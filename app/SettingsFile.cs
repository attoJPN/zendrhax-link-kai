using System.Text.Json;

namespace MuseWindows;

/// <summary>
/// El archivo de los ajustes de la app (<see cref="AppSettings"/>): se lee sin fiarse de lo que trae y se guarda sin
/// dejar nunca medio archivo. Cada ajuste se mira por separado, así que uno estropeado no se lleva a los demás.
/// </summary>
public sealed class SettingsFile
{
    public enum Condition
    {
        /// <summary>No había archivo: la primera vez que se abre la app.</summary>
        New,
        Good,
        /// <summary>No es lo que la app guarda, entero o en algún ajuste.</summary>
        Damaged,
        /// <summary>Está, pero Windows no lo dejó leer.</summary>
        Unreadable,
    }

    private readonly string _path;
    private readonly Action<Exception> _failed;
    private readonly Dictionary<string, JsonElement> _saved = new();
    private bool _keepOld;

    public Condition State { get; private set; } = Condition.New;

    /// <summary>Lo último que se quiso guardar no está en el disco: vale solo hasta cerrar la app.</summary>
    public bool Unsaved { get; private set; }

    private SettingsFile(string path, Action<Exception> failed) => (_path, _failed) = (path, failed);

    /// <summary>Lee el archivo. No lanza nunca: lo que no se entiende queda en <see cref="State"/>.</summary>
    public static SettingsFile Open(string path, Action<Exception> failed)
    {
        var file = new SettingsFile(path, failed);
        try
        {
            string? text = null;
            for (var attempt = 0; text is null; attempt++)
            {
                try
                {
                    text = File.ReadAllText(path);
                }
                // Un antivirus o una copia de seguridad lo sueltan enseguida.
                catch (IOException error) when (attempt < 5 && error is not (FileNotFoundException or DirectoryNotFoundException))
                {
                    Thread.Sleep(60);
                }
            }
            using var document = JsonDocument.Parse(text);
            if (document.RootElement.ValueKind == JsonValueKind.Object)
            {
                foreach (var saved in document.RootElement.EnumerateObject()) file._saved[saved.Name] = saved.Value.Clone();
                file.State = Condition.Good;
            }
            else
            {
                file.State = Condition.Damaged;
            }
        }
        catch (Exception error) when (error is FileNotFoundException or DirectoryNotFoundException)
        {
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            failed(error);
            file.State = Condition.Unreadable;
        }
        catch (Exception error) when (error is JsonException or InvalidOperationException)
        {
            file._saved.Clear();        // un nombre que no se puede leer, a mitad: no se sabe qué más falta
            file.State = Condition.Damaged;
        }
        file._keepOld = file.State is Condition.Damaged or Condition.Unreadable;
        return file;
    }

    /// <summary>Un sí o no.</summary>
    /// <param name="otherwise">Lo que vale si no está guardado.</param>
    /// <param name="damaged">Lo que vale si no está y el archivo venía mal: pudo decir lo contrario de lo de fábrica.
    /// Cuenta lo leído hasta ese momento, así que un ajuste con este valor se lee el último.</param>
    public bool Flag(string name, bool otherwise, bool? damaged = null)
    {
        if (_saved.TryGetValue(name, out var saved))
        {
            if (saved.ValueKind is JsonValueKind.True or JsonValueKind.False) return saved.GetBoolean();
            Spoiled();
        }
        return State is Condition.Damaged or Condition.Unreadable ? damaged ?? otherwise : otherwise;
    }

    /// <summary>Un texto de los que la app admite.</summary>
    public string Text(string name, string otherwise, Func<string, bool> valid)
    {
        if (!_saved.TryGetValue(name, out var saved)) return otherwise;
        try
        {
            if (saved.ValueKind == JsonValueKind.String) return saved.GetString() is { } text && valid(text) ? text : otherwise;
        }
        catch (InvalidOperationException)       // medio emoji suelto (\ud800): es JSON, pero no es texto
        {
        }
        Spoiled();
        return otherwise;
    }

    /// <summary>Un número entero, o null si no hay.</summary>
    public int? Number(string name)
    {
        if (!_saved.TryGetValue(name, out var saved) || saved.ValueKind == JsonValueKind.Null) return null;
        if (saved.ValueKind == JsonValueKind.Number && saved.TryGetInt32(out var number)) return number;
        Spoiled();
        return null;
    }

    /// <summary>Un número con decimales, o null si no hay (Kai: velocidad del TTS).</summary>
    public double? Real(string name)
    {
        if (!_saved.TryGetValue(name, out var saved) || saved.ValueKind == JsonValueKind.Null) return null;
        if (saved.ValueKind == JsonValueKind.Number && saved.TryGetDouble(out var number)) return number;
        Spoiled();
        return null;
    }

    private void Spoiled() => (State, _keepOld) = (Condition.Damaged, true);

    /// <summary>
    /// Guarda: se escribe aparte, hasta el disco, y ocupa el sitio del archivo de una vez. Si algo falla, el archivo
    /// sigue como estaba. El que vino estropeado se aparta antes en <c>.damaged</c>.
    /// </summary>
    public bool Save(string json)
    {
        var partial = _path + ".tmp";
        try
        {
            using (var stream = new FileStream(partial, FileMode.Create, FileAccess.Write, FileShare.None))
            {
                stream.Write(System.Text.Encoding.UTF8.GetBytes(json));
                stream.Flush(flushToDisk: true);
            }
            if (_keepOld)
            {
                try
                {
                    File.WriteAllBytes(_path + ".damaged", File.ReadAllBytes(_path));       // sin heredar «solo lectura»
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException)
                {
                    _failed(error);     // sin copia, pero lo nuevo sí se guarda
                }
            }
            for (var attempt = 0; ; attempt++)
            {
                try
                {
                    File.Move(partial, _path, overwrite: true);
                    break;
                }
                catch (Exception error) when (attempt < 4 && (error is IOException or UnauthorizedAccessException))
                {
                    Thread.Sleep(40);
                }
            }
            _keepOld = Unsaved = false;
            return true;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            _failed(error);
            try
            {
                File.Delete(partial);
            }
            catch (Exception again) when (again is IOException or UnauthorizedAccessException)
            {
            }
            Unsaved = true;
            return false;
        }
    }
}
