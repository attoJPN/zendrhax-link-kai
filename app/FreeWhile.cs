using System.Text.Json;

namespace MuseWindows;

/// <summary>
/// «Sin preguntar» durante un rato: lo que el dueño tiene en «preguntar» deja de preguntarse el tiempo que
/// elija, y vuelve solo. Lo abre y lo cierra el dueño aquí; el reloj lo lleva el motor y no se guarda en disco.
/// El motor dice cuánto queda, no a qué hora acaba: la hora se repite o salta con el cambio de horario.
/// </summary>
public static class FreeWhile
{
    /// <summary>Los ratos que se ofrecen. El motor no acepta otros.</summary>
    public static readonly int[] Minutes = [15, 30, 60, 120];

    /// <summary>Lo que un rato puede dejar sin preguntar, en el orden en que se enseña. Igual que en el motor.</summary>
    public static readonly string[] Kinds =
        ["system.run", "file.read", "file.write", "screen.capture", "screen.input", "pc.clipboard", "pc.controls"];

    public static string Length(int minutes) =>
        minutes < 60 ? Loc.T("{0} minutos", minutes) : minutes == 60 ? Loc.T("1 hora") : Loc.T("{0} horas", minutes / 60);

    /// <summary>Un instante como la hora que verá el dueño en el reloj de este PC.</summary>
    public static string Hour(DateTimeOffset when, TimeZoneInfo? zone = null) =>
        TimeZoneInfo.ConvertTime(when, zone ?? TimeZoneInfo.Local).ToString("HH:mm", System.Globalization.CultureInfo.InvariantCulture);

    /// <summary>Lo que queda, en minutos hacia arriba: «1 minuto» es el último.</summary>
    public static int MinutesLeft(TimeSpan left) => (int)Math.Ceiling(Math.Max(0, left.TotalMinutes));

    public static string Remaining(TimeSpan left) => MinutesLeft(left) switch
    {
        <= 1 => Loc.T("1 minuto"),
        < 60 and var minutes => Loc.T("{0} minutos", minutes),
        var minutes => Loc.T("{0} h {1} min", minutes / 60, minutes % 60),
    };

    public static string KindName(string kind) => kind switch
    {
        "pc.clipboard" => Loc.T("Usar el portapapeles"),
        "pc.controls" => Loc.T("Volumen, brillo y bloqueo"),
        _ => PermissionProfiles.CommandName(kind),
    };

    /// <summary>Lo que se abriría ahora: solo lo que está en «preguntar». Lo apagado y lo ya permitido no cambian.</summary>
    public static List<string> WouldOpen(IReadOnlyDictionary<string, string> modes) =>
        Kinds.Where(kind => (modes.TryGetValue(kind, out var mode) ? mode : kind == "screen.input" ? "deny" : "ask") == "ask").ToList();

    /// <summary>Un rato abierto. Si no es seguro (<paramref name="Sure"/>), cuenta como abierto todo lo que podría estarlo.</summary>
    public sealed record Open(TimeSpan Left, IReadOnlyList<string> Kinds, bool Sure);

    /// <summary>
    /// Lo que dice el motor: cuánto queda y qué abre; null si dice que no hay nada abierto. Lo que no se entiende
    /// no se da por cerrado: la app diría que se pregunta sin saberlo, y quitaría el botón para acabarlo.
    /// </summary>
    public static Open? Read(JsonElement message)
    {
        var unsure = new Open(TimeSpan.Zero, Kinds, Sure: false);
        if (message.ValueKind != JsonValueKind.Object || !message.TryGetProperty("left", out var left) ||
            left.ValueKind != JsonValueKind.Number || !left.TryGetDouble(out var seconds) ||
            !(seconds >= 0 && seconds <= 4 * 3600 + 60))        // más de lo que el motor concede nunca no se cree
        {
            return unsure;
        }
        if (seconds == 0) return null;
        if (!message.TryGetProperty("kinds", out var listed) || listed.ValueKind != JsonValueKind.Array) return unsure;
        var kinds = Kinds.Where(kind => listed.EnumerateArray().Any(one => one.ValueKind == JsonValueKind.String && one.ValueEquals(kind))).ToList();
        return new Open(TimeSpan.FromSeconds(seconds), kinds, Sure: true);
    }

    /// <summary>Los permisos como valen ahora: lo guardado y, con un rato abierto, lo que eso deja sin preguntar.</summary>
    public static Dictionary<string, string> Effective(IReadOnlyDictionary<string, string> modes, IReadOnlyList<string> open)
    {
        var now = modes.ToDictionary(pair => pair.Key, pair => pair.Value);
        foreach (var kind in open.Where(Kinds.Contains))       // lo que un rato no puede abrir, no se enseña abierto
        {
            if ((now.TryGetValue(kind, out var mode) ? mode : kind == "screen.input" ? "deny" : "ask") == "ask") now[kind] = "allow";
        }
        return now;
    }

    /// <summary>Lo que se le dice al dueño antes de empezar: hasta cuándo, qué se abre y qué no.</summary>
    public static string Warning(IReadOnlyDictionary<string, string> modes, int minutes, DateTimeOffset now, TimeZoneInfo? zone = null)
    {
        var opens = WouldOpen(modes);
        var brake = !modes.TryGetValue("system.brake", out var braked) || braked == "allow";
        var lines = new List<string>
        {
            Loc.T("Hasta las {0}, Muse hará esto sin preguntarte:", Hour(now.AddMinutes(minutes), zone)),
            string.Join("\n", opens.Select(kind => "•  " + KindName(kind))),
        };
        if (opens.Contains("system.run")) lines.Add(PermissionProfiles.RunRisk(brake));
        if (opens.Contains("screen.input")) lines.Add(PermissionProfiles.InputRisk());
        lines.Add(Loc.T("Lo que tienes apagado sigue apagado. Actuar como administrador y apagar el PC se preguntan igual, y usar otras IA y los servidores MCP siguen como están."));
        lines.Add(Loc.T("Después vuelve a preguntarse solo. Pausar a Muse o cerrar la app lo acaba antes."));
        return string.Join("\n\n", lines);
    }
}
