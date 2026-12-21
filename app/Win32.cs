using System.Runtime.InteropServices;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Windows.Graphics;

namespace MuseWindows;

/// <summary>Lo poco de Win32 que WinUI 3 no ofrece: foco, tamaño en píxeles reales y el icono de bandeja.</summary>
internal static class Win32
{
    public const int WM_DESTROY = 0x0002;
    public const int WM_LBUTTONUP = 0x0202;
    public const int WM_LBUTTONDBLCLK = 0x0203;
    public const int WM_RBUTTONUP = 0x0205;
    public const int WM_APP = 0x8000;

    public const int NIM_ADD = 0, NIM_MODIFY = 1, NIM_DELETE = 2;
    public const int NIF_MESSAGE = 1, NIF_ICON = 2, NIF_TIP = 4, NIF_INFO = 0x10;
    public const int NIIF_USER = 4, NIIF_LARGE_ICON = 0x20, NIIF_RESPECT_QUIET_TIME = 0x80;
    public const int NIN_BALLOONUSERCLICK = 0x0405;
    public const int MF_STRING = 0, MF_SEPARATOR = 0x800;
    public const int TPM_RIGHTBUTTON = 0x2, TPM_NONOTIFY = 0x80, TPM_RETURNCMD = 0x100;
    public const int IMAGE_ICON = 1, LR_LOADFROMFILE = 0x10, SM_CXSMICON = 49, SM_CYSMICON = 50, SM_CXICON = 11, SM_CYICON = 12;

