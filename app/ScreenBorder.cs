using Microsoft.UI.Dispatching;
using Windows.UI.ViewManagement;

namespace MuseWindows;

/// <summary>
/// Un borde de color alrededor de cada pantalla mientras Muse la mira o usa el ratón y el teclado.
/// Respira despacio, para que se note sin mirarlo. Son cuatro tiras por pantalla: el centro queda libre, se hace clic a
/// través de ellas, nunca cogen el foco y no salen en las capturas (tampoco en las que recibe Muse).
/// </summary>
internal sealed class ScreenBorder : IDisposable
{
    private const double Line = 4, Glow = 54;     // en píxeles a escala 100 %
    private const double BreathMs = 2600, Dimmest = 0.4;
    private static readonly TimeSpan BreathStep = TimeSpan.FromMilliseconds(40);

    private readonly DispatcherQueueTimer _breath;
    private long _began;

    private readonly bool _hiddenFromCaptures;
    private readonly List<IntPtr> _strips = [];
    private List<(IntPtr Monitor, Overlay.RECT Area, Overlay.RECT Work, uint Dpi)> _drawn = [];

    /// <param name="hiddenFromCaptures">Falso solo en las pruebas, para poder fotografiarlo.</param>
    public ScreenBorder(DispatcherQueue ui, bool hiddenFromCaptures = true)
    {
        _hiddenFromCaptures = hiddenFromCaptures;
        _breath = ui.CreateTimer();
        _breath.Interval = BreathStep;
        _breath.Tick += (_, _) => Breathe();
    }

    public bool Visible => _strips.Count > 0;

    public IReadOnlyList<IntPtr> Strips => _strips;

    /// <summary>Lo pone. Si ya estaba, solo lo vuelve a traer encima, salvo que las pantallas hayan cambiado.</summary>
    public void Show()
    {
        var screens = Overlay.Screens();
        if (Visible && screens.SequenceEqual(_drawn))
        {
            foreach (var strip in _strips)
            {
                Overlay.Raise(strip);
            }
            return;
        }
        Hide();
        _drawn = screens;
        foreach (var (_, area, _, dpi) in screens)
        {
            var scale = dpi / 96.0;
            int width = area.Right - area.Left, height = area.Bottom - area.Top;
            var thick = (int)Math.Ceiling(Glow * scale);
            if (width <= thick * 2 || height <= thick * 2)
            {
                continue;
            }
            Add(area, 0, 0, width, thick, scale);
            Add(area, 0, height - thick, width, thick, scale);
            Add(area, 0, thick, thick, height - thick * 2, scale);
            Add(area, width - thick, thick, thick, height - thick * 2, scale);
        }
        _began = Environment.TickCount64;
        if (Visible && new UISettings().AnimationsEnabled)
        {
            _breath.Start();
        }
    }

    /// <summary>Lo que se ve en ese punto de la respiración: empieza entero y nunca se apaga del todo.</summary>
    internal static double Breath(double passedMs) =>
        Dimmest + (1 - Dimmest) * (0.5 + 0.5 * Math.Cos(passedMs / BreathMs * 2 * Math.PI));

    private void Breathe()
    {
        var seen = Breath(Environment.TickCount64 - _began);
        foreach (var strip in _strips)
        {
            Overlay.Fade(strip, seen);
        }
    }

    public void Hide()
    {
        _breath.Stop();
        foreach (var strip in _strips)
        {
            Win32.DestroyWindow(strip);
        }
        _strips.Clear();
    }

    public void Dispose() => Hide();

    /// <summary>Lo opaco que es el borde a esa distancia del filo: una línea, y un resplandor que se apaga.</summary>
    internal static double Opacity(double distance, double scale)
    {
        if (distance < Line * scale)
        {
            return 0.95;
        }
        var rest = 1 - (distance - Line * scale) / ((Glow - Line) * scale);
        return rest <= 0 ? 0 : 0.6 * rest * rest;
    }

    private void Add(Overlay.RECT screen, int left, int top, int width, int height, double scale)
    {
        int screenWidth = screen.Right - screen.Left, screenHeight = screen.Bottom - screen.Top;
        var pixels = new int[width * height];
        for (var y = 0; y < height; y++)
        {
            var vertical = Math.Min(top + y, screenHeight - 1 - top - y);
            for (var x = 0; x < width; x++)
            {
                var alpha = Opacity(Math.Min(vertical, Math.Min(left + x, screenWidth - 1 - left - x)), scale);
                pixels[y * width + x] = PointMark.Color(alpha, Overlay.Red, Overlay.Green, Overlay.Blue);
            }
        }
        var strip = Overlay.Create(screen.Left + left, screen.Top + top, width, height, pixels, _hiddenFromCaptures);
        if (strip != IntPtr.Zero)
        {
            _strips.Add(strip);
        }
    }
}
