using System.Text.Json;

namespace MuseWindows;

/// <summary>
/// «Sin preguntar» durante un rato: lo que el dueño tiene en «preguntar» deja de preguntarse el tiempo que
/// elija, y vuelve solo. Lo abre y lo cierra el dueño aquí; el reloj lo lleva el motor y no se guarda en disco.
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

    /// <summary>Una hora del día, como se enseña al dueño.</summary>
    public static string Hour(DateTime when) => when.ToString("HH:mm", System.Globalization.CultureInfo.InvariantCulture);

    public static string KindName(string kind) => kind switch
    {
        "pc.clipboard" => Loc.T("Usar el portapapeles"),
        "pc.controls" => Loc.T("Volumen, brillo y bloqueo"),
        _ => PermissionProfiles.CommandName(kind),
    };

    /// <summary>Lo que se abriría ahora: solo lo que está en «preguntar». Lo apagado y lo ya permitido no cambian.</summary>
    public static List<string> WouldOpen(IReadOnlyDictionary<string, string> modes) =>
        Kinds.Where(kind => (modes.TryGetValue(kind, out var mode) ? mode : kind == "screen.input" ? "deny" : "ask") == "ask").ToList();

    /// <summary>
    /// Lo que dice el motor: hasta cuándo y qué. Sin hora, con una hora ya pasada o con algo que no se entiende,
    /// no hay nada abierto: ante la duda la app enseña que se pregunta.
    /// </summary>
    public static (DateTime? Until, IReadOnlyList<string> Kinds) Read(JsonElement message, DateTime now)
    {
        if (message.ValueKind != JsonValueKind.Object || !message.TryGetProperty("until", out var until) ||
            until.ValueKind != JsonValueKind.Number || !until.TryGetDouble(out var seconds) ||
            double.IsNaN(seconds) || seconds <= 0 || seconds > 4102444800)
        {
            return (null, []);
        }
        var at = DateTimeOffset.FromUnixTimeMilliseconds((long)(seconds * 1000)).LocalDateTime;
        // Más de lo que el motor concede nunca (4 horas) tampoco se cree.
        if (at <= now || at > now.AddHours(4).AddMinutes(1)) return (null, []);
        var kinds = new List<string>();
        if (message.TryGetProperty("kinds", out var listed) && listed.ValueKind == JsonValueKind.Array)
        {
            foreach (var kind in listed.EnumerateArray())
            {
                if (kind.ValueKind == JsonValueKind.String && Kinds.Contains(kind.GetString())) kinds.Add(kind.GetString()!);
            }
        }
        return (at, kinds);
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
    public static string Warning(IReadOnlyDictionary<string, string> modes, int minutes, DateTime now)
    {
        var opens = WouldOpen(modes);
        var brake = !modes.TryGetValue("system.brake", out var braked) || braked == "allow";
        var lines = new List<string>
        {
            Loc.T("Hasta las {0}, Muse hará esto sin preguntarte:", Hour(now.AddMinutes(minutes))),
            string.Join("\n", opens.Select(kind => "•  " + KindName(kind))),
        };
        if (opens.Contains("system.run")) lines.Add(PermissionProfiles.RunRisk(brake));
        if (opens.Contains("screen.input")) lines.Add(PermissionProfiles.InputRisk());
        lines.Add(Loc.T("Lo que tienes apagado sigue apagado. Actuar como administrador y apagar el PC se preguntan igual, y los servidores MCP siguen como están."));
        lines.Add(Loc.T("Después vuelve a preguntarse solo. Pausar a Muse o cerrar la app lo acaba antes."));
        return string.Join("\n\n", lines);
    }
}
