namespace MuseWindows;

/// <summary>Un perfil de permisos: lo que fija para cada tipo de acción. Los define el motor.</summary>
public sealed record PermissionProfile(string Id, IReadOnlyDictionary<string, string> Modes);

/// <summary>Lo que cambiaría un permiso al aplicar un perfil.</summary>
public sealed record ProfileChange(string Command, string From, string To)
{
    /// <summary>Si deja a Muse hacer más que ahora: es lo único que se confirma.</summary>
    public bool Widens => PermissionProfiles.Rank(To) > PermissionProfiles.Rank(From);
}

/// <summary>Cómo está este PC para Muse ahora mismo, dicho en una línea, y qué cambiar para dejarle menos.</summary>
/// <param name="Level">«open» (actúa sin que nadie lo vea antes), «some» (lee o cambia archivos, o mira, sin preguntar), «asks» u «off».</param>
public sealed record Posture(string Level, string Title, string Message);

/// <summary>Nombres y textos de los perfiles, y la cuenta de qué cambia al aplicar uno.</summary>
public static class PermissionProfiles
{
    public const string Mine = "mine";

    /// <summary>Lo que fija un perfil, en el orden en que se enseña. Lo demás no lo toca ninguno.</summary>
    public static readonly string[] Commands =
        ["system.run", "system.admin", "screen.capture", "screen.input", "file.read", "file.write"];

    public static int Rank(string mode) => mode switch { "allow" => 2, "ask" => 1, _ => 0 };

    public static string Name(string id) => id switch
    {
        "look" => Loc.T("Solo mirar"),
        "careful" => Loc.T("Preguntar todo"),
        "work" => Loc.T("Trabajo"),
        "free" => Loc.T("Manos libres"),
        Mine => Loc.T("Mi perfil"),
        _ => Loc.T("Personalizado"),
    };

    public static string About(string id) => id switch
    {
        "look" => Loc.T("Muse puede leer archivos y ver la pantalla, preguntándote cada vez. No ejecuta comandos ni cambia nada."),
        "careful" => Loc.T("Lo de fábrica: Muse te pregunta antes de cada comando, cada archivo y cada mirada. Sin ratón ni administrador."),
        "work" => Loc.T("Comandos y archivos sin preguntar, para que trabaje seguido. Te pregunta para ver la pantalla, usar el ratón o actuar como administrador. Nadie ve sus comandos antes: un error suyo puede borrar o cambiar cosas tuyas."),
        "free" => Loc.T("Todo sin preguntar, también la pantalla y el ratón. Solo te pregunta para actuar como administrador. Es dejarle tu sitio en el PC: actúa como tú en todo lo que tengas abierto."),
        Mine => Loc.T("Los permisos que guardaste como tuyos."),
        _ => Loc.T("Los permisos de ahora no coinciden con ningún perfil. Elige uno para cambiarlos todos de una vez, o guárdalos como «Mi perfil»."),
    };

    public static string CommandName(string command) => command switch
    {
        "system.run" => Loc.T("Ejecutar comandos"),
        "system.admin" => Loc.T("Actuar como administrador"),
        "screen.capture" => Loc.T("Ver la pantalla"),
        "screen.input" => Loc.T("Usar el ratón y el teclado"),
        "file.read" => Loc.T("Leer archivos"),
        _ => Loc.T("Crear y modificar archivos"),
    };

    public static string ModeName(string mode) => mode switch
    {
        "allow" => Loc.T("sin preguntar"),
        "ask" => Loc.T("preguntándote"),
        _ => Loc.T("apagado"),
    };

    /// <summary>Qué permisos cambiarían, en orden. Un permiso que el motor aún no ha dicho cuenta como apagado.</summary>
    public static List<ProfileChange> Changes(IReadOnlyDictionary<string, string> now, IReadOnlyDictionary<string, string> target)
    {
        var changes = new List<ProfileChange>();
        foreach (var command in Commands)
        {
            if (!target.TryGetValue(command, out var to)) continue;
            var from = now.TryGetValue(command, out var mode) ? mode : "deny";
            if (from != to) changes.Add(new ProfileChange(command, from, to));
        }
        return changes;
    }

    /// <summary>Qué puede pasar con los comandos sin preguntar, y si el freno sigue puesto.</summary>
    public static string RunRisk(bool brake) =>
        Loc.T("Un error suyo puede borrar o estropear cosas de tu cuenta de Windows: archivos, programas, ajustes. Lo que borra un comando no tiene copia.") + " " +
        (brake ? Loc.T("Lo que no tiene vuelta atrás se te sigue preguntando.") : Loc.T("Tampoco se pregunta lo que no tiene vuelta atrás: ese freno está apagado."));

    /// <summary>Qué quiere decir el ratón y el teclado sin preguntar.</summary>
    public static string InputRisk() =>
        Loc.T("Con el ratón y el teclado actúa como tú en cualquier programa o web donde tengas la sesión abierta: puede enviar un mensaje o confirmar una compra.");

