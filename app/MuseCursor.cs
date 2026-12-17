using Microsoft.UI.Dispatching;
using Windows.UI.ViewManagement;

namespace MuseWindows;

/// <summary>
/// El cursor de Muse: una flecha verde con su mascota al lado, sin texto, que va hasta donde Muse actúa; al pulsar se
/// encoge como un muelle y salta un destello. El puntero de Windows se esconde si queda debajo
/// (<see cref="PointerVeil"/>). Es solo un dibujo: se hace clic a través de él, no coge el foco y no sale en las fotos
/// que recibe Muse.
/// Cuando Muse usa un botón sin el ratón, el del dueño no se mueve y este sí.
/// </summary>
internal sealed class MuseCursor : IDisposable
{
    private const double GlideMs = 170, BurstMs = 460, PressMs = 320, MaxScale = 3;
    private static readonly TimeSpan Smooth = TimeSpan.FromMilliseconds(16);

    private readonly bool _hiddenFromCaptures;
    private readonly DispatcherQueueTimer _clock;
    private readonly PointerVeil _veil;
    private readonly Dictionary<int, (Sprite Art, int TipX, int TipY)> _drawn = [];
    private Sprite[] _mascot = [];
    private double _frameMs = 100, _scale;
    private bool _left, _up;
    private IntPtr _window, _burst;
    private int[] _squashed = [];
    private bool _pressed;          // el último cuadro se pintó encogido
    private int _frame = -1;
    private (double X, double Y) _from, _at, _to;
    private (int X, int Y) _pressedOn;
    private long _leftAt, _pressAt = long.MaxValue, _shownAt;

    /// <param name="hiddenFromCaptures">Falso solo en las pruebas, para poder fotografiarlo.</param>
    public MuseCursor(DispatcherQueue ui, bool hiddenFromCaptures = true)
    {
        _hiddenFromCaptures = hiddenFromCaptures;
        _veil = new PointerVeil(ui);
        _clock = ui.CreateTimer();
        _clock.Tick += (_, _) => Step();
    }

    public bool Visible => _window != IntPtr.Zero;

    /// <summary>La mascota: un cuadro si está quieta, varios si se mueve, ninguno si no la hay.</summary>
    public void Dress(Sprite[] mascot, double frameMs = 100)
    {
        _mascot = mascot;
        _frameMs = Math.Max(40, frameMs);
        _drawn.Clear();
        _frame = -1;
        if (Visible)
        {
            Step();
        }
    }

    public void Point(int x, int y, bool press)
    {
        var screen = Overlay.Screens().FirstOrDefault(item => x >= item.Area.Left && x < item.Area.Right
            && y >= item.Area.Top && y < item.Area.Bottom);
        if (screen.Monitor == IntPtr.Zero)
        {
            return;
        }
        var scale = Math.Min(MaxScale, screen.Dpi / 96.0);
        var (left, up) = CursorArt.Side(x, y, screen.Area.Right, screen.Area.Bottom, scale);
        if (scale != _scale || left != _left || up != _up)
        {
            (_scale, _left, _up, _frame) = (scale, left, up, -1);
            _drawn.Clear();
        }
        var now = Environment.TickCount64;
        if (!Visible)
        {
            _at = (x, y);
            _shownAt = now;
        }
        _from = _at;
        _to = (x, y);
        _leftAt = now;
        if (press)
        {
            DropBurst();
            _pressedOn = (x, y);
            var far = Math.Max(Math.Abs(_to.X - _from.X), Math.Abs(_to.Y - _from.Y));
            _pressAt = now + (far > 4 * scale ? (long)(GlideMs * 0.6) : 0);       // salta cuando la flecha ya casi ha llegado
        }
        _veil.Cover(x, y, scale);
        Step();
        if (Visible)
        {
            Overlay.Raise(_window);
        }
    }

    public void Hide()
    {
        _clock.Stop();
        _veil.Lift();
        DropBurst();
        _pressAt = long.MaxValue;
        if (_window != IntPtr.Zero)
        {
            Win32.DestroyWindow(_window);
        }
        _window = IntPtr.Zero;
        _frame = -1;
    }

    public void Dispose()
    {
        Hide();
        _veil.Dispose();
    }

