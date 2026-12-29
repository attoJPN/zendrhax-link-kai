using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;

namespace MuseWindows.Controls;

/// <summary>
/// Una fila de un listado que se despliega al tocarla. Cerrada ocupa dos líneas: qué es y cómo está, cada una
/// recortada si no cabe, con sus botones al lado. Dentro va lo largo (<see cref="Body"/>).
/// </summary>
public sealed partial class FoldRow : UserControl
{
    public const string Plain = "Quiet", Fine = "Good", Caution = "Warn", Wrong = "Bad";

    private static readonly FontFamily Mono = new("Cascadia Mono, Consolas");
    private TextBlock? _output;
    private ScrollViewer? _outputScroll;

    public FoldRow() => InitializeComponent();

    /// <summary>Los botones de la fila, siempre a la vista.</summary>
    public UIElementCollection Actions => ActionRow.Children;

    /// <summary>Lo que se ve al desplegarla.</summary>
    public UIElementCollection Body => BodyPanel.Children;

    public bool IsOpen
    {
        get => Fold.IsExpanded;
        set => Fold.IsExpanded = value;
    }

    /// <summary>Se desplegó o se recogió.</summary>
    public event Action<bool>? Folded;

    /// <summary>Lo que dice la fila. Se puede llamar cada segundo: solo toca lo que cambió.</summary>
    public void Show(string title, string line, string glyph, string tone = Plain, bool busy = false, bool code = false)
    {
        if (TitleText.Text != title)
        {
            TitleText.Text = title;
            AutomationProperties.SetName(Fold, title);
        }
        if (LineText.Text != line) LineText.Text = line;
        if (code) TitleText.FontFamily = Mono;
        MarkIcon.Glyph = glyph;
        MarkIcon.Visibility = busy ? Visibility.Collapsed : Visibility.Visible;
        Ring.IsActive = busy;
        Ring.Visibility = busy ? Visibility.Visible : Visibility.Collapsed;
        VisualStateManager.GoToState(this, tone, false);
    }

    /// <summary>Un párrafo dentro de la fila; con <paramref name="label"/>, precedido de lo que es.</summary>
    public TextBlock Say(string text, string label = "", bool code = false)
    {
        if (label.Length > 0) Body.Add(Label(label));
        var said = new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap, IsTextSelectionEnabled = true };
        if (code)
        {
            said.FontFamily = Mono;
            said.FontSize = 12;
        }
        Body.Add(said);
        return said;
    }

    /// <summary>Lo que ha escrito un programa: en una caja con su propio desplazamiento, siempre por el final.</summary>
    public void ShowOutput(string label, string text)
    {
        if (_output is null)
        {
            Body.Add(Label(label));
            _output = new TextBlock { FontFamily = Mono, FontSize = 12, TextWrapping = TextWrapping.Wrap, IsTextSelectionEnabled = true };
            _outputScroll = new ScrollViewer { MaxHeight = 240, Padding = new Thickness(0, 0, 14, 0), Content = _output };
            _outputScroll.Loaded += (_, _) => ToTheEnd();
            Body.Add(_outputScroll);
        }
        if (_output.Text == text) return;
        // Si el dueño subió a leer algo, no se le mueve de donde está.
        var following = _outputScroll!.VerticalOffset >= _outputScroll.ScrollableHeight - 24;
        _output.Text = text;
        if (following) ToTheEnd();
    }

    private void ToTheEnd()
    {
        _outputScroll!.UpdateLayout();
        _outputScroll.ChangeView(null, _outputScroll.ScrollableHeight, null, true);
    }

    private static TextBlock Label(string text) => new()
    {
        Text = text, Opacity = .72, Margin = new Thickness(0, 4, 0, 0),
        Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"],
    };

    private void OnOpening(Expander sender, ExpanderExpandingEventArgs args) => Folded?.Invoke(true);

    private void OnClosed(Expander sender, ExpanderCollapsedEventArgs args) => Folded?.Invoke(false);
}
