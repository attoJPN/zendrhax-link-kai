using System.Text.Json;
using System.Text.Json.Nodes;

namespace MuseWindows;

/// <summary>Uno de los Muse de este PC. El de siempre lleva el id vacío.</summary>
public sealed record MuseAccount(string Id, string Name);

/// <summary>Qué Muse hay en este PC y cuál se usa.</summary>
public sealed record MuseBook(string Current, string MainName, IReadOnlyList<MuseAccount> Others)
{
    public static MuseBook Empty { get; } = new("", "", []);

    /// <summary>Todos, con el de siempre delante.</summary>
    public IReadOnlyList<MuseAccount> All(string mainDefault) =>
        [new MuseAccount("", MainName.Length > 0 ? MainName : mainDefault), .. Others];

    public bool Holds(string id) => id.Length == 0 || Others.Any(account => account.Id == id);
}

/// <summary>
/// Varios Muse en un mismo PC, de uno en uno. Cada Muse tiene lo que es suyo y de nadie más: su vinculación
/// (carpeta <c>state</c>) y el inicio de sesión del chat (carpeta <c>WebView2</c>). Lo demás (permisos, proyectos,
/// rutinas, Actividad) es de este PC y vale para todos. Cambiar de uno a otro reinicia la app, y solo lo hace el
/// dueño desde Ajustes: el motor no sabe que hay más de uno y Muse no tiene orden para cambiarlo.
/// </summary>
public static class MuseAccounts
{
    public const string FileName = "muse-accounts.json";
    public const int Most = 6, LongestName = 30;

    /// <summary>Seis letras o cifras: lo único que llega a formar parte del nombre de una carpeta.</summary>
    public static bool ValidId(string? id) =>
        id is { Length: 6 } && id.All(letter => letter is >= 'a' and <= 'z' or >= '0' and <= '9');

    /// <summary>El nombre que escribió el dueño, limpio; nada si no queda nombre.</summary>
    public static string CleanName(string? name)
    {
        var clean = new string((name ?? "").Where(letter => !char.IsControl(letter)).ToArray()).Trim();
        return clean.Length > LongestName ? clean[..LongestName].Trim() : clean;
    }

    public static string StateFolder(string data, string id) => Path.Combine(data, id.Length == 0 ? "state" : "state-" + id);

    public static string WebFolder(string data, string id) => Path.Combine(data, id.Length == 0 ? "WebView2" : "WebView2-" + id);

    /// <summary>Lo guardado, o un PC con un solo Muse si no hay nada o no se entiende. Nunca lanza.</summary>
    public static MuseBook Parse(string? json)
    {
        try
        {
            if (string.IsNullOrWhiteSpace(json) || JsonNode.Parse(json) is not JsonObject saved)
            {
                return MuseBook.Empty;
            }
            var others = new List<MuseAccount>();
            foreach (var item in saved["others"] as JsonArray ?? [])
            {
                if (item is JsonObject one && Text(one["id"]) is { } id && ValidId(id) && others.All(other => other.Id != id)
                    && CleanName(Text(one["name"])) is { Length: > 0 } name && others.Count < Most)
                {
                    others.Add(new MuseAccount(id, name));
                }
            }
            var current = Text(saved["current"]) ?? "";
            // Uno que no está en la lista no se usa: se vuelve al de siempre, nunca a una carpeta cualquiera.
            return new MuseBook(others.Any(other => other.Id == current) ? current : "", CleanName(Text(saved["main"])), others);
        }
        catch (Exception error) when (error is JsonException or InvalidOperationException or FormatException)
        {
            return MuseBook.Empty;
        }
    }

    private static string? Text(JsonNode? node) =>
        node is JsonValue value && value.TryGetValue<string>(out var text) ? text : null;

    public static string Write(MuseBook book) => new JsonObject
    {
        ["current"] = book.Current,
        ["main"] = book.MainName,
        ["others"] = new JsonArray(book.Others.Select(account => (JsonNode)new JsonObject { ["id"] = account.Id, ["name"] = account.Name }).ToArray()),
    }.ToJsonString(new JsonSerializerOptions { WriteIndented = true });

    public static string NewId(MuseBook book, Random? random = null)
    {
        const string letters = "abcdefghijklmnopqrstuvwxyz0123456789";
        random ??= Random.Shared;
        while (true)
        {
            var id = new string(Enumerable.Range(0, 6).Select(_ => letters[random.Next(letters.Length)]).ToArray());
            if (!book.Holds(id))
            {
                return id;
            }
        }
    }

    /// <summary>Otro Muse en la lista; el mismo cuaderno si el nombre no vale, ya está o no caben más.</summary>
    public static MuseBook Add(MuseBook book, string? name, string id)
    {
        var clean = CleanName(name);
        return clean.Length == 0 || !ValidId(id) || book.Holds(id) || book.Others.Count >= Most || Named(book, clean, id)
            ? book
            : book with { Others = [.. book.Others, new MuseAccount(id, clean)] };
    }

    public static MuseBook Rename(MuseBook book, string id, string? name)
    {
        var clean = CleanName(name);
        if (clean.Length == 0 || !book.Holds(id) || Named(book, clean, id))
        {
            return book;
        }
        return id.Length == 0
            ? book with { MainName = clean }
            : book with { Others = [.. book.Others.Select(account => account.Id == id ? account with { Name = clean } : account)] };
    }

    /// <summary>Quita uno de la lista. El de siempre y el que se está usando no se quitan.</summary>
    public static MuseBook Remove(MuseBook book, string id) =>
        id.Length == 0 || id == book.Current || !book.Holds(id) ? book : book with { Others = [.. book.Others.Where(account => account.Id != id)] };

    public static MuseBook Switch(MuseBook book, string id) => book.Holds(id) ? book with { Current = id } : book;

    private static bool Named(MuseBook book, string name, string except) =>
        book.Others.Any(account => account.Id != except && string.Equals(account.Name, name, StringComparison.CurrentCultureIgnoreCase))
        || (except.Length > 0 && book.MainName.Length > 0 && string.Equals(book.MainName, name, StringComparison.CurrentCultureIgnoreCase));

    public static MuseBook Load(string data)
    {
        try
        {
            var file = Path.Combine(data, FileName);
            return File.Exists(file) ? Parse(File.ReadAllText(file)) : MuseBook.Empty;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return MuseBook.Empty;       // sin poder leerlo: el Muse de siempre
        }
    }

    /// <summary>Guarda el cuaderno entero o no cambia nada (se escribe aparte y se pone en su sitio de una vez).</summary>
    public static bool Save(string data, MuseBook book)
    {
        var file = Path.Combine(data, FileName);
        var partial = file + ".new";
        try
        {
            Directory.CreateDirectory(data);
            File.WriteAllText(partial, Write(book));
            File.Move(partial, file, overwrite: true);
            return true;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            try { File.Delete(partial); } catch (Exception again) when (again is IOException or UnauthorizedAccessException) { }
            return false;
        }
    }

    /// <summary>Borra de este PC lo que era de ese Muse: su vinculación y su inicio de sesión. El de siempre no se toca.</summary>
    public static bool Forget(string data, string id)
    {
        if (!ValidId(id))
        {
            return false;
        }
        var gone = true;
        foreach (var folder in new[] { StateFolder(data, id), WebFolder(data, id) })
        {
            try
            {
                if (Directory.Exists(folder))
                {
                    Directory.Delete(folder, recursive: true);
                }
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
                gone = false;
            }
        }
        return gone;
    }
}
