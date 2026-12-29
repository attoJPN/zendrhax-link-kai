using System.Collections.ObjectModel;
using System.Diagnostics;
using System.Text;
using System.Text.Json;
using Microsoft.UI.Dispatching;

namespace MuseWindows;

public enum LinkState
{
    Starting,
    EngineMissing,
    NotPaired,
    Connecting,
    Connected,
    Disconnected,
    Stopped,
}

/// <summary>Una pregunta del motor: Muse quiere hacer algo y el usuario decide.</summary>
public sealed record AskRequest(string Id, string Command, string Title, string Detail, bool CanRemember, int TimeoutSeconds)
{
    /// <summary>El comando o la ruta, exactos.</summary>
    public string Text { get; init; } = "";

    /// <summary>Al escribir un archivo: cómo quedaría entero, con números de línea, para el visor.</summary>
    public string Full { get; init; } = "";

    /// <summary>Al escribir un archivo que ya existía: solo lo que cambia.</summary>
    public string Changes { get; init; } = "";

    /// <summary>Para qué lo quiere, según Muse. Es su palabra, no una garantía.</summary>
    public string Reason { get; init; } = "";

    /// <summary>La carpeta en la que se ejecuta un comando.</summary>
    public string Where { get; init; } = "";

    /// <summary>Qué puede hacer el comando, en frases que el motor deduce al leerlo.</summary>
    public IReadOnlyList<string> Hints { get; init; } = [];

    /// <summary>Al guardar un archivo: "create" u "overwrite".</summary>
    public string Action { get; init; } = "";

    /// <summary>Con el ratón y el teclado: cada paso, en orden.</summary>
    public IReadOnlyList<AskStep> Steps { get; init; } = [];
}

/// <summary>
/// Un paso de Muse con el ratón o el teclado: qué hace ("click", "type", "key", "focus"...),
/// en qué ventana, y el texto o las teclas.
/// </summary>
public sealed record AskStep(string Do, string Where, string Text, string Keys, int Amount, string Paste = "");

internal static class ApprovalAction
{
    public static string Label(string action) => action switch
    {
        "invoke" => Loc.T("Activar"),
        "select" => Loc.T("Seleccionar"),
        "toggle" => Loc.T("Cambiar el estado"),
        "expand" => Loc.T("Desplegar"),
        "collapse" => Loc.T("Contraer"),
        _ => action,
    };
}

public sealed class ActivityEntry
{
    public string Time { get; init; } = "";
    public string Command { get; init; } = "";
    public string Summary { get; init; } = "";
    public string Decision { get; init; } = "";
    public bool Ok { get; init; }
    public string Error { get; init; } = "";

    public string TimeText => DateTimeOffset.TryParse(Time, out var when) ? Loc.DayAndTime(when) : Time;

    public bool Allowed => Decision is "allow" or "always" or "rule" or "auto" or "allow_chat" or "owner";

    private DateTimeOffset? _when;
    private bool _whenRead;
    private string? _searchText;

    /// <summary>Cuándo fue, o null si la hora no se entiende.</summary>
    public DateTimeOffset? When
    {
        get
        {
            if (!_whenRead)
            {
                _whenRead = true;
                _when = DateTimeOffset.TryParse(Time, out var when) ? when : null;
            }
            return _when;
        }
    }

    /// <summary>El grupo por el que se filtra en Actividad.</summary>
    public string Group => Command switch
    {
        "system.run" or "system.admin" => "commands",
        "pc.notice" => "notices",
        _ when Command.StartsWith("file.", StringComparison.Ordinal) => "files",
        _ when Command.StartsWith("screen.", StringComparison.Ordinal) => "screen",
        _ when Command.StartsWith("device.", StringComparison.Ordinal) => "queries",
        _ => "other",
    };

    /// <summary>Cómo acabó, para filtrar: hecho, con fallo o sin ejecutarse.</summary>
    public string Result => !Allowed ? "blocked" : Ok ? "done" : "failed";

    /// <summary>Si la palabra aparece en lo que se ve de esta acción, sin mirar mayúsculas ni acentos.</summary>
    public bool Mentions(string word)
    {
        _searchText ??= string.Join('\n', Kind, Detail, Outcome, Error, Command, Backup);
        return System.Globalization.CultureInfo.InvariantCulture.CompareInfo.IndexOf(
            _searchText, word,
            System.Globalization.CompareOptions.IgnoreCase | System.Globalization.CompareOptions.IgnoreNonSpace) >= 0;
    }

    /// <summary>Qué pasó, como lo diría una persona.</summary>
    public string Outcome => Decision switch
    {
        "deny" => Loc.T("Lo denegaste"),
        "timeout" => Loc.T("No respondiste a tiempo"),
        "deny_chat" => Loc.T("Lo denegaste desde el chat"),
        "asked_chat" => Loc.T("Espera tu respuesta en el chat"),
        "busy_chat" => Loc.T("Otra petición esperaba ya tu respuesta en el chat"),
        "allow_chat" => Loc.T("Lo permitiste desde el chat"),
        "off" => Loc.T("Desactivado en Permisos"),
        "project_off" => Loc.T("No lo permites en ese proyecto"),
        "paused" => Loc.T("Muse estaba en pausa"),
        "protected" when Command == "app.tamper" => Loc.T("Se dejó como estaba"),
        "protected" => Loc.T("Bloqueado: es de la propia app"),
        "owner" => Ok ? Loc.T("Lo deshiciste tú desde Actividad") : Loc.T("Quisiste deshacerlo desde Actividad, pero falló"),
        _ when !Ok => Loc.T("Permitido, pero falló"),
        "always" => Loc.T("Permitido siempre"),
        "rule" => Loc.T("Permitido (ya lo habías aceptado)"),
        "auto" => Loc.T("Permitido sin preguntar"),
        _ => Loc.T("Lo permitiste"),
    };

    /// <summary>Icono del resultado: hecho, bloqueado o con fallo.</summary>
    public string OutcomeGlyph => !Allowed ? "\uE711" : Ok ? "\uE73E" : "\uE7BA";

    /// <summary>El tipo de acción, sin nombres técnicos.</summary>
    public string Kind => Command switch
    {
        "system.run" => Loc.T("Ejecutar un comando"),
        "system.admin" => Loc.T("Ejecutar un comando como administrador"),
        "screen.capture" => Loc.T("Ver la pantalla"),
        "screen.read" => Loc.T("Leer una ventana"),
        "screen.input" => Loc.T("Usar el ratón y el teclado"),
        "screen.point" => Loc.T("Señalarte algo en la pantalla"),
        "file.read" or "file.text" => Loc.T("Leer un archivo"),
        "file.view" => Loc.T("Ver una imagen o un documento"),
        "file.doc" => Loc.T("Leer un documento"),
        "file.glob" => Loc.T("Buscar archivos"),
        "file.grep" => Loc.T("Buscar un texto en archivos"),
        "file.write" => Loc.T("Guardar un archivo"),
        "file.edit" => Loc.T("Cambiar un archivo"),
        "file.create" => Loc.T("Crear un archivo de texto"),
        "file.restore" => Loc.T("Deshacer un cambio en un archivo"),
        "file.backups" => Loc.T("Ver las copias de archivos guardadas"),
        "system.job" => Loc.T("Ver cómo va un comando largo"),
        "device.health" => Loc.T("Ver el estado del PC"),
        "device.help" => Loc.T("Consultar qué puede hacer en este PC"),
        "device.presence" => Loc.T("Ver si estás en el PC"),
        "pc.notice" => Loc.T("Aviso del PC a Muse"),
        "routine.list" => Loc.T("Ver tus rutinas de pasos"),
        "routine.run" => Loc.T("Lanzar una rutina de pasos"),
        "routine.save" => Loc.T("Proponerte una rutina de pasos"),
        _ when PcTools.Is(Command) => PcTools.Kind(Command),
        "app.tamper" => Loc.T("Cambio en los ajustes hecho fuera de la app"),
        _ when Command.StartsWith("mcp.", StringComparison.Ordinal) => Loc.T("Usar una herramienta de un servidor MCP"),
        _ => Command,
    };

    /// <summary>El comando, o la ruta del archivo sin la posición del trozo.</summary>
    public string Detail
    {
        get
        {
            if (Command == "app.tamper")
            {
                var closed = Summary.EndsWith(" closed", StringComparison.Ordinal);
                var what = (closed ? Summary[..^7] : Summary) switch
                {
                    "permissions" => Loc.T("Los permisos"),
                    "rules" => Loc.T("Las reglas de «permitir siempre»"),
                    "pause" => Loc.T("La pausa de Muse"),
                    "projects" => Loc.T("La lista de proyectos"),
                    "mcp" => Loc.T("La lista de servidores MCP"),
                    var other => other,
                };
                return closed
                    ? Loc.T("{0}: cambio hecho con la app cerrada", what)
                    : Loc.T("{0}: cambio hecho desde fuera de la app", what);
            }
            if (Command is "file.read" or "file.write" or "file.text" or "file.view" or "file.doc")
            {
                var at = Summary.LastIndexOf(" @", StringComparison.Ordinal);
                var file = at > 0 ? Summary[..at] : Summary;
                // De un documento, qué página miró o desde qué parte leyó: la primera no hace falta decirla.
                if (at > 0 && int.TryParse(Summary[(at + 2)..], out var page) && page > 1)
                {
                    if (Command == "file.view") return Loc.T("{0} · página {1}", file, page);
                    if (Command == "file.doc") return Loc.T("{0} · desde la parte {1}", file, page);
                }
                return file;
            }
            if (Command == "screen.capture")
            {
                return Summary switch
                {
                    "all screens" => Loc.T("Todas las pantallas"),
                    "screen 1" => Loc.T("La pantalla principal"),
                    _ when Summary.StartsWith("screen ", StringComparison.Ordinal) => Loc.T("La pantalla {0}", Summary[7..]),
                    _ when Summary.StartsWith("window: ", StringComparison.Ordinal) => Loc.T("La ventana «{0}»", Summary[8..]),
                    _ => Summary,
                };
            }
            if (PcTools.Is(Command))
            {
                return PcTools.FromSummary(Command, Summary);
            }
            if (Command == "routine.save" && Summary.LastIndexOf(" · ", StringComparison.Ordinal) is var cut and > 0
                && Summary.EndsWith(" steps", StringComparison.Ordinal))
            {
                // "Mi mañana · 3 steps"
                return Loc.T("«{0}» · pasos: {1}", Summary[..cut], Summary[(cut + 3)..^6]);
            }
            if (Command == "routine.run" && Summary.Length > 0)
            {
                return Loc.T("La rutina «{0}»", Summary);
            }
            if (Command == "screen.read")
            {
                var ocr = Summary.EndsWith(" (OCR)", StringComparison.Ordinal);
                var target = ocr ? Summary[..^6] : Summary;
                return (target.StartsWith("read window: ", StringComparison.Ordinal)
                    ? Loc.T("La ventana «{0}»", target[13..])
                    : Loc.T("La ventana que tenías delante")) + (ocr ? " · OCR" : "");
            }
            if (Command == "screen.input")
            {
                if (Summary.StartsWith("UIA ", StringComparison.Ordinal))
                    return ApprovalAction.Label(Summary[4..]) + " · UI Automation";
                // "3 steps" o "3 steps; window: Bloc de notas"
                var count = Summary.Split(' ')[0];
                var at = Summary.IndexOf("; window: ", StringComparison.Ordinal);
                return at < 0
                    ? Loc.T("Acciones: {0}", count)
                    : Loc.T("Acciones: {0}", count) + " · " + Loc.T("La ventana «{0}»", Summary[(at + 10)..]);
            }
            return Summary;
        }
    }

    public string Backup { get; init; } = "";
    public string BackupText => Loc.T("Copia de recuperación · {0}", Backup);
    public bool HasBackup => Backup.Length > 0;
    public string UndoLabel => Loc.T("Ver qué cambió y deshacer");
    public bool HasDetail => !string.IsNullOrEmpty(Detail);

    public static ActivityEntry? Parse(JsonElement entry)
    {
        if (entry.ValueKind != JsonValueKind.Object)
        {
            return null;
        }
        return new ActivityEntry
        {
            Time = Text(entry, "time"),
            Command = Text(entry, "command"),
            Summary = Text(entry, "summary"),
            Backup = Text(entry, "backup"),
            Decision = Text(entry, "decision"),
            Ok = entry.TryGetProperty("ok", out var ok) && ok.ValueKind == JsonValueKind.True,
            Error = Text(entry, "error"),
        };
    }

    internal static string Text(JsonElement parent, string name) =>
        parent.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() ?? "" : "";
}

/// <summary>Una copia de recuperación frente al archivo de ahora, como la ve el motor (<c>Backups.compare</c>).</summary>
/// <param name="Asked">El identificador por el que se preguntó.</param>
/// <param name="State">missing, gone, folder, already, same, unreadable, created, deleted o changed.</param>
/// <param name="Kind">En changed: text (con <paramref name="Diff"/>), binary o big.</param>
public sealed record BackupComparison(
    string Asked, string State, string Kind, string Path, string Time, IReadOnlyList<string> Diff,
    int More, int Added, int Removed, long SizeBefore, long SizeNow)
{
    public bool CanUndo => State is "created" or "deleted" or "changed";
}

/// <summary>Cómo acabó un deshacer pedido por el dueño.</summary>
public sealed record BackupRestoreResult(string Asked, bool Ok, string Code, string Path, bool Removed);

/// <summary>Una regla de "permitir siempre" guardada por el motor.</summary>
public sealed class AllowRule
{
    /// <summary>El texto del botón, en el idioma de la app (las plantillas de lista no pasan por Loc.Apply).</summary>
    public string RemoveLabel => Loc.T("Quitar");

    public string Command { get; init; } = "";
    public string Text { get; init; } = "";
    public string Cwd { get; init; } = "";

    public string Title => Command switch
    {
        "file.read" => Loc.T("Leer este archivo"),
        "file.search" => Loc.T("Buscar aquí archivos y textos"),
        _ when Command.StartsWith("mcp.", StringComparison.Ordinal) => Loc.T("Usar esta herramienta"),
        _ => Loc.T("Ejecutar este comando"),
    };
    /// <summary>Sin la huella de la herramienta MCP, que solo le sirve al motor.</summary>
    public string Shown => Command.StartsWith("mcp.", StringComparison.Ordinal) ? Text.Split(" #")[0] : Text;
    public string Where => string.IsNullOrEmpty(Cwd) ? "" : Loc.T("En la carpeta {0}", Cwd);
    public bool HasWhere => !string.IsNullOrEmpty(Cwd);
}

/// <summary>Una terminal o sesión que Muse tiene abierta en el PC (muse-session).</summary>
public sealed class MuseSession
{
    public string Name { get; init; } = "";

    /// <summary>"terminal", "session" o "job".</summary>
    public string Kind { get; init; } = "";
    public bool Busy { get; init; }
    public string Cwd { get; init; } = "";
    public string Last { get; init; } = "";

    public bool IsTerminal => Kind == "terminal";

