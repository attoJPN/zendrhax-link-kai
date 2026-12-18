using System.Globalization;
using System.Text.Json;

namespace MuseWindows;

/// <summary>Un encargo guardado: un nombre, lo que se le escribe a Muse y, si el dueño quiere, a qué hora cada día.</summary>
/// <param name="State">Cómo quedó el último envío (el de <paramref name="LastRun"/>): «pending» se mandó y no se
/// sabe si llegó, «sent» llegó, «failed» no llegó. Vacío en las de antes.</param>
public sealed record Routine(string Id, string Name, string Text, string At = "", string LastRun = "", string State = "")
{
    public const string Pending = "pending", Sent = "sent", Failed = "failed";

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
    /// Devuelve el número del envío, con el que el motor dirá después si llegó; null si no hay conexión.</summary>
    public static Func<Routine, bool, int?>? Runner { get; set; }

    public static event Action? Changed;

    public static string File => Path.Combine(Paths.Data, "routines.json");

    /// <summary>De dónde se leen y dónde se guardan: el archivo. Las comprobaciones ponen otro sitio.</summary>
    public static Func<string?> Reader { get; set; } = ReadFile;
    public static Func<string, bool> Writer { get; set; } = WriteFile;

    // Lo ya mandado desde que arrancó la app (rutina y día), y los envíos que esperan la respuesta del motor. Lo
    // primero es lo que impide mandar dos veces lo mismo aunque el disco no deje apuntarlo.
    private static readonly HashSet<string> Queued = [];
    private static readonly Dictionary<int, (string Id, string Day)> Waiting = [];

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
                    var state = Read("state");
                    found.Add(new Routine(id, name.Trim(), text, Hour(at) ?? "", Read("last_run"),
                        state is Routine.Pending or Routine.Sent or Routine.Failed ? state : ""));
                }
            }
        }
        catch (JsonException)
        {
        }
        return found;
    }

    public static string Write(IEnumerable<Routine> all) => JsonSerializer.Serialize(
        all.Select(routine => new { id = routine.Id, name = routine.Name, text = routine.Text, at = routine.At, last_run = routine.LastRun, state = routine.State }));

    private static string? ReadFile()
    {
        try
        {
            return System.IO.File.ReadAllText(File);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return null;
        }
    }

    private static bool WriteFile(string json)
    {
        try
        {
            System.IO.File.WriteAllText(File, json);
            return true;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            Paths.LogAppError(error);
            return false;
        }
    }

    public static List<Routine> Load() => Parse(Reader() ?? "");

    /// <summary>Guarda la lista. False si el disco no dejó.</summary>
    public static bool Save(IEnumerable<Routine> all)
    {
        var saved = Writer(Write(all));
        Changed?.Invoke();
        return saved;
    }

    /// <summary>Manda una ahora. Si tiene hora, hoy ya cuenta como mandada.</summary>
    /// <remarks>
    /// Primero se apunta («pendiente», con el día) y después se manda: si la app se corta en medio, se sabe que
    /// salió. Sola, a su hora, no sale si no se pudo apuntar, y nunca dos veces el mismo día mientras la app siga
    /// abierta. Que llegó lo dice el motor después (<see cref="Confirm"/>).
    /// </remarks>
    /// <param name="byHand">El dueño pulsó «Mandar ahora»; si no, salió sola a su hora y puede no estar delante.</param>
    public static bool Run(string id, DateTime now, bool byHand)
    {
        var all = Load();
        var at = all.FindIndex(routine => routine.Id == id);
        if (at < 0 || Runner is null) return false;
        var today = now.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
        var key = id + "|" + today;
        if (!byHand && Queued.Contains(key)) return false;
        var before = all[at];
        all[at] = before with { LastRun = today, State = Routine.Pending };
        var noted = Writer(Write(all));
        if (!noted && !byHand) return false;       // sin poder apuntarla volvería a salir cada medio minuto
        if (Runner(before, byHand) is not { } number)
        {
            all[at] = before;                       // no hay conexión: no salió, se deja como estaba
            if (noted) Writer(Write(all));
            return false;
        }
        Queued.Add(key);
        Waiting[number] = (id, today);
        Changed?.Invoke();
        return true;
    }

    /// <summary>El motor dice cómo acabó el envío con ese número: llegó al chat de Muse o no.</summary>
    public static void Confirm(int number, bool arrived)
    {
        if (!Waiting.Remove(number, out var sent)) return;     // no era una rutina
        var all = Load();
        var at = all.FindIndex(routine => routine.Id == sent.Id);
        if (at < 0 || all[at].LastRun != sent.Day) return;      // la quitaron, o ya se mandó otro día
        all[at] = all[at] with { State = arrived ? Routine.Sent : Routine.Failed };
        Save(all);
    }

    /// <summary>Solo para las comprobaciones: como una app recién abierta.</summary>
    public static void Forget()
    {
        Queued.Clear();
        Waiting.Clear();
    }
}
