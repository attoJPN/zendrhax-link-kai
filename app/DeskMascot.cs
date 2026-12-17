using System.Runtime.InteropServices;
using Microsoft.UI.Dispatching;
using Windows.UI.ViewManagement;

namespace MuseWindows;

/// <summary>
/// La mascota suelta en el escritorio, cuando la ventana de la app está cerrada o minimizada: un clic la abre, el botón
/// derecho saca el menú del icono de junto al reloj, y se arrastra adonde se quiera. Se aparta mientras Muse usa la
/// pantalla (para no taparle nada) y cuando hay algo a pantalla completa. No sale en las capturas ni coge el foco.
/// </summary>
internal sealed class DeskMascot : IDisposable
{
    private const string ClassName = "ZendrhaxLinkMascot";
    private const int Layered = 0x80000, ToolWindow = 0x80, TopMost = 0x8, NoActivate = 0x08000000;
    private const int Popup = unchecked((int)0x80000000);
    private const uint MouseMove = 0x0200, ButtonDown = 0x0201, RightUp = 0x0205, CaptureLost = 0x0215, MouseActivate = 0x0021;
    private static readonly TimeSpan LookEvery = TimeSpan.FromSeconds(2);

    private readonly bool _hiddenFromCaptures;
    private readonly DispatcherQueue _ui;
    private readonly DispatcherQueueTimer _clock, _look;
    private readonly Win32.WndProc _procedure;      // debe vivir tanto como la ventana
    private Sprite[] _frames = [];
    private double _frameMs = 100;
    private IntPtr _window;
    private int _frame, _left, _top;
    private bool _wanted, _dragging, _moved;
    private Win32.POINT _grabbed;
    private (int Left, int Top) _before;

    public event Action? Opened;
    public event Action? MenuRequested;

    /// <summary>El dueño la soltó aquí.</summary>
    public event Action<int, int>? Dropped;

    /// <param name="hiddenFromCaptures">Falso solo en las pruebas, para poder fotografiarla.</param>
    public DeskMascot(DispatcherQueue ui, bool hiddenFromCaptures = true)
    {
        _hiddenFromCaptures = hiddenFromCaptures;
        _ui = ui;
        _clock = ui.CreateTimer();
        _clock.Tick += (_, _) => Next();
        _look = ui.CreateTimer();
        _look.Interval = LookEvery;
        _look.Tick += (_, _) => Update();
        _procedure = Procedure;
    }

    public bool Visible => _window != IntPtr.Zero;

    /// <summary>Los puntos por pulgada de la pantalla en la que está, o estaría.</summary>
    public static uint DpiAt(int x, int y) => Overlay.Screens().FirstOrDefault(screen => x >= screen.Area.Left
        && x < screen.Area.Right && y >= screen.Area.Top && y < screen.Area.Bottom) is { Dpi: > 0 } found ? found.Dpi : 96;

    public void Dress(Sprite[] frames, double frameMs)
    {
        _frames = frames;
        _frameMs = Math.Max(40, frameMs);
        _frame = 0;
        Update();
        if (Visible && frames.Length > 0)
        {
            Place();
            Draw();
            Animate();
        }
    }

    /// <summary>Que esté o que no, y dónde la dejó el dueño la última vez (null: nunca la movió).</summary>
    public void Want(bool wanted, int? left = null, int? top = null)
    {
        _wanted = wanted;
        if (!Visible)
        {
            _given = left is { } x && top is { } y ? (x, y) : null;
        }
        if (wanted)
        {
            _look.Start();
        }
        else
        {
            _look.Stop();
        }
        Update();
    }

    private (int Left, int Top)? _given;

    public void Dispose()
    {
        _look.Stop();
        _wanted = false;
        Update();
    }

    private int Width => _frames.Length > 0 ? _frames[0].Width : 0;

    private int Height => _frames.Length > 0 ? _frames[0].Height : 0;