    public string Title => Kind switch
    {
        "terminal" => Loc.T("Terminal «{0}»", Name),
        "job" => Loc.T("Trabajo en segundo plano «{0}»", Name),
        _ => Loc.T("Sesión «{0}»", Name),
    };

    public string Subtitle
    {
        get
        {
            var where = Cwd.Length > 0 ? Loc.T("En {0}", Cwd) : "";
            var what = Last.Length == 0 ? "" : Busy ? Loc.T("Ejecutando: {0}", Last) : Loc.T("Lo último: {0}", Last);
            return where.Length > 0 && what.Length > 0 ? what + " · " + where : where + what;     // qué hace, antes que dónde
        }
    }
}

/// <summary>Lo que se ve ahora en una sesión de Muse.</summary>
public sealed record SessionScreen(string Name, bool Gone, bool Open, bool Terminal, IReadOnlyList<string> Lines, long Seq);

/// <summary>
/// Cómo va el asistente de vinculación del motor (pair_assistant.py). Los pasos son
/// "wsl", "linux", "usbipd", "share" y "pair"; cada uno "todo", "running", "done" o "failed".
/// </summary>
public sealed class PairingState
{
    public static readonly string[] StepIds = ["wsl", "linux", "usbipd", "share", "pair"];

    public bool Known { get; init; }
    public IReadOnlyDictionary<string, string> Steps { get; init; } = new Dictionary<string, string>();
    public bool Busy { get; init; }

    /// <summary>Dentro del paso "pair": "lending", "preparing", "phone" o "returning".</summary>
    public string Stage { get; init; } = "";
    public string Problem { get; init; } = "";
    public string ProblemDetail { get; init; } = "";

    /// <summary>El nombre que hay que elegir en la app de Muse del móvil, cuando ya se anuncia.</summary>
    public string PhoneName { get; init; } = "";

    /// <summary>El código que el móvil debe enseñar igual. Vacío: un móvil que ya lo pasó otra vez.</summary>
    public string PhoneCode { get; init; } = "";
    public string Adapter { get; init; } = "";

    public string Distro { get; init; } = "";
    public string Bluetooth { get; init; } = "ok";

    /// <summary>usbipd sigue ofreciendo el adaptador por la red local. Solo hace falta mientras se vincula.</summary>
    public bool Shared { get; init; }

    /// <summary>Existe el Linux propio de la vinculación (se puede quitar para liberar espacio).</summary>
    public bool Linux { get; init; }

    /// <summary>En ese Linux puede quedar una copia de las claves: el motor sigue intentando borrarla.</summary>
    public bool CopyLeft { get; init; }

    public string Step(string id) => Steps.TryGetValue(id, out var state) ? state : "todo";

    /// <summary>Estado visual de la devolución del adaptador, incluida la retirada del uso compartido.</summary>
    public string ReturnState(bool pairingAgain) => this switch
    {
        { Known: false } => "todo",
        { Busy: true, Stage: "returning" or "unsharing" } => "running",
        { Busy: true } => "todo",
        { Bluetooth: not "ok" } => "failed",
        { Problem: "unshare_failed" or "unshare_declined" } => "failed",
        _ when !pairingAgain && Step("pair") == "done" && !Shared => "done",
        _ => "todo",
    };

    /// <summary>Todo listo salvo vincular: solo falta que el dueño acepte prestar el Bluetooth.</summary>
    /// Compartir el adaptador va después de ese sí, para que no se quede compartido si no se llega a vincular.
    public bool Prepared => Known && StepIds.Take(3).All(id => Step(id) == "done");

    public string Running => StepIds.FirstOrDefault(id => Step(id) == "running") ?? "";
}

/// <summary>«Volver a vincular» con el PC ya vinculado: el asistente sigue abierto hasta que se vincule otra vez.</summary>
/// Estar vinculado no basta para cerrarlo: ya lo estaba al pulsar el botón.
public sealed class PairAgain
{
    private bool _tried;        // este intento llegó al paso de vincular

    public bool Open { get; private set; }

    public void Start() => (Open, _tried) = (true, false);

    /// <summary>El dueño pulsó el botón del asistente: lo de un intento anterior no cuenta para este.</summary>
    public void Act() => _tried = false;

    public void Close() => (Open, _tried) = (false, false);

    public void See(PairingState pairing, bool paired)
    {
        if (pairing.Busy)
        {
            _tried |= pairing.Running == "pair";
        }
        else if (_tried && paired && pairing.Bluetooth == "ok" && pairing.Problem is "" or "cleanup_failed")
        {
            Close();            // vinculado y sin nada a medias: vuelve la vista de «listo»
        }
    }
}

/// <summary>Un servidor MCP que el dueño añadió: sus herramientas son comandos de Muse, con su interruptor.</summary>
/// <summary>El modo aislado: encendido, poniendo marcas, y las carpetas que Windows cerró, abrió o no aceptó.</summary>
/// <param name="Left">Las que siguen marcadas porque Windows no dejó quitarles la marca: se reintenta.</param>
/// <param name="Wide">Los proyectos cerrados demasiado amplios para cerrarlos con Windows.</param>
/// <param name="Strict">El dueño pidió el nivel estricto: los comandos, dentro de un contenedor de Microsoft.</param>
/// <param name="StrictOk">Este Windows tiene ese contenedor; si no, sigue el modo aislado normal.</param>
/// <param name="StrictWhy">Por qué no lo tiene: «missing» (falta el ejecutor) o «windows» (este Windows no lo trae).</param>
public sealed record IsolationState(bool On, bool Busy, IReadOnlyList<string> Closed, IReadOnlyList<string> Open,
    IReadOnlyList<string> Failed, IReadOnlyList<string> Barred, IReadOnlyList<string> Left, IReadOnlyList<string> Wide,
    bool Strict = false, bool StrictOk = false, string StrictWhy = "", IReadOnlyList<string>? Held = null)
{
    /// <summary>Lo que tenía que quedar cerrado y no lo está: mientras haya algo aquí, el motor no lanza comandos
    /// ni servidores MCP aislados.</summary>
    public IReadOnlyList<string> Unsafe => Held ?? [];
}

public sealed class McpServer
{
    public string Id { get; init; } = "";
    public string Name { get; init; } = "";

    /// <summary>"program" (lo arranca la app) o "http" (una dirección).</summary>
    public string Kind { get; init; } = "program";

    /// <summary>El programa con sus argumentos, o la dirección. Sin claves.</summary>
    public string Where { get; init; } = "";

    /// <summary>Los nombres de sus claves (variables o cabeceras). Los valores no salen del motor.</summary>
    public IReadOnlyList<string> Keys { get; init; } = [];

    /// <summary>"off", "starting", "ready" o "problem".</summary>
    public string State { get; init; } = "off";
    public string Problem { get; init; } = "";
    public int Tools { get; init; }

    /// <summary>El interruptor: <c>mcp.&lt;id&gt;</c>.</summary>
    public string Command => "mcp." + Id;

    /// <summary>Cómo está, en una línea para el dueño.</summary>
    public string Status => State switch
    {
        "off" => Loc.T("Apagado: no se arranca y Muse no ve sus herramientas."),
        "starting" => Loc.T("Arrancando…"),
        "ready" => Tools == 1 ? Loc.T("Responde. Da 1 herramienta a Muse.") : Loc.T("Responde. Da {0} herramientas a Muse.", Tools),
        _ => Loc.T("No responde: {0}", Explain(Problem)),
    };

    /// <summary>Lo que dice el motor de por qué no arranca, contado para el dueño. Lo que no conoce va tal cual.</summary>
    public static string Explain(string problem)
    {
        const string NoProgram = "the program does not exist: ", NoFolder = "the folder does not exist: ";
        if (problem.Length == 0) return Loc.T("sin más detalle");
        if (problem.StartsWith(NoProgram, StringComparison.Ordinal))
        {
            var program = problem[NoProgram.Length..].Trim();
            return Loc.T("no existe el programa {0}. Si lo importaste de otro programa, puede que su configuración esté vieja: quítalo y añádelo otra vez.", program);
        }
        if (problem.StartsWith(NoFolder, StringComparison.Ordinal))
        {
            var folder = problem[NoFolder.Length..].Trim();
            return Loc.T("no existe la carpeta {0}.", folder);
        }
        if (problem.StartsWith("the program could not start", StringComparison.Ordinal))
            return Loc.T("el programa no se pudo arrancar.");
        if (problem.StartsWith("the server did not answer within", StringComparison.Ordinal))
            return Loc.T("no contestó a tiempo. Si es un puente a un programa, como Blender o Unity, ábrelo y activa su complemento.");
        if (problem.StartsWith("the server closed", StringComparison.Ordinal))
            return Loc.T("el servidor se cerró al arrancar.") + (problem.Length > 17 ? " " + problem[17..].Trim(' ', ':') : "");
        if (problem.StartsWith("the server does not respond", StringComparison.Ordinal))
            return Loc.T("no hay nada escuchando en esa dirección.");
        if (problem.StartsWith("the server answered HTTP 401", StringComparison.Ordinal) || problem.StartsWith("the server answered HTTP 403", StringComparison.Ordinal))
            return Loc.T("pide una clave que falta o no vale.");
        return problem;
    }
}

/// <summary>Un servidor encontrado al importar o al pegar una configuración, para marcarlo y añadirlo.</summary>
public sealed record McpFound(int Index, string Name, string Origin, string Where, IReadOnlyList<string> Keys, bool Listed);

/// <summary>Una herramienta que da un servidor, como la ve Muse y como la llama el servidor.</summary>
public sealed record McpTool(string Name, string Original, bool Code, string Description);

/// <summary>Una carpeta de trabajo del dueño. Muse la ve en su ayuda para saber dónde está cada cosa.</summary>
public sealed class Project
{
    public string Id { get; init; } = "";
    public string Name { get; init; } = "";
    public string Path { get; init; } = "";
    public string Note { get; init; } = "";

    /// <summary>Lo que Muse puede hacer ahí, si el dueño eligió algo distinto del resto del PC (<see cref="AccessLevels"/>).</summary>
    public string Access { get; init; } = "general";

    public static readonly string[] AccessLevels = ["general", "ask", "edit", "free", "read", "closed"];

    /// <summary>El nombre de un nivel, como lo ve el dueño.</summary>
    public static string AccessName(string level) => level switch
    {
        "ask" => Loc.T("Preguntarme todo"),
        "edit" => Loc.T("Leer y cambiar archivos sin preguntar"),
        "free" => Loc.T("Trabajar sin preguntar"),
        "read" => Loc.T("Solo leer"),
        "closed" => Loc.T("No entrar"),
        _ => Loc.T("Como en el resto del PC"),
    };

    /// <summary>Qué significa, y hasta dónde llega de verdad.</summary>
    public static string AccessMeaning(string level) => level switch
    {
        "ask" => Loc.T("Muse te pregunta antes de leer, cambiar un archivo o ejecutar un comando en esta carpeta, aunque en el resto del PC no lo haga. Tampoco valen aquí las veces que elegiste «No volver a preguntarme»."),
        "edit" => Loc.T("Muse lee y cambia los archivos de esta carpeta sin preguntar. Los comandos te los pregunta siempre, aunque antes eligieras «No volver a preguntarme».") + Above,
        "free" => Loc.T("Muse lee, cambia archivos y ejecuta comandos en esta carpeta sin que los veas antes. Si en un comando se ve algo de fuera, o no está claro, te pregunta. Un programa o un script del proyecto puede tocar otras cosas por dentro: eso la app no lo ve.") + Above,
        "read" => Loc.T("Muse lee los archivos de esta carpeta sin preguntar, pero no los cambia ni ejecuta comandos en ella.") + Above,
        "closed" => Loc.T("Muse no lee, no cambia y no ejecuta nada en esta carpeta. Si en el resto del PC dejas los comandos sin preguntar, un comando que esconda la ruta podría llegar a ella."),
        _ => Loc.T("Se aplican los ajustes de la página Permisos."),
    };

    /// <summary>Los niveles que dejan hacer algo sin preguntar mandan también sobre un «Bloquear» general.</summary>
    private static string Above => "\n\n" + Loc.T("Esto vale por encima de la página Permisos: aunque allí lo tengas en «Bloquear», aquí Muse podrá hacerlo. Pausar a Muse lo para todo igualmente.");

    public string AccessText => Loc.T("Permisos aquí: {0}", AccessName(Access));

    public Microsoft.UI.Xaml.Visibility AccessVisibility =>
        Access == "general" ? Microsoft.UI.Xaml.Visibility.Collapsed : Microsoft.UI.Xaml.Visibility.Visible;

    /// <summary>La carpeta no está ahora mismo (movida, renombrada o en un disco sin conectar).</summary>
    public bool Missing { get; init; }

    public string PathText => Missing ? Path + " · " + Loc.T("La carpeta no está ahora mismo") : Path;

    public Microsoft.UI.Xaml.Visibility NoteVisibility =>
        Note.Length > 0 ? Microsoft.UI.Xaml.Visibility.Visible : Microsoft.UI.Xaml.Visibility.Collapsed;

    public string OpenLabel => Loc.T("Abrir");

    public bool CanOpen => !Missing;

    public string EditLabel => Loc.T("Cambiar");

    public string RemoveLabel => Loc.T("Quitar");
}

/// <summary>Algo que Muse le dejó encargado al PC (muse-watch): cuando ocurra, el PC le escribe.</summary>
public sealed class Watch
{
    public string RemoveLabel => Loc.T("Quitar");

    public string Id { get; init; } = "";
    public string Kind { get; init; } = "";
    public string Target { get; init; } = "";
    public double Amount { get; init; }

    /// <summary>La hora a la que toca, en segundos desde 1970; 0 si no es por hora.</summary>
    public double Due { get; init; }
    public string Note { get; init; } = "";
    public bool Repeat { get; init; }

    /// <summary>La rutina de pasos que Muse pidió lanzar cuando salte; vacío si el aviso solo le escribe.</summary>
    public string Routine { get; init; } = "";

    private DateTimeOffset DueTime => DateTimeOffset.FromUnixTimeMilliseconds((long)(Due * 1000));

    /// <summary>Cuándo avisará, sin nombres técnicos.</summary>
    public string Title
    {
        get
        {
            var when = Kind switch
            {
                "in" or "at" when Repeat => Loc.T("Cada día a las {0}", Loc.Time(DueTime)),
                "in" or "at" => Loc.T("El {0}", Loc.DayAndTime(DueTime)),
                "session" => Loc.T("Cuando termine lo que corre en la terminal «{0}»", Target),
                "process" => Loc.T("Cuando se cierre el programa «{0}»", Target),
                "window" => Loc.T("Cuando cambie lo que pone la ventana «{0}»", Target),
                "file" => Loc.T("Cuando cambie «{0}»", Target),
                "battery" => Loc.T("Cuando la batería baje al {0} %", Amount),
                "disk" => Loc.T("Cuando en el disco {0} queden menos de {1} GB", Target, Amount),
                "back" => Loc.T("Cuando vuelvas al PC"),
                "away" => Loc.T("Cuando lleves {0} minutos sin usar el PC", Amount),
                _ => Kind,
            };
            return Repeat && Kind is not ("in" or "at") ? when + " · " + Loc.T("cada vez que pase") : when;
        }
    }