    private void DropBurst()
    {
        if (_burst != IntPtr.Zero)
        {
            Win32.DestroyWindow(_burst);
        }
        _burst = IntPtr.Zero;
    }

    /// <summary>El destello, en el punto que se pulsó y no donde vaya la flecha. Falso cuando ya acabó.</summary>
    private bool Spark(long now, bool moves)
    {
        var part = (now - _pressAt) / BurstMs;
        if (part < 0)
        {
            return _pressAt != long.MaxValue;       // aún no ha llegado, o no hay nada que pulsar
        }
        if (part >= 1)
        {
            DropBurst();
            _pressAt = long.MaxValue;
            return false;
        }
        var burst = CursorArt.Burst(_scale, moves ? part : 0.55);       // sin animaciones, el aro quieto un momento
        int left = _pressedOn.X - burst.Width / 2, top = _pressedOn.Y - burst.Height / 2;
        if (_burst == IntPtr.Zero)
        {
            _burst = Overlay.Create(left, top, burst.Width, burst.Height, burst.Pixels, _hiddenFromCaptures);
            Overlay.Raise(_window);                 // la flecha, por delante
        }
        else if (moves)
        {
            Overlay.Paint(_burst, left, top, burst.Width, burst.Height, burst.Pixels);
        }
        return true;
    }

    private void Step()
    {
        var now = Environment.TickCount64;
        var moves = new UISettings().AnimationsEnabled;        // quien apagó las animaciones de Windows, aquí tampoco
        var part = moves ? Math.Min(1, (now - _leftAt) / GlideMs) : 1;
        var eased = 1 - Math.Pow(1 - part, 3);
        _at = (_from.X + (_to.X - _from.X) * eased, _from.Y + (_to.Y - _from.Y) * eased);
        var frame = _mascot.Length < 2 || !moves ? 0 : (int)((now - _shownAt) / _frameMs) % _mascot.Length;
        if (!_drawn.TryGetValue(frame, out var drawn))
        {
            drawn = _drawn[frame] = CursorArt.Compose(Sized(frame), _scale, _left, _up);
        }
        int left = (int)Math.Round(_at.X) - drawn.TipX, top = (int)Math.Round(_at.Y) - drawn.TipY;
        var size = moves && now >= _pressAt ? CursorArt.Press((now - _pressAt) / PressMs) : 1;
        if (_window != IntPtr.Zero && (size != 1 || _pressed))
        {
            var pixels = drawn.Art.Pixels;
            if (size != 1)
            {
                if (_squashed.Length != pixels.Length)
                {
                    _squashed = new int[pixels.Length];
                }
                CursorArt.Scale(pixels, _squashed, drawn.Art.Width, drawn.Art.Height, drawn.TipX, drawn.TipY, size);
                pixels = _squashed;
            }
            _pressed = size != 1;
            Overlay.Paint(_window, left, top, drawn.Art.Width, drawn.Art.Height, pixels);
        }
        else if (_window == IntPtr.Zero)
        {
            _window = Overlay.Create(left, top, drawn.Art.Width, drawn.Art.Height, drawn.Art.Pixels, _hiddenFromCaptures);
        }
        else if (frame != _frame)
        {
            Overlay.Paint(_window, left, top, drawn.Art.Width, drawn.Art.Height, drawn.Art.Pixels);
        }
        else
        {
            Overlay.Move(_window, left, top);
        }
        _frame = frame;
        var sparks = Spark(now, moves);
        _clock.Stop();
        if (part < 1 || sparks || _pressed)
        {
            _clock.Interval = Smooth;
        }
        else if (moves && _mascot.Length > 1)
        {
            _clock.Interval = TimeSpan.FromMilliseconds(_frameMs);
        }
        else
        {
            return;         // quieto: no hay nada que mover
        }
        _clock.IsRepeating = false;
        _clock.Start();
    }

    private Sprite? Sized(int frame)
    {
        if (_mascot.Length == 0)
        {
            return null;
        }
        var source = _mascot[frame];
        var shrink = CursorArt.MascotSize * _scale / Math.Max(source.Width, source.Height);
        return CursorArt.Resize(source, 0, 0, source.Width, source.Height,
            Math.Max(1, (int)Math.Round(source.Width * shrink)), Math.Max(1, (int)Math.Round(source.Height * shrink)));
    }
}
