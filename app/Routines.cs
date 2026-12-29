using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace MuseWindows;

/// <summary>Un encargo guardado: un nombre, lo que se le escribe a Muse y, si el dueño quiere, a qué hora cada día.</summary>
/// <param name="State">Cómo quedó el último envío (el de <paramref name="LastRun"/>): «pending» se mandó y no se
/// sabe si llegó, «sent» llegó, «failed» no llegó. Vacío en las de antes.</param>
public sealed record Routine(string Id, string Name, string Text, string At = "", string LastRun = "", string State = "")
{
    public const string Pending = "pending", Sent = "sent", Failed = "failed";

    public bool Timed => At.Length > 0;

    /// <summary>Los pasos que el PC ejecuta seguidos cuando Muse la lanza por su nombre (<see cref="RoutineSteps"/>),
    /// escritos tal como se guardan; vacío en las que solo son un texto.</summary>
    public string Steps { get; init; } = "";

    /// <summary>El dueño deja que el PC la lance solo cuando salte un aviso de Muse (muse-watch con -Routine),
    /// sin nadie delante de la conversación. Solo él lo marca, en la página Rutinas; solo cuenta si tiene pasos.</summary>
    public bool Alone { get; init; }

    /// <summary>Si de verdad puede lanzarse sola: marcada y con pasos.</summary>
    public bool RunsAlone => Alone && Steps.Length > 0;

    /// <summary>No es como el dueño la guardó desde la app: apareció o cambió por fuera. No se manda hasta que
    /// él la revise. No se guarda en el archivo: se deduce del sello al leer.</summary>
    public bool Strange { get; init; }
}

/// <summary>
/// Las rutinas del dueño: encargos que le escribió a Muse y quiere repetir con un clic o a una hora. Es el dueño
/// quien las crea y las lanza; la app solo manda su texto al chat, como si lo escribiera él. Se guardan en la
/// carpeta de la app, que Muse no puede tocar: así no puede dejarse encargos a sí mismo.
/// </summary>
public static class Routines
{
    public const int Most = 30, MostName = 60, MostText = 4000;
    /// <summary>Cuánto después de su hora se manda todavía una rutina: si la app estaba cerrada más tiempo, se salta.</summary>
    public static readonly TimeSpan Late = TimeSpan.FromMinutes(10);

    /// <summary>Quien la manda de verdad (lo pone la app al arrancar): la rutina, y si el dueño la mandó a mano.
    /// Devuelve el número del envío, con el que el motor dirá después si llegó; null si no hay conexión.</summary>
    public static Func<Routine, bool, int?>? Runner { get; set; }

    public static event Action? Changed;

    /// <summary>Algo cambió por fuera de la app: quien las enseñe, que las lea otra vez.</summary>
    public static void Refresh() => Changed?.Invoke();

    public static string File => Path.Combine(Paths.Data, "routines.json");

    /// <summary>De dónde se leen y dónde se guardan: el archivo. Las comprobaciones ponen otro sitio.</summary>
    public static Func<string?> Reader { get; set; } = ReadFile;
    public static Func<string, bool> Writer { get; set; } = WriteFile;

    // El sello: la huella de cada rutina tal como el dueño la guardó desde la app, en un archivo aparte que solo
    // esta cuenta de Windows puede abrir. Lo pone la app al arrancar (RoutineSeal); sin él no se comprueba nada.
    /// <summary>Si hay sello que comprobar.</summary>
    public static bool Sealing { get; set; }
    /// <summary>El sello guardado: null si no lo hay, vacío si está pero no se deja leer.</summary>
    public static Func<string?> SealReader { get; set; } = () => null;
    public static Func<string, bool> SealWriter { get; set; } = _ => true;
    /// <summary>Si en este PC ya se guardó un sello alguna vez: que falte entonces no es «la primera vez».</summary>
    public static Func<bool> SealedBefore { get; set; } = () => false;