    public string NoteText => Routine.Length == 0 ? Loc.T("Nota de Muse: {0}", Note)
        : Loc.T("Nota de Muse: {0}", Note) + "\n" + Loc.T("Al saltar, el PC lanzará sola tu rutina «{0}», si la tienes marcada para eso en Rutinas.", Routine);
}

/// <summary>
/// Lanza el motor de Python (<c>python -m musewin serve</c>) y habla con él por
/// líneas JSON. Todos sus eventos y colecciones se tocan solo en el hilo de la interfaz.
/// </summary>
public sealed class EngineClient
{
    private const int MaxActivity = 2000;

    private readonly DispatcherQueue _ui;
    private readonly object _writeLock = new();
    private Process? _process;
    private volatile bool _stopping;
    private bool _restartPending;
    internal bool RestartPending => _restartPending;
    private string? _permissionRequest;
    private bool _permissionTimedOut;
    private (string Command, string Mode)? _failedChange;
    private string? _failedProfile;
    public bool CanChangePermissions => Permissions.Count > 0 && !SavingPermission &&
        State is not (LinkState.Starting or LinkState.EngineMissing or LinkState.Stopped);

    public bool SavingPermission => _permissionRequest is not null && !_permissionTimedOut;
    public bool PermissionError => (_failedChange is not null || _failedProfile is not null) && !SavingPermission;
    public event Action? ApprovalsInvalidated;
    private int _restartSeconds = 2;

    /// <summary>Por qué se detuvo el motor la última vez, y cuántas veces seguidas sin llegar a arrancar.</summary>
    public EngineStop? LastStop { get; private set; }
    public int Stops { get; private set; }

    private sealed class ActivityCollection : ObservableCollection<ActivityEntry>
    {
        public void Load(IEnumerable<ActivityEntry> entries)
        {
            foreach (var entry in entries) Items.Add(entry);
            OnCollectionChanged(new(System.Collections.Specialized.NotifyCollectionChangedAction.Reset));
        }
    }

    private readonly ActivityCollection _activity = new();
    public ObservableCollection<ActivityEntry> Activity => _activity;
    public ObservableCollection<AllowRule> Rules { get; } = new();
    public ObservableCollection<Watch> Watches { get; } = new();

    /// <summary>Las carpetas de trabajo del dueño, como las tiene guardadas el motor.</summary>
    public ObservableCollection<Project> Projects { get; } = new();

    /// <summary>El motor le tiene pedido a Windows que no se suspenda: Muse está trabajando.</summary>
    public bool KeepingAwake { get; private set; }

    public event Action? AwakeChanged;

    /// <summary>El motor no pudo añadir una carpeta: "already_listed", "too_many" o "not_a_folder".</summary>
    public event Action<string>? ProjectProblem;

    /// <summary>El modo aislado, como lo tiene el motor: si está puesto y qué carpetas marcó Windows.</summary>
    public IsolationState Isolation { get; private set; } = new(false, false, [], [], [], [], [], []);
    public event Action? IsolationChanged;

    /// <summary>Los servidores MCP del dueño, como los tiene el motor, con su estado.</summary>
    public ObservableCollection<McpServer> McpServers { get; } = new();
    public event Action? McpChanged;

    /// <summary>Lo que se encontró al importar ("mcp_find") o al leer un bloque pegado ("mcp_parse").</summary>
    public event Action<string, IReadOnlyList<McpFound>>? McpFoundArrived;

    /// <summary>Lo que no se pudo añadir: "not_a_server", "too_many", "keys_not_saved" o "not_saved".</summary>
    public event Action<IReadOnlyList<string>>? McpAddProblems;

    /// <summary>La respuesta a «Probar»: id, si arrancó, por qué no, y sus herramientas.</summary>
    public event Action<string, bool, string, IReadOnlyList<McpTool>>? McpTested;
    public ObservableCollection<MuseSession> Sessions { get; } = new();

    /// <summary>Los comandos que siguen en segundo plano y los que acabaron hace poco; el más reciente primero.</summary>
    public IReadOnlyList<BackgroundJob> Jobs { get; private set; } = [];
    public event Action? JobsChanged;

    /// <summary>La respuesta a <see cref="RequestSessionScreen"/>.</summary>
    public event Action<SessionScreen>? SessionScreenArrived;

    /// <summary>El modo de cada tipo de acción: "ask", "allow" o "deny".</summary>
    public Dictionary<string, string> Permissions { get; } = new();

    public LinkState State { get; private set; } = LinkState.Starting;
    public string? MuseName { get; private set; }
    public string NodeId { get; private set; } = "";
    public string Shell { get; private set; } = "";

    /// <summary>True cuando el motor ya ha dicho qué falta por configurar.</summary>
    public bool SetupKnown { get; private set; }
    public bool HasToken { get; private set; }
    public bool Paired { get; private set; }

    /// <summary>El nombre que hay que elegir en la app de Muse del móvil al vincular.</summary>
    public string BleName { get; private set; } = "";

    /// <summary>El nombre con el que Windows anuncia de verdad este PC por Bluetooth.</summary>
    public string AdvertisedName { get; private set; } = "";

    /// <summary>Falta el token o la vinculación: hay que pasar por «Conexión».</summary>
    public bool NeedsSetup => SetupKnown && (!HasToken || !Paired);

    public event Action? StatusChanged;
    public event Action? PermissionsChanged;

    /// <summary>Los perfiles de permisos que ofrece el motor, «Mi perfil» incluido si está guardado.</summary>
    public List<PermissionProfile> Profiles { get; } = new();
    /// <summary>El perfil que coincide con los permisos de ahora; vacío si no coincide ninguno.</summary>
    public string Profile { get; private set; } = "";
    public event Action? ProfilesChanged;
    public event Action? SetupChanged;

    /// <summary>Cómo va el asistente de vinculación.</summary>
    public PairingState Pairing { get; private set; } = new();

    /// <summary>Lo que van diciendo WSL, usbipd y el SDK durante la vinculación (para «Detalles técnicos»).</summary>
    public List<string> PairingLog { get; } = [];
    public event Action? PairingChanged;
    public event Action? PairingLogChanged;

    /// <summary>Resultado de guardar el token: si quedó guardado y, si no, el motivo.</summary>
    public event Action<bool, string>? TokenSaved;
    public event Action<AskRequest>? Asked;
    public event Action<string>? AskClosed;

    /// <summary>Muse ha escrito un mensaje nuevo en el chat; lleva su texto, recortado.</summary>
    public event Action<string>? MuseMessage;

    /// <summary>Permisos, reglas o pausa cambiaron sin pasar por la app: qué ("permissions", "rules", "pause") y si fue con la app cerrada.</summary>
    public event Action<string, bool>? Tampered;

    public EngineClient(DispatcherQueue ui)
    {
        _ui = ui;
    }

    /// <summary>El dueño paró a Muse: el motor rechaza todo hasta que reanude. Lo dice el motor.</summary>
    public bool Paused { get; private set; }
    public event Action? PauseChanged;

    private FreeWhile.Open? _free;
    private long _freeHeard;

    /// <summary>El reloj de lo que queda: no cambia con la hora de Windows y sigue contando con el PC suspendido.</summary>
    internal Func<long> Ticks { get; init; } = () => Environment.TickCount64;

    /// <summary>
    /// Hay un rato «sin preguntar» (<see cref="FreeWhile"/>) abierto, o no está claro que se haya cerrado. Lo cierra
    /// solo el motor: mientras no lo diga, se enseña abierto y se puede acabar.
    /// </summary>
    public bool FreeNow => _free is not null;

    /// <summary>Se entendió lo que dijo el motor.</summary>
    public bool FreeSure => _free?.Sure != false;

    /// <summary>Lo que le queda; cero si se está acabando o no se sabe.</summary>
    public TimeSpan FreeLeft => _free is { Sure: true } free && free.Left - TimeSpan.FromMilliseconds(Ticks() - _freeHeard) is var left && left > TimeSpan.Zero
        ? left : TimeSpan.Zero;

    /// <summary>El instante en que se vuelve a preguntar; null si no hay rato abierto o no se sabe.</summary>
    public DateTimeOffset? FreeUntil => FreeLeft > TimeSpan.Zero ? DateTimeOffset.UtcNow + FreeLeft : null;

    /// <summary>Lo que ese rato deja sin preguntar.</summary>
    public IReadOnlyList<string> FreeKinds => _free?.Kinds ?? [];

    public event Action? FreeChanged;

    /// <summary>Abre un rato «sin preguntar» de los que se ofrecen; 0 vuelve a preguntar ya. Vale cuando el motor lo confirma.</summary>
    public void SetFree(int minutes) => Send(new { op = "set_free", minutes });

    /// <summary>Muse está mirando la pantalla o usando el ratón y el teclado ahora mismo.</summary>
    public bool ScreenInUse { get; private set; }

    public event Action? ScreenUseChanged;

    /// <summary>Lo que Muse está señalando en la pantalla, o null.</summary>
    public PointMark? Mark { get; private set; }

    public event Action? MarkChanged;

    /// <summary>Dónde va a actuar Muse, en píxeles de la pantalla, y si pulsa ahí.</summary>
    public event Action<int, int, bool>? CursorMoved;

    /// <summary>La imagen del Muse del dueño, tal como llega; vacía si ya no la hay.</summary>
    public event Action<byte[]>? PictureChanged;

    /// <summary>Una de sus animaciones, en MP4: "idle" (en reposo), "working" (trabajando)… Llegan después de la imagen.</summary>
    public event Action<string, byte[]>? ClipArrived;

    /// <summary>Qué hace Muse: "online" en reposo, "working", "making_something"… Los códigos son de Meta.</summary>
    public string Doing { get; private set; } = MascotMood.Resting;

    /// <summary>Cómo lo cuenta Muse, en el idioma del dueño («Buscando el tiempo»). Puede venir vacío.</summary>
    public string DoingText { get; private set; } = "";

    public event Action? DoingChanged;

    /// <summary>Lo que Muse va escribiendo en el chat: de qué mensaje, el texto entero hasta ahora, si acabó, si trae algo
    /// que el globo no enseña, y las respuestas que ofrece como botones.</summary>
    public event Action<string, string, bool, bool, IReadOnlyList<string>>? MuseSaid;

    /// <summary>La llamada de voz: vacío sin llamada; si no, "connecting", "listening", "speaking" o "working".</summary>
    public string CallState { get; private set; } = "";

    public bool InCall => CallState.Length > 0;

    /// <summary>Lo que el MOTOR tiene silenciado en la llamada: lo último que confirmó. Lo que el dueño acaba de
    /// pedir no cuenta hasta que el motor lo confirme (<see cref="MicChange"/> dice que está en camino).</summary>
    public bool CallMicOff { get; private set; }

    /// <summary>La puerta automática del motor (lectura en voz alta por altavoces): la captura está
    /// cerrada aunque el dueño no haya silenciado nada. Solo se enseña; no es su interruptor.</summary>
    public bool CallGateOff { get; private set; }

    public bool CallSoundOff { get; private set; }

    // Lo pedido que el motor aún no confirmó (null: nada pendiente) y el número de la última petición, que el motor
    // devuelve en cada estado: una respuesta anterior a esa petición no la da por hecha.
    private bool? _micAsked, _soundAsked;
    private int _muteAsked;
    private bool _micUnconfirmed;

    // El número más alto que el motor ha devuelto en esta llamada: un estado con uno menor es viejo y no cambia
    // lo que se enseña. Y el del último «abre el micrófono» que SALIÓ hacia el motor y este no ha contestado (0:
    // ninguno): mientras lo haya, el micrófono puede estar abierto, diga lo que diga lo último confirmado.
    private int _muteSeen, _micOpenSent;

    /// <summary>El micrófono puede estar abierto aunque lo último confirmado sea «silenciado»: salió un «ábrelo»
    /// y el motor aún no ha dicho qué hizo con él.</summary>
    public bool MicMayBeOpen => _micOpenSent > 0;

    /// <summary>Hacia dónde va cada interruptor: lo pedido, si hay algo en camino; si no, lo que se enseña. De aquí
    /// parte el siguiente clic, para que dos seguidos no se pisen; con el micrófono en duda, el clic lo silencia.</summary>
    public bool MicWanted => _micAsked ?? MicShownOff;

    public bool SoundWanted => _soundAsked ?? CallSoundOff;

    /// <summary>Se puede decir «silenciado»: el motor lo confirmó y no ha salido después ningún «ábrelo» que siga
    /// sin respuesta. Nunca es cierto si el motor puede estar captando.</summary>
    public bool MicShownOff => CallMicOff && !MicMayBeOpen;

    /// <summary>El cambio del micrófono: "" (ninguno), "muting" u "opening" (en camino), "failed" (el último no se
    /// hizo: el micrófono está como dice <see cref="MicShownOff"/>) o "unknown" (salió un «ábrelo» y el motor no
    /// ha contestado: no se sabe si está abierto).</summary>
    public string MicChange => _micAsked is { } asked ? asked ? MicShownOff ? "" : "muting" : "opening"
        : MicMayBeOpen ? "unknown" : _micUnconfirmed ? "failed" : "";

    /// <summary>Hay un silencio pedido sin confirmar, y cuál es: quien lleve el reloj llama a
    /// <see cref="MuteUnanswered"/> si pasa demasiado.</summary>
    public bool MutePending => _micAsked is not null || _soundAsked is not null;

    public int MuteNumber => _muteAsked;

    /// <summary>Cuánto se espera la confirmación del motor antes de decir que no llegó.</summary>
    public static readonly TimeSpan MuteWait = TimeSpan.FromSeconds(3);

    /// <summary>Solo para las comprobaciones: por dónde salen las órdenes en vez de por el motor.</summary>
    internal Func<string, bool>? Wire { get; set; }

    /// <summary>La llamada es «Solo actuar»: la voz de Muse no suena. Se queda con lo de la última hasta que empiece otra.</summary>
    public bool CallQuiet { get; private set; }

    /// <summary>De la última que acabó: por qué no pudo ser ("microphone", "offline"...) y por qué terminó
    /// ("hung_up", "idle_timeout"...). Vacíos al empezar otra.</summary>
    public string CallProblem { get; private set; } = "";

    public string CallEnd { get; private set; } = "";

    public event Action? CallChanged;

    /// <summary>Llama a Muse: el micrófono de este PC va hacia él hasta que se cuelgue. Solo lo pide el dueño.</summary>
    /// <param name="video">Pide además el vídeo de Muse hablando (<see cref="CallVideo"/>). De aquí no sube ninguna imagen.</param>
    /// <param name="quiet">«Solo actuar»: Muse escucha y hace, pero su voz no suena; sin vídeo.</param>
    public void StartCall(bool headphones, bool video = false, bool quiet = false)
    {
        (CallProblem, CallEnd, CallQuiet) = ("", "", quiet);
        ChatTargetId = AppSettings.CallChat.Id;
        // El chat elegido en Configuración; vacío es el principal.
        Send(new { op = "call_start", headphones, video = video && !quiet, quiet,
                   thread_id = AppSettings.CallChat.Id });
    }

