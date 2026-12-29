using System.Runtime.InteropServices;

namespace MuseWindows;

/// <summary>
/// Ventanas que solo se ven: están encima de todo, se hace clic a través de ellas y nunca cogen el foco.
/// Con ellas se pinta el borde (<see cref="ScreenBorder"/>), lo que Muse señala (<see cref="ScreenPointer"/>)
/// y su cursor (<see cref="MuseCursor"/>).
/// </summary>
internal static class Overlay
{
    private const string ClassName = "ZendrhaxLinkScreenBorder";
    private const int Popup = unchecked((int)0x80000000);
    private const int Layered = 0x80000, Transparent = 0x20, ToolWindow = 0x80, TopMost = 0x8, NoActivate = 0x08000000;
    private const uint NoSize = 1, NoMove = 2, KeepOrder = 4, DoNotActivate = 0x10, ShowIt = 0x40;
    private const uint ExcludeFromCapture = 0x11;

    // El verde de la marca: ni el azul de Codex ni el naranja de Claude.
    public const int Red = 0x26, Green = 0xE8, Blue = 0xA0;

    private static Win32.WndProc? _procedure;     // el delegado debe vivir tanto como la clase de ventana

    /// <summary>Crea una y la pinta. Cero si Windows no quiso.</summary>
    /// <param name="pixels">Cada punto, por filas, en ARGB con el color ya multiplicado por su opacidad.</param>
    public static IntPtr Create(int left, int top, int width, int height, int[] pixels, bool hiddenFromCaptures)
    {
        var instance = Win32.GetModuleHandleW(null);
        if (_procedure is null)
        {
            _procedure = Win32.DefWindowProcW;
            var windowClass = new Win32.WNDCLASSEX
            {
                cbSize = Marshal.SizeOf<Win32.WNDCLASSEX>(),
                lpfnWndProc = Marshal.GetFunctionPointerForDelegate(_procedure),
                hInstance = instance,
                lpszClassName = ClassName,
            };
            Win32.RegisterClassExW(ref windowClass);
        }
        var window = Win32.CreateWindowExW(Layered | Transparent | ToolWindow | TopMost | NoActivate, ClassName, "", Popup,
            left, top, width, height, IntPtr.Zero, IntPtr.Zero, instance, IntPtr.Zero);
        if (window == IntPtr.Zero)
        {
            return IntPtr.Zero;
        }
        if (hiddenFromCaptures)
        {
            HideFromCaptures(window);
        }
        if (!Paint(window, left, top, width, height, pixels))
        {
            Win32.DestroyWindow(window);
            return IntPtr.Zero;
        }
        Raise(window);
        return window;
    }

    /// <summary>Que no salga en capturas ni grabaciones. Antes de Windows 10 2004 no existe: saldría.</summary>
    public static void HideFromCaptures(IntPtr window) => SetWindowDisplayAffinity(window, ExcludeFromCapture);

    /// <summary>La pantalla principal: la que tiene el punto 0,0.</summary>
    public static (IntPtr Monitor, RECT Area, RECT Work, uint Dpi) Primary(List<(IntPtr Monitor, RECT Area, RECT Work, uint Dpi)> screens) =>
        screens.FirstOrDefault(screen => screen.Area is { Left: 0, Top: 0 }) is { Dpi: > 0 } found ? found : screens[0];

    public static void Raise(IntPtr window) =>
        SetWindowPos(window, new IntPtr(-1), 0, 0, 0, 0, NoSize | NoMove | DoNotActivate | ShowIt);

    public static void Move(IntPtr window, int left, int top) =>
        SetWindowPos(window, IntPtr.Zero, left, top, 0, 0, NoSize | KeepOrder | DoNotActivate);

    /// <summary>Lo que se ve toda ella, de 0 a 1, sin volver a pintarla.</summary>
    public static void Fade(IntPtr window, double opacity)
    {
        var blend = 0x01000000 | (int)(Math.Clamp(opacity, 0, 1) * 255) << 16;
        UpdateLayeredWindow(window, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, 0, ref blend, 2);
    }

