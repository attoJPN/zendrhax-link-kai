using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Text.RegularExpressions;

namespace MuseWindows;

/// <summary>Un mensaje del chat rápido: del dueño o de Muse.</summary>
public sealed class TalkLine(bool mine, string id) : INotifyPropertyChanged
{
    private string _text = "", _note = "";

    public bool Mine { get; } = mine;

    public bool Theirs => !Mine;

    public string Id { get; } = id;

    public string Text
    {
        get => _text;
        set => Set(ref _text, value, nameof(Text));
    }

    /// <summary>Lo que se dice debajo, en pequeño: que no llegó, o que hay algo más en el chat completo.</summary>
    public string Note
    {
        get => _note;
        set
        {
            Set(ref _note, value, nameof(Note));
            PropertyChanged?.Invoke(this, new(nameof(HasNote)));
        }
    }

    public bool HasNote => _note.Length > 0;

    public event PropertyChangedEventHandler? PropertyChanged;

    private void Set(ref string field, string value, string name)
    {
        if (field != value)
        {
            field = value;
            PropertyChanged?.Invoke(this, new(name));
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

    public TalkLine Say(string text)
    {
        var line = new TalkLine(true, "") { Text = text };
        Add(line);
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