    /// <summary>El chat destino de ahora mismo (vacío: el principal): adónde van el
    /// chat rápido, las capturas y el globo, y en qué chat está la llamada si la hay.
    /// No siempre es el guardado para la próxima llamada: con «mantener el chat
    /// destino» apagado, al colgar y al rearrancar el destino vuelve solo al
    /// principal aunque el guardado siga siendo un lateral. El motor avisa de cada
    /// cambio con <c>chat_target</c>; también lo mueve la orden hablada de cambiar
    /// de chat.</summary>
    public string ChatTargetId { get; private set; } = "";

    /// <summary>Elige el chat destino (menú ⇄ del chat rápido o Configuración). Con
    /// una llamada en marcha, el motor la mueve a ese chat (cuelga y vuelve a llamar
    /// con el mismo modo) y confirma con <c>call_switch</c>, que es cuando se guarda
    /// la elección. Sin llamada es una orden expresa y se aplica al momento, con
    /// «mantener el chat destino» encendido o apagado: el destino del chat rápido y
    /// las capturas pasa a ser ese chat (o el principal, con id vacío), y la elección
    /// queda guardada para la próxima llamada. Apagado, el destino volverá solo al
    /// principal al terminar la próxima llamada y al rearrancar.</summary>
    public void SelectCallChat(string id, string title)
    {
        if (InCall)
        {
            Send(new { op = "call_switch", thread_id = id, title });
            return;
        }
        AppSettings.CallChat = (id, title);
        ChatTargetId = id;
        Send(new { op = "call_switch", thread_id = id, title });
        ChatsChanged?.Invoke();
        CallChanged?.Invoke();
    }

    /// <summary>Un chat lateral que se puede elegir para la llamada: su identificador y su título.</summary>
    public sealed record ChatChoice(string Id, string Title);

    /// <summary>Los chats laterales que el motor conoce (se han movido desde que arrancó), el
    /// último primero y sin archivar. Para elegir el de la llamada en Configuración.</summary>
    public IReadOnlyList<ChatChoice> Chats { get; private set; } = [];

    public event Action? ChatsChanged;

    /// <summary>Un chat lateral con su estado de visibilidad para la lista de
    /// Configuración: <see cref="Hidden"/> es que no sale en el menú de cambio
    /// ni se puede elegir por voz.</summary>
    public sealed record ChatVisibility(string Id, string Title, bool Hidden);

    /// <summary>Todos los chats laterales que el motor conoce, también los
    /// ocultos, para marcar cuáles salen en el menú de cambio.</summary>
    public IReadOnlyList<ChatVisibility> AllChats { get; private set; } = [];

    public event Action? AllChatsChanged;

    /// <summary>Un trozo del vídeo de Muse en una llamada (H.264), en su orden. Llega FUERA del hilo de la interfaz, para
    /// no frenarla con 25 trozos por segundo.</summary>
    public event Action<byte[]>? CallVideo;

    private const string VideoLine = "{\"event\": \"call_video\"";

    private void Video(string line)
    {
        try
        {
            using var document = JsonDocument.Parse(line);
            if (Bytes(document.RootElement, "unit") is { Length: > 0 } unit)
            {
                CallVideo?.Invoke(unit);
            }
        }
        catch (JsonException)
        {
        }
    }

    public void StopCall() => Send(new { op = "call_stop" });

    /// <summary>Silencia o abre el micrófono de la llamada. Va solo ese interruptor: mandar también el otro, tal
    /// como estaba en la última respuesta del motor, deshacía un cambio pedido un instante antes.</summary>
    public void MuteMic(bool off) => Mute(off, null);

    /// <summary>Deja de oír a Muse, o vuelve a oírla. Va solo ese interruptor.</summary>
    public void MuteSound(bool off) => Mute(null, off);

    private void Mute(bool? micOff, bool? soundOff)
    {
        if (!InCall) return;
        // Lo pedido queda «en camino»: el siguiente clic parte de ahí, pero no se enseña como hecho hasta que el
        // motor lo confirme. Si la orden ni sale, se dice ya.
        (_micAsked, _soundAsked) = (micOff ?? _micAsked, soundOff ?? _soundAsked);
        _muteAsked++;
        if (micOff is not null)
        {
            _micUnconfirmed = false;        // un intento nuevo del micrófono; tocar el sonido no borra su aviso
        }
        var order = MuteOrder(micOff, soundOff);
        order["n"] = _muteAsked;
        if (!Send(order))
        {
            MuteUnanswered();               // no salió: el micrófono sigue como estaba
            return;
        }
        if (micOff == false)
        {
            _micOpenSent = _muteAsked;      // salió: desde ya puede estar abierto, hasta que el motor diga qué hizo
        }
        CallChanged?.Invoke();
    }

    /// <summary>El motor no confirmó a tiempo, o la orden no salió: lo pedido no se da por hecho. Si era el
    /// micrófono, se dice hasta el siguiente intento o hasta que confirme (<see cref="MicChange"/>: "failed" si
    /// sigue como estaba; "unknown" si había salido un «ábrelo», porque entonces puede estar abierto).</summary>
    public void MuteUnanswered()
    {
        if (!MutePending) return;
        _micUnconfirmed = _micAsked is { } asked && asked != MicShownOff;
        (_micAsked, _soundAsked) = (null, null);
        CallChanged?.Invoke();
    }

    /// <summary>Pasó el plazo sin confirmación: no se da por hecho, y se le pregunta al motor cómo está.</summary>
    public void MuteTimedOut()
    {
        if (!MutePending) return;
        MuteUnanswered();
        Send(new { op = "call_state" });
    }

    /// <summary>La orden de silenciar, solo con lo que cambia: el motor deja como está lo que no se nombra.</summary>
    internal static Dictionary<string, object> MuteOrder(bool? micOff, bool? soundOff)
    {
        var order = new Dictionary<string, object> { ["op"] = "call_mute" };
        if (micOff is { } mic) order["mic_off"] = mic;
        if (soundOff is { } sound) order["sound_off"] = sound;
        return order;
    }

    /// <param name="muteNumber">El número de la última petición de silencio que el motor atendió; null si no lo dice.</param>
    private void SetCall(string state, bool micOff, bool soundOff, string problem, string end, bool? quiet = null, int? muteNumber = null, bool gateOff = false)
    {
        var live = state is "connecting" or "listening" or "speaking" or "working" ? state : "";
        var fresh = live.Length == 0 || CallState.Length == 0;      // acaba, o empieza: la cuenta parte de cero
        if (fresh)
        {
            (_micAsked, _soundAsked, _micUnconfirmed, _muteAsked, _muteSeen, _micOpenSent) = (null, null, false, 0, 0, 0);
        }
        // Un estado con un número menor que otro ya recibido es viejo: no cambia lo que se sabe de los silencios.
        var stale = !fresh && muteNumber is { } old && old < _muteSeen;
        CallState = live;
        if (!stale)
        {
            (CallMicOff, CallSoundOff) = (live.Length > 0 && micOff, live.Length > 0 && soundOff);
            CallGateOff = live.Length > 0 && gateOff;
            _muteSeen = muteNumber ?? _muteSeen;
            // Solo la respuesta a la última petición (o una posterior) la da por atendida: una anterior, que llega
            // tarde, deja lo pedido en camino. Lo mismo el «ábrelo»: deja de estar en duda cuando el motor contesta
            // a esa petición o a una posterior. Un estado sin número (un motor antiguo) se cree como está.
            if (muteNumber is not { } answered || answered >= _muteAsked)
            {
                (_micAsked, _soundAsked, _micUnconfirmed) = (null, null, false);
            }
            if (muteNumber is not { } heard || heard >= _micOpenSent)
            {
                _micOpenSent = 0;
            }
        }
        if ((live.Length > 0 || problem.Length > 0) && quiet is { } silent)
        {
            CallQuiet = silent;     // también la que no llegó a empezar: el aviso dice cuál era
        }
        if (live.Length == 0)
        {
            (CallProblem, CallEnd) = (problem, end);
        }
        CallChanged?.Invoke();
    }

    /// <summary>El dueño escribió algo en el chat desde otro sitio (el chat completo, la web, el móvil): su id y el texto.</summary>
    public event Action<string, string>? OwnerSaid;

    /// <summary>Muse enseña algo que no es texto: su id, qué es ("image", "file", "link", "other"), su nombre, su dirección y,
    /// si ya llegó, la imagen.</summary>
    public event Action<string, string, string, string, byte[]?>? MuseShowed;

    /// <summary>La vista previa que se pidió con <see cref="Preview"/>: título e imagen, vacíos si no la hay.</summary>
    public event Action<int, string, byte[]?>? Previewed;

    /// <summary>Si llegó lo que se mandó con <see cref="Say"/> y, si no, por qué.</summary>
    public event Action<int, bool, string>? SaySent;

    /// <summary>Si llegó la foto de pantalla que se mandó con <see cref="SendScreenshot"/> y, si no, por qué
    /// ("paused", "offline", "capture", "unsure", "failed", o "window_gone" / "window_ambiguous" /
    /// "window_blocked" / "window_minimized" / "window_elevated" si la ventana elegida no se pudo fotografiar).</summary>
    public event Action<int, bool, string>? ScreenshotSent;

    /// <summary>Una ventana visible que se puede elegir para la foto de pantalla: título exacto y proceso.</summary>
    public sealed record WindowChoice(string Title, string Process);

    /// <summary>Las ventanas que pidió <see cref="ListWindows"/>: su número, si salió bien y la lista
    /// (sin apps excluidas, gestores de contraseñas ni esta app).</summary>
    public event Action<int, bool, IReadOnlyList<WindowChoice>>? WindowsListed;

    /// <summary>La lectura en voz alta de «Solo actuar» con el servicio de voz registrado
    /// (stream-companion), tal como la confirma el motor: si está encendida de verdad y si la
    /// enciende la variable MUSEWIN_TEN_VOICE (entonces el interruptor de Configuración no la apaga).</summary>
    public bool TenVoiceOn { get; private set; }

    public bool TenVoiceEnvOn { get; private set; }

    public event Action? TenVoiceChanged;

    /// <summary>Lo que se está registrando como servicio de voz, tal como se escribe en
    /// Configuración. <paramref name="ApiKey"/> vacío mantiene la clave guardada en el motor;
    /// <paramref name="ClearKey"/> la borra. La clave nunca vuelve del motor.</summary>
    public sealed record TtsForm(string Provider, string Url, string Model, string Voice, double Speed,
        string Instructions = "", string ApiKey = "", bool ClearKey = false,
        string LaunchCommand = "", bool LaunchAuto = false);

    /// <summary>El servicio de voz registrado, tal como lo confirma el motor. Sin la clave: solo si
    /// hay una guardada. <paramref name="Configured"/> es si hay destino efectivo (registro o
    /// variables MUSEWIN_TTS_PROVIDER / MUSEWIN_TTS_URL); sin eso la lectura no funciona y los
    /// campos van vacíos. <paramref name="Registered"/> es si el registro está guardado en la app
    /// (con solo variables es falso y no se guarda). <paramref name="EnvFields"/> son los campos
    /// que mandan las variables MUSEWIN_TTS_* sobre lo guardado; <paramref name="External"/> si la
    /// dirección sale de este PC e <paramref name="Insecure"/> si además va por http sin cifrar.</summary>
    public sealed record TtsState(string Provider, string Url, string Model, string Voice, double Speed,
        string Instructions, bool Configured, bool Registered, bool KeySet,
        IReadOnlyList<string> EnvFields, bool External, bool Insecure);

    /// <summary>Una voz que se puede elegir en el servicio registrado.</summary>
    public sealed record TtsVoiceChoice(string Id, string Name);

    public TtsState? Tts { get; private set; }

    /// <summary>El motor confirmó el registro de voz (o lo rechazó: <c>ok</c> falso y el tipo de
    /// problema). También llega al arrancar, con el número 0.</summary>
    public event Action<int, bool, string>? TtsConfigChanged;

    /// <summary>La prueba de voz terminó: si se oyó y, si no, el tipo de fallo.</summary>
    public event Action<int, bool, string>? TtsTested;

    /// <summary>Las voces que devolvió el servicio de voz.</summary>
    public event Action<int, bool, string, IReadOnlyList<TtsVoiceChoice>>? TtsVoicesListed;

    /// <summary>El servicio de voz local tal como lo ve el motor: <paramref name="State"/>
    /// es "stopped" (sin arrancar), "starting" (esperando respuesta), "ready" (responde)
    /// o "exited" (terminó, con <paramref name="ExitCode"/>). <paramref name="Owned"/>
    /// es si lo arrancó el motor (solo ese se puede parar desde aquí; uno que ya
    /// respondía no se toca). <paramref name="Problem"/> es solo el tipo de fallo y
    /// <paramref name="LogPath"/> dónde quedó la salida del servicio.</summary>
    public sealed record TtsServiceState(string State, bool Owned, int? ExitCode,
        string Problem, string LogPath);

    public TtsServiceState? TtsService { get; private set; }

    /// <summary>El motor confirmó el estado del servicio de voz local. También llega al
    /// arrancar y cuando cambia solo (arranque automático, salida del proceso…).</summary>
    public event Action<int, bool, string>? TtsServiceChanged;
    /// <summary>El motor pregunta qué rutinas de pasos tiene el dueño (Muse quiere verlas o lanzar una). Lleva el
    /// número de la pregunta, para <see cref="SendRoutines"/>.</summary>
    public event Action<int>? RoutinesWanted;

    /// <summary>Muse propone guardar una rutina de pasos: el número de la pregunta, el nombre y los pasos tal
    /// como llegaron. Quien decide es el dueño; se contesta con <see cref="AnswerRoutine"/>.</summary>
    public event Action<int, string, string>? RoutineProposed;

    /// <summary>Las rutinas de pasos del dueño, para el motor: el nombre, los pasos y si puede lanzarse sola.</summary>
    public void SendRoutines(int id, IEnumerable<Routine> routines) => Send(new
    {
        op = "routines", id,
        routines = routines.Select(routine =>
        {
            using var read = JsonDocument.Parse(routine.Steps);
            return new { name = routine.Name, alone = routine.RunsAlone, steps = read.RootElement.Clone() };
        }).ToList(),
    });

    /// <summary>Lo que el dueño decidió de la rutina que Muse propuso.</summary>
    public void AnswerRoutine(int id, bool saved, string why = "") => Send(new { op = "routine_answer", id, saved, why });

    private int _said;

    /// <summary>Manda esto al chat de Muse, como escrito en este PC. Devuelve su número, para <see cref="SaySent"/>.</summary>
    /// <param name="auto">Lo manda la app sola (una rutina a su hora): el dueño puede no estar delante.</param>
    public int Say(string text, byte[]? picture = null, bool auto = false)
    {
        Send(new { op = "chat_send", id = ++_said, text, image = picture is null ? "" : Convert.ToBase64String(picture), auto });
        return _said;
    }

