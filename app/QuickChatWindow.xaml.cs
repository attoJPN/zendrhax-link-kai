using Microsoft.UI.Dispatching;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Windows.Graphics;
using VirtualKey = Windows.System.VirtualKey;

namespace MuseWindows;

/// <summary>
/// El chat rápido: un globo junto a la mascota para escribirle a Muse sin abrir la app. Lo que se manda sale por la
/// conexión de este PC y acaba en el chat de siempre. Un «sí» escrito aquí no aprueba ningún permiso: para eso sale la
/// ventana de permisos.
/// </summary>
public sealed partial class QuickChatWindow : Window
{
    private const int Wide = 370, GapToMascot = 10;

    private readonly EngineClient _engine;
    private bool _closeForReal;
    private readonly QuickTalk _talk;
    private readonly Dictionary<int, (TalkLine Line, string Text, byte[]? Picture, List<string> Files)> _sending = [];
    private bool _open, _away, _fitting;
    private Box? _mascot;

    /// <summary>Que se abra la app por el chat.</summary>
    public event Action? WholeRequested;

    public QuickChatWindow(EngineClient engine, QuickTalk talk)
    {
        (_engine, _talk) = (engine, talk);
        InitializeComponent();
        Title = Loc.T("Chat rápido");
        Loc.Apply(Content);
        foreach (var button in new[] { WholeButton, HideButton, SendButton, AttachButton, DetachButton, CallButton, HangUpButton, CallNoteButton, ScreenshotButton, ScreenshotTargetButton })
        {
            ToolTipService.SetToolTip(button, Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(button));
        }
        AttachButton.Flyout = More();
        ExtendsContentIntoTitleBar = true;
        AppSettings.ApplyTheme(this);
        var presenter = OverlappedPresenter.Create();
        presenter.IsResizable = presenter.IsMaximizable = presenter.IsMinimizable = false;
        presenter.IsAlwaysOnTop = true;
        presenter.SetBorderAndTitleBar(true, false);
        AppWindow.SetPresenter(presenter);
        AppWindow.IsShownInSwitchers = false;
        AppWindow.SetIcon(Paths.Icon);
        AppWindow.Closing += (_, closing) =>        // Alt+F4: se guarda, no se pierde
        {
            if (_closeForReal)
            {
                return;
            }
            closing.Cancel = true;
            Hide();
        };
        TalkList.ItemsSource = talk.Lines;
        TalkList.SizeChanged += OnResized;
        talk.Lines.CollectionChanged += (_, _) => DispatcherQueue.TryEnqueue(() => { if (Showing) Fit(); });
        Root.KeyDown += (_, pressed) =>
        {
            if (pressed.Key == VirtualKey.Escape)
            {
                pressed.Handled = true;
                Hide();
            }
        };
        engine.DoingChanged += ShowState;
        engine.StatusChanged += OnEngineState;
        engine.PauseChanged += ShowState;
        engine.SaySent += OnSent;
        engine.ScreenshotSent += OnScreenshotSent;
        engine.WindowsListed += OnWindowsListed;
        engine.Previewed += OnPreviewed;
        engine.CallChanged += OnCallChanged;
        engine.ChatsChanged += ShowCall;      // el título del chat destino, al listarlo el motor
        AppSettings.CallsChanged += ShowCall;
        ShowState();
        ShowCall();
    }

    /// <summary>El dueño lo tiene a la vista.</summary>
    public bool Showing => _open && !_away;

    /// <summary>Salió a la vista o dejó de estarlo.</summary>
    public event Action? ShowingChanged;

    /// <param name="mascot">Junto a qué se pone; null: abajo a la derecha.</param>
    public void Open(Box? mascot)
    {
        (_open, _away, _mascot) = (true, false, mascot);
        ShowState();
        Fit();
        AppWindow.Show();
        Activate();
        Win32.SetForegroundWindow(Win32.Handle(this));
        InputBox.Focus(FocusState.Programmatic);
        DispatcherQueue.TryEnqueue(DispatcherQueuePriority.Low, Fit);       // ya con los textos medidos
        ShowingChanged?.Invoke();
    }

