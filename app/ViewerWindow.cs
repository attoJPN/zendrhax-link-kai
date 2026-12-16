using Microsoft.UI.Text;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Xaml.Media;

namespace MuseWindows;

/// <summary>
/// Lo que Muse quiere escribir en un archivo, entero, para decidir con todo delante: «Lo que cambia» (si el
/// archivo ya existía) y «Archivo entero», con números de línea y un buscador. Solo lee: no aprueba nada,
/// eso se hace en la ventana de permiso. Es una ventana de la app, así que Muse no puede leerla.
/// </summary>
public sealed class ViewerWindow : Window
{
    private readonly string _full;
    private readonly string _changes;
    private readonly RichEditBox _text = new()
    {
        IsReadOnly = true,
        IsSpellCheckEnabled = false,
        TextWrapping = TextWrapping.NoWrap,
        FontFamily = new FontFamily("Cascadia Mono, Consolas"),
        FontSize = 13,
    };
    private readonly TextBox _search = new() { PlaceholderText = Loc.T("Buscar en el archivo"), MinWidth = 260 };
    private readonly TextBlock _count = new() { VerticalAlignment = VerticalAlignment.Center, MinWidth = 70 };
    private readonly ToggleButton _changesTab = new();
    private readonly ToggleButton _fullTab = new();
    private string _shown = "";
    private List<int> _found = [];
    private int _at = -1;

    public ViewerWindow(string path, string full, string changes)
    {
        _full = full;
        _changes = changes;
        Title = Loc.T("Lo que Muse quiere escribir");
        AppSettings.ApplyTheme(this);
        AppWindow.SetIcon(Paths.Icon);
        if (AppWindow.Presenter is OverlappedPresenter presenter)
        {
            presenter.IsAlwaysOnTop = true;     // la ventana de permiso también lo está: si no, quedaría detrás
        }

        _changesTab.Content = Loc.T("Lo que cambia");
        _fullTab.Content = Loc.T("Archivo entero");
        _changesTab.Visibility = changes.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
        _fullTab.Visibility = full.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
        _changesTab.Click += (_, _) => Show(changes: true);
        _fullTab.Click += (_, _) => Show(changes: false);

        var previous = new Button { Content = new FontIcon { Glyph = "", FontSize = 12 } };
        var next = new Button { Content = new FontIcon { Glyph = "", FontSize = 12 } };
        ToolTipService.SetToolTip(previous, Loc.T("Anterior"));
        ToolTipService.SetToolTip(next, Loc.T("Siguiente"));
        previous.Click += (_, _) => Move(-1);
        next.Click += (_, _) => Move(1);
        _search.TextChanged += (_, _) => Find();
        _search.KeyDown += (_, e) =>
        {
            if (e.Key == Windows.System.VirtualKey.Enter)
            {
                Move(1);
                e.Handled = true;
            }
        };

        var top = new StackPanel { Spacing = 8 };
        top.Children.Add(new TextBlock
        {
            Text = path, TextWrapping = TextWrapping.Wrap, IsTextSelectionEnabled = true,
            Foreground = (Brush)Application.Current.Resources["TextFillColorSecondaryBrush"],
        });
        var bar = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
        bar.Children.Add(_changesTab);
        bar.Children.Add(_fullTab);
        bar.Children.Add(new Border { Width = 16 });
        bar.Children.Add(_search);
        bar.Children.Add(previous);
        bar.Children.Add(next);
        bar.Children.Add(_count);
        top.Children.Add(bar);

        var note = new TextBlock
        {
            Text = Loc.T("Aquí solo se mira. Para permitirlo o no, vuelve a la ventana de permiso. Muse no puede leer esta ventana."),
            TextWrapping = TextWrapping.Wrap,
            Foreground = (Brush)Application.Current.Resources["TextFillColorSecondaryBrush"],
        };

        var grid = new Grid { Padding = new Thickness(16), RowSpacing = 12 };
        grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        grid.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
        grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        Grid.SetRow(_text, 1);
        Grid.SetRow(note, 2);
        grid.Children.Add(top);
        grid.Children.Add(_text);
        grid.Children.Add(note);
        Content = grid;
        Loc.Apply(Content);

        Show(changes: changes.Length > 0);
    }

    public void Present()
    {
        Win32.ResizeAndCenter(this, 980, 720);
        Activate();
        Win32.SetForegroundWindow(Win32.Handle(this));
    }

    private void Show(bool changes)
    {
        _changesTab.IsChecked = changes;
        _fullTab.IsChecked = !changes;
        _shown = changes ? _changes : _full;
        var document = _text.Document;
        _text.IsReadOnly = false;
        document.SetText(TextSetOptions.None, _shown);
        if (changes)
        {
            Paint(document);
        }
        _text.IsReadOnly = true;
        Find();
    }

    /// <summary>Lo que se quita en rojo y lo que se pone en verde, como en la ventana de permiso.</summary>
    private void Paint(Microsoft.UI.Text.RichEditTextDocument document)
    {
        var removed = Windows.UI.Color.FromArgb(255, 0xD1, 0x34, 0x38);
        var added = Windows.UI.Color.FromArgb(255, 0x10, 0x7C, 0x10);
        var start = 0;
        var painted = 0;
        foreach (var line in _shown.Split('\n'))
        {
            if (painted > 20000)
            {
                break;
            }
            if (line.StartsWith("- ", StringComparison.Ordinal) || line.StartsWith("+ ", StringComparison.Ordinal))
            {
                var range = document.GetRange(start, start + line.Length);
                range.CharacterFormat.ForegroundColor = line[0] == '-' ? removed : added;
                painted++;
            }
            else if (line.StartsWith("──", StringComparison.Ordinal))
            {
                document.GetRange(start, start + line.Length).CharacterFormat.Bold = FormatEffect.On;
            }
            start += line.Length + 1;   // RichEdit guarda cada salto de línea como un solo carácter
        }
    }

    private void Find()
    {
        _found = [];
        _at = -1;
        var wanted = _search.Text;
        if (wanted.Length > 0)
        {
            for (var at = _shown.IndexOf(wanted, StringComparison.OrdinalIgnoreCase);
                 at >= 0 && _found.Count < 10000;
                 at = _shown.IndexOf(wanted, at + wanted.Length, StringComparison.OrdinalIgnoreCase))
            {
                _found.Add(at);
            }
        }
        if (_found.Count > 0)
        {
            Move(1);
        }
        else
        {
            _count.Text = wanted.Length > 0 ? Loc.T("Ninguno") : "";
        }
    }

    private void Move(int step)
    {
        if (_found.Count == 0)
        {
            return;
        }
        _at = ((_at + step) % _found.Count + _found.Count) % _found.Count;
        var start = _found[_at];
        var range = _text.Document.GetRange(start, start + _search.Text.Length);
        _text.Document.Selection.SetRange(range.StartPosition, range.EndPosition);
        range.ScrollIntoView(PointOptions.None);
        _count.Text = Loc.T("{0} de {1}", _at + 1, _found.Count);
    }
}