    /// <summary>Manda una foto de la pantalla al chat, como adjunta por el dueño (stream-companion). La hace el
    /// motor con las mismas exclusiones que la foto que pide Muse (apps excluidas y gestores de contraseñas
    /// quedan fuera); en pausa el motor la rechaza sin hacerla. Si en Configuración se eligió una ventana
    /// (<see cref="AppSettings.ScreenshotWindow"/>), se fotografía solo esa; si ya no está, el motor lo
    /// dice y no fotografía la pantalla entera en su lugar. Devuelve su número, para
    /// <see cref="ScreenshotSent"/>.</summary>
    public int SendScreenshot(string text)
    {
        var (title, process) = AppSettings.ScreenshotWindow;
        object? window = title.Length == 0 ? null : new { title, process };
        Send(new { op = "screenshot_send", id = ++_said, text, window });
        return _said;
    }

    /// <summary>Pide las ventanas visibles para elegir cuál fotografiar en Configuración. Devuelve su
    /// número, para <see cref="WindowsListed"/>.</summary>
    public int ListWindows()
    {
        Send(new { op = "list_windows", id = ++_said });
        return _said;
    }

    /// <summary>Enciende o apaga la lectura en voz alta en «Solo actuar», sin reiniciar el motor. El motor
    /// contesta con el estado real (<see cref="TenVoiceChanged"/>): con MUSEWIN_TEN_VOICE puesta sigue
    /// encendida aunque aquí se apague.</summary>
    public void SetTenVoice(bool on) => Send(new { op = "ten_voice_set", on });

    /// <summary>Enciende o apaga el cierre automático del micrófono mientras suena la
    /// lectura en voz alta, sin reiniciar el motor.</summary>
    public void SetMicGate(bool on) => Send(new { op = "mic_gate_set", on });
    public void SetHeadphones(bool on) => Send(new { op = "headphones_set", on });

    /// <summary>通話後も宛先チャットを維持する設定を、保存済み通話先と一緒に
    /// エンジンへ送る (接続時と変更時)。ONならエンジンはそのチャットを宛先に
    /// して購読を始め、OFFで通話外なら宛先をメインへ戻す。こちらの表示
    /// (<see cref="ChatTargetId"/>) も同じ規則で合わせる: 再起動直後のOFFでは
    /// エンジン側の宛先が最初からメインで変化イベントが出ないため。通話中は
    /// その通話の宛先を変えない (保存済み通話先の更新だけが伝わる)。</summary>
    public void SetKeepChatTarget()
    {
        if (!InCall)
        {
            ChatTargetId = AppSettings.KeepChatTarget ? AppSettings.CallChat.Id : "";
        }
        Send(new
        {
            op = "keep_chat_target_set",
            on = AppSettings.KeepChatTarget,
            thread_id = AppSettings.CallChat.Id,
        });
        CallChanged?.Invoke();
    }

    /// <summary>Muestra u oculta un chat lateral en el menú de cambio (y en la
    /// elección por voz). El motor lo guarda y contesta con las listas nuevas.</summary>
    public void SetChatHidden(string id, string title, bool hidden) =>
        Send(new { op = "chat_hidden_set", id, title, hidden });

    /// <summary>Registra el servicio de voz. El motor valida, guarda la clave cifrada (DPAPI) y, si la
    /// lectura está encendida, la rehace al momento. Devuelve su número, para
    /// <see cref="TtsConfigChanged"/>; lo no secreto se guarda en los ajustes al recibir el sí.</summary>
    public int SetTtsConfig(TtsForm form)
    {
        Send(new
        {
            op = "tts_config_set", id = ++_said, provider = form.Provider, url = form.Url,
            model = form.Model, voice = form.Voice, speed = form.Speed,
            instructions = form.Instructions, api_key = form.ApiKey, clear_key = form.ClearKey,
            launch_command = form.LaunchCommand, launch_auto = form.LaunchAuto,
        });
        return _said;
    }

    /// <summary>Prueba la voz con una frase corta, también sin guardar lo que se está escribiendo.</summary>
    public int TestTts(TtsForm form, string text)
    {
        Send(new
        {
            op = "tts_test", id = ++_said, text, provider = form.Provider, url = form.Url,
            model = form.Model, voice = form.Voice, speed = form.Speed,
            instructions = form.Instructions, api_key = form.ApiKey, clear_key = form.ClearKey,
            launch_command = form.LaunchCommand, launch_auto = form.LaunchAuto,
        });
        return _said;
    }

    /// <summary>Pide las voces del servicio que se está escribiendo (openai: la lista conocida).</summary>
    public int ListTtsVoices(TtsForm form)
    {
        Send(new
        {
            op = "tts_voices", id = ++_said, provider = form.Provider, url = form.Url,
            model = form.Model, voice = form.Voice, speed = form.Speed,
            instructions = form.Instructions, api_key = form.ApiKey, clear_key = form.ClearKey,
            launch_command = form.LaunchCommand, launch_auto = form.LaunchAuto,
        });
        return _said;
    }

    /// <summary>Arranca el servicio de voz local con el comando de Configuración, también
    /// sin guardar lo que se está escribiendo. Solo con direcciones de este PC; si ya
    /// responde, no se arranca otro. Devuelve su número, para <see cref="TtsServiceChanged"/>.</summary>
    public int StartTtsService(TtsForm form)
    {
        Send(new
        {
            op = "tts_service_start", id = ++_said, provider = form.Provider, url = form.Url,
            model = form.Model, voice = form.Voice, speed = form.Speed,
            instructions = form.Instructions, api_key = form.ApiKey, clear_key = form.ClearKey,
            launch_command = form.LaunchCommand, launch_auto = form.LaunchAuto,
        });
        return _said;
    }

    /// <summary>Para el servicio de voz local, solo si lo arrancó el motor. Uno que ya
    /// estaba en marcha no se toca. Devuelve su número, para <see cref="TtsServiceChanged"/>.</summary>
    public int StopTtsService()
    {
        Send(new { op = "tts_service_stop", id = ++_said });
        return _said;
    }

    /// <summary>Pide el estado actual del servicio de voz local.</summary>
    public int RequestTtsServiceState()
    {
        Send(new { op = "tts_service_state", id = ++_said });
        return _said;
    }

    /// <summary>Pide el título y la imagen de una página. Este PC la visita: solo cuando el dueño lo pulsa.</summary>
    public int Preview(string url)
    {
        Send(new { op = "link_preview", id = ++_said, url });
        return _said;
    }

    private void SetDoing(string code, string text)
    {
        if ((code, text) != (Doing, DoingText))
        {
            (Doing, DoingText) = (code, text);
            DoingChanged?.Invoke();
        }
    }

    /// <summary>Pone o quita la pausa general. El cambio vale cuando el motor lo confirma.</summary>
    public void SetPaused(bool paused) => Send(new { op = "set_pause", paused });

    /// <summary>La respuesta a <see cref="CompareBackup"/>.</summary>
    public event Action<BackupComparison>? BackupCompared;

    /// <summary>La respuesta a <see cref="RestoreBackup"/>.</summary>
    public event Action<BackupRestoreResult>? BackupRestored;

    /// <summary>Pide al motor qué cambiaría al volver a una copia. No cambia nada.</summary>
    public void CompareBackup(string id) => Send(new { op = "backup_show", id });

    /// <summary>El motor terminó de revisar cada pieza (página Diagnóstico).</summary>
    public event Action<DiagnosisResult>? Diagnosed;

    /// <summary>Pide al motor que revise conexión, vinculación, red y Bluetooth. Solo mira; contesta con Diagnosed.</summary>
    public void Diagnose() => Send(new { op = "diagnose" });

    /// <summary>El dueño deshace un cambio: el archivo vuelve a como estaba en esa copia.</summary>
    public void RestoreBackup(string id) => Send(new { op = "backup_restore", id });

    public string StatusText => Paused ? Loc.T("En pausa") + " · " + LinkText : LinkText;

    /// <summary>Por qué no hay conexión, si el motor lo sabe: <c>restarting</c> (el servidor de Muse se reinicia) o <c>waking</c> (no se le alcanza: dormido o arrancando).</summary>
    public string Why { get; private set; } = "";

    /// <summary>Si el corte tiene una causa conocida que no es un fallo: se enseña sin alarmar.</summary>
    public bool Waiting => (State is LinkState.Connecting or LinkState.Disconnected) && (Why is "restarting" or "waking");

    private string LinkText => State switch
    {
        LinkState.Connecting or LinkState.Disconnected when Why == "restarting" => Loc.T("Muse se está reiniciando; vuelve solo"),
        LinkState.Connecting or LinkState.Disconnected when Why == "waking" => Loc.T("Esperando a que Muse despierte…"),
        LinkState.Starting => Loc.T("Iniciando…"),
        LinkState.EngineMissing => Loc.T("No se encuentra el motor"),
        LinkState.NotPaired => Loc.T("Sin emparejar con Muse"),
        LinkState.Connecting => Loc.T("Conectando con Muse…"),
        LinkState.Connected => Loc.T("Conectado a {0}", string.IsNullOrEmpty(MuseName) ? "Muse" : MuseName),
        LinkState.Disconnected => Loc.T("Sin conexión; reintentando…"),
        _ when Stops >= 3 => Loc.T("El motor no arranca; mira Diagnóstico"),
        _ => Loc.T("Motor detenido; reiniciando…"),
    };

    public async void Start()
    {
        var history = await Task.Run(() => ActivityHistory.Read(Paths.ActivityLog, MaxActivity));
        if (_stopping) return;
        _activity.Load(history);
        StartProcess();
    }