    /// <summary>Las pantallas: dónde está cada una, dónde se puede poner algo sin tapar la barra de tareas, y su escala.</summary>
    public static List<(IntPtr Monitor, RECT Area, RECT Work, uint Dpi)> Screens()
    {
        var screens = new List<(IntPtr Monitor, RECT Area, RECT Work, uint Dpi)>();
        EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, (IntPtr monitor, IntPtr _, ref RECT area, IntPtr _) =>
        {
            var info = new MONITORINFO { Size = Marshal.SizeOf<MONITORINFO>() };
            var work = GetMonitorInfoW(monitor, ref info) ? info.Work : area;
            screens.Add((monitor, area, work, GetDpiForMonitor(monitor, 0, out var dpi, out _) == 0 ? dpi : 96));
            return true;
        }, IntPtr.Zero);
        return screens;
    }

    /// <summary>Las ventanas a la vista de otros programas, de arriba abajo, sin las del escritorio (<see cref="FullScreen"/>).</summary>
    public static List<FullScreen.Seen> Windows()
    {
        var seen = new List<FullScreen.Seen>();
        EnumWindows((window, _) =>
        {
            Win32.GetWindowThreadProcessId(window, out var process);
            if (process == Environment.ProcessId || !IsWindowVisible(window) || IsIconic(window)
                || DwmGetWindowAttribute(window, 14 /* CLOAKED */, out var cloaked, 4) == 0 && cloaked != 0
                || !GetWindowRect(window, out var area) || area.Right <= area.Left || area.Bottom <= area.Top)
            {
                return true;
            }
            var name = new char[64];
            if (new string(name, 0, GetClassNameW(window, name, name.Length)) is "Progman" or "WorkerW" or "Shell_TrayWnd"
                or "Shell_SecondaryTrayWnd" or "XamlExplorerHostIslandWindow")
            {
                return true;
            }
            int style = GetWindowLongW(window, -16), extra = GetWindowLongW(window, -20);
            seen.Add(new(new Box(area.Left, area.Top, area.Right - area.Left, area.Bottom - area.Top),
                (extra & (Transparent | NoActivate)) != 0, (style & 0xC00000 /* CAPTION */) == 0xC00000 && IsZoomed(window),
                (extra & TopMost) != 0));
            return true;
        }, IntPtr.Zero);
        return seen;
    }

    private delegate bool WindowSeen(IntPtr window, IntPtr data);

    [DllImport("user32.dll")]
    private static extern bool EnumWindows(WindowSeen seen, IntPtr data);

    [DllImport("user32.dll")]
    private static extern bool IsWindowVisible(IntPtr window);

    [DllImport("user32.dll")]
    private static extern bool IsIconic(IntPtr window);

    [DllImport("user32.dll")]
    private static extern bool IsZoomed(IntPtr window);

    [DllImport("user32.dll")]
    private static extern bool GetWindowRect(IntPtr window, out RECT area);

    [DllImport("user32.dll")]
    private static extern int GetWindowLongW(IntPtr window, int index);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetClassNameW(IntPtr window, [Out] char[] name, int room);

    [DllImport("dwmapi.dll")]
    private static extern int DwmGetWindowAttribute(IntPtr window, int attribute, out int value, int size);

    /// <summary>Un texto blanco sobre negro, por filas: lo claro que es cada punto dice cuánto lo cubre la letra.</summary>
    public static (int Width, int Height, int[] Pixels) Text(string text, int maxWidth, int pixelsHigh, int weight = 600)
    {
        var canvas = CreateCompatibleDC(IntPtr.Zero);
        var font = CreateFontW(-pixelsHigh, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 4 /* ANTIALIASED_QUALITY */, 0, "Segoe UI");
        var oldFont = SelectObject(canvas, font);
        try
        {
            var room = new RECT { Right = maxWidth, Bottom = 10000 };
            const uint format = 0x10 /* WORDBREAK */ | 0x800 /* NOPREFIX */ | 0x2000 /* EDITCONTROL: parte palabras largas */;
            DrawTextW(canvas, text, -1, ref room, format | 0x400 /* CALCRECT */);
            int width = Math.Clamp(room.Right, 1, maxWidth), height = Math.Max(1, room.Bottom);
            var bitmap = Section(canvas, width, height, out var bits);
            if (bitmap == IntPtr.Zero)
            {
                return (0, 0, []);
            }
            var previous = SelectObject(canvas, bitmap);
            SetBkMode(canvas, 1);
            SetTextColor(canvas, 0xFFFFFF);
            room = new RECT { Right = width, Bottom = height };
            DrawTextW(canvas, text, -1, ref room, format);
            GdiFlush();
            var pixels = new int[width * height];
            Marshal.Copy(bits, pixels, 0, pixels.Length);
            SelectObject(canvas, previous);
            DeleteObject(bitmap);
            return (width, height, pixels);
        }
        finally
        {
            SelectObject(canvas, oldFont);
            DeleteObject(font);
            DeleteDC(canvas);
        }
    }

    private static IntPtr Section(IntPtr canvas, int width, int height, out IntPtr bits)
    {
        var header = new BITMAPINFOHEADER
        {
            biSize = Marshal.SizeOf<BITMAPINFOHEADER>(), biWidth = width, biHeight = -height, biPlanes = 1, biBitCount = 32,
        };
        return CreateDIBSection(canvas, ref header, 0, out bits, IntPtr.Zero, 0);
    }

    /// <summary>La vuelve a pintar, en ese sitio y con ese tamaño.</summary>
    public static bool Paint(IntPtr window, int left, int top, int width, int height, int[] pixels)
    {
        var canvas = CreateCompatibleDC(IntPtr.Zero);
        var bitmap = Section(canvas, width, height, out var bits);
        if (bitmap == IntPtr.Zero)
        {
            DeleteDC(canvas);
            return false;
        }
        var previous = SelectObject(canvas, bitmap);
        try
        {
            Marshal.Copy(pixels, 0, bits, width * height);
            var position = new Win32.POINT { X = left, Y = top };
            var size = new Win32.POINT { X = width, Y = height };
            var origin = new Win32.POINT();
            var blend = 0x01FF0000;     // BLENDFUNCTION: AC_SRC_OVER, 0, 255, AC_SRC_ALPHA
            return UpdateLayeredWindow(window, IntPtr.Zero, ref position, ref size, canvas, ref origin, 0, ref blend, 2);
        }
        finally
        {
            SelectObject(canvas, previous);
            DeleteObject(bitmap);
            DeleteDC(canvas);
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    internal struct RECT
    {
        public int Left, Top, Right, Bottom;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct MONITORINFO
    {
        public int Size;
        public RECT Area, Work;
        public uint Flags;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct BITMAPINFOHEADER
    {
        public int biSize, biWidth, biHeight;
        public short biPlanes, biBitCount;
        public int biCompression, biSizeImage, biXPelsPerMeter, biYPelsPerMeter, biClrUsed, biClrImportant;
    }

    private delegate bool MonitorProc(IntPtr monitor, IntPtr canvas, ref RECT area, IntPtr data);

    [DllImport("user32.dll")]
    private static extern bool EnumDisplayMonitors(IntPtr canvas, IntPtr clip, MonitorProc visit, IntPtr data);

    [DllImport("shcore.dll")]
    private static extern int GetDpiForMonitor(IntPtr monitor, int type, out uint x, out uint y);

    [DllImport("user32.dll")]
    private static extern bool SetWindowDisplayAffinity(IntPtr window, uint affinity);

    [DllImport("user32.dll")]
    private static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint flags);

    [DllImport("user32.dll")]
    private static extern bool UpdateLayeredWindow(IntPtr window, IntPtr screen, ref Win32.POINT position, ref Win32.POINT size,
        IntPtr canvas, ref Win32.POINT origin, int key, ref int blend, int flags);

    [DllImport("gdi32.dll")]
    private static extern IntPtr CreateCompatibleDC(IntPtr canvas);

    [DllImport("gdi32.dll")]
    private static extern bool DeleteDC(IntPtr canvas);

    [DllImport("gdi32.dll")]
    private static extern IntPtr CreateDIBSection(IntPtr canvas, ref BITMAPINFOHEADER header, uint usage, out IntPtr bits,
        IntPtr section, uint offset);

    [DllImport("gdi32.dll")]
    private static extern IntPtr SelectObject(IntPtr canvas, IntPtr thing);

    [DllImport("gdi32.dll")]
    private static extern bool DeleteObject(IntPtr thing);

    [DllImport("user32.dll")]
    private static extern bool UpdateLayeredWindow(IntPtr window, IntPtr screen, IntPtr position, IntPtr size,
        IntPtr canvas, IntPtr origin, int key, ref int blend, int flags);

    [DllImport("user32.dll")]
    private static extern bool GetMonitorInfoW(IntPtr monitor, ref MONITORINFO info);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int DrawTextW(IntPtr canvas, string text, int length, ref RECT room, uint format);

    [DllImport("gdi32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr CreateFontW(int height, int width, int escapement, int orientation, int weight, uint italic,
        uint underline, uint strikeOut, uint charSet, uint precision, uint clip, uint quality, uint pitch, string face);

    [DllImport("gdi32.dll")]
    private static extern int SetBkMode(IntPtr canvas, int mode);

    [DllImport("gdi32.dll")]
    private static extern uint SetTextColor(IntPtr canvas, uint color);

    [DllImport("gdi32.dll")]
    private static extern bool GdiFlush();
}