    /// <summary>La pone o la quita, según lo que se quiera y lo que haya en la pantalla.</summary>
    private void Update()
    {
        var show = _wanted && _frames.Length > 0 && (_dragging || !FullScreen());
        if (show == Visible)
        {
            return;
        }
        if (show)
        {
            Register();
            if (_given is { } place)
            {
                (_left, _top) = place;
            }
            else if (Overlay.Screens() is { Count: > 0 } screens)        // la primera vez, abajo a la derecha
            {
                var work = Overlay.Primary(screens).Work;
                (_left, _top) = (work.Right - Width - 24, work.Bottom - Height - 12);
            }
            Place();
            _window = Win32.CreateWindowExW(Layered | ToolWindow | TopMost | NoActivate, ClassName, "", Popup, _left, _top, Width, Height,
                IntPtr.Zero, IntPtr.Zero, Win32.GetModuleHandleW(null), IntPtr.Zero);
            if (_window == IntPtr.Zero)
            {
                return;
            }
            if (_hiddenFromCaptures)
            {
                Overlay.HideFromCaptures(_window);
            }
            Draw();
            Overlay.Raise(_window);
            Animate();
        }
        else
        {
            _clock.Stop();
            var window = _window;
            _window = IntPtr.Zero;
            _dragging = false;
            Win32.DestroyWindow(window);
        }
    }

    private void Animate()
    {
        _clock.Stop();
        if (_frames.Length > 1 && new UISettings().AnimationsEnabled)
        {
            _clock.Interval = TimeSpan.FromMilliseconds(_frameMs);
            _clock.Start();
        }
    }

    private void Next()
    {
        if (Visible && _frames.Length > 0)
        {
            _frame = (_frame + 1) % _frames.Length;
            Draw();
        }
    }

    private void Draw() => Overlay.Paint(_window, _left, _top, Width, Height, _frames[Math.Min(_frame, _frames.Length - 1)].Pixels);

    /// <summary>Entera dentro de alguna pantalla: la de antes puede no estar ya.</summary>
    private void Place() => (_left, _top) = CursorArt.Inside(_left, _top, Width, Height,
        [.. Overlay.Screens().Select(screen => new Box(screen.Work.Left, screen.Work.Top,
            screen.Work.Right - screen.Work.Left, screen.Work.Bottom - screen.Work.Top))]);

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
            case ButtonDown:
                Win32.GetCursorPos(out _grabbed);
                (_before, _dragging, _moved) = ((_left, _top), true, false);
                SetCapture(window);
                return IntPtr.Zero;
            case MouseMove when _dragging:
                Win32.GetCursorPos(out var now);
                int across = now.X - _grabbed.X, down = now.Y - _grabbed.Y;
                // Lo que Windows llama arrastrar (SM_CXDRAG, SM_CYDRAG): menos que eso es un clic con el pulso movido.
                _moved |= Math.Abs(across) > Win32.GetSystemMetrics(68) || Math.Abs(down) > Win32.GetSystemMetrics(69);
                if (_moved)
                {
                    (_left, _top) = (_before.Left + across, _before.Top + down);
                    Overlay.Move(window, _left, _top);
                }
                return IntPtr.Zero;
            case Win32.WM_LBUTTONUP when _dragging:
                _dragging = false;
                ReleaseCapture();
                if (_moved)
                {
                    Drop(window);
                }
                else
                {
                    _ui.TryEnqueue(() => Opened?.Invoke());
                }
                return IntPtr.Zero;
            case CaptureLost when _dragging:        // algo se lo quitó a medias: se queda donde estaba
                _dragging = false;
                if (_moved)
                {
                    Drop(window);
                }
                return IntPtr.Zero;
            case RightUp:
                _ui.TryEnqueue(() => MenuRequested?.Invoke());
                return IntPtr.Zero;
        }
        return Win32.DefWindowProcW(window, message, wParam, lParam);
    }

    private void Drop(IntPtr window)
    {
        Place();
        Overlay.Move(window, _left, _top);
        var (left, top) = (_left, _top);
        _given = (left, top);
        _ui.TryEnqueue(() => Dropped?.Invoke(left, top));
    }

    /// <summary>Hay un juego, una película o una presentación a pantalla completa: ahí no pinta nada.</summary>
    private static bool FullScreen() => SHQueryUserNotificationState(out var state) == 0 && state is 2 or 3 or 4;

    [DllImport("shell32.dll")]
    private static extern int SHQueryUserNotificationState(out int state);

    [DllImport("user32.dll")]
    private static extern IntPtr LoadCursorW(IntPtr instance, nint name);

    [DllImport("user32.dll")]
    private static extern IntPtr SetCapture(IntPtr window);

    [DllImport("user32.dll")]
    private static extern bool ReleaseCapture();
}
