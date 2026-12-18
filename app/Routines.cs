using System.Globalization;
using System.Text.Json;

namespace MuseWindows;

/// <summary>Un encargo guardado: un nombre, lo que se le escribe a Muse y, si el dueño quiere, a qué hora cada día.</summary>
public sealed record Routine(string Id, string Name, string Text, string At = "", string LastRun = "")
{
    public bool Timed => At.Length > 0;
}

/// <summary>
/// Las rutinas del dueño: encargos que le escribió a Muse y quiere repetir con un clic o a una hora. Es el dueño
/// quien las crea y las lanza; la app solo manda su texto al chat, como si lo escribiera él. Se guardan en la
/// carpeta de la app, que Muse no puede tocar: así no puede dejarse encargos a sí mismo.
/// </summary>
public static class Routines
{
    public const int Most = 30, MostName = 60, MostText = 4000;
    /// <summary>Cuánto después de su hora se manda todavía una rutina: si la app estaba cerrada más tiempo, se salta.</summary>
    public static readonly TimeSpan Late = TimeSpan.FromMinutes(10);

    /// <summary>Quien la manda de verdad (lo pone la app al arrancar): la rutina, y si el dueño la mandó a mano.
    /// False si no hay conexión.</summary>
    public static Func<Routine, bool, bool>? Runner { get; set; }

    public static event Action? Changed;

    public static string File => Path.Combine(Paths.Data, "routines.json");

    /// <summary>La hora «HH:mm» bien escrita, o null si no es una hora.</summary>
    public static string? Hour(string? written) =>
        TimeOnly.TryParseExact((written ?? "").Trim(), ["H:mm", "HH:mm"], CultureInfo.InvariantCulture, DateTimeStyles.None, out var time)
            ? time.ToString("HH:mm", CultureInfo.InvariantCulture) : null;

    /// <summary>Por qué no vale lo que el dueño escribió, o null si vale.</summary>
    public static string? Problem(string name, string text, string at) =>
        name.Trim().Length == 0 ? "name" : text.Trim().Length == 0 ? "text"
        : name.Trim().Length > MostName || text.Length > MostText ? "long"
        : at.Trim().Length > 0 && Hour(at) is null ? "hour" : null;

    /// <summary>Las que toca mandar ahora: tienen hora, ya llegó (hace poco) y hoy aún no se mandaron.</summary>
    public static List<Routine> Due(IEnumerable<Routine> all, DateTime now)
    {
        var today = now.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
        return [.. all.Where(routine => routine.Timed && routine.LastRun != today && Hour(routine.At) is { } at
            && TimeOnly.ParseExact(at, "HH:mm", CultureInfo.InvariantCulture) is var time
            && now.TimeOfDay >= time.ToTimeSpan() && now.TimeOfDay - time.ToTimeSpan() < Late)];
    }

    /// <summary>Lo guardado, sin lo que no se entienda.</summary>
    public static List<Routine> Parse(string json)
    {
        var found = new List<Routine>();
        try
        {
            using var saved = JsonDocument.Parse(json);
            if (saved.RootElement.ValueKind != JsonValueKind.Array) return found;
            foreach (var one in saved.RootElement.EnumerateArray())
            {
                string Read(string name) => one.ValueKind == JsonValueKind.Object && one.TryGetProperty(name, out var value)
                    && value.ValueKind == JsonValueKind.String ? value.GetString() ?? "" : "";
                var (id, name, text, at) = (Read("id"), Read("name"), Read("text"), Read("at"));
                if (id.Length > 0 && Problem(name, text, at) is null && found.Count < Most && found.All(other => other.Id != id))
                {
                    found.Add(new Routine(id, name.Trim(), text, Hour(at) ?? "", Read("last_run")));
                }
            }
        }
        catch (JsonException)
        {
        }
        return found;
    }

    public static string Write(IEnumerable<Routine> all) => JsonSerializer.Serialize(
        all.Select(routine => new { id = routine.Id, name = routine.Name, text = routine.Text, at = routine.At, last_run = routine.LastRun }));

    public static List<Routine> Load()
    {
        try
        {
            return Parse(System.IO.File.ReadAllText(File));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return [];
        }
    }

    public static void Save(IEnumerable<Routine> all)
    {
        try
        {
            System.IO.File.WriteAllText(File, Write(all));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            Paths.LogAppError(error);
        }
        Changed?.Invoke();
    }

    /// <summary>Manda una ahora. Si tiene hora, hoy ya cuenta como mandada.</summary>
    /// <param name="byHand">El dueño pulsó «Mandar ahora»; si no, salió sola a su hora y puede no estar delante.</param>
    public static bool Run(string id, DateTime now, bool byHand)
    {
        var all = Load();
        var at = all.FindIndex(routine => routine.Id == id);
        if (at < 0 || Runner is null || !Runner(all[at], byHand)) return false;
        all[at] = all[at] with { LastRun = now.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture) };
        Save(all);
        return true;
    }
}
