using System.Runtime.InteropServices;
using Microsoft.UI.Dispatching;

namespace MuseWindows;

/// <summary>
/// La señal de que el micrófono está abierto, en su propia ventana para no pintar nada encima de la mascota. Con la
/// mascota a la vista es una insignia suelta pegada a ella por fuera: un clic silencia o devuelve el micrófono. Sin la
/// mascota (no está puesta, la app está delante o Muse usa la pantalla) es una pastilla abajo a la derecha, junto al
/// reloj: un clic en la insignia silencia o devuelve el micrófono, la equis cuelga y el resto saca el chat rápido. No
/// coge el foco ni sale en las capturas.
/// </summary>
internal sealed class MicPill : IDisposable
{
    private const string ClassName = "ZendrhaxLinkMic";
    private const int Layered = 0x80000, ToolWindow = 0x80, TopMost = 0x8, NoActivate = 0x08000000;
    private const int Popup = unchecked((int)0x80000000);
    private const uint LeftUp = 0x0202, MouseActivate = 0x0021;

    private readonly bool _hiddenFromCaptures;
    private readonly DispatcherQueue _ui;
    private readonly Win32.WndProc _procedure;      // debe vivir tanto como la ventana
    private IntPtr _window;
    private (MicSign Sign, string Text, bool Dark, int Left, int Top) _shown;
    private int _width, _height;
    private double _scale = 1;
    private bool _dot;          // es la insignia suelta, no la pastilla

    /// <summary>La insignia: silenciar el micrófono o devolverlo.</summary>
    public event Action? MicClicked;

    /// <summary>La equis: colgar.</summary>
    public event Action? Closed;

    /// <summary>El resto: el chat rápido.</summary>
    public event Action? Clicked;

    /// <param name="hiddenFromCaptures">Falso solo en las pruebas, para poder fotografiarla.</param>
    public MicPill(DispatcherQueue ui, bool hiddenFromCaptures = true)
    {
        (_ui, _hiddenFromCaptures) = (ui, hiddenFromCaptures);
        _procedure = Procedure;
    }

    public bool Visible => _window != IntPtr.Zero;

    /// <summary>La insignia suelta, pegada por fuera a la mascota que está ahí; la sigue si se mueve.</summary>
    public void Beside(MicSign sign, Box mascot)
    {
        if (sign == MicSign.None || Overlay.Screens() is not { Count: > 0 } screens)
        {
            Hide();
            return;
        }
        var size = MicArt.DotSize(Math.Min(mascot.Width, mascot.Height));
        var (left, top) = MicArt.Beside(mascot, size, [.. screens.Select(screen => new Box(screen.Work.Left, screen.Work.Top,
            screen.Work.Right - screen.Work.Left, screen.Work.Bottom - screen.Work.Top))]);
        if (Visible && _shown == (sign, "", false, left, top) && _dot && _width == size)
        {
            return;
        }
        Put(MicArt.Dot(size, sign), left, top, (sign, "", false, left, top), dot: true);
    }

    /// <summary>La pastilla de junto al reloj: la pone, o la cambia si ya estaba.</summary>
    public void Show(MicSign sign, string text, bool dark)
    {
        if (sign == MicSign.None || Overlay.Screens() is not { Count: > 0 } screens)
        {
            Hide();
            return;
        }
        if (Visible && !_dot && (_shown.Sign, _shown.Text, _shown.Dark) == (sign, text, dark))
        {
            return;
        }
        var screen = Overlay.Primary(screens);
        _scale = screen.Dpi / 96.0;
        var pill = MicArt.Pill(Overlay.Text(text, (int)(260 * _scale), (int)(13 * _scale), 600), _scale, sign, dark);
        int left = screen.Work.Right - pill.Width - (int)(12 * _scale), top = screen.Work.Bottom - pill.Height - (int)(10 * _scale);
        Put(pill, left, top, (sign, text, dark, left, top), dot: false);
    }

    private void Put(Sprite art, int left, int top, (MicSign, string, bool, int, int) shown, bool dot)
    {
        if (Visible && (art.Width, art.Height) != (_width, _height))
        {
            Hide();             // otro tamaño: una ventana nueva
        }
        (_shown, _dot) = (shown, dot);
        (_width, _height) = (art.Width, art.Height);
        if (!Visible)
        {
            Register();
            _window = Win32.CreateWindowExW(Layered | ToolWindow | TopMost | NoActivate, ClassName, "", Popup, left, top,
                _width, _height, IntPtr.Zero, IntPtr.Zero, Win32.GetModuleHandleW(null), IntPtr.Zero);
            if (_window == IntPtr.Zero)
            {
                return;
            }
            if (_hiddenFromCaptures)
            {
                Overlay.HideFromCaptures(_window);
            }
        }
        Overlay.Paint(_window, left, top, _width, _height, art.Pixels);
        Overlay.Raise(_window);
    }

    public void Hide()
    {
        if (Visible)
        {
            var window = _window;
            _window = IntPtr.Zero;
            Win32.DestroyWindow(window);
        }
        _shown = default;
    }

    public void Dispose() => Hide();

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
            case LeftUp:
                var x = (short)(lParam.ToInt64() & 0xFFFF);
                var hit = _dot ? MicClicked : MicArt.OnClose(_width, _height, x, _scale) ? Closed
                    : x <= (8 + 22 + 4) * _scale ? MicClicked : Clicked;
                _ui.TryEnqueue(() => hit?.Invoke());
                return IntPtr.Zero;
        }
        return Win32.DefWindowProcW(window, message, wParam, lParam);
    }

    [DllImport("user32.dll")]
    private static extern IntPtr LoadCursorW(IntPtr instance, nint name);
}
