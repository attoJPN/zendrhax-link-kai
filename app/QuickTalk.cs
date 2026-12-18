using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Text.RegularExpressions;

namespace MuseWindows;

/// <summary>Un mensaje del chat rápido: del dueño o de Muse.</summary>
public sealed class TalkLine(bool mine, string id) : INotifyPropertyChanged
{
    private string _text = "", _note = "", _card = "", _detail = "", _url = "";
    private byte[]? _picture;
    private bool _previewed;
    private IReadOnlyList<string> _options = [];

    public bool Mine { get; } = mine;

    public bool Theirs => !Mine;

    public bool MineText => Mine && _text.Length > 0;

    public bool TheirText => Theirs && _text.Length > 0;

    public string Id { get; } = id;

    public string Text
    {
        get => _text;
        set => Set(ref _text, value, nameof(Text), nameof(MineText), nameof(TheirText), nameof(TheirBubble));
    }

    /// <summary>Una imagen: la que mandó Muse, la que mandó el dueño, o la de la vista previa de un enlace.</summary>
    public byte[]? Picture
    {
        get => _picture;
        set => Set(ref _picture, value, nameof(Picture), nameof(HasPicture));
    }

    public bool HasPicture => _picture is { Length: > 0 };

    /// <summary>Un enlace o un archivo: su título, y debajo de dónde es.</summary>
    public string Card
    {
        get => _card;
        set => Set(ref _card, value, nameof(Card), nameof(HasCard));
    }

    public bool HasCard => _card.Length > 0;

    public string Detail
    {
        get => _detail;
        set => Set(ref _detail, value, nameof(Detail), nameof(HasDetail));
    }

    public bool HasDetail => _detail.Length > 0;

    /// <summary>Adónde lleva la tarjeta; vacío si es un archivo.</summary>
    public string Url
    {
        get => _url;
        set => Set(ref _url, value, nameof(Url), nameof(HasUrl), nameof(CanPreview));
    }

    public bool HasUrl => _url.Length > 0;

    /// <summary>Ya se pidió la vista previa.</summary>
    public bool Previewed
    {
        get => _previewed;
        set => Set(ref _previewed, value, nameof(Previewed), nameof(CanPreview));
    }

    public bool CanPreview => !_previewed && _url.StartsWith("https://", StringComparison.Ordinal);

    /// <summary>Las respuestas que Muse ofrece como botones. Se quitan en cuanto el dueño contesta algo.</summary>
    public IReadOnlyList<string> Options
    {
        get => _options;
        set => Set(ref _options, value, nameof(Options), nameof(HasOptions), nameof(TheirBubble));
    }

    public bool HasOptions => _options.Count > 0;

    /// <summary>El globo de Muse: su texto, los botones, o las dos cosas.</summary>
    public bool TheirBubble => TheirText || HasOptions;

    /// <summary>Lo que se dice debajo, en pequeño: que no llegó, o que hay algo más en el chat completo.</summary>
    public string Note
    {
        get => _note;
        set => Set(ref _note, value, nameof(Note), nameof(HasNote));
    }

    public bool HasNote => _note.Length > 0;

    public event PropertyChangedEventHandler? PropertyChanged;

    private void Set<T>(ref T field, T value, params string[] names)
    {
        if (!EqualityComparer<T>.Default.Equals(field, value))
        {
            field = value;
            foreach (var name in names)
            {
                PropertyChanged?.Invoke(this, new(name));
            }
        }
    }
}

/// <summary>
/// Lo que se dice en el chat rápido desde que se abrió la app. Solo vive en la memoria: la conversación de verdad, entera,
/// está en el chat de Muse.
/// </summary>
public sealed partial class QuickTalk
{
    public const int Most = 30;

    public ObservableCollection<TalkLine> Lines { get; } = [];

    public TalkLine Say(string text, byte[]? picture = null, IReadOnlyList<string>? files = null)
    {
        foreach (var asked in Lines)
        {
            asked.Options = [];
        }
        var line = new TalkLine(true, "") { Text = text, Picture = picture, Card = Names(files ?? []) };
        Add(line);
        return line;
    }