    // Lo ya mandado desde que arrancó la app (rutina y día), y los envíos que esperan la respuesta del motor. Lo
    // primero es lo que impide mandar dos veces lo mismo aunque el disco no deje apuntarlo.
    private static readonly HashSet<string> Queued = [];
    private static readonly Dictionary<int, (string Id, string Day)> Waiting = [];
    // El último envío de cada rutina: la respuesta de uno anterior, si llega tarde, ya no cambia cómo quedó.
    private static readonly Dictionary<string, int> Latest = [];

    /// <summary>Hay que sellar y todavía no se pudo guardar el primer sello: no se sabe cuáles son las del dueño,
    /// así que ninguna sale sola hasta que se pueda (se ven y se pueden mandar a mano).</summary>
    public static bool Unsealed => Sealing && SealReader() is null && !SealedBefore();

    /// <summary>La hora «HH:mm» bien escrita, o null si no es una hora.</summary>
    public static string? Hour(string? written) =>
        TimeOnly.TryParseExact((written ?? "").Trim(), ["H:mm", "HH:mm"], CultureInfo.InvariantCulture, DateTimeStyles.None, out var time)
            ? time.ToString("HH:mm", CultureInfo.InvariantCulture) : null;

    /// <summary>Por qué no vale lo que el dueño escribió, o null si vale.</summary>
    public static string? Problem(string name, string text, string at) =>
        name.Trim().Length == 0 ? "name" : text.Trim().Length == 0 ? "text"
        : name.Trim().Length > MostName || text.Length > MostText ? "long"
        : at.Trim().Length > 0 && Hour(at) is null ? "hour" : null;

    /// <summary>Las que toca mandar ahora: tienen hora, ya llegó (hace poco) y hoy aún no se mandaron.</summary>
    public static List<Routine> Due(IEnumerable<Routine> all, DateTime now)
    {
        if (Unsealed) return [];
        var today = now.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
        return [.. all.Where(routine => routine.Timed && !routine.Strange && routine.LastRun != today && Hour(routine.At) is { } at
            && TimeOnly.ParseExact(at, "HH:mm", CultureInfo.InvariantCulture) is var time
            && now.TimeOfDay >= time.ToTimeSpan() && now.TimeOfDay - time.ToTimeSpan() < Late)];
    }

    // Las que les tocó salir con Muse en pausa (rutina y día). Salen al quitar la pausa, si sigue siendo ese día
    // y la app no se cerró entre medias; no se guardan en disco.
    // Se retiene LA VERSIÓN a la que le tocó (su huella: nombre, hora y texto): si el dueño la cambia durante la
    // pausa, lo retenido ya no vale y la nueva espera a su propia hora.
    private static readonly Dictionary<string, (string Day, string Print)> Held = [];