    public void Hide()
    {
        if (_open)
        {
            _open = false;
            AppWindow.Hide();
            ShowingChanged?.Invoke();
        }
    }

    /// <summary>La app se cierra: la ventana deja de atender al motor y se cierra de verdad.</summary>
    public void CloseForReal()
    {
        Hide();
        _closeForReal = true;
        _engine.DoingChanged -= ShowState;
        _engine.StatusChanged -= OnEngineState;
        _engine.PauseChanged -= ShowState;
        _engine.SaySent -= OnSent;
        _engine.ScreenshotSent -= OnScreenshotSent;
        _engine.WindowsListed -= OnWindowsListed;
        _engine.Previewed -= OnPreviewed;
        _engine.CallChanged -= OnCallChanged;
        _engine.ChatsChanged -= ShowCall;
        AppSettings.CallsChanged -= ShowCall;
        Close();
    }

    /// <summary>Se aparta mientras Muse usa la pantalla, y vuelve después donde estaba, sin coger el foco.</summary>
    public void StepAside(bool away)
    {
        if (away == _away)
        {
            return;
        }
        _away = away;
        if (_open && away)
        {
            AppWindow.Hide();
        }
        else if (_open)
        {
            Fit();
            AppWindow.Show(false);
        }
        ShowingChanged?.Invoke();
    }

    /// <summary>La mascota cambió de sitio.</summary>
    public void Follow(Box? mascot)
    {
        _mascot = mascot ?? _mascot;
        if (Showing)
        {
            Fit();
        }
    }

    private void OnResized(object sender, SizeChangedEventArgs e)
    {
        if (Showing)
        {
            DispatcherQueue.TryEnqueue(Fit);
        }
    }

    /// <summary>Tan alto como lo que hay dentro, y siempre entero en la pantalla de la mascota.</summary>
    private void Fit()
    {
        if (_fitting)
        {
            return;
        }
        _fitting = true;
        try
        {
            TalkScroll.Visibility = _talk.Lines.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
            Body.Measure(new(Wide, double.PositiveInfinity));
            var screens = Overlay.Screens();
            if (screens.Count == 0)
            {
                return;
            }
            var work = Overlay.Primary(screens).Work;
            var beside = _mascot ?? new Box(work.Right, work.Bottom - 12, 0, 0);
            var scale = DeskMascot.DpiAt(beside.Left + beside.Width / 2 - (_mascot is null ? 1 : 0),
                beside.Top + beside.Height / 2) / 96.0;
            int edgeWide = AppWindow.Size.Width - AppWindow.ClientSize.Width, edgeHigh = AppWindow.Size.Height - AppWindow.ClientSize.Height;
            int width = (int)Math.Ceiling(Wide * scale) + edgeWide;
            int height = (int)Math.Ceiling(Body.DesiredSize.Height * scale) + edgeHigh;
            var (left, top) = CursorArt.Beside(beside with { Left = beside.Left - (_mascot is null ? 1 : 0) }, width, height,
                (int)(GapToMascot * scale), [.. screens.Select(screen => new Box(screen.Work.Left, screen.Work.Top,
                    screen.Work.Right - screen.Work.Left, screen.Work.Bottom - screen.Work.Top))]);
            AppWindow.MoveAndResize(new RectInt32(left, top, width, height));
            TalkScroll.UpdateLayout();
            TalkScroll.ChangeView(null, TalkScroll.ScrollableHeight, null, true);
        }
        finally
        {
            _fitting = false;
        }
    }

