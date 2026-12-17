using System.Runtime.InteropServices;
using Microsoft.UI.Dispatching;

namespace MuseWindows;

/// <summary>
/// Esconde el puntero de Windows mientras está justo debajo del de Muse, para que no se vean los dos. En cuanto el dueño
/// mueve el ratón vuelve a verse. Si la app se cierra de golpe, lo devuelve Windows; si se queda colgada, un reloj aparte.
/// </summary>
internal sealed class PointerVeil : IDisposable
{
    private static readonly TimeSpan LookEvery = TimeSpan.FromMilliseconds(30), Hung = TimeSpan.FromSeconds(2);

    private readonly DispatcherQueueTimer _look;
    private readonly Timer _rescue;
    private readonly object _turn = new();
    private bool _hidden, _ready, _refused;
    private (int X, int Y) _under;
    private double _scale = 1;

    public PointerVeil(DispatcherQueue ui)
    {
        _look = ui.CreateTimer();
        _look.Interval = LookEvery;
        _look.Tick += (_, _) => Look();
        _rescue = new Timer(_ => Show(still: true), null, Timeout.Infinite, Timeout.Infinite);
    }

    /// <summary>El cursor de Muse va a este punto.</summary>
    public void Cover(int x, int y, double scale)
    {
        (_under, _scale) = ((x, y), scale);
        _look.Start();
        Look();
    }

    /// <summary>El de Muse ya no está: el de Windows se ve, pase lo que pase.</summary>
    public void Lift()
    {
        _look.Stop();
        Show(still: true);
    }

    public void Dispose()
    {
        Lift();
        _rescue.Dispose();
    }

    private void Look()
    {
        Win32.GetCursorPos(out var at);
        if (!CursorArt.Covers(_hidden, Math.Max(Math.Abs(at.X - _under.X), Math.Abs(at.Y - _under.Y)), _scale))
        {
            Show(still: false);
            return;
        }
        lock (_turn)
        {
            if (!_hidden && !_refused)
            {
                _ready = _ready || MagInitialize();
                _hidden = _ready && MagShowSystemCursor(false);
                _refused = !_hidden;            // este Windows no deja: se ven los dos, como antes
            }
            if (_hidden)
            {
                _rescue.Change(Hung, Timeout.InfiniteTimeSpan);
            }
        }
    }

    /// <param name="still">Nadie lo está moviendo.</param>
    private void Show(bool still)
    {
        lock (_turn)
        {
            if (_hidden)
            {
                MagShowSystemCursor(true);
                _hidden = false;
                if (still)
                {
                    // Windows no lo vuelve a pintar hasta que se mueve: un píxel de ida y vuelta. Nunca «a donde estaba»: si
                    // Muse lo mueve en ese instante, su clic caería en el sitio viejo.
                    mouse_event(1 /* MOUSEEVENTF_MOVE */, 1, 0, 0, 0);
                    mouse_event(1, -1, 0, 0, 0);
                }
            }
        }
    }

    [DllImport("user32.dll")]
    private static extern void mouse_event(uint flags, int x, int y, int data, nuint extra);

    [DllImport("magnification.dll")]
    private static extern bool MagInitialize();

    [DllImport("magnification.dll")]
    private static extern bool MagShowSystemCursor(bool show);
}