    /// <summary>A estas les tocaba ahora y Muse está en pausa: se retienen.</summary>
    public static void Hold(IEnumerable<Routine> due, DateTime now)
    {
        foreach (var routine in due)
        {
            Held[routine.Id] = (now.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture), Print(routine));
        }
    }

    /// <summary>Las retenidas por la pausa que toca mandar ya: son de hoy, son la misma versión a la que le tocó,
    /// siguen siendo del dueño y hoy no se mandaron. Una que no salga (sin conexión) sigue retenida hasta que
    /// salga o acabe el día. La que cambió, se quitó o es de otro día deja de estar retenida.</summary>
    public static List<Routine> Freed(IEnumerable<Routine> all, DateTime now)
    {
        var today = now.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
        var list = all.ToList();
        foreach (var (id, held) in Held.ToList())
        {
            if (held.Day != today || list.FirstOrDefault(routine => routine.Id == id) is not { } found || Print(found) != held.Print)
            {
                Held.Remove(id);
            }
        }
        return Unsealed ? [] : [.. list.Where(routine => Held.ContainsKey(routine.Id) && routine.Timed && !routine.Strange && routine.LastRun != today)];
    }

    /// <summary>Lo guardado, sin lo que no se entienda.</summary>
    public static List<Routine> Parse(string json)
    {
        var found = new List<Routine>();
        try
        {
            using var saved = JsonDocument.Parse(json);
            if (saved.RootElement.ValueKind != JsonValueKind.Array) return found;
            foreach (var one in saved.RootElement.EnumerateArray())
            {
                string Read(string name) => one.ValueKind == JsonValueKind.Object && one.TryGetProperty(name, out var value)
                    && value.ValueKind == JsonValueKind.String ? value.GetString() ?? "" : "";
                var (id, name, text, at) = (Read("id"), Read("name"), Read("text"), Read("at"));
                if (id.Length > 0 && Problem(name, text, at) is null && found.Count < Most && found.All(other => other.Id != id))
                {
                    var state = Read("state");
                    // Unos pasos que no valgan no se quedan: y como el sello los llevaba, la rutina sale como extraña.
                    var steps = one.TryGetProperty("steps", out var listed) && listed.ValueKind == JsonValueKind.Array
                        ? RoutineSteps.Canon(listed.GetRawText()) ?? "" : "";
                    // Solo un «true» de verdad, y solo con pasos: sin ellos no hay nada que lanzar.
                    var alone = steps.Length > 0 && one.TryGetProperty("alone", out var marked) && marked.ValueKind == JsonValueKind.True;
                    found.Add(new Routine(id, name.Trim(), text, Hour(at) ?? "", Read("last_run"),
                        state is Routine.Pending or Routine.Sent or Routine.Failed ? state : "") { Steps = steps, Alone = alone });
                }
            }
        }
        catch (JsonException)
        {
        }
        return found;
    }

    public static string Write(IEnumerable<Routine> all) => JsonSerializer.Serialize(all.Select(routine =>
    {
        var one = new Dictionary<string, object>
        {
            ["id"] = routine.Id, ["name"] = routine.Name, ["text"] = routine.Text, ["at"] = routine.At,
            ["last_run"] = routine.LastRun, ["state"] = routine.State,
        };
        if (RoutineSteps.Canon(routine.Steps) is { } steps)
        {
            using var read = JsonDocument.Parse(steps);
            one["steps"] = read.RootElement.Clone();
            if (routine.Alone) one["alone"] = true;
        }
        return one;
    }));

    private static string? ReadFile() => ReadWhole(File);

    private static bool WriteFile(string json) => WriteWhole(File, json);

    /// <summary>Una lista entera: se entiende y es una lista (aunque esté vacía). Media lista no lo es.</summary>
    internal static bool Whole(string? json)
    {
        try
        {
            using var saved = JsonDocument.Parse(json ?? "");
            return saved.RootElement.ValueKind == JsonValueKind.Array;
        }
        catch (JsonException)
        {
            return false;
        }
    }

    private static string? Text(string path)
    {
        try
        {
            return System.IO.File.ReadAllText(path);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return null;
        }
    }

    /// <summary>Lo guardado. Si el archivo está pero no es una lista entera (se cortó, o lo estropeó otro), vale la
    /// copia de la vez anterior; un archivo que no se deja leer NO se cambia por la copia, que puede ser más vieja.</summary>
    internal static string? ReadWhole(string file)
    {
        var saved = Text(file);
        if (saved is null || Whole(saved)) return saved;
        return Text(file + ".bak") is { } kept && Whole(kept) ? kept : saved;
    }

    /// <summary>
    /// Guarda sin dejar nunca media lista: se escribe aparte, se comprueba que quedó entera y solo entonces ocupa
    /// el sitio del archivo, de una vez. La versión anterior queda de copia (<c>.bak</c>), salvo que estuviera rota.
    /// Si algo falla, el archivo sigue como estaba.
    /// </summary>
    /// <param name="failed">Quién anota el fallo; si no se dice, el registro de la app.</param>
    internal static bool WriteWhole(string file, string json, Action<Exception>? failed = null)
    {
        var partial = file + ".tmp";
        try
        {
            System.IO.File.WriteAllText(partial, json);
            if (System.IO.File.ReadAllText(partial) != json)
            {
                throw new IOException("the routines file was not written whole");
            }
            if (System.IO.File.Exists(file) && Whole(Text(file)))
            {
                try
                {
                    System.IO.File.Replace(partial, file, file + ".bak", ignoreMetadataErrors: true);
                    return true;
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException or PlatformNotSupportedException)
                {
                    // Sin copia (otro programa la tiene cogida, un disco que no lo admite): al menos, de una vez.
                }
            }
            System.IO.File.Move(partial, file, overwrite: true);
            return true;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            (failed ?? Paths.LogAppError)(error);
            try
            {
                if (System.IO.File.Exists(partial)) System.IO.File.Delete(partial);
            }
            catch (Exception again) when (again is IOException or UnauthorizedAccessException)
            {
            }
            return false;
        }
    }

    /// <summary>La huella de lo que decide qué se manda y cuándo, y de los pasos que el PC ejecutaría. Cuándo se
    /// mandó la última vez no entra. La de una rutina sin pasos es la de siempre: las de antes siguen selladas.</summary>
    public static string Print(Routine routine)
    {
        var plain = Convert.ToHexString(SHA256.HashData(
            Encoding.UTF8.GetBytes(string.Join("\n", routine.Id, routine.Name, routine.At, routine.Text))));
        if (routine.Steps.Length == 0) return plain;
        // Que pueda lanzarse sola entra en la huella: marcarla por fuera la deja como extraña, y no se ofrece.
        return Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(
            (routine.Alone ? "alone\n" : "") + "steps\n" + plain + "\n" + routine.Steps)));
    }

    /// <summary>Las rutinas de pasos que Muse puede ver y lanzar: las del dueño, selladas. Sin el primer sello, ninguna.</summary>
    public static List<Routine> Offered() =>
        Unsealed ? [] : [.. Load().Where(routine => !routine.Strange && routine.Steps.Length > 0)];

    /// <summary>La rutina a la que irían los pasos que Muse propone con ese nombre: la que ya se llama así, si hay una sola.</summary>
    public static Routine? Named(string name) =>
        Load().Where(routine => SameName(routine.Name, name)).ToList() is [var only] ? only : null;

    private static bool SameName(string one, string other) => string.Equals(
        string.Join(' ', one.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries)),
        string.Join(' ', other.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries)), StringComparison.OrdinalIgnoreCase);

    /// <summary>
    /// El dueño aceptó los pasos que Muse propuso: se guardan con ese nombre. Si ya tiene una rutina que se llama
    /// así, los pasos son para ella (su texto y su hora no cambian); si no, es una nueva, con <paramref name="text"/>
    /// como lo que se le escribe a Muse. Devuelve por qué no se guardó, o null si se guardó.
    /// </summary>
    public static string? Keep(string name, string steps, string text)
    {
        name = string.Join(' ', name.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        if (RoutineSteps.Canon(steps) is not { } canon || Problem(name, text, "") is not null) return "invalid";
        var all = Load();
        var same = all.Where(routine => SameName(routine.Name, name)).ToList();
        if (same.Count > 1 || same.Any(routine => routine.Strange)) return "invalid";    // no se sabe cuál, o no es del dueño
        if (same.Count == 1)
        {
            // Unos pasos nuevos no heredan el «puede lanzarse sola»: el dueño lo marcó para los de antes.
            all[all.IndexOf(same[0])] = same[0] with { Steps = canon, Alone = false };
        }
        else if (all.Count >= Most)
        {
            return "full";
        }
        else
        {
            all.Add(new Routine(Guid.NewGuid().ToString("N"), name, text) { Steps = canon });
        }
        return Save(all) ? null : "disk";
    }

    private static Dictionary<string, string> Prints(string seal)
    {
        try
        {
            return JsonSerializer.Deserialize<Dictionary<string, string>>(seal) ?? [];
        }
        catch (JsonException)
        {
            return [];
        }
    }

    private static bool Seal(IEnumerable<Routine> all) => SealWriter(JsonSerializer.Serialize(
        all.Where(routine => !routine.Strange).ToDictionary(routine => routine.Id, Print)));

    /// <summary>Un sello que da por buenas las de antes Y las que se van a guardar: el paso intermedio de
    /// <see cref="Save"/>. Una rutina puede llevar así dos huellas, separadas por «|».</summary>
    private static bool SealBoth(Dictionary<string, string> before, IEnumerable<Routine> all)
    {
        var both = new Dictionary<string, string>(before);
        // Lo que hay ahora mismo en el archivo: su huella no se suelta hasta que el cambio esté hecho. Repetir un
        // guardado que falló no puede dejar sin huella a la versión que sigue en disco.
        Dictionary<string, string>? there = null;
        if (Reader() is { } disk)
        {
            there = [];
            foreach (var routine in Parse(disk))
            {
                there.TryAdd(routine.Id, Print(routine));
            }
        }
        foreach (var routine in all.Where(routine => !routine.Strange))
        {
            var print = Print(routine);
            // De las huellas que el sello ya tenía se quedan las de lo que hay en disco (todas, si no se pudo
            // leer), y se añade la nueva: así tampoco se acumulan las de intentos que no llegaron a guardarse.
            var kept = both.TryGetValue(routine.Id, out var old)
                ? old.Split('|').Where(one => one != print && (there is null || !there.TryGetValue(routine.Id, out var now) || one == now))
                : [];
            both[routine.Id] = string.Join("|", kept.Append(print));
        }
        return SealWriter(JsonSerializer.Serialize(both));
    }

    /// <summary>Al arrancar la app: la primera vez con sello, lo que hay se da por bueno y se sella, también si
    /// no hay ninguna. Desde entonces, una rutina que el sello no conozca es extraña.</summary>
    public static void Begin()
    {
        if (Sealing && SealReader() is null && !SealedBefore()) Seal(Parse(Reader() ?? ""));
    }

    /// <summary>Lo guardado. Con sello, la que no coincide con lo que el dueño guardó sale como extraña.</summary>
    public static List<Routine> Load()
    {
        var all = Parse(Reader() ?? "");
        if (!Sealing) return all;
        var seal = SealReader();
        if (seal is null && !SealedBefore()) return all;        // aún no hubo sello (lo pone Begin)
        var known = Prints(seal ?? "");
        return [.. all.Select(routine => known.TryGetValue(routine.Id, out var print) && print.Split('|').Contains(Print(routine))
            ? routine : routine with { Strange = true })];
    }

    /// <summary>Guarda la lista y sella las que el dueño conoce. False si el disco no dejó, y entonces lo que
    /// había sigue como estaba.</summary>
    /// <remarks>
    /// Son dos archivos, y cualquiera de las dos escrituras puede fallar o cortarse. Por eso va en tres pasos:
    /// un sello que vale para lo de antes y para lo nuevo, luego la lista, y al final el sello solo con lo nuevo.
    /// Se corte donde se corte, lo que queda en el archivo es una versión del dueño que el sello reconoce: nunca
    /// se pierde la rutina anterior ni queda una suya marcada como extraña.
    /// </remarks>
    public static bool Save(IEnumerable<Routine> all)
    {
        var list = all.ToList();
        bool saved;
        if (!Sealing)
        {
            saved = Writer(Write(list));
        }
        else
        {
            saved = SealBoth(Prints(SealReader() ?? ""), list) && Writer(Write(list));
            if (saved) Seal(list);      // si este último falla, el sello sigue valiendo también para la de antes
        }
        Changed?.Invoke();
        return saved;
    }

    /// <summary>El dueño la ha leído y la da por suya.</summary>
    public static bool Accept(string id)
    {
        var all = Load();
        var at = all.FindIndex(routine => routine.Id == id);
        if (at < 0) return false;
        all[at] = all[at] with { Strange = false };
        return Save(all);
    }

    /// <summary>Manda una ahora. Si tiene hora, hoy ya cuenta como mandada.</summary>
    /// <remarks>
    /// Primero se apunta («pendiente», con el día) y después se manda: si la app se corta en medio, se sabe que
    /// salió. Sola, a su hora, no sale si no se pudo apuntar, y nunca dos veces el mismo día mientras la app siga
    /// abierta. Que llegó lo dice el motor después (<see cref="Confirm"/>).
    /// </remarks>
    /// <param name="byHand">El dueño pulsó «Mandar ahora»; si no, salió sola a su hora y puede no estar delante.</param>
    public static bool Run(string id, DateTime now, bool byHand)
    {
        var all = Load();
        var at = all.FindIndex(routine => routine.Id == id);
        if (at < 0 || Runner is null || all[at].Strange) return false;    // la que cambió por fuera no sale, ni a mano
        if (!byHand && Unsealed) return false;      // sin el primer sello ninguna sale sola
        var today = now.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
        var key = id + "|" + today;
        if (!byHand && Queued.Contains(key)) return false;
        var before = all[at];
        all[at] = before with { LastRun = today, State = Routine.Pending };
        var noted = Writer(Write(all));
        if (!noted && !byHand) return false;       // sin poder apuntarla volvería a salir cada medio minuto
        if (Runner(before, byHand) is not { } number)
        {
            all[at] = before;                       // no hay conexión: no salió, se deja como estaba
            if (noted) Writer(Write(all));
            return false;
        }
        Queued.Add(key);
        Waiting[number] = (id, today);
        Latest[id] = number;
        Changed?.Invoke();
        return true;
    }

    /// <summary>El motor dice cómo acabó el envío con ese número: llegó al chat de Muse o no.</summary>
    public static void Confirm(int number, bool arrived)
    {
        if (!Waiting.Remove(number, out var sent)) return;     // no era una rutina
        // La respuesta de un envío anterior de la misma rutina: manda el último, que es el que el dueño ve.
        // (El último se recuerda aunque ya haya contestado: la respuesta del anterior puede llegar después.)
        if (Latest.TryGetValue(sent.Id, out var last) && last != number) return;
        var all = Load();
        var at = all.FindIndex(routine => routine.Id == sent.Id);
        if (at < 0 || all[at].LastRun != sent.Day) return;      // la quitaron, o ya se mandó otro día
        all[at] = all[at] with { State = arrived ? Routine.Sent : Routine.Failed };
        Save(all);
    }

    /// <summary>La línea de una rutina en el listado: lo que falla primero y, si no falla nada, cuándo sale y qué hace.</summary>
    public static string Line(Routine routine)
    {
        if (routine.Strange) return Loc.T("Cambió por fuera de la app: ábrela y revísala");
        var parts = new List<string>();
        if (routine.LastRun.Length > 0 && routine.State == Routine.Failed) parts.Add(Loc.T("La última vez no llegó"));
        if (routine.LastRun.Length > 0 && routine.State == Routine.Pending) parts.Add(Loc.T("La última vez, sin confirmar"));
        parts.Add(routine.Timed ? Loc.T("Cada día a las {0}", routine.At) : Loc.T("Solo cuando la mandes tú"));
        var steps = RoutineSteps.Count(routine.Steps);
        if (steps > 0) parts.Add(steps == 1 ? Loc.T("1 paso") : Loc.T("{0} pasos", steps));
        if (routine.RunsAlone) parts.Add(Loc.T("puede lanzarse sola"));
        return string.Join(" · ", parts);
    }

    /// <summary>Solo para las comprobaciones: como una app recién abierta.</summary>
    public static void Forget()
    {
        Queued.Clear();
        Waiting.Clear();
        Latest.Clear();
        Held.Clear();
    }
}