    private void StartProcess()
    {
        if (_stopping)
        {
            return;
        }
        var engine = Paths.FindEngine();
        if (engine is null)
        {
            SetState(LinkState.EngineMissing);
            return;
        }
        var start = new ProcessStartInfo(Paths.EnginePython(engine))
        {
            WorkingDirectory = engine,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardInputEncoding = new UTF8Encoding(false),
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
        };
        // -s: sin la carpeta de paquetes del usuario (%APPDATA%\Python), donde cualquier programa suyo podría dejar
        // un .pth que se ejecutaría dentro del motor. -E: sin variables PYTHON*. -B, -u y -X utf8 hacen lo que
        // hacían esas variables.
        foreach (var argument in new[] { "-s", "-E", "-B", "-u", "-X", "utf8", "-m", "musewin", "-v", "serve" })
        {
            start.ArgumentList.Add(argument);
        }
        start.Environment["PYTHONDONTWRITEBYTECODE"] = "1";
        // El motor no deja que Muse toque ni lea las ventanas de este proceso, se llame como se llame el ejecutable.
        start.Environment["MUSEWIN_APP_PID"] = Environment.ProcessId.ToString(System.Globalization.CultureInfo.InvariantCulture);
        start.Environment["PYTHONUNBUFFERED"] = "1";
        start.Environment["PYTHONIOENCODING"] = "utf-8";
        // Que otro Python instalado en el PC no cambie de dónde carga el motor sus piezas.
        start.Environment.Remove("PYTHONHOME");
        start.Environment.Remove("PYTHONPATH");
        start.Environment.Remove("PYTHONSTARTUP");
        // La carpeta de datos la decide la app, no una variable que otro programa haya puesto con setx.
        start.Environment["MUSEGADGET_STATE_DIR"] = Paths.State;
        foreach (var name in start.Environment.Keys.Where(key => key.StartsWith("WEBVIEW2_", StringComparison.OrdinalIgnoreCase)).ToList())
        {
            start.Environment.Remove(name);
        }

        Process process;
        try
        {
            process = Process.Start(start) ?? throw new InvalidOperationException("no se pudo lanzar el motor");
        }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            Paths.LogAppError(error);
            LastStop = EngineStop.Refused(error is System.ComponentModel.Win32Exception refused ? refused.NativeErrorCode : 0);
            Stops++;
            SetState(LinkState.Stopped);
            RestartLater();
            return;
        }
        _process = process;
        SetState(LinkState.Starting);
        var tail = new List<string>();
        var log = Task.Run(() => CopyLog(process, tail));
        _ = Task.Run(() => ReadEvents(process, log, tail));
    }

    private async Task ReadEvents(Process process, Task log, List<string> tail)
    {
        try
        {
            while (await process.StandardOutput.ReadLineAsync() is { } line)
            {
                if (line.StartsWith(VideoLine, StringComparison.Ordinal))
                {
                    if (!_stopping && ReferenceEquals(_process, process)) Video(line);
                    continue;
                }
                _ui.TryEnqueue(() =>
                {
                    if (!_stopping && ReferenceEquals(_process, process)) Handle(line);
                });
            }
        }
        catch (IOException)
        {
        }
        try { await process.WaitForExitAsync(); }
        catch (ObjectDisposedException) { return; }
        // Lo último que escribió dice por qué se cerró: se espera a tenerlo, pero no para siempre.
        await Task.WhenAny(log, Task.Delay(TimeSpan.FromSeconds(2)));
        int code;
        try { code = process.ExitCode; }
        catch (InvalidOperationException) { code = 0; }
        List<string> last;
        lock (tail) last = [.. tail];
        var stop = EngineStop.From(code, last);
        _ui.TryEnqueue(() => OnExited(process, stop));
    }

    private static async Task CopyLog(Process process, List<string> tail)
    {
        try
        {
            await using var log = new StreamWriter(
                new FileStream(Paths.EngineLog, FileMode.Create, FileAccess.Write, FileShare.ReadWrite));
            while (await process.StandardError.ReadLineAsync() is { } line)
            {
                lock (tail)
                {
                    tail.Add(line);
                    if (tail.Count > EngineStop.Tail) tail.RemoveAt(0);
                }
                await log.WriteLineAsync(line);
                await log.FlushAsync();
            }
        }
        catch (IOException)
        {
        }
    }

    private void OnExited(Process process, EngineStop stop)
    {
        if (!ReferenceEquals(process, _process))
        {
            return;
        }
        if (!_stopping)
        {
            LastStop = stop;
            Stops++;
        }
        _process = null;
        ApprovalsInvalidated?.Invoke();
        _permissionRequest = null;
        Permissions.Clear();
        PermissionsChanged?.Invoke();
        // El rato «sin preguntar» vive en el motor: sin él, se acabó.
        _free = null;
        FreeChanged?.Invoke();
        Profiles.Clear();
        Profile = "";
        ProfilesChanged?.Invoke();
        _restartPending = false;
        Pairing = new();
        PairingChanged?.Invoke();
        Jobs = [];          // viven lo que el motor: con él se cortaron
        JobsChanged?.Invoke();
        ScreenInUse = false;
        ScreenUseChanged?.Invoke();
        Mark = null;
        MarkChanged?.Invoke();
        if (InCall)
        {
            SetCall("", false, false, "failed", "");      // sin motor no hay llamada: el micrófono ya está cerrado
        }
        if (_stopping) return;
        process.Dispose();
        SetState(LinkState.Stopped);
        RestartLater();
    }

    private void RestartLater()
    {
        var wait = TimeSpan.FromSeconds(_restartSeconds);
        _restartSeconds = Math.Min(_restartSeconds * 2, 60);
        var timer = _ui.CreateTimer();
        timer.Interval = wait;
        timer.IsRepeating = false;
        timer.Tick += (_, _) => StartProcess();
        timer.Start();
    }

    private static byte[]? Bytes(JsonElement message, string name) =>
        message.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String
        && value.TryGetBytesFromBase64(out var bytes) ? bytes : null;

    internal void Handle(string line)
    {
        JsonDocument document;
        try
        {
            document = JsonDocument.Parse(line);
        }
        catch (JsonException)
        {
            return;
        }
        using (document)
        {
            var message = document.RootElement;
            if (message.ValueKind != JsonValueKind.Object)
            {
                return;
            }
            try
            {
            switch (ActivityEntry.Text(message, "event"))
            {
                case "hello":
                    TellVersion();      // cada motor que arranca vuelve a saber qué versión hay
                    Send(new { op = "chat_open", open = _chatOpen });
                    SetTenVoice(AppSettings.TenVoice);      // el interruptor guardado, otra vez en cada motor
                    SetMicGate(AppSettings.MicGate);
                    SetHeadphones(AppSettings.CallHeadphones);
                    SetKeepChatTarget();      // 維持ONなら保存済み通話先が最初から宛先
                    NodeId = ActivityEntry.Text(message, "node_id");
                    Shell = ActivityEntry.Text(message, "shell");
                    var paired = message.TryGetProperty("paired", out var value) && value.ValueKind == JsonValueKind.True;
                    SetState(paired ? LinkState.Connecting : LinkState.NotPaired);
                    break;
                case "status":
                    MuseName = ActivityEntry.Text(message, "muse_name") is { Length: > 0 } name ? name : MuseName;
                    Why = ActivityEntry.Text(message, "why");
                    SetState(ActivityEntry.Text(message, "state") switch
                    {
                        "connected" => LinkState.Connected,
                        "connecting" => LinkState.Connecting,
                        _ => LinkState.Disconnected,
                    });
                    Stops = 0;      // habla: arrancó
                    if (State == LinkState.Connected)
                    {
                        _restartSeconds = 2;
                    }
                    break;
                case "ask":
                    Asked?.Invoke(new AskRequest(
                        ActivityEntry.Text(message, "id"), ActivityEntry.Text(message, "command"),
                        ActivityEntry.Text(message, "title"), ActivityEntry.Text(message, "detail"),
                        message.TryGetProperty("can_remember", out var can) && can.ValueKind == JsonValueKind.True,
                        message.TryGetProperty("timeout_s", out var seconds) && seconds.ValueKind == JsonValueKind.Number && seconds.TryGetInt32(out var s) ? s : 120)
                    {
                        Text = ActivityEntry.Text(message, "text"),
                        Full = ActivityEntry.Text(message, "full"),
                        Changes = ActivityEntry.Text(message, "changes"),
                        Reason = ActivityEntry.Text(message, "reason"),
                        Where = ActivityEntry.Text(message, "where"),
                        Action = ActivityEntry.Text(message, "action"),
                        Hints = message.TryGetProperty("hints", out var hints) && hints.ValueKind == JsonValueKind.Array
                            ? hints.EnumerateArray().Where(h => h.ValueKind == JsonValueKind.String)
                                .Select(h => h.GetString() ?? "").ToList()
                            : [],
                        Steps = message.TryGetProperty("steps", out var steps) && steps.ValueKind == JsonValueKind.Array
                            ? steps.EnumerateArray().Where(step => step.ValueKind == JsonValueKind.Object)
                                .Select(step => new AskStep(
                                    ActivityEntry.Text(step, "do"), ActivityEntry.Text(step, "where"),
                                    ActivityEntry.Text(step, "text"), ActivityEntry.Text(step, "keys"),
                                    step.TryGetProperty("amount", out var amount) && amount.ValueKind == JsonValueKind.Number && amount.TryGetInt32(out var notches) ? notches : 0,
                                    ActivityEntry.Text(step, "paste")))
                                .ToList()
                            : [],
                    });
                    break;
                case "muse_message":
                    if (ActivityEntry.Text(message, "text") is { Length: > 0 } written)
                    {
                        MuseMessage?.Invoke(written);
                    }
                    break;
                case "muse_doing":
                    SetDoing(ActivityEntry.Text(message, "code") is { Length: > 0 } code ? code : MascotMood.Resting,
                        ActivityEntry.Text(message, "text"));
                    break;
                case "owner_said":
                    if (ActivityEntry.Text(message, "id") is { Length: > 0 } wroteId)
                    {
                        OwnerSaid?.Invoke(wroteId, ActivityEntry.Text(message, "text"));
                    }
                    break;
                case "call_video":
                    Video(line);
                    break;
                case "call":
                    SetCall(ActivityEntry.Text(message, "state"), Flag(message, "mic_off"), Flag(message, "sound_off"),
                        ActivityEntry.Text(message, "problem"), ActivityEntry.Text(message, "why"), Flag(message, "quiet"),
                        message.TryGetProperty("mute_n", out var muted) && muted.ValueKind == JsonValueKind.Number && muted.TryGetInt32(out var handled) ? handled : null,
                        Flag(message, "gate_off"));
                    break;
                case "muse_says":
                    if (ActivityEntry.Text(message, "id") is { Length: > 0 } said)
                    {
                        MuseSaid?.Invoke(said, ActivityEntry.Text(message, "text"), Flag(message, "done"), Flag(message, "more"),
                            message.TryGetProperty("options", out var choices) && choices.ValueKind == JsonValueKind.Array
                                ? [.. choices.EnumerateArray().Where(one => one.ValueKind == JsonValueKind.String).Select(one => one.GetString()!)]
                                : []);
                    }
                    break;
                case "muse_shows":
                    if (ActivityEntry.Text(message, "id") is { Length: > 0 } showed)
                    {
                        MuseShowed?.Invoke(showed, ActivityEntry.Text(message, "kind"), ActivityEntry.Text(message, "name"),
                            ActivityEntry.Text(message, "url"), Bytes(message, "image"));
                    }
                    break;
                case "link_preview":
                    if (message.TryGetProperty("id", out var previewed) && previewed.ValueKind == JsonValueKind.Number && previewed.TryGetInt32(out var page))
                    {
                        Previewed?.Invoke(page, ActivityEntry.Text(message, "title"), Bytes(message, "image"));
                    }
                    break;
                case "chat_sent":
                    if (message.TryGetProperty("id", out var sent) && sent.ValueKind == JsonValueKind.Number && sent.TryGetInt32(out var which))
                    {
                        SaySent?.Invoke(which, Flag(message, "ok"), ActivityEntry.Text(message, "problem"));
                    }
                    break;
                case "screenshot_sent":
                    if (message.TryGetProperty("id", out var shot) && shot.ValueKind == JsonValueKind.Number && shot.TryGetInt32(out var shotId))
                    {
                        ScreenshotSent?.Invoke(shotId, Flag(message, "ok"), ActivityEntry.Text(message, "problem"));
                    }
                    break;
                case "windows":
                    if (message.TryGetProperty("id", out var listed) && listed.ValueKind == JsonValueKind.Number && listed.TryGetInt32(out var listedId))
                    {
                        var windows = new List<WindowChoice>();
                        if (message.TryGetProperty("windows", out var items) &&
                            items.ValueKind == JsonValueKind.Array)
                        {
                            foreach (var item in items.EnumerateArray())
                            {
                                if (item.ValueKind == JsonValueKind.Object &&
                                    ActivityEntry.Text(item, "title") is { Length: > 0 } windowTitle)
                                {
                                    windows.Add(new WindowChoice(windowTitle, ActivityEntry.Text(item, "process")));
                                }
                            }
                        }
                        WindowsListed?.Invoke(listedId, Flag(message, "ok"), windows);
                    }
                    break;
                case "call_switch":
                    // El motor movió la llamada o el destino a otro chat (botón,
                    // Configuración u orden hablada): la elección se guarda como si
                    // se hubiera hecho en Configuración.
                    if (Flag(message, "ok"))
                    {
                        ChatTargetId = ActivityEntry.Text(message, "thread_id");
                        AppSettings.CallChat = (ChatTargetId, ActivityEntry.Text(message, "title"));
                        ChatsChanged?.Invoke();
                        CallChanged?.Invoke();
                    }
                    break;
                case "chat_target":
                    // 現在の宛先が変わった (通話終了時のメイン復帰、維持ONでの
                    // 復元、削除フォールバック等)。保存済み通話先は変えない。
                    ChatTargetId = ActivityEntry.Text(message, "thread_id");
                    CallChanged?.Invoke();
                    break;
                case "chat_target_gone":
                    // 宛先/保存済みサイドチャットが削除・アーカイブされた: エンジンは
                    // メインへ戻したので、保存済み選択も消して表示を合わせる。
                    AppSettings.CallChat = ("", "");
                    if (!InCall)
                    {
                        ChatTargetId = "";
                    }
                    ChatsChanged?.Invoke();
                    CallChanged?.Invoke();
                    break;
                case "chats":
                    var chats = new List<ChatChoice>();
                    if (message.TryGetProperty("chats", out var chatItems) &&
                        chatItems.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var item in chatItems.EnumerateArray())
                        {
                            if (item.ValueKind == JsonValueKind.Object &&
                                ActivityEntry.Text(item, "id") is { Length: > 0 } chatId)
                            {
                                chats.Add(new ChatChoice(chatId, ActivityEntry.Text(item, "title")));
                            }
                        }
                    }
                    Chats = chats;
                    ChatsChanged?.Invoke();
                    break;
                case "chats_all":
                    var allChats = new List<ChatVisibility>();
                    if (message.TryGetProperty("chats", out var allItems) &&
                        allItems.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var item in allItems.EnumerateArray())
                        {
                            if (item.ValueKind == JsonValueKind.Object &&
                                ActivityEntry.Text(item, "id") is { Length: > 0 } allId)
                            {
                                allChats.Add(new ChatVisibility(
                                    allId, ActivityEntry.Text(item, "title"),
                                    Flag(item, "hidden")));
                            }
                        }
                    }
                    AllChats = allChats;
                    AllChatsChanged?.Invoke();
                    break;
                case "ten_voice":
                    (TenVoiceOn, TenVoiceEnvOn) = (Flag(message, "on"), Flag(message, "env"));
                    TenVoiceChanged?.Invoke();
                    break;
                case "tts_config":
                    if (message.TryGetProperty("config", out var tts) && tts.ValueKind == JsonValueKind.Object)
                    {
                        Tts = new TtsState(
                            ActivityEntry.Text(tts, "provider"), ActivityEntry.Text(tts, "url"),
                            ActivityEntry.Text(tts, "model"), ActivityEntry.Text(tts, "voice"),
                            tts.TryGetProperty("speed", out var ttsSpeed) && ttsSpeed.ValueKind == JsonValueKind.Number && ttsSpeed.TryGetDouble(out var speed)
                                ? speed : 1.0,
                            ActivityEntry.Text(tts, "instructions"),
                            Flag(tts, "configured"), Flag(tts, "registered"),
                            Flag(tts, "key_set"),
                            tts.TryGetProperty("env_fields", out var envFields) &&
                            envFields.ValueKind == JsonValueKind.Array
                                ? [.. envFields.EnumerateArray()
                                    .Where(field => field.ValueKind == JsonValueKind.String)
                                    .Select(field => field.GetString()!)]
                                : [],
                            Flag(tts, "external"), Flag(tts, "insecure"));
                    }
                    TtsConfigChanged?.Invoke(
                        IntOr(message, "id", 0),
                        Flag(message, "ok"), ActivityEntry.Text(message, "problem"));
                    break;
                case "tts_test":
                    if (message.TryGetProperty("id", out var test) && test.ValueKind == JsonValueKind.Number && test.TryGetInt32(out var testId))
                    {
                        TtsTested?.Invoke(testId, Flag(message, "ok"), ActivityEntry.Text(message, "problem"));
                    }
                    break;
                case "tts_voices":
                    if (message.TryGetProperty("id", out var voices) && voices.ValueKind == JsonValueKind.Number && voices.TryGetInt32(out var voicesId))
                    {
                        var voiceChoices = new List<TtsVoiceChoice>();
                        if (message.TryGetProperty("voices", out var items) &&
                            items.ValueKind == JsonValueKind.Array)
                        {
                            foreach (var item in items.EnumerateArray())
                            {
                                if (item.ValueKind == JsonValueKind.Object &&
                                    ActivityEntry.Text(item, "id") is { Length: > 0 } voiceId)
                                {
                                    voiceChoices.Add(new TtsVoiceChoice(voiceId, ActivityEntry.Text(item, "name")));
                                }
                            }
                        }
                        TtsVoicesListed?.Invoke(voicesId, Flag(message, "ok"),
                            ActivityEntry.Text(message, "problem"), voiceChoices);
                    }
                    break;
                case "tts_service":
                    if (message.TryGetProperty("service", out var service) &&
                        service.ValueKind == JsonValueKind.Object)
                    {
                        TtsService = new TtsServiceState(
                            ActivityEntry.Text(service, "state"), Flag(service, "owned"),
                            service.TryGetProperty("exit_code", out var exitCode) &&
                            exitCode.ValueKind == JsonValueKind.Number &&
                            exitCode.TryGetInt32(out var exitCodeValue) ? exitCodeValue : null,
                            ActivityEntry.Text(service, "problem"),
                            ActivityEntry.Text(service, "log_path"));
                    }
                    TtsServiceChanged?.Invoke(
                        IntOr(message, "id", 0),
                        Flag(message, "ok"), ActivityEntry.Text(message, "problem"));
                    break;
                case "ask_closed":
                    AskClosed?.Invoke(ActivityEntry.Text(message, "id"));
                    break;
                case "routines_wanted":
                    if (message.TryGetProperty("id", out var routinesAsk) && routinesAsk.TryGetInt32(out var routinesNumber))
                    {
                        RoutinesWanted?.Invoke(routinesNumber);
                    }
                    break;
                case "routine_proposed":
                    if (message.TryGetProperty("id", out var routineAsk) && routineAsk.TryGetInt32(out var routineNumber))
                    {
                        RoutineProposed?.Invoke(routineNumber, ActivityEntry.Text(message, "name"),
                            message.TryGetProperty("steps", out var routineSteps) && routineSteps.ValueKind == JsonValueKind.Array
                                ? routineSteps.GetRawText() : "");
                    }
                    break;
                case "activity":
                    if (message.TryGetProperty("entry", out var entry) && ActivityEntry.Parse(entry) is { } parsed)
                    {
                        AddActivity(parsed);
                    }
                    break;
                case "setup":
                    var known = SetupKnown;
                    var wasPaired = Paired;
                    SetupKnown = true;
                    HasToken = Flag(message, "has_token");
                    Paired = Flag(message, "paired");
                    BleName = ActivityEntry.Text(message, "ble_name");
                    AdvertisedName = ActivityEntry.Text(message, "advertised_name");
                    SetupChanged?.Invoke();
                    if (known && (wasPaired != Paired || Flag(message, "renewed")))
                    {
                        // Vinculado (también otra vez) o desvinculado: el motor empieza de cero con lo que hay ahora.
                        Restart();
                    }
                    break;
                case "pairing":
                    var pairSteps = new Dictionary<string, string>();
                    if (message.TryGetProperty("steps", out var stepList) && stepList.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var pairStep in stepList.EnumerateArray())
                        {
                            pairSteps[ActivityEntry.Text(pairStep, "id")] = ActivityEntry.Text(pairStep, "state");
                        }
                    }
                    var failed = message.TryGetProperty("problem", out var pairProblem) && pairProblem.ValueKind == JsonValueKind.Object;
                    Pairing = new PairingState
                    {
                        Known = Flag(message, "known"),
                        Steps = pairSteps,
                        Busy = Flag(message, "busy"),
                        Stage = ActivityEntry.Text(message, "stage"),
                        Problem = failed ? ActivityEntry.Text(pairProblem, "code") : "",
                        ProblemDetail = failed ? ActivityEntry.Text(pairProblem, "detail") : "",
                        PhoneName = ActivityEntry.Text(message, "phone_name"),
                        PhoneCode = ActivityEntry.Text(message, "phone_code"),
                        Adapter = ActivityEntry.Text(message, "adapter"),
                        Bluetooth = ActivityEntry.Text(message, "bluetooth") is { Length: > 0 } bluetooth ? bluetooth : "ok",
                        Linux = Flag(message, "linux"),
                        Shared = Flag(message, "shared"),
                        CopyLeft = Flag(message, "copy_left"),
                        Distro = ActivityEntry.Text(message, "distro"),
                    };
                    PairingChanged?.Invoke();
                    if (_restartPending && !Pairing.Busy) Restart();
                    break;
                case "pairing_log":
                    if (message.TryGetProperty("lines", out var logLines) && logLines.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var logLine in logLines.EnumerateArray())
                        {
                            PairingLog.Add(logLine.ToString());
                        }
                        if (PairingLog.Count > 400)
                        {
                            PairingLog.RemoveRange(0, PairingLog.Count - 400);
                        }
                        PairingLogChanged?.Invoke();
                    }
                    break;
                case "token":
                    var saved = Flag(message, "ok");
                    TokenSaved?.Invoke(saved, ActivityEntry.Text(message, "problem"));
                    if (saved && Paired)
                    {
                        Restart();
                    }
                    break;
                case "permissions":
                    if (message.TryGetProperty("request", out var request))
                    {
                        if (_permissionRequest != request.GetString()) break;
                        _permissionRequest = null;
                        if (Flag(message, "saved"))
                        {
                            _failedChange = null;
                            _failedProfile = null;
                        }
                    }
                    Permissions.Clear();
                    if (message.TryGetProperty("permissions", out var modes) && modes.ValueKind == JsonValueKind.Object)
                    {
                        foreach (var mode in modes.EnumerateObject())
                        {
                            if (mode.Value.ValueKind == JsonValueKind.String)
                            {
                                Permissions[mode.Name] = mode.Value.GetString() ?? "ask";
                            }
                        }
                    }
                    PermissionsChanged?.Invoke();
                    break;
                case "free":
                    (_free, _freeHeard) = (FreeWhile.Read(message), Ticks());
                    FreeChanged?.Invoke();
                    break;
                case "profiles":
                    Profiles.Clear();
                    if (message.TryGetProperty("profiles", out var offered) && offered.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var profile in offered.EnumerateArray())
                        {
                            if (profile.ValueKind == JsonValueKind.Object && ReadProfile(ActivityEntry.Text(profile, "id"), profile, "modes") is { } offeredProfile)
                            {
                                Profiles.Add(offeredProfile);
                            }
                        }
                    }
                    if (ReadProfile(PermissionProfiles.Mine, message, "mine") is { } ownProfile) Profiles.Add(ownProfile);
                    Profile = ActivityEntry.Text(message, "current");
                    ProfilesChanged?.Invoke();
                    break;
                case "rules":
                    Rules.Clear();
                    if (message.TryGetProperty("rules", out var rules) && rules.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var rule in rules.EnumerateArray())
                        {
                            Rules.Add(new AllowRule
                            {
                                Command = ActivityEntry.Text(rule, "command"),
                                Text = ActivityEntry.Text(rule, "text"),
                                Cwd = ActivityEntry.Text(rule, "cwd"),
                            });
                        }
                    }
                    break;
                case "sessions":
                    Sessions.Clear();
                    if (message.TryGetProperty("sessions", out var sessions) && sessions.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var session in sessions.EnumerateArray())
                        {
                            Sessions.Add(new MuseSession
                            {
                                Name = ActivityEntry.Text(session, "name"),
                                Kind = ActivityEntry.Text(session, "kind"),
                                Busy = Flag(session, "busy"),
                                Cwd = ActivityEntry.Text(session, "cwd"),
                                Last = ActivityEntry.Text(session, "last"),
                            });
                        }
                    }
                    break;
                case "jobs":
                    var jobs = new List<BackgroundJob>();
                    if (message.TryGetProperty("jobs", out var jobListed) && jobListed.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var job in jobListed.EnumerateArray())
                        {
                            jobs.Add(new BackgroundJob
                            {
                                Id = ActivityEntry.Text(job, "id"),
                                Kind = ActivityEntry.Text(job, "kind"),
                                State = ActivityEntry.Text(job, "state"),
                                Command = ActivityEntry.Text(job, "command"),
                                Folder = ActivityEntry.Text(job, "cwd"),
                                Last = ActivityEntry.Text(job, "last"),
                                Stopping = Flag(job, "stopping"),
                                TimedOut = Flag(job, "timed_out"),
                                ExitCode = job.TryGetProperty("exit_code", out var exited) && exited.ValueKind == JsonValueKind.Number ? exited.GetInt32() : null,
                                Took = TimeSpan.FromSeconds(Number(job, "running_s")),
                                EndedAgo = TimeSpan.FromSeconds(Number(job, "ended_s_ago")),
                                Told = DateTimeOffset.UtcNow,
                            });
                        }
                    }
                    Jobs = jobs;
                    JobsChanged?.Invoke();
                    break;
                case "session_screen":
                    var lines = message.TryGetProperty("lines", out var rows) && rows.ValueKind == JsonValueKind.Array
                        ? rows.EnumerateArray().Select(row => row.ValueKind == JsonValueKind.String ? row.GetString() ?? "" : "").ToList()
                        : new List<string>();
                    SessionScreenArrived?.Invoke(new SessionScreen(
                        ActivityEntry.Text(message, "name"), Flag(message, "gone"), Flag(message, "open"),
                        Flag(message, "terminal"), lines, (long)Number(message, "seq")));
                    break;
                case "backup":
                    var diff = new List<string>();
                    if (message.TryGetProperty("diff", out var diffLines) && diffLines.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var changed in diffLines.EnumerateArray())
                        {
                            diff.Add(changed.ValueKind == JsonValueKind.String ? changed.GetString() ?? "" : "");
                        }
                    }
                    BackupCompared?.Invoke(new BackupComparison(
                        ActivityEntry.Text(message, "asked"), ActivityEntry.Text(message, "state"),
                        ActivityEntry.Text(message, "kind"), ActivityEntry.Text(message, "path"),
                        ActivityEntry.Text(message, "time"), diff, (int)Number(message, "more"),
                        (int)Number(message, "added"), (int)Number(message, "removed"),
                        (long)Number(message, "size_before"), (long)Number(message, "size_now")));
                    break;
                case "backup_restored":
                    BackupRestored?.Invoke(new BackupRestoreResult(
                        ActivityEntry.Text(message, "asked"), Flag(message, "ok"), ActivityEntry.Text(message, "code"),
                        ActivityEntry.Text(message, "path"), Flag(message, "removed")));
                    break;
                case "diagnosis":
                    Diagnosed?.Invoke(ReadDiagnosis(message));
                    break;
                case "tamper":
                    Tampered?.Invoke(ActivityEntry.Text(message, "what"), Flag(message, "closed"));
                    break;
                case "pause":
                    Paused = Flag(message, "paused");
                    PauseChanged?.Invoke();
                    if (Paused && Mark is not null)
                    {
                        Mark = null;        // y al reanudar no vuelve: ya no se sabe si sigue ahí
                        MarkChanged?.Invoke();
                    }
                    StatusChanged?.Invoke();
                    break;
                case "screen_use":
                    ScreenInUse = Flag(message, "active");
                    ScreenUseChanged?.Invoke();
                    break;
                case "point":
                    if (PointMark.Parse(message) is { } mark)
                    {
                        Mark = mark;
                    }
                    else if (Mark is null || message.TryGetProperty("id", out var gone) && gone.ValueKind == JsonValueKind.Number && gone.TryGetInt32(out var id) && id != Mark.Id)
                    {
                        break;      // quitan una que ya no está: la de ahora se queda
                    }
                    else
                    {
                        Mark = null;
                    }
                    MarkChanged?.Invoke();
                    break;
                case "cursor":
                    if (ScreenInUse && !Paused && message.TryGetProperty("x", out var across) && across.ValueKind == JsonValueKind.Number
                        && across.TryGetInt32(out var x) && message.TryGetProperty("y", out var down)
                        && down.ValueKind == JsonValueKind.Number && down.TryGetInt32(out var y))
                    {
                        CursorMoved?.Invoke(x, y, Flag(message, "press"));
                    }
                    break;
                case "muse_picture":
                    if (Bytes(message, "image") is { } image)
                    {
                        PictureChanged?.Invoke(image);
                    }
                    break;
                case "muse_clip":
                    if (Bytes(message, "video") is { Length: > 0 } video)
                    {
                        ClipArrived?.Invoke(ActivityEntry.Text(message, "name"), video);
                    }
                    break;
                case "isolation":
                    Isolation = new IsolationState(Flag(message, "on"), Flag(message, "busy"), TextList(message, "closed"),
                        TextList(message, "open"), TextList(message, "failed"), TextList(message, "barred"),
                        TextList(message, "left"), TextList(message, "wide"),
                        Flag(message, "strict"), Flag(message, "strict_ok"), ActivityEntry.Text(message, "strict_why"),
                        TextList(message, "unsafe"));
                    IsolationChanged?.Invoke();
                    break;
                case "awake":
                    KeepingAwake = Flag(message, "holding");
                    AwakeChanged?.Invoke();
                    break;
                case "projects":
                    Projects.Clear();
                    if (message.TryGetProperty("projects", out var projects) && projects.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var project in projects.EnumerateArray())
                        {
                            Projects.Add(new Project
                            {
                                Id = ActivityEntry.Text(project, "id"),
                                Name = ActivityEntry.Text(project, "name"),
                                Path = ActivityEntry.Text(project, "path"),
                                Note = ActivityEntry.Text(project, "note"),
                                Missing = Flag(project, "missing"),
                                Access = ActivityEntry.Text(project, "access") is { Length: > 0 } level ? level : "general",
                            });
                        }
                    }
                    if (ActivityEntry.Text(message, "problem") is { Length: > 0 } projectProblem)
                    {
                        ProjectProblem?.Invoke(projectProblem);
                    }
                    break;
                case "mcp":
                    McpServers.Clear();
                    if (message.TryGetProperty("servers", out var servers) && servers.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var server in servers.EnumerateArray())
                        {
                            McpServers.Add(new McpServer
                            {
                                Id = ActivityEntry.Text(server, "id"),
                                Name = ActivityEntry.Text(server, "name"),
                                Kind = ActivityEntry.Text(server, "kind"),
                                Where = ActivityEntry.Text(server, "where"),
                                Keys = TextList(server, "keys"),
                                State = ActivityEntry.Text(server, "state"),
                                Problem = ActivityEntry.Text(server, "problem"),
                                Tools = server.TryGetProperty("tools", out var count) && count.ValueKind == JsonValueKind.Number && count.TryGetInt32(out var n) ? n : 0,
                            });
                        }
                    }
                    if (TextList(message, "problems") is { Count: > 0 } addProblems)
                    {
                        McpAddProblems?.Invoke(addProblems);
                    }
                    McpChanged?.Invoke();
                    break;
                case "mcp_found":
                    var found = new List<McpFound>();
                    if (message.TryGetProperty("servers", out var offeredServers) && offeredServers.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var item in offeredServers.EnumerateArray())
                        {
                            found.Add(new McpFound(
                                item.TryGetProperty("index", out var index) && index.ValueKind == JsonValueKind.Number && index.TryGetInt32(out var i) ? i : -1,
                                ActivityEntry.Text(item, "name"), ActivityEntry.Text(item, "origin"),
                                ActivityEntry.Text(item, "where"), TextList(item, "keys"), Flag(item, "listed")));
                        }
                    }
                    McpFoundArrived?.Invoke(ActivityEntry.Text(message, "asked"), found);
                    break;
                case "mcp_tools":
                    var tools = new List<McpTool>();
                    if (message.TryGetProperty("tools", out var offeredTools) && offeredTools.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var tool in offeredTools.EnumerateArray())
                        {
                            tools.Add(new McpTool(ActivityEntry.Text(tool, "name"), ActivityEntry.Text(tool, "original"),
                                Flag(tool, "code"), ActivityEntry.Text(tool, "description")));
                        }
                    }
                    McpTested?.Invoke(ActivityEntry.Text(message, "id"), Flag(message, "ok"),
                        ActivityEntry.Text(message, "problem"), tools);
                    break;
                case "watches":
                    Watches.Clear();
                    if (message.TryGetProperty("watches", out var watches) && watches.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var watch in watches.EnumerateArray())
                        {
                            Watches.Add(new Watch
                            {
                                Id = ActivityEntry.Text(watch, "id"),
                                Kind = ActivityEntry.Text(watch, "kind"),
                                Target = ActivityEntry.Text(watch, "target"),
                                Amount = Number(watch, "amount"),
                                Due = Number(watch, "due"),
                                Note = ActivityEntry.Text(watch, "note"),
                                Repeat = Flag(watch, "repeat"),
                                Routine = ActivityEntry.Text(watch, "routine"),
                            });
                        }
                    }
                    break;
            }
            }
            catch (Exception error)
            {
                // Un evento del motor que rompe al enseñarlo no debe tumbar la app:
                // queda en el registro con el nombre del evento y se sigue.
                Paths.LogAppNote($"engine event failed: {ActivityEntry.Text(message, "event")}");
                Paths.LogAppError(error);
            }
        }
    }

    private static DiagnosisResult ReadDiagnosis(JsonElement message)
    {
        var checks = new List<DiagnosisCheck>();
        if (message.TryGetProperty("checks", out var list) && list.ValueKind == JsonValueKind.Array)
        {
            foreach (var item in list.EnumerateArray())
            {
                if (item.ValueKind != JsonValueKind.Object) continue;
                var args = new Dictionary<string, double>();
                if (item.TryGetProperty("args", out var given) && given.ValueKind == JsonValueKind.Object)
                {
                    foreach (var arg in given.EnumerateObject())
                    {
                        // Solo números y síes o noes: aquí no puede llegar un texto.
                        if (arg.Value.ValueKind == JsonValueKind.Number) args[arg.Name] = arg.Value.GetDouble();
                        else if (arg.Value.ValueKind is JsonValueKind.True or JsonValueKind.False)
                            args[arg.Name] = arg.Value.ValueKind == JsonValueKind.True ? 1 : 0;
                    }
                }
                var state = ActivityEntry.Text(item, "state");
                checks.Add(new DiagnosisCheck(
                    ActivityEntry.Text(item, "id"),
                    state is Diagnosis.Ok or Diagnosis.Warn or Diagnosis.Fail ? state : Diagnosis.Info,
                    ActivityEntry.Text(item, "code"), args));
            }
        }
        DiagnosisAbout? about = null;
        if (message.TryGetProperty("about", out var facts) && facts.ValueKind == JsonValueKind.Object)
        {
            var kinds = new Dictionary<string, int>();
            if (facts.TryGetProperty("kinds", out var counted) && counted.ValueKind == JsonValueKind.Object)
            {
                foreach (var kind in counted.EnumerateObject())
                {
                    if (kind.Value.ValueKind == JsonValueKind.Number) kinds[kind.Name] = (int)kind.Value.GetDouble();
                }
            }
            about = new DiagnosisAbout(
                ActivityEntry.Text(facts, "engine"), ActivityEntry.Text(facts, "python"),
                ActivityEntry.Text(facts, "windows"), ActivityEntry.Text(facts, "arch"),
                (int)Number(facts, "warnings"), (int)Number(facts, "errors"), (int)Number(facts, "sessions"), kinds);
        }
        return new DiagnosisResult(Flag(message, "busy"), Flag(message, "failed"), checks, about);
    }

    private static double Number(JsonElement parent, string name) =>
        parent.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.Number ? value.GetDouble() : 0;

    /// <summary>Un perfil solo vale si trae un modo conocido para cada permiso que fija.</summary>
    private static PermissionProfile? ReadProfile(string id, JsonElement holder, string name)
    {
        if (id.Length == 0 || !holder.TryGetProperty(name, out var modes) || modes.ValueKind != JsonValueKind.Object) return null;
        var read = new Dictionary<string, string>();
        foreach (var command in PermissionProfiles.Commands)
        {
            if (!modes.TryGetProperty(command, out var mode) || mode.ValueKind != JsonValueKind.String ||
                mode.GetString() is not ("ask" or "allow" or "deny"))
            {
                return null;
            }
            read[command] = mode.GetString()!;
        }
        return new PermissionProfile(id, read);
    }

    private static List<string> TextList(JsonElement message, string name) =>
        message.TryGetProperty(name, out var list) && list.ValueKind == JsonValueKind.Array
            ? list.EnumerateArray().Where(item => item.ValueKind == JsonValueKind.String).Select(item => item.GetString() ?? "").ToList()
            : [];

    /// <summary>Un entero del motor, o el valor de reserva si falta o viene nulo
    /// (los avisos de arranque llevan «id»: null, y TryGetInt32 sobre un nulo
    /// lanza en vez de devolver falso).</summary>
    private static int IntOr(JsonElement message, string name, int fallback) =>
        message.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.Number &&
        value.TryGetInt32(out var number) ? number : fallback;

    private static bool Flag(JsonElement message, string name) =>
        message.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.True;

    private void SetState(LinkState state)
    {
        State = state;
        if (state != LinkState.Connected)
        {
            SetDoing(MascotMood.Resting, "");
        }
        StatusChanged?.Invoke();
    }

    private void AddActivity(ActivityEntry entry)
    {
        Activity.Insert(0, entry);
        while (Activity.Count > MaxActivity)
        {
            Activity.RemoveAt(Activity.Count - 1);
        }
    }

    /// <summary>decision: "allow", "always" o "deny".</summary>
    public void Answer(string id, string decision) => Send(new { answer = id, decision });

    /// <summary>Quita un encargo de Muse al PC. El motor responde con la lista nueva.</summary>
    public void CancelWatch(Watch watch) => Send(new { op = "cancel_watch", id = watch.Id });

    /// <summary>Añade una carpeta a los proyectos. El motor responde con la lista nueva.</summary>
    public void AddProject(string path, string name, string note, string access) =>
        Send(new { op = "project_add", path, name, note, access });

    public void UpdateProject(Project project, string name, string note, string access) =>
        Send(new { op = "project_update", id = project.Id, name, note, access });

    /// <summary>Lo saca de la lista. La carpeta no se toca.</summary>
    public void RemoveProject(Project project) => Send(new { op = "project_remove", id = project.Id });

    /// <summary>Busca los servidores MCP que tienen apuntados otros programas (Claude Desktop, Cursor, VS Code).</summary>
    public void FindMcp() => Send(new { op = "mcp_find" });

    /// <summary>Lee un bloque de configuración pegado. El motor responde con lo que encontró.</summary>
    public void ParseMcp(string text) => Send(new { op = "mcp_parse", text });

    /// <summary>Añade lo marcado de lo último encontrado. Entra apagado.</summary>
    public void AddMcp(IEnumerable<int> picks) => Send(new { op = "mcp_add", picks = picks.ToArray() });

    /// <summary>Añade uno escrito a mano. Las claves van al motor, que las guarda cifradas.</summary>
    public void AddMcp(string name, string command, string args, string url, Dictionary<string, string> keys) =>
        Send(new
        {
            op = "mcp_add",
            server = url.Length > 0
                ? (object)new { name, url, headers = keys }
                : new { name, command, args, env = keys },
        });

    public void RemoveMcp(McpServer server) => Send(new { op = "mcp_remove", id = server.Id });

    /// <summary>Arranca el servidor un momento y enseña sus herramientas, aunque esté apagado.</summary>
    public void TestMcp(McpServer server) => Send(new { op = "mcp_test", id = server.Id });

    public void RequestSessionScreen(string name) => Send(new { op = "session_screen", name });

    /// <summary>El dueño escribe en una sesión de Muse. El motor no lo guarda en ningún registro.</summary>
    public void TypeInSession(string name, string text, bool enter) => Send(new { op = "session_type", name, text, enter });

    /// <summary>Para un comando que sigue en segundo plano, sin pausar a Muse.</summary>
    public void StopJob(string id) => Send(new { op = "job_stop", id });

    public void StopSession(string name) => Send(new { op = "session_stop", name });

    public void ForgetRule(AllowRule rule) =>
        Send(new { op = "forget_rule", rule = new { command = rule.Command, text = rule.Text, cwd = rule.Cwd } });

    /// <summary>mode: "ask", "allow" o "deny". El motor lo guarda y responde con el estado nuevo.</summary>
    public async void SetPermission(string command, string mode)
    {
        if (_stopping || SavingPermission) return;
        _permissionTimedOut = false;
        _failedChange = (command, mode);
        _failedProfile = null;
        var request = _permissionRequest = Guid.NewGuid().ToString("N");
        PermissionsChanged?.Invoke();
        Send(new { op = "set_permission", command, mode, request });
        await Task.Delay(TimeSpan.FromSeconds(10));
        if (_permissionRequest == request)
        {
            _permissionTimedOut = true;
            PermissionsChanged?.Invoke();
        }
    }

    /// <summary>Aplica un perfil: el motor cambia todos sus permisos de una vez y responde con el estado nuevo.</summary>
    public async void SetProfile(string profile)
    {
        if (_stopping || SavingPermission) return;
        _permissionTimedOut = false;
        _failedChange = null;
        _failedProfile = profile;
        var request = _permissionRequest = Guid.NewGuid().ToString("N");
        PermissionsChanged?.Invoke();
        Send(new { op = "set_profile", profile, request });
        await Task.Delay(TimeSpan.FromSeconds(10));
        if (_permissionRequest == request)
        {
            _permissionTimedOut = true;
            PermissionsChanged?.Invoke();
        }
    }

    /// <summary>Guarda los permisos de ahora como «Mi perfil».</summary>
    public void SaveMyProfile() => Send(new { op = "save_profile" });

    public void RetryPermission()
    {
        if (_failedProfile is { } profile) SetProfile(profile);
        else if (_failedChange is { } change) SetPermission(change.Command, change.Mode);
    }

    private bool _chatOpen;

    /// <summary>El chat está a la vista y delante, o deja de estarlo: así Muse sabe si se le escribe desde este PC.</summary>
    public void TellChatOpen(bool open)
    {
        if (open == _chatOpen) return;
        _chatOpen = open;
        Send(new { op = "chat_open", open });
    }

    /// <summary>Le dice al motor qué versión hay instalada y si hay una más nueva, para que Muse lo sepa.</summary>
    public void TellVersion() => Send(new
    {
        op = "app_version",
        installed = Updater.CurrentDisplay,
        available = Updater.Available ? Updater.Latest!.Display : null,
    });

    /// <summary>Guarda el token SDK en el motor. No se registra ni vuelve a salir de él.</summary>
    public void SetToken(string token) => Send(new { op = "set_token", token });

    /// <summary>Vuelve a mirar si este PC ya está vinculado (la vinculación se hace fuera de la app).</summary>
    public void RefreshSetup() => Send(new { op = "setup_state" });

    public void RefreshPairing() => Send(new { op = "pairing_state" });

    /// <summary>
    /// Da los pasos que falten para vincular. <paramref name="lend"/> es el sí del dueño a que
    /// Windows se quede sin Bluetooth unos minutos; sin él, el motor se para justo antes.
    /// </summary>
    public void StartPairing(bool lend, bool force) => Send(new { op = "pairing_start", lend, force });

    public void CancelPairing() => Send(new { op = "pairing_cancel" });

    /// <summary>La respuesta del dueño a «¿es tu móvil?»: sin su sí, el token no va al móvil.</summary>
    public void ConfirmPhone(bool yes, string code) => Send(new { op = "pairing_confirm_phone", yes, code });

    /// <summary>Devuelve a Windows el Bluetooth que se quedó prestado al Linux.</summary>
    public void ReturnBluetooth() => Send(new { op = "pairing_return" });

    /// <summary>Deja de compartir el Bluetooth por USB/IP. Windows pide administrador.</summary>
    public void StopSharingBluetooth() => Send(new { op = "pairing_unshare" });

    /// <summary>Borra el Linux propio de la vinculación. Se vuelve a descargar si hace falta.</summary>
    public void RemovePairingLinux() => Send(new { op = "pairing_remove_linux" });

    /// <summary>Olvida la vinculación de este PC. El dispositivo sigue en la lista de la app de Muse.</summary>
    public void Unpair() => Send(new { op = "unpair" });

    /// <summary>Reinicia el motor para volver a conectar ahora.</summary>
    public void Restart()
    {
        if (_stopping) return;
        if (Pairing.Busy || Pairing.Bluetooth is "lent" or "unknown")
        {
            _restartPending = true;
            return;
        }
        _restartPending = false;
        ApprovalsInvalidated?.Invoke();
        var process = _process;
        if (process is null)
        {
            if (State == LinkState.EngineMissing)
            {
                StartProcess();
            }
            return;
        }
        _restartSeconds = 1;
        try
        {
            process.Kill(entireProcessTree: true);
        }
        catch (Exception error) when (error is InvalidOperationException or System.ComponentModel.Win32Exception)
        {
        }
    }

    /// <summary>Manda una orden al motor. False si no salió (no hay motor, o su entrada está rota).</summary>
    private bool Send(object message)
    {
        if (Wire is { } wire) return wire(JsonSerializer.Serialize(message));
        var process = _process;
        if (_stopping || process is null) return false;
        try
        {
            lock (_writeLock)
            {
                process.StandardInput.WriteLine(JsonSerializer.Serialize(message));
                process.StandardInput.Flush();
            }
            return true;
        }
        catch (Exception error) when (error is IOException or InvalidOperationException or ObjectDisposedException)
        {
            return false;
        }
    }

    public async Task StopAsync()
    {
        _stopping = true;
        ApprovalsInvalidated?.Invoke();
        var process = _process;
        if (process is null) return;
        try
        {
            await Task.Run(() =>
            {
                lock (_writeLock)
                {
                    process.StandardInput.WriteLine("{\"op\":\"stop\"}");
                    process.StandardInput.Close();
                }
            });
        }
        catch (Exception error) when (error is IOException or InvalidOperationException)
        {
            Paths.LogAppError(error);
        }
        try
        {
            var exit = process.WaitForExitAsync();
            // No interrumpir la devolución del adaptador. El asistente tiene límites por operación.
            var grace = Pairing.Busy || Pairing.Bluetooth == "lent" ? 165 : 10;
            if (await Task.WhenAny(exit, Task.Delay(TimeSpan.FromSeconds(grace))) != exit &&
                !File.Exists(Path.Combine(Paths.Data, "bluetooth-lent.json")))
            {
                process.Kill(entireProcessTree: true);
            }
            await exit;
        }
        catch (Exception error) when (error is InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            Paths.LogAppError(error);
        }
        finally
        {
            process.Dispose();
        }
    }
}

