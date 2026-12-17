using Microsoft.UI.Dispatching;
using Windows.UI.ViewManagement;

namespace MuseWindows;

/// <summary>
/// El cursor de Muse: una flecha verde con su mascota al lado, sin texto, que va hasta donde Muse actúa y hace un aro al
/// pulsar. Es solo un dibujo: se hace clic a través de él, no coge el foco y no sale en las fotos que recibe Muse.
/// Cuando Muse usa un botón sin el ratón, el del dueño no se mueve y este sí.
/// </summary>
internal sealed class MuseCursor : IDisposable
{
    private const double GlideMs = 170, RingMs = 420, MaxScale = 3;
    private static readonly TimeSpan Smooth = TimeSpan.FromMilliseconds(16);

    private readonly bool _hiddenFromCaptures;
    private readonly DispatcherQueueTimer _clock;
    private readonly Dictionary<int, (Sprite Art, int TipX, int TipY)> _drawn = [];
    private Sprite[] _mascot = [];
    private double _frameMs = 100, _scale;
    private bool _left, _up;
    private IntPtr _window, _ring;
    private int _frame = -1;
    private (double X, double Y) _from, _at, _to;
    private long _leftAt, _ringAt, _shownAt;

    /// <param name="hiddenFromCaptures">Falso solo en las pruebas, para poder fotografiarlo.</param>
    public MuseCursor(DispatcherQueue ui, bool hiddenFromCaptures = true)
    {
        _hiddenFromCaptures = hiddenFromCaptures;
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
            DropRing();
            var ring = CursorArt.Ring(scale);
            _ring = Overlay.Create(x - ring.Width / 2, y - ring.Height / 2, ring.Width, ring.Height, ring.Pixels, _hiddenFromCaptures);
            _ringAt = now;
        }
        Step();
        if (Visible)
        {
            Overlay.Raise(_window);
        }
    }

    public void Hide()
    {
        _clock.Stop();
        DropRing();
        if (_window != IntPtr.Zero)
        {
            Win32.DestroyWindow(_window);
        }
        _window = IntPtr.Zero;
        _frame = -1;
    }

    public void Dispose() => Hide();

    private void DropRing()
    {
        if (_ring != IntPtr.Zero)
        {
            Win32.DestroyWindow(_ring);
        }
        _ring = IntPtr.Zero;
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
        if (_window == IntPtr.Zero)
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
        if (_ring != IntPtr.Zero)
        {
            var gone = (now - _ringAt) / RingMs;
            if (gone >= 1)
            {
                DropRing();
            }
            else
            {
                Overlay.Fade(_ring, 1 - gone);
            }
        }
        _clock.Stop();
        if (part < 1 || _ring != IntPtr.Zero)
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
