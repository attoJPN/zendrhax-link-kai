namespace MuseWindows;

/// <summary>
/// Cómo se le cuenta al dueño lo que Muse pide con las herramientas del PC: el portapapeles, el volumen, el brillo,
/// bloquear, apagar y las ventanas. El motor manda los datos (<c>action</c>, <c>text</c>, <c>where</c>); las frases
/// se ponen aquí, en el idioma de la app, para la ventana que pregunta y para Actividad.
/// </summary>
public static class PcTools
{
    public static bool Is(string command) => command is "clipboard.read" or "clipboard.write" or "pc.volume"
        or "pc.brightness" or "pc.lock" or "pc.power" or "screen.windows" or "screen.arrange";

    /// <summary>
    /// Una carpeta que no se le puede cerrar a Muse: un disco entero, o una que lleva dentro lo que la app, Muse o
    /// Windows necesitan (los datos de la app, la carpeta temporal, AppData, Windows).
    /// </summary>
    public static bool TooWide(string folder, IEnumerable<string>? needed = null)
    {
        static string Plain(string path) => Path.GetFullPath(path).TrimEnd('\\', '/').ToLowerInvariant();
        string chosen;
        try
        {
            if (!Path.IsPathFullyQualified(folder)) return true;
            chosen = Plain(folder);
        }
        catch (Exception e) when (e is ArgumentException or NotSupportedException or PathTooLongException)
        {
            return true;
        }
        if (chosen.Length <= 3) return true;
        needed ??= [
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
            Environment.GetFolderPath(Environment.SpecialFolder.Windows),
            Path.GetTempPath(), AppContext.BaseDirectory,
        ];
        return needed.Where(path => path.Length > 0).Select(Plain).Any(path => path == chosen || path.StartsWith(chosen + "\\", StringComparison.Ordinal));
    }

    /// <summary>El título de la ventana que pregunta.</summary>
    public static string Title(string command, string action) => command switch
    {
        "clipboard.read" => Loc.T("Muse quiere leer lo que tienes copiado"),
        "clipboard.write" => Loc.T("Muse quiere dejarte un texto listo para pegar"),
        "pc.volume" => Loc.T("Muse quiere usar el volumen de tu PC"),
        "pc.brightness" => Loc.T("Muse quiere usar el brillo de la pantalla"),
        "pc.lock" => Loc.T("Muse quiere bloquear tu sesión de Windows"),
        "pc.power" => action switch
        {
            "sleep" => Loc.T("Muse quiere suspender tu PC"),
            "shutdown" => Loc.T("Muse quiere apagar tu PC"),
            "restart" => Loc.T("Muse quiere reiniciar tu PC"),
            _ => Loc.T("Muse quiere anular el apagado en marcha"),
        },
        "screen.windows" => Loc.T("Muse quiere ver qué ventanas tienes abiertas"),
        _ => Loc.T("Muse quiere colocar una de tus ventanas"),
    };

    public static string Glyph(string command) => command switch
    {
        "clipboard.read" or "clipboard.write" => "\uE77F",
        "pc.volume" => "\uE767",
        "pc.brightness" => "\uE706",
        "pc.lock" => "\uE72E",
        "pc.power" => "\uE7E8",
        _ => "\uE737",
    };

    /// <summary>El nombre corto de la acción, para Actividad.</summary>
    public static string Kind(string command) => command switch
    {
        "clipboard.read" => Loc.T("Leer lo que tienes copiado"),
        "clipboard.write" => Loc.T("Dejar un texto en el portapapeles"),
        "pc.volume" => Loc.T("Volumen del PC"),
        "pc.brightness" => Loc.T("Brillo de la pantalla"),
        "pc.lock" => Loc.T("Bloquear la sesión"),
        "pc.power" => Loc.T("Apagar, reiniciar o suspender"),
        "screen.windows" => Loc.T("Ver qué ventanas hay abiertas"),
        "screen.arrange" => Loc.T("Colocar una ventana"),
        _ => command,
    };

    /// <summary>Qué va a pasar, en una frase.</summary>
    public static string What(string command, string action, string text, string where) => command switch
    {
        "clipboard.read" => Loc.T("El texto que hayas copiado, o los nombres de los archivos copiados"),
        "clipboard.write" => Loc.T("Un texto de {0} caracteres", where.Length > 0 ? where : text.Length.ToString()),
        "pc.volume" => string.Join(" · ", new[]
            {
                text.Length > 0 ? Loc.T("Volumen al {0} %", text) : "",
                action == "mute" ? Loc.T("Silenciar el sonido") : action == "unmute" ? Loc.T("Volver a activar el sonido") : "",
            }.Where(part => part.Length > 0).DefaultIfEmpty(Loc.T("Solo ver cómo está"))),
        "pc.brightness" => text.Length == 0 ? Loc.T("Solo ver cómo está")
            : where.Length > 0 ? Loc.T("Brillo al {0} % en la pantalla {1}", text, where) : Loc.T("Brillo al {0} %", text),
        "pc.lock" => Loc.T("Como al pulsar Win+L"),
        "pc.power" => action switch
        {
            "sleep" => Loc.T("Suspender el PC ahora"),
            "shutdown" => Loc.T("Apagar el PC dentro de {0} min", text.Length > 0 ? text : "1"),
            "restart" => Loc.T("Reiniciar el PC dentro de {0} min", text.Length > 0 ? text : "1"),
            _ => Loc.T("Anular el apagado o el reinicio que está en marcha"),
        },
        "screen.windows" => Loc.T("El título y el programa de cada ventana abierta"),
        _ => Loc.T("{0}: la ventana «{1}»", Arrange(action, where), text),
    };

    private static string Arrange(string action, string where) => action switch
    {
        "front" => Loc.T("Traer al frente"),
        "minimize" => Loc.T("Minimizar"),
        "maximize" => Loc.T("Maximizar"),
        "restore" => Loc.T("Restaurar"),
        "close" => Loc.T("Cerrar"),
        "left" => Loc.T("Poner en la mitad izquierda"),
        "right" => Loc.T("Poner en la mitad derecha"),
        "top" => Loc.T("Poner en la mitad de arriba"),
        "bottom" => Loc.T("Poner en la mitad de abajo"),
        "screen" => Loc.T("Llevar a la pantalla {0}", where),
        _ => action,
    };

    /// <summary>Lo mismo, a partir de la línea que guarda Actividad («acción · texto · dónde», sin lo que falte).</summary>
    public static string FromSummary(string command, string summary)
    {
        var parts = summary.Split(" · ", StringSplitOptions.RemoveEmptyEntries);
        static bool Number(string part) => part.Length > 0 && part.All(char.IsAsciiDigit);
        switch (command)
        {
            case "clipboard.write":
                return What(command, "", "", summary.Split(' ')[0]);
            case "pc.volume":
                return What(command, parts.FirstOrDefault(part => !Number(part)) ?? "", parts.FirstOrDefault(Number) ?? "", "");
            case "pc.brightness":
                return What(command, "", parts.ElementAtOrDefault(0) ?? "", parts.ElementAtOrDefault(1) ?? "");
            case "pc.power":
                return What(command, parts.ElementAtOrDefault(0) ?? "", parts.ElementAtOrDefault(1) ?? "", "");
            case "screen.arrange" when parts.Length >= 2:
                var toScreen = parts[0] == "screen" && parts.Length >= 3 && Number(parts[^1]);
                var title = string.Join(" · ", parts[1..(toScreen ? ^1 : parts.Length)]);
                return What(command, parts[0], title, toScreen ? parts[^1] : "");
            default:
                return What(command, "", "", "");
        }
    }
}
