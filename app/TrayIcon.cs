using System.Runtime.InteropServices;

namespace MuseWindows;

/// <summary>
/// El icono junto al reloj. WinUI 3 no trae uno, así que se usa Shell_NotifyIcon
/// con una ventana oculta que recibe sus clics.
/// </summary>
internal sealed class TrayIcon : IDisposable
{
    private const int CallbackMessage = Win32.WM_APP + 1;
    private const string ClassName = "MuseWindowsTray";

    private readonly Win32.WndProc _procedure;   // el delegado debe vivir tanto como la ventana
    private readonly IntPtr _window;
    private readonly IntPtr _icon;
    private readonly IntPtr _bigIcon;
    private readonly uint _taskbarCreated;
    private Win32.NOTIFYICONDATA _data;
    private bool _disposed;

    /// <summary>Clic izquierdo en el icono.</summary>
    public event Action? Opened;

    /// <summary>Clic derecho: quien escucha llama a <see cref="ShowMenu"/>.</summary>
    public event Action? MenuRequested;

    /// <summary>Clic en un aviso de <see cref="Notify"/>.</summary>
    public event Action? NotificationClicked;

    /// <summary>El dueño pulsó uno de los atajos de teclado (<see cref="HotKeys"/>): cuál.</summary>
    public event Action<int>? HotKeyPressed;

    /// <summary>Pone (o quita, con una combinación vacía) un atajo que vale desde cualquier programa.
    /// False si Windows no lo deja: otro programa ya usa esa combinación.</summary>
    public bool SetHotKey(int id, string keys)
    {
        if (_disposed) return false;
        Win32.UnregisterHotKey(_window, id);
        return HotKeys.Parse(keys) is not var (modifiers, key) || Win32.RegisterHotKey(_window, id, modifiers | Win32.MOD_NOREPEAT, key);
    }

    public TrayIcon(string iconPath, string tooltip)
    {
        _procedure = WindowProcedure;
        var instance = Win32.GetModuleHandleW(null);
        var windowClass = new Win32.WNDCLASSEX
        {
            cbSize = Marshal.SizeOf<Win32.WNDCLASSEX>(),
            lpfnWndProc = Marshal.GetFunctionPointerForDelegate(_procedure),
            hInstance = instance,
            lpszClassName = ClassName,
        };
        Win32.RegisterClassExW(ref windowClass);
        _window = Win32.CreateWindowExW(0, ClassName, "", 0, 0, 0, 0, 0, IntPtr.Zero, IntPtr.Zero, instance, IntPtr.Zero);
        // El Explorador avisa con este mensaje cuando se reinicia y hay que volver a poner el icono.
        _taskbarCreated = Win32.RegisterWindowMessageW("TaskbarCreated");
        _icon = Win32.LoadImageW(IntPtr.Zero, iconPath, Win32.IMAGE_ICON,
            Win32.GetSystemMetrics(Win32.SM_CXSMICON), Win32.GetSystemMetrics(Win32.SM_CYSMICON),
            Win32.LR_LOADFROMFILE);
        _bigIcon = Win32.LoadImageW(IntPtr.Zero, iconPath, Win32.IMAGE_ICON,
            Win32.GetSystemMetrics(Win32.SM_CXICON), Win32.GetSystemMetrics(Win32.SM_CYICON),
            Win32.LR_LOADFROMFILE);
        _data = new Win32.NOTIFYICONDATA
        {
            cbSize = Marshal.SizeOf<Win32.NOTIFYICONDATA>(),
            hWnd = _window,
            uID = 1,
            uFlags = Win32.NIF_MESSAGE | Win32.NIF_ICON | Win32.NIF_TIP,
            uCallbackMessage = CallbackMessage,
            hIcon = _icon,
            szTip = Shorten(tooltip),
            szInfo = "",
            szInfoTitle = "",
        };
        Win32.Shell_NotifyIconW(Win32.NIM_ADD, ref _data);
    }

    public void SetTooltip(string tooltip)
    {
        if (_disposed)
        {
            return;
        }
        _data.szTip = Shorten(tooltip);
        Win32.Shell_NotifyIconW(Win32.NIM_MODIFY, ref _data);
    }

    /// <summary>Un aviso de Windows con el icono de la app. Respeta «No molestar».</summary>
    public void Notify(string title, string text)
    {
        if (_disposed)
        {
            return;
        }
        var notice = _data;
        notice.uFlags |= Win32.NIF_INFO;
        notice.szInfoTitle = title.Length <= 63 ? title : title[..63];
        notice.szInfo = text.Length <= 255 ? text : text[..254] + "…";
        notice.dwInfoFlags = Win32.NIIF_USER | Win32.NIIF_LARGE_ICON | Win32.NIIF_RESPECT_QUIET_TIME;
        notice.hBalloonIcon = _bigIcon;
        Win32.Shell_NotifyIconW(Win32.NIM_MODIFY, ref notice);
    }

    /// <summary>Muestra el menú junto al cursor y devuelve el id elegido (0 si se cierra sin elegir).
    /// Un elemento con id 0 es un separador; uno con id negativo no sale (lo que ahora no toca).</summary>
    public int ShowMenu(params (int Id, string Text)[] items)
    {
        var menu = Win32.CreatePopupMenu();
        try
        {
            foreach (var (id, text) in items.Where(item => item.Id >= 0))
            {
                Win32.AppendMenuW(menu, id == 0 ? Win32.MF_SEPARATOR : Win32.MF_STRING, id, id == 0 ? null : text);
            }
            Win32.GetCursorPos(out var cursor);
            // Sin esto el menú no se cierra al hacer clic fuera.
            Win32.SetForegroundWindow(_window);
            return Win32.TrackPopupMenuEx(menu,
                Win32.TPM_RETURNCMD | Win32.TPM_NONOTIFY | Win32.TPM_RIGHTBUTTON,
                cursor.X, cursor.Y, _window, IntPtr.Zero);
        }
        finally
        {
            Win32.DestroyMenu(menu);
        }
    }

    private IntPtr WindowProcedure(IntPtr hwnd, uint message, IntPtr wParam, IntPtr lParam)
    {
        if (message == CallbackMessage)
        {
            switch ((int)lParam & 0xFFFF)
            {
                case Win32.WM_LBUTTONUP:
                case Win32.WM_LBUTTONDBLCLK:
                    Opened?.Invoke();
                    break;
                case Win32.WM_RBUTTONUP:
                    MenuRequested?.Invoke();
                    break;
                case Win32.NIN_BALLOONUSERCLICK:
                    NotificationClicked?.Invoke();
                    break;
            }
            return IntPtr.Zero;
        }
        if (message == Win32.WM_HOTKEY)
        {
            HotKeyPressed?.Invoke((int)wParam);
            return IntPtr.Zero;
        }
        if (message == _taskbarCreated && !_disposed)
        {
            Win32.Shell_NotifyIconW(Win32.NIM_ADD, ref _data);
        }
        return Win32.DefWindowProcW(hwnd, message, wParam, lParam);
    }

    private static string Shorten(string text) => text.Length <= 127 ? text : text[..127];

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }
        _disposed = true;
        foreach (var id in new[] { HotKeys.Quick, HotKeys.Snip, HotKeys.Voice }) Win32.UnregisterHotKey(_window, id);
        Win32.Shell_NotifyIconW(Win32.NIM_DELETE, ref _data);
        Win32.DestroyWindow(_window);
        if (_icon != IntPtr.Zero)
        {
            Win32.DestroyIcon(_icon);
        }
        if (_bigIcon != IntPtr.Zero)
        {
            Win32.DestroyIcon(_bigIcon);
        }
    }
}