/// <summary>Actividad se enseña por páginas: las cuentas de qué entra en cada una.</summary>
public static class Paging
{
    public const int Size = 50;

    public static int Pages(int count) => Math.Max(1, (count + Size - 1) / Size);

    public static int Clamp(int page, int count) => Math.Clamp(page, 0, Pages(count) - 1);

    /// <summary>El primero y el último de la página, contando desde 1; (0, 0) si no hay nada.</summary>
    public static (int First, int Last) Range(int page, int count)
    {
        if (count <= 0)
        {
            return (0, 0);
        }
        page = Clamp(page, count);
        return (page * Size + 1, Math.Min(count, (page + 1) * Size));
    }
}

internal static class ActivityHistory
{
    // El primer arranque tras actualizar puede encontrarse con un registro antiguo enorme.
    public static List<ActivityEntry> Read(string path, int limit)
    {
        List<ActivityEntry> entries = [];
        for (var part = 0; part <= 3 && entries.Count < limit; part++)
        {
            try
            {
                var name = part == 0 ? path : $"{path}.{part}";
                if (!File.Exists(name) || File.GetLastWriteTimeUtc(name) < DateTime.UtcNow.AddDays(-30)) continue;
                using var stream = new FileStream(name, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
                var start = Math.Max(0, stream.Length - 4 * 1024 * 1024);
                stream.Seek(start, SeekOrigin.Begin);
                using var reader = new StreamReader(stream, Encoding.UTF8);
                if (start > 0) reader.ReadLine();
                var lines = new Queue<string>();
                while (reader.ReadLine() is { } line)
                {
                    lines.Enqueue(line);
                    if (lines.Count > limit - entries.Count) lines.Dequeue();
                }
                foreach (var line in lines.Reverse())
                {
                    try
                    {
                        using var document = JsonDocument.Parse(line);
                        if (document.RootElement.ValueKind == JsonValueKind.Object &&
                            ActivityEntry.Parse(document.RootElement) is { } entry) entries.Add(entry);
                    }
                    catch (Exception error) when (error is JsonException or InvalidOperationException) { }
                }
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
                Paths.LogAppError(error);
            }
        }
        return entries;
    }
}
