using Microsoft.Win32;

namespace MuseWindows;

/// <summary>
/// Enseñarle un archivo a Muse sin escribir su ruta: soltándolo sobre la mascota, o desde el Explorador
/// («Enseñar a Muse», que abre la app con <c>--show archivo</c>). En los dos casos el archivo queda adjunto
/// en el chat rápido y no se manda nada: lo manda el dueño, con lo que quiera decir.
/// </summary>
public static class ShowToMuse
{
    public const string Flag = "--show";
    public const string MenuKey = @"Software\Classes\*\shell\ZendrhaxLink.Show";
    public const int Most = 16;

    /// <summary>Lo que se escribe en la entrada del Explorador: esta app, con el archivo elegido.</summary>
    public static string Command(string exe) => $"\"{exe}\" {Flag} \"%1\"";

    /// <summary>Los archivos que vienen detrás de <c>--show</c>; nada si no viene o no son rutas enteras.</summary>
    public static List<string> Files(IReadOnlyList<string> args)
    {
        var found = new List<string>();
        var at = -1;
        for (var index = 0; index < args.Count; index++)
        {
            if (string.Equals(args[index], Flag, StringComparison.OrdinalIgnoreCase)) { at = index; break; }
        }
        if (at < 0) return found;
        foreach (var path in args.Skip(at + 1))
        {
            if (path.StartsWith("--", StringComparison.Ordinal)) break;
            if (Usable(path) && !found.Contains(path, StringComparer.OrdinalIgnoreCase) && found.Count < Most) found.Add(path);
        }
        return found;
    }

    /// <summary>Una ruta entera de este PC o de la red, sin nada raro dentro. Que exista lo mira quien la adjunta.</summary>
    public static bool Usable(string? path) =>
        path is { Length: > 2 and < 32000 } && !path.Any(char.IsControl) && path.IndexOfAny(['"', '<', '>', '|', '*', '?']) < 0 &&
        ((char.IsAsciiLetter(path[0]) && path[1] == ':' && path[2] is '\\' or '/') || path.StartsWith(@"\\", StringComparison.Ordinal));

    /// <summary>Una línea de órdenes de Windows, en sus trozos: las comillas agrupan y no forman parte del trozo.</summary>
    public static List<string> Split(string? line)
    {
        var parts = new List<string>();
        var current = new System.Text.StringBuilder();
        bool quoted = false, any = false;
        foreach (var letter in line ?? "")
        {
            if (letter == '"') { quoted = !quoted; any = true; }
            else if (char.IsWhiteSpace(letter) && !quoted)
            {
                if (any) parts.Add(current.ToString());
                current.Clear();
                any = false;
            }
            else { current.Append(letter); any = true; }
        }
        if (any) parts.Add(current.ToString());
        return parts;
    }

    /// <summary>La entrada «Enseñar a Muse» del menú del Explorador, solo para este usuario de Windows.</summary>
    public static bool InExplorer
    {
        get => Registered(MenuKey, Environment.ProcessPath ?? "");
        set
        {
            if (value) Register(MenuKey, Environment.ProcessPath ?? "", Loc.T("Enseñar a Muse"));
            else Unregister(MenuKey);
        }
    }

    /// <summary>Si la app se movió de carpeta, la entrada debe apuntar a la nueva.</summary>
    public static void Refresh()
    {
        var exe = Environment.ProcessPath ?? "";
        if (exe.Length > 0 && Reads(MenuKey) is { } command && !string.Equals(command, Command(exe), StringComparison.OrdinalIgnoreCase))
        {
            Register(MenuKey, exe, Loc.T("Enseñar a Muse"));
        }
    }

    internal static bool Registered(string key, string exe) =>
        exe.Length > 0 && string.Equals(Reads(key), Command(exe), StringComparison.OrdinalIgnoreCase);

    internal static bool Register(string key, string exe, string title)
    {
        if (exe.Length == 0) return false;
        try
        {
            using var entry = Registry.CurrentUser.CreateSubKey(key);
            entry.SetValue("MUIVerb", title);
            entry.SetValue("Icon", $"\"{exe}\"");
            using var command = entry.CreateSubKey("command");
            command.SetValue("", Command(exe));
            return true;
        }
        catch (Exception error) when (error is UnauthorizedAccessException or IOException or System.Security.SecurityException)
        {
            Paths.LogAppError(error);
            return false;
        }
    }

    internal static void Unregister(string key)
    {
        try
        {
            Registry.CurrentUser.DeleteSubKeyTree(key, throwOnMissingSubKey: false);
        }
        catch (Exception error) when (error is UnauthorizedAccessException or IOException or System.Security.SecurityException or ArgumentException)
        {
            Paths.LogAppError(error);
        }
    }

    private static string? Reads(string key)
    {
        try
        {
            using var command = Registry.CurrentUser.OpenSubKey(key + @"\command");
            return command?.GetValue("") as string;
        }
        catch (Exception error) when (error is UnauthorizedAccessException or IOException or System.Security.SecurityException)
        {
            return null;
        }
    }
}