    /// <summary>Lo que el dueño escribió en otro sitio (el chat completo, la web, el móvil): se ve aquí también, una vez.</summary>
    public TalkLine? Wrote(string id, string text)
    {
        if (text.Trim().Length == 0 || Lines.Any(line => line.Mine && line.Id == id))
        {
            return null;
        }
        foreach (var asked in Lines)
        {
            asked.Options = [];
        }
        var line = new TalkLine(true, id) { Text = text.Trim() };
        Add(line);
        return line;
    }

    /// <summary>Los nombres de unos archivos, sin su carpeta.</summary>
    public static string Names(IReadOnlyList<string> files) =>
        string.Join(", ", files.Select(file => Path.GetFileName(file.TrimEnd('\\')) is { Length: > 0 } name ? name : file));

    /// <summary>Lo que se manda: lo escrito y, debajo, dónde están los archivos. Viaja la ruta, no el archivo: Muse lo lee
    /// en el PC si tiene permiso.</summary>
    public static string WithFiles(string text, IReadOnlyList<string> files) => files.Count == 0 ? text
        : (text + "\n\n" + string.Join("\n", files.Select(file => Loc.T("Archivo en este PC: {0}", file)))).Trim();

    /// <summary>Muse enseña una imagen, un archivo o un enlace. La imagen llega después que su aviso.</summary>
    public TalkLine Show(string id, string kind, string name, string url, byte[]? picture)
    {
        var line = Lines.LastOrDefault(line => line.Theirs && line.Id == id);
        var isNew = line is null;
        line ??= new TalkLine(false, id);
        line.Note = "";
        if (kind == "link" && Uri.TryCreate(url, UriKind.Absolute, out var target))
        {
            (line.Card, line.Detail, line.Url) = (target.Host,
                target.AbsolutePath.Length > 1 ? Uri.UnescapeDataString(target.AbsolutePath) : "", url);
        }
        else if (kind == "image")
        {
            line.Picture = picture ?? line.Picture;
            line.Card = line.HasPicture ? "" : name.Length > 0 ? name : Loc.T("Imagen");
            line.Detail = line.HasPicture ? "" : Loc.T("Trayendo la imagen…");
        }
        else if (kind == "file")
        {
            (line.Card, line.Detail) = (name.Length > 0 ? name : Loc.T("Archivo"), Loc.T("Ábrelo en el chat completo."));
        }
        else
        {
            line.Note = Loc.T("Ha contestado con algo que aquí no se ve. Ábrelo en el chat completo.");
        }
        if (isNew)
        {
            Add(line);
        }
        return line;
    }

    /// <summary>Muse va escribiendo: el mismo mensaje crece en su sitio.</summary>
    public TalkLine Hear(string id, string text)
    {
        var line = Lines.LastOrDefault(line => line.Theirs && line.Id == id);
        if (line is null)
        {
            line = new TalkLine(false, id);
            Add(line);
        }
        line.Text = Plain(text);
        return line;
    }

    public void Clear() => Lines.Clear();

    private void Add(TalkLine line)
    {
        Lines.Add(line);
        while (Lines.Count > Most)
        {
            Lines.RemoveAt(0);
        }
    }

    /// <summary>Muse escribe con marcas de formato, que aquí se verían como asteriscos: queda el texto, y los enlaces con su dirección.</summary>
    public static string Plain(string text)
    {
        text = Links().Replace(text, found => found.Groups[1].Value == found.Groups[2].Value
            ? found.Groups[2].Value : $"{found.Groups[1].Value} ({found.Groups[2].Value})");
        text = Titles().Replace(text, "");
        text = Bullets().Replace(text, "$1• ");
        text = Bold().Replace(text, "$1");
        return Code().Replace(text, "$1").Trim();
    }

    [GeneratedRegex(@"\[([^\[\]\n]+)\]\((https?://[^\s()]+)\)")]
    private static partial Regex Links();

    [GeneratedRegex(@"^#{1,6}[ \t]+", RegexOptions.Multiline)]
    private static partial Regex Titles();

    [GeneratedRegex(@"^([ \t]*)[*-][ \t]+", RegexOptions.Multiline)]
    private static partial Regex Bullets();

    [GeneratedRegex(@"\*\*(\S(?:[^\n]*?\S)?)\*\*")]
    private static partial Regex Bold();

    [GeneratedRegex(@"`([^`\n]+)`")]
    private static partial Regex Code();
}