    /// <summary>
    /// El aviso que queda a la vista en Permisos mientras Muse actúa sin que nadie lo vea antes;
    /// null si todo lo que cambia cosas se pregunta.
    /// </summary>
    public static (string Title, string Message)? Risk(IReadOnlyDictionary<string, string> modes)
    {
        bool Is(string command, string mode, string unset) => (modes.TryGetValue(command, out var now) ? now : unset) == mode;
        var run = Is("system.run", "allow", "ask");
        var input = Is("screen.input", "allow", "deny");
        if (!run && !input)
        {
            return null;
        }
        var title = run && input ? Loc.T("Muse actúa en este PC sin que lo veas antes") : run ? Loc.T("Muse ejecuta comandos sin que los veas antes") : Loc.T("Muse usa el ratón y el teclado sin que lo veas antes");
        var parts = new List<string>();
        if (run)
        {
            parts.Add(RunRisk(Is("system.brake", "allow", "allow")));
        }
        if (input)
        {
            parts.Add(InputRisk());
        }
        parts.Add(Loc.T("Pasa con cualquier IA que actúa sin revisión: mira Actividad de vez en cuando."));
        return (title, string.Join(" ", parts));
    }

    /// <summary>
    /// El resumen que encabeza Permisos: en qué punto está el PC entre «todo se pregunta» y «Muse actúa solo»,
    /// y qué tocar para bajarlo. ``modes`` son los permisos como valen ahora (con un rato «sin preguntar» ya contado);
    /// ``freeUntil`` dice que parte de eso es de un rato y hasta cuándo.
    /// </summary>
    public static Posture PostureOf(IReadOnlyDictionary<string, string> modes, DateTimeOffset? freeUntil = null)
    {
        string Now(string command, string unset) => modes.TryGetValue(command, out var now) ? now : unset;
        bool On(string command, string unset = "deny") => Now(command, unset) == "allow";
        var run = On("system.run", "ask");
        var input = On("screen.input");
        var quiet = new[] { "file.read", "file.write", "screen.capture" }.Where(command => On(command, "ask")).ToList();
        var parts = new List<string>();
        if (freeUntil is { } until)
        {
            parts.Add(Loc.T("Hasta las {0} no se pregunta lo que normalmente preguntas; después vuelve solo.", FreeWhile.Hour(until)));
        }
        string level, title;
        if (run || input)
        {
            var risk = Risk(modes)!.Value;
            (level, title) = ("open", risk.Title);
            parts.Add(risk.Message);
            var lower = new List<string>();
            if (run) lower.Add(Loc.T("pon «Ejecutar comandos» en preguntar"));
            if (input) lower.Add(Loc.T("pon «Usar el ratón y el teclado» en preguntar"));
            if (run && !On("lock.isolated")) lower.Add(Loc.T("o enciende el modo aislado, para que sea Windows quien le cierre lo que tú elijas"));
            parts.Add(Loc.T("Para dejarle menos: {0}.", string.Join(", ", lower)));
        }
        else if (quiet.Count > 0)
        {
            (level, title) = ("some", Loc.T("Muse lee o cambia cosas sin preguntar, pero no actúa solo"));
            parts.Add(Loc.T("Sin preguntar: {0}. Los comandos y el ratón no pasan sin que los veas antes.", string.Join(", ", quiet.Select(CommandName))));
            if (quiet.Contains("file.read") || quiet.Contains("screen.capture"))
            {
                parts.Add(Loc.T("Lo que lee y lo que ve llega a Muse sin que lo veas antes: cierra las carpetas y excluye las apps que no deba ver."));
            }
        }
        else if (Commands.All(command => Now(command, command is "system.admin" or "screen.input" ? "deny" : "ask") == "deny"))
        {
            (level, title) = ("off", Loc.T("Muse no puede hacer nada en este PC"));
            parts.Add(Loc.T("Todo está apagado: no ejecuta, no lee, no mira y no pulsa. Enciende lo que quieras dejarle."));
        }
        else
        {
            (level, title) = ("asks", Loc.T("Muse te pregunta antes de actuar"));
            parts.Add(Loc.T("Nada de lo que ejecuta, lee, cambia o pulsa pasa sin que lo veas antes."));
        }
        if (level != "off" && On("chat.approve"))
        {
            parts.Add(On("chat.approve.admin")
                ? Loc.T("Las preguntas también se pueden contestar desde el chat, incluidas las de administrador: quien tenga tu cuenta de Muse puede decir que sí.")
                : Loc.T("Las preguntas también se pueden contestar desde el chat: quien tenga tu cuenta de Muse puede decir que sí."));
        }
        return new Posture(level, title, string.Join(" ", parts));
    }

    /// <summary>Una línea por cambio: «Ejecutar comandos: preguntándote → sin preguntar».</summary>
    public static string Explain(IEnumerable<ProfileChange> changes) => string.Join("\n",
        changes.Select(change => $"•  {CommandName(change.Command)}: {ModeName(change.From)} → {ModeName(change.To)}"));
}
