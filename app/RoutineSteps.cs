using System.Text;
using System.Text.Json;

namespace MuseWindows;

/// <summary>
/// Los pasos de una rutina: una lista corta de órdenes que el PC ejecuta seguidas cuando Muse la lanza. Muse la
/// propone, pero aquí se le enseña al dueño paso a paso, con palabras, y es él quien la guarda. Lo que se guarda
/// es exactamente lo que se enseñó: una sola forma de escribirlo (<see cref="Canon"/>), que es la que lleva el sello.
/// </summary>
public static class RoutineSteps
{
    public const int Most = 12;
    /// <summary>Lo más que ocupan, escritos. El motor tiene su propio tope, más estrecho, y vuelve a comprobarlos al lanzarlos.</summary>
    public const int MostChars = 24000;

    /// <summary>Lo que puede ir en una rutina. Lo que el dueño contesta siempre en persona (administrador, apagar),
    /// lo que cambia archivos y otra rutina quedan fuera, aquí y en el motor.</summary>
    public static readonly string[] Commands = ["system.run", "screen.input", "screen.read", "screen.windows", "screen.arrange",
        "clipboard.write", "pc.volume", "pc.brightness"];

    /// <summary>Los pasos, escritos de la única forma en que se guardan; null si no son una lista de pasos que valga.</summary>
    public static string? Canon(string? json)
    {
        if (string.IsNullOrWhiteSpace(json) || json.Length > MostChars) return null;
        try
        {
            using var read = JsonDocument.Parse(json);
            var root = read.RootElement;
            if (root.ValueKind != JsonValueKind.Array || root.GetArrayLength() is < 1 or > Most) return null;
            using var stream = new MemoryStream();
            using (var writer = new Utf8JsonWriter(stream))
            {
                writer.WriteStartArray();
                foreach (var step in root.EnumerateArray())
                {
                    if (step.ValueKind != JsonValueKind.Object || step.EnumerateObject().Any(part => part.Name is not ("command" or "params"))
                        || !step.TryGetProperty("command", out var command) || command.ValueKind != JsonValueKind.String
                        || !Commands.Contains(command.GetString()))
                    {
                        return null;
                    }
                    var has = step.TryGetProperty("params", out var given);
                    if (has && given.ValueKind != JsonValueKind.Object) return null;
                    writer.WriteStartObject();
                    writer.WriteString("command", command.GetString());
                    writer.WritePropertyName("params");
                    if (has)
                    {
                        given.WriteTo(writer);
                    }
                    else
                    {
                        writer.WriteStartObject();
                        writer.WriteEndObject();
                    }
                    writer.WriteEndObject();
                }
                writer.WriteEndArray();
            }
            var canon = Encoding.UTF8.GetString(stream.ToArray());
            return canon.Length > MostChars ? null : canon;
        }
        catch (JsonException)
        {
            return null;
        }
    }

    /// <summary>Cuántos pasos son.</summary>
    public static int Count(string steps)
    {
        try
        {
            using var read = JsonDocument.Parse(steps);
            return read.RootElement.ValueKind == JsonValueKind.Array ? read.RootElement.GetArrayLength() : 0;
        }
        catch (JsonException)
        {
            return 0;
        }
    }

    /// <summary>Cada paso contado con palabras, en orden y entero: lo que el dueño lee antes de guardarla. Lo que
    /// se ejecuta o se escribe sale tal cual, sin recortar.</summary>
    public static List<string> Describe(string steps)
    {
        var lines = new List<string>();
        try
        {
            using var read = JsonDocument.Parse(steps);
            if (read.RootElement.ValueKind != JsonValueKind.Array) return lines;
            var number = 0;
            foreach (var step in read.RootElement.EnumerateArray())
            {
                number++;
                var command = Word(step, "command");
                var given = step.ValueKind == JsonValueKind.Object && step.TryGetProperty("params", out var found)
                    && found.ValueKind == JsonValueKind.Object ? found : default;
                var told = One(command, given);
                lines.Add($"{number}. {told[0]}");
                lines.AddRange(told.Skip(1).Select(more => "      · " + more));
                // Lo que la frase no cuenta se enseña tal cual: nada de un paso queda sin ver.
                var rest = Unsaid(command, given);
                if (rest.Length > 0) lines.Add("      · " + Loc.T("Además: {0}", rest));
            }
        }
        catch (JsonException)
        {
        }
        return lines;
    }

    private static string Word(JsonElement from, string name) =>
        from.ValueKind == JsonValueKind.Object && from.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String
            ? value.GetString() ?? "" : "";

    private static string Number(JsonElement from, string name) =>
        from.ValueKind == JsonValueKind.Object && from.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.Number
            ? value.GetRawText() : "";

    private static string Flat(string text) => text.Replace("\r\n", "\n").Replace("\r", "\n").Replace("\n", " ↵ ");

    // Lo que cada frase ya cuenta de su comando. Cualquier otro dato del paso se enseña aparte, sin interpretar.
    private static readonly Dictionary<string, string[]> Said = new()
    {
        ["system.run"] = ["command", "cwd", "reason"],
        ["screen.input"] = ["window", "steps", "stop_if", "reason"],
        ["screen.read"] = ["window", "full_text", "ocr", "reason"],
        ["screen.windows"] = ["reason"],
        ["screen.arrange"] = ["do", "window", "screen", "reason"],
        ["clipboard.write"] = ["text", "reason"],
        ["pc.volume"] = ["level", "mute", "reason"],
        ["pc.brightness"] = ["level", "screen", "reason"],
    };