    private void OnEngineState()
    {
        if (_engine.State != LinkState.Connected)
        {
            foreach (var (_, sent) in _sending)     // se cortó a medias: no se sabe si llegó
            {
                sent.Line.Note = Problem("unsure");
            }
            _sending.Clear();
            foreach (var (_, shot) in _shots)
            {
                shot.Note = Problem("unsure");
            }
            _shots.Clear();
        }
        ShowState();
    }

    private void ShowState()
    {
        NameText.Text = _engine.MuseName is { Length: > 0 } name ? name : "Muse";
        LabelChatTarget();
        InputBox.PlaceholderText = Loc.T("Escribe a {0}", NameText.Text);
        StatusLine.Text = _engine.State != LinkState.Connected ? _engine.StatusText
            : _engine.DoingText is { Length: > 0 } doing ? doing
            : _engine.Doing == "needs_approval" ? Loc.T("Espera tu respuesta en el chat completo")
            : _engine.Doing == "out_of_credits" ? Loc.T("Sin créditos")
            : MascotMood.Busy(_engine.Doing) ? Loc.T("Trabajando…")
            : _engine.Paused ? _engine.StatusText
            : Loc.T("Conectado");
    }

    /// <summary>La nota de un mensaje, a su mismo lado.</summary>
    public static HorizontalAlignment Side(bool mine) => mine ? HorizontalAlignment.Right : HorizontalAlignment.Left;

    private void OnInputKey(object sender, KeyRoutedEventArgs e)
    {
        // Intro manda; con Mayús, otra línea.
        if (e.Key == VirtualKey.Enter
            && !Microsoft.UI.Input.InputKeyboardSource.GetKeyStateForCurrentThread(VirtualKey.Shift).HasFlag(Windows.UI.Core.CoreVirtualKeyStates.Down))
        {
            e.Handled = true;
            Send();
        }
    }

    private void OnSend(object sender, RoutedEventArgs e)
    {
        Send();
        InputBox.Focus(FocusState.Programmatic);
    }

    private void Send()
    {
        var text = InputBox.Text.Replace("\r\n", "\n").Replace('\r', '\n').Trim();
        if (Say(text, _picture, [.. _files]))
        {
            InputBox.Text = "";
            Detach();
        }
    }

    /// <summary>False si no hay nada que mandar o no hay conexión: lo escrito se queda donde estaba.</summary>
    private bool Say(string text, byte[]? picture, List<string> files)
    {
        var whole = QuickTalk.WithFiles(text, files);
        if (whole.Length == 0 && picture is null)
        {
            return false;
        }
        if (_engine.State != LinkState.Connected)
        {
            StatusLine.Text = Problem("offline");
            return false;
        }
        var line = _talk.Say(text, picture, files);
        _sending[_engine.Say(whole, picture)] = (line, text, picture, files);
        return true;
    }

    private void OnSent(int id, bool ok, string problem)
    {
        if (!_sending.Remove(id, out var sent) || ok)
        {
            return;
        }
        sent.Line.Note = Problem(problem);
        if (problem != "unsure" && InputBox.Text.Length == 0 && _picture is null && _files.Count == 0)
        {
            InputBox.Text = sent.Text;                  // para no tener que escribirlo otra vez
            InputBox.SelectionStart = InputBox.Text.Length;
            _picture = sent.Picture;
            _files.AddRange(sent.Files);
            ShowAttached();
        }
    }

    private static string Problem(string code) => code switch
    {
        "offline" => Loc.T("Sin conexión con Muse: no se ha enviado."),
        "unsure" => Loc.T("No se sabe si llegó. Míralo en el chat completo."),
        "long" => Loc.T("Es demasiado largo para el chat rápido."),
        "image" => Loc.T("Esa imagen no se puede mandar."),
        _ => Loc.T("No se ha podido enviar. Prueba otra vez."),
    };

    private void OnWhole(object sender, RoutedEventArgs e)
    {
        Hide();
        WholeRequested?.Invoke();
    }

    private void OnHide(object sender, RoutedEventArgs e) => Hide();
}
