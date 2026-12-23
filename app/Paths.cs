namespace MuseWindows;

/// <summary>Dónde están los datos de la app y el motor de Python.</summary>
public static class Paths
{
    /// <summary>
    /// La misma carpeta que usa el motor: %LOCALAPPDATA%\MuseWindows. MUSEWIN_DATA_DIR la cambia,
    /// para probar una copia de la app sin tocar los ajustes ni la sesión de la instalada.
    /// </summary>
    public static string Data { get; } =
        Chosen("MUSEWIN_DATA_DIR") is { } chosen
            ? Path.GetFullPath(chosen)
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MuseWindows");

    /// <summary>True si esta copia usa su propia carpeta de datos: puede abrirse junto a la instalada.</summary>
    public static bool IsSeparateCopy => Chosen("MUSEWIN_DATA_DIR") is not null;

    /// <summary>La app instalada (con su desinstalador al lado) no hace caso de estas variables: cualquier
    /// programa del usuario puede ponerlas (setx) y llevar los permisos o el motor a otra carpeta.</summary>
    private static bool Installed => File.Exists(Path.Combine(AppContext.BaseDirectory, "unins000.exe"));

    private static string? Chosen(string name) =>
        !Installed && Environment.GetEnvironmentVariable(name) is { Length: > 0 } value ? value : null;

    /// <summary>
    /// Qué Muse se usa en esta sesión de la app (<see cref="MuseAccounts"/>). Se lee una sola vez, al abrirla:
    /// cambiar de Muse la reinicia, así el motor y el chat nunca van cada uno con uno distinto.
    /// </summary>
    public static string Muse { get; } = MuseAccounts.Load(Data).Current;

    /// <summary>La vinculación y el token del Muse que se usa.</summary>
    public static string State => MuseAccounts.StateFolder(Data, Muse);

    /// <summary>El inicio de sesión del chat del Muse que se usa.</summary>
    public static string WebViewData => MuseAccounts.WebFolder(Data, Muse);
    public static string ActivityLog => Path.Combine(Data, "activity.jsonl");

    /// <summary>Donde el motor guarda cada archivo antes de que Muse lo cambie.</summary>
    public static string Backups => Path.Combine(Data, "backups");
    public static string EngineLog => Path.Combine(Data, "engine.log");

    /// <summary>La salida del servicio de voz local que arranca el motor (si ha arrancado alguna vez).</summary>
    public static string TtsServiceLog => Path.Combine(Data, "tts-service.log");
    public static string AppLog => Path.Combine(Data, "app.log");
    public static string Icon => Path.Combine(AppContext.BaseDirectory, "Assets", "zendrhax-link.ico");

    /// <summary>La guía para vincular el PC, que va junto a la carpeta del motor (docs/).</summary>
    public static string? PairingGuide()
    {
        var engine = FindEngine();
        if (engine is null)
        {
            return null;
        }
        var docs = Path.GetFullPath(Path.Combine(engine, "..", "docs"));
        var english = Path.Combine(docs, "pairing.html");
        var spanish = Path.Combine(docs, "vincular.html");
        return Loc.IsEnglish && File.Exists(english) ? english : File.Exists(spanish) ? spanish : null;
    }

    public static void EnsureDataFolder() => Directory.CreateDirectory(Data);

    /// <summary>
    /// La carpeta engine/: la que diga MUSEWIN_ENGINE_DIR o, si no, la que se encuentre
    /// subiendo desde el .exe. Instalada, está junto al .exe; al compilar, en el repositorio.
    /// </summary>
    public static string? FindEngine()
    {
        var chosen = Chosen("MUSEWIN_ENGINE_DIR");
        if (!string.IsNullOrEmpty(chosen) && IsEngine(chosen))
        {
            return chosen;
        }
        for (var folder = new DirectoryInfo(AppContext.BaseDirectory); folder is not null; folder = folder.Parent)
        {
            var candidate = Path.Combine(folder.FullName, "engine");
            if (IsEngine(candidate))
            {
                return candidate;
            }
        }
        return null;
    }

    /// <summary>
    /// El Python del motor: el que trae la app instalada (carpeta python/ junto a engine/)
    /// o, en el repositorio, el entorno virtual del motor.
    /// </summary>
    public static string EnginePython(string engine)
    {
        var bundled = Path.Combine(engine, "..", "python", "python.exe");
        return File.Exists(bundled)
            ? Path.GetFullPath(bundled)
            : Path.Combine(engine, ".venv", "Scripts", "python.exe");
    }

    private static bool IsEngine(string folder) =>
        File.Exists(Path.Combine(folder, "musewin", "__main__.py")) && File.Exists(EnginePython(folder));

    public static void LogAppNote(string note)
    {
        try
        {
            File.AppendAllText(AppLog, $"{DateTime.Now:s} {note}{Environment.NewLine}");
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
        }
    }

    public static void LogAppError(Exception error)
    {
        try
        {
            File.AppendAllText(AppLog, $"{DateTime.Now:s} {error}{Environment.NewLine}");
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
        }
    }
}