    private static string Unsaid(string command, JsonElement given)
    {
        if (given.ValueKind != JsonValueKind.Object) return "";
        var said = Said.GetValueOrDefault(command) ?? [];
        return string.Join(", ", given.EnumerateObject().Where(part => !said.Contains(part.Name))
            .Select(part => $"{part.Name} = {part.Value.GetRawText()}"));
    }

    private static List<string> One(string command, JsonElement given)
    {
        switch (command)
        {
            case "system.run":
                var (where, line) = (Word(given, "cwd"), Flat(Word(given, "command")));
                var run = new List<string> { Loc.T("Ejecutar este comando: {0}", line) };
                if (where.Length > 0) run.Add(Loc.T("En la carpeta {0}", where));
                return run;
            case "screen.input":
                var target = Word(given, "window");
                var input = new List<string> { Loc.T("En la ventana «{0}», con el ratón y el teclado:", target) };
                if (given.ValueKind == JsonValueKind.Object && given.TryGetProperty("steps", out var list) && list.ValueKind == JsonValueKind.Array)
                {
                    input.AddRange(list.EnumerateArray().Select(Press));
                }
                if (given.ValueKind == JsonValueKind.Object && given.TryGetProperty("stop_if", out var stops))
                {
                    var names = stops.ValueKind == JsonValueKind.String ? [stops.GetString() ?? ""]
                        : stops.ValueKind == JsonValueKind.Array ? stops.EnumerateArray().Select(stop => stop.ValueKind == JsonValueKind.String ? stop.GetString() ?? "" : stop.GetRawText()).ToList()
                        : [stops.GetRawText()];
                    input.AddRange(names.Select(name => Loc.T("Parar si aparece «{0}»", name)));
                }
                return input;
            case "screen.read":
                var window = Word(given, "window");
                return [window.Length > 0 ? Loc.T("Leer el texto de la ventana «{0}» y dárselo a Muse", window)
                    : Loc.T("Leer el texto de la ventana que esté delante y dárselo a Muse")];
            case "screen.windows":
                return [Loc.T("Ver qué ventanas hay abiertas")];
            case "screen.arrange":
                return [PcTools.What(command, Word(given, "do"), Word(given, "window"), Number(given, "screen"))];
            case "clipboard.write":
                var left = Flat(Word(given, "text"));
                return [Loc.T("Dejar este texto en el portapapeles: {0}", left)];
            case "pc.volume":
                var mute = given.ValueKind == JsonValueKind.Object && given.TryGetProperty("mute", out var muted)
                    ? muted.ValueKind == JsonValueKind.True ? "mute" : muted.ValueKind == JsonValueKind.False ? "unmute" : "" : "";
                return [Loc.T("Volumen del PC") + ": " + PcTools.What(command, mute, Number(given, "level"), "")];
            case "pc.brightness":
                return [Loc.T("Brillo de la pantalla") + ": " + PcTools.What(command, "", Number(given, "level"), Number(given, "screen"))];
            default:
                return [command];
        }
    }

    /// <summary>Un paso de ratón o teclado, con palabras. Lo que no se reconozca sale tal cual está escrito.</summary>
    private static string Press(JsonElement step)
    {
        var (action, name) = (Word(step, "do"), Word(step, "name"));
        var (typed, keys, gone) = (Flat(Word(step, "text")), Word(step, "keys"), Word(step, "gone"));
        // Desplazar buscando un texto: hasta cuántas veces (8 si no se dice, como en el motor).
        var (until, times) = (Word(step, "until"), Number(step, "times"));
        var up = Number(step, "amount").StartsWith('-');
        if (times.Length == 0) times = "8";
        string At(string what) => name.Length > 0 ? Loc.T("{0} en «{1}»", what, name) : what;
        var told = action switch
        {
            "click" => At(Loc.T("Hacer clic")),
            "double_click" => At(Loc.T("Hacer doble clic")),
            "right_click" => At(Loc.T("Hacer clic con el botón derecho")),
            "move" => At(Loc.T("Mover el ratón")),
            "scroll" when until.Length > 0 && name.Length > 0 => up
                ? Loc.T("Desplazar hacia arriba en «{0}» hasta que aparezca un texto con «{1}» (como mucho {2} veces)", name, until, times)
                : Loc.T("Desplazar hacia abajo en «{0}» hasta que aparezca un texto con «{1}» (como mucho {2} veces)", name, until, times),
            "scroll" => At(up ? Loc.T("Desplazar hacia arriba") : Loc.T("Desplazar hacia abajo")),
            "type" => Loc.T("Escribir: {0}", typed),
            "key" => Loc.T("Pulsar {0}", keys),
            "wait" => Loc.T("Esperar un momento"),
            "wait_for" when gone.Length > 0 => Loc.T("Esperar a que desaparezca «{0}»", gone),
            "wait_for" => Loc.T("Esperar a que aparezca «{0}»", name),
            _ => "",
        };
        string[] known = ["do", "name", "kind", "text", "keys", "seconds", "gone", "amount", "until", "times"];
        var odd = step.ValueKind != JsonValueKind.Object || told.Length == 0
            || step.EnumerateObject().Any(part => !known.Contains(part.Name));
        return odd ? step.GetRawText() : told;
    }
}
