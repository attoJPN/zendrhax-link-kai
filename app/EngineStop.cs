using System.Text.RegularExpressions;

namespace MuseWindows;

/// <summary>
/// Por qué se detuvo el motor, deducido de su código de salida y de lo último que escribió. Solo guarda el
/// tipo del motivo, el código y el nombre del error (un identificador): nada de rutas ni de texto del registro,
/// porque acaba en el informe de diagnóstico que el usuario copia y manda.
/// </summary>
public sealed partial record EngineStop(int Code, string Kind, string Error = "")
{
    /// <summary>Ya hay otro motor abierto en este PC: el nuevo se cierra solo.</summary>
    public const string OtherCopy = "other_copy";
    /// <summary>Windows no dejó lanzarlo: bloqueado, en cuarentena o le falta un archivo.</summary>
    public const string Blocked = "blocked";
    /// <summary>Se cerró sin escribir nada: Python no llegó a arrancar.</summary>
    public const string NoStart = "no_start";
    /// <summary>Arrancó y falló con un error de Python.</summary>
    public const string Crash = "crash";
    public const string Unknown = "unknown";

    /// <summary>Cuántas líneas del final se miran.</summary>
    public const int Tail = 40;

    // La última línea de un error de Python: «paquete.TipoDeError: mensaje» o «TipoDeError» sola.
    [GeneratedRegex(@"^(?:[A-Za-z_]\w*\.)*([A-Za-z_]\w{0,38}(?:Error|Exception))(?::|$)")]
    private static partial Regex PythonError();

    public static EngineStop From(int code, IReadOnlyList<string> last)
    {
        if (last.Any(line => line.Contains("El motor ya está en marcha en este equipo", StringComparison.Ordinal)))
        {
            return new(code, OtherCopy);
        }
        for (var at = last.Count - 1; at >= 0; at--)
        {
            if (PythonError().Match(last[at]) is { Success: true } found) return new(code, Crash, found.Groups[1].Value);
        }
        return new(code, last.Any(line => line.Trim().Length > 0) ? Unknown : NoStart);
    }

    /// <summary>Windows se negó a lanzarlo, con su código de error.</summary>
    public static EngineStop Refused(int error) => new(error, Blocked);

    /// <summary>El código como lo enseña Windows cuando es un fallo de arranque (0xC0000135), o tal cual.</summary>
    public string Shown => Code is < 0 or > 0xFFFF ? "0x" + unchecked((uint)Code).ToString("X8") : Code.ToString(System.Globalization.CultureInfo.InvariantCulture);
}