    public delegate IntPtr WndProc(IntPtr hwnd, uint message, IntPtr wParam, IntPtr lParam);

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct WNDCLASSEX
    {
        public int cbSize;
        public int style;
        public IntPtr lpfnWndProc;
        public int cbClsExtra;
        public int cbWndExtra;
        public IntPtr hInstance;
        public IntPtr hIcon;
        public IntPtr hCursor;
        public IntPtr hbrBackground;
        public string? lpszMenuName;
        public string lpszClassName;
        public IntPtr hIconSm;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct NOTIFYICONDATA
    {
        public int cbSize;
        public IntPtr hWnd;
        public int uID;
        public int uFlags;
        public int uCallbackMessage;
        public IntPtr hIcon;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string szTip;
        public int dwState;
        public int dwStateMask;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string szInfo;
        public int uVersion;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 64)] public string szInfoTitle;
        public int dwInfoFlags;
        public Guid guidItem;
        public IntPtr hBalloonIcon;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct POINT
    {
        public int X;
        public int Y;
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern ushort RegisterClassExW(ref WNDCLASSEX windowClass);

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr CreateWindowExW(int exStyle, string className, string windowName, int style,
        int x, int y, int width, int height, IntPtr parent, IntPtr menu, IntPtr instance, IntPtr param);

    [DllImport("user32.dll")]
    public static extern IntPtr DefWindowProcW(IntPtr hwnd, uint message, IntPtr wParam, IntPtr lParam);

    public const uint WM_DROPFILES = 0x0233;

    /// <summary>La ventana acepta archivos arrastrados desde el Explorador (le llegan con WM_DROPFILES).</summary>
    [DllImport("shell32.dll")]
    public static extern void DragAcceptFiles(IntPtr hwnd, bool accept);

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    public static extern uint DragQueryFileW(IntPtr drop, uint index, char[]? name, uint size);

    [DllImport("shell32.dll")]
    public static extern void DragFinish(IntPtr drop);

    /// <summary>Los archivos de un WM_DROPFILES, que queda cerrado.</summary>
    public static List<string> DroppedFiles(IntPtr drop)
    {
        var files = new List<string>();
        try
        {
            var count = DragQueryFileW(drop, 0xFFFFFFFF, null, 0);
            for (uint index = 0; index < count && index < 64; index++)
            {
                var length = DragQueryFileW(drop, index, null, 0);
                if (length is 0 or > 32000) continue;
                var name = new char[length + 1];
                var written = DragQueryFileW(drop, index, name, (uint)name.Length);
                if (written > 0) files.Add(new string(name, 0, (int)written));
            }
        }
        finally
        {
            DragFinish(drop);
        }
        return files;
    }

    [DllImport("user32.dll")]
    public static extern bool DestroyWindow(IntPtr hwnd);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern uint RegisterWindowMessageW(string name);

    [DllImport("user32.dll")]
    public static extern bool SetForegroundWindow(IntPtr hwnd);

    [DllImport("user32.dll")]
    public static extern uint GetDpiForWindow(IntPtr hwnd);

    [DllImport("user32.dll")]
    public static extern bool GetCursorPos(out POINT point);

    [DllImport("user32.dll")]
    public static extern int GetSystemMetrics(int index);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern IntPtr LoadImageW(IntPtr instance, string name, int type, int width, int height, int load);

    [DllImport("user32.dll")]
    public static extern bool DestroyIcon(IntPtr icon);

    [DllImport("user32.dll")]
    public static extern IntPtr CreatePopupMenu();

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern bool AppendMenuW(IntPtr menu, int flags, nint id, string? text);

    [DllImport("user32.dll")]
    public static extern int TrackPopupMenuEx(IntPtr menu, int flags, int x, int y, IntPtr hwnd, IntPtr parameters);

    [DllImport("user32.dll")]
    public static extern bool DestroyMenu(IntPtr menu);

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    public static extern bool Shell_NotifyIconW(int message, ref NOTIFYICONDATA data);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    public static extern IntPtr GetModuleHandleW(string? name);

    [DllImport("user32.dll")]
    public static extern IntPtr GetForegroundWindow();

    // Atajos de teclado que valen desde cualquier programa.
    public const int WM_HOTKEY = 0x0312;
    public const uint MOD_NOREPEAT = 0x4000;

    [DllImport("user32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool RegisterHotKey(IntPtr hwnd, int id, uint modifiers, uint key);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool UnregisterHotKey(IntPtr hwnd, int id);

    [DllImport("user32.dll")]
    public static extern uint GetClipboardSequenceNumber();

    [DllImport("user32.dll")]
    public static extern short GetAsyncKeyState(int key);

    [DllImport("user32.dll")]
    public static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint process);

    [StructLayout(LayoutKind.Sequential)]
    public struct KEYBDINPUT
    {
        public ushort Key, Scan;
        public uint Flags, Time;
        public IntPtr Extra;
        private readonly long _room;        // INPUT es tan grande como su variante mayor (la del ratón)
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct INPUT
    {
        public uint Type;
        public KEYBDINPUT Keyboard;
    }

    [DllImport("user32.dll", SetLastError = true)]
    public static extern uint SendInput(uint count, INPUT[] inputs, int size);

    /// <summary>Pulsa y suelta una combinación de teclas, como si el dueño la pulsara.</summary>
    public static void Press(params ushort[] keys)
    {
        var inputs = new List<INPUT>();
        foreach (var key in keys) inputs.Add(new INPUT { Type = 1, Keyboard = new KEYBDINPUT { Key = key } });
        foreach (var key in keys.Reverse()) inputs.Add(new INPUT { Type = 1, Keyboard = new KEYBDINPUT { Key = key, Flags = 0x2 } });
        SendInput((uint)inputs.Count, [.. inputs], Marshal.SizeOf<INPUT>());
    }

    // Sin nombre público en uxtheme.dll: es como el Explorador y el Bloc de notas
    // ponen sus menús clásicos en oscuro (Windows 10 1903 en adelante).
    [DllImport("uxtheme.dll", EntryPoint = "#135")]
    private static extern int SetPreferredAppMode(int mode);

    [DllImport("uxtheme.dll", EntryPoint = "#136")]
    private static extern void FlushMenuThemes();

    /// <summary>Los menús de Win32 (el del icono junto al reloj) siguen el modo claro u oscuro de Windows.</summary>
    public static void LetMenusFollowTheTheme()
    {
        try
        {
            SetPreferredAppMode(1);     // AllowDark: oscuro cuando Windows lo está
            FlushMenuThemes();
        }
        catch (Exception error) when (error is EntryPointNotFoundException or DllNotFoundException)
        {
            // Un Windows que no lo trae: el menú se queda claro.
        }
    }

    public static IntPtr Handle(Window window) => WinRT.Interop.WindowNative.GetWindowHandle(window);

    /// <summary>Tamaño en píxeles independientes de la escala, centrada en su pantalla.</summary>
    public static void ResizeAndCenter(Window window, int width, int height)
    {
        var scale = GetDpiForWindow(Handle(window)) / 96.0;
        var area = DisplayArea.GetFromWindowId(window.AppWindow.Id, DisplayAreaFallback.Primary).WorkArea;
        var size = new SizeInt32(
            Math.Min((int)(width * scale), area.Width), Math.Min((int)(height * scale), area.Height));
        window.AppWindow.MoveAndResize(new RectInt32(
            area.X + (area.Width - size.Width) / 2, area.Y + (area.Height - size.Height) / 2,
            size.Width, size.Height));
    }

    /// <summary>Que no se pueda encoger por debajo de ese tamaño (en píxeles independientes de la escala): más pequeña,
    /// la app se desfigura y no se puede trabajar. Nunca más que la pantalla en la que está, y se recalcula si la
    /// llevan a otra con otra escala.</summary>
    public static void KeepAtLeast(Window window, int width, int height)
    {
        void Apply()
        {
            if (window.AppWindow.Presenter is not OverlappedPresenter presenter)
            {
                return;
            }
            var scale = GetDpiForWindow(Handle(window)) / 96.0;
            var area = DisplayArea.GetFromWindowId(window.AppWindow.Id, DisplayAreaFallback.Primary).WorkArea;
            int wide = Math.Min((int)(width * scale), area.Width), high = Math.Min((int)(height * scale), area.Height);
            if (presenter.PreferredMinimumWidth != wide)
            {
                presenter.PreferredMinimumWidth = wide;
            }
            if (presenter.PreferredMinimumHeight != high)
            {
                presenter.PreferredMinimumHeight = high;
            }
        }
        Apply();
        window.AppWindow.Changed += (_, change) =>
        {
            if (change.DidPositionChange)
            {
                Apply();
            }
        };
    }
}
