using System.Diagnostics;
using System.Runtime.InteropServices;
using Microsoft.UI.Dispatching;
using Windows.UI.ViewManagement;

namespace MuseWindows;

/// <summary>
/// Lo que Muse acaba de escribir, en un globo de cómic que sale de la mascota: con una barra que se gasta y, al acabarse,
/// se va solo. Con el ratón encima, la barra se para. Un clic saca el chat rápido y el botón derecho lo quita. No coge el
/// foco ni sale en las capturas.
/// </summary>
internal sealed class MascotBubble : IDisposable
{
    private const string ClassName = "ZendrhaxLinkBubble";
    private const int Layered = 0x80000, ToolWindow = 0x80, TopMost = 0x8, NoActivate = 0x08000000;
    private const int Popup = unchecked((int)0x80000000);
    private const uint MouseMove = 0x0200, LeftUp = 0x0202, RightUp = 0x0205, MouseLeave = 0x02A3, MouseActivate = 0x0021;
    private const double OpenMs = 260, CloseMs = 130;

    private readonly bool _hiddenFromCaptures;
    private readonly DispatcherQueue _ui;
    private readonly DispatcherQueueTimer _clock;
    private readonly Win32.WndProc _procedure;      // debe vivir tanto como la ventana
    private readonly Stopwatch _since = new();      // desde que empezó a salir, o a irse
    private IntPtr _window;
    private string _title = "", _text = "";
    private bool _dark, _hover, _leaving, _moves;
    private double _scale = 1, _total, _left, _last;
    private BubbleArt.Spot _spot;
    private BubbleArt.Colors _colors;
    private Sprite _bubble = new(0, 0, []);
    private int[] _ready = [], _shown = [];

    /// <summary>El dueño lo tocó: quiere contestar.</summary>
    public event Action? Clicked;

    /// <param name="hiddenFromCaptures">Falso solo en las pruebas, para poder fotografiarlo.</param>
    public MascotBubble(DispatcherQueue ui, bool hiddenFromCaptures = true)
    {
        (_ui, _hiddenFromCaptures) = (ui, hiddenFromCaptures);
        _clock = ui.CreateTimer();
        _clock.Interval = TimeSpan.FromMilliseconds(16);
        _clock.Tick += (_, _) => Next();
        _procedure = Procedure;
    }

    public bool Visible => _window != IntPtr.Zero;

    /// <summary>Que la mascota diga esto. Si ya estaba diciendo algo, dice lo nuevo.</summary>
    public void Say(string title, string text, Box mascot, bool dark)
    {
        text = BubbleArt.Short(text);
        if (text.Length == 0)
        {
            return;
        }
        var again = Visible && !_leaving;
        (_title, _text, _dark) = (title, text, dark);
        _moves = new UISettings().AnimationsEnabled;
        _total = _left = BubbleArt.Seconds(text) * 1000;
        _leaving = _hover = false;
        if (!Build(mascot))
        {
            Hide();
            return;
        }
        if (!Visible)
        {
            Register();
            _window = Win32.CreateWindowExW(Layered | ToolWindow | TopMost | NoActivate, ClassName, "", Popup, _spot.Left, _spot.Top,
                _bubble.Width, _bubble.Height, IntPtr.Zero, IntPtr.Zero, Win32.GetModuleHandleW(null), IntPtr.Zero);
            if (_window == IntPtr.Zero)
            {
                return;
            }
            if (_hiddenFromCaptures)
            {
                Overlay.HideFromCaptures(_window);
            }
        }
        _since.Restart();
        _last = again ? OpenMs : 0;         // ya estaba fuera: cambia lo que dice, sin volver a salir
        _opened = again || !_moves;
        Draw(_opened ? 1 : BubbleArt.Pop(0));
        Overlay.Raise(_window);
        _clock.Start();
    }

    private bool _opened;

    /// <summary>La mascota cambió de sitio, o se fue (null): el globo va con ella.</summary>
    public void Follow(Box? mascot)
    {
        if (!Visible)
        {
            return;
        }
        if (mascot is not { } here)
        {
            Hide();
            return;
        }
        var before = _spot;
        var size = (_bubble.Width, _bubble.Height);
        var scale = DeskMascot.DpiAt(here.Left + here.Width / 2, here.Top + here.Height / 2) / 96.0;
        var spot = scale == _scale ? BubbleArt.Place(here, size.Width, size.Height, _scale, Screens()) : default;
        if (scale == _scale && (spot.Above, spot.Tip) == (before.Above, before.Tip))
        {
            _spot = spot;
            Overlay.Move(_window, spot.Left, spot.Top);
        }
        else if (Build(here))
        {
            Draw(1);
        }
    }

    /// <summary>Se quita ya, sin adornos.</summary>
    public void Hide()
    {
        _clock.Stop();
        if (Visible)
        {
            var window = _window;
            _window = IntPtr.Zero;
            Win32.DestroyWindow(window);
        }
        _hover = false;
    }

    public void Dispose() => Hide();

    private static Box[] Screens() => [.. Overlay.Screens().Select(screen => new Box(screen.Work.Left, screen.Work.Top,
        screen.Work.Right - screen.Work.Left, screen.Work.Bottom - screen.Work.Top))];

    private bool Build(Box mascot)
    {
        _scale = DeskMascot.DpiAt(mascot.Left + mascot.Width / 2, mascot.Top + mascot.Height / 2) / 96.0;
        _colors = BubbleArt.Colors.For(_dark);
        var wide = (int)(BubbleArt.Wide * _scale);
        var title = _title.Length > 0 ? Overlay.Text(_title, wide, (int)(BubbleArt.TitleSize * _scale), 700) : (0, 0, []);
        var text = Overlay.Text(_text, wide, (int)(BubbleArt.TextSize * _scale), 400);
        if (text.Width == 0)
        {
            return false;
        }
        var inner = Math.Max((int)(96 * _scale), Math.Max(title.Width, text.Width));       // un «Sí» también lleva su barra
        var (width, height) = BubbleArt.Size(inner, title.Height + text.Height, _scale);
        _spot = BubbleArt.Place(mascot, width, height, _scale, Screens());
        _bubble = BubbleArt.Draw(width, height, _spot, _scale, _colors, title, text);
        (_ready, _shown) = (new int[width * height], new int[width * height]);
        return true;
    }

    private void Draw(double size)
    {
        Array.Copy(_bubble.Pixels, _ready, _ready.Length);
        BubbleArt.Bar(_ready, _bubble.Width, _bubble.Height, _spot, _scale, _colors, _left / _total);
        var pixels = _ready;
        if (size != 1)
        {
            BubbleArt.Grow(_ready, _shown, _bubble.Width, _bubble.Height, _spot, _scale, size);
            pixels = _shown;
        }
        Overlay.Paint(_window, _spot.Left, _spot.Top, _bubble.Width, _bubble.Height, pixels);
    }

    private void Next()
    {
        if (!Visible)
        {
            _clock.Stop();
            return;
        }
        var now = _since.Elapsed.TotalMilliseconds;
        var passed = now - _last;
        if (_leaving)
        {
            if (now >= CloseMs || !_moves)
            {
                Hide();
                return;
            }
            Draw(Math.Max(0.02, 1 - now / CloseMs));
            return;
        }
        if (!_opened)
        {
            _opened = now >= OpenMs;
            _last = now;
            Draw(_opened ? 1 : BubbleArt.Pop(now / OpenMs));
            return;
        }
        if (passed < 33)            // la barra va despacio: treinta veces por segundo sobran
        {
            return;
        }
        _last = now;
        if (_hover)
        {
            return;                 // lo está leyendo
        }
        _left -= passed;
        if (_left <= 0)
        {
            _leaving = true;
            _since.Restart();
            return;
        }
        Draw(1);
    }

    private void Register()
    {
        var windowClass = new Win32.WNDCLASSEX
        {
            cbSize = Marshal.SizeOf<Win32.WNDCLASSEX>(),
            lpfnWndProc = Marshal.GetFunctionPointerForDelegate(_procedure),
            hInstance = Win32.GetModuleHandleW(null),
            hCursor = LoadCursorW(IntPtr.Zero, 32649 /* IDC_HAND */),
            lpszClassName = ClassName,
        };
        Win32.RegisterClassExW(ref windowClass);        // la segunda vez dice que ya existe
    }

    private IntPtr Procedure(IntPtr window, uint message, IntPtr wParam, IntPtr lParam)
    {
        switch (message)
        {
            case MouseActivate:
                return 3;       // MA_NOACTIVATE: lo que el dueño tenía delante sigue delante
            case MouseMove when !_hover:
                _hover = true;
                var track = new TRACKMOUSEEVENT { Size = Marshal.SizeOf<TRACKMOUSEEVENT>(), Flags = 2 /* TME_LEAVE */, Window = window };
                TrackMouseEvent(ref track);
                return IntPtr.Zero;
            case MouseLeave:
                _hover = false;
                return IntPtr.Zero;
            case LeftUp:
                _ui.TryEnqueue(() =>
                {
                    Hide();
                    Clicked?.Invoke();
                });
                return IntPtr.Zero;
            case RightUp:
                _ui.TryEnqueue(Hide);
                return IntPtr.Zero;
        }
        return Win32.DefWindowProcW(window, message, wParam, lParam);
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct TRACKMOUSEEVENT
    {
        public int Size, Flags;
        public IntPtr Window;
        public int Hover;
    }

    [DllImport("user32.dll")]
    private static extern bool TrackMouseEvent(ref TRACKMOUSEEVENT track);

    [DllImport("user32.dll")]
    private static extern IntPtr LoadCursorW(IntPtr instance, nint name);
}
