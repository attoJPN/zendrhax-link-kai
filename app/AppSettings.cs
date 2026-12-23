using System.Text.Json;
using Microsoft.Win32;

namespace MuseWindows;

/// <summary>Los ajustes de la app que no son permisos: inicio con Windows, qué pasa al cerrar la ventana, idioma, avisos y actualizaciones.</summary>
public static class AppSettings
{
    private const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    private const string RunName = "MuseWindows";

    private static readonly string File = Path.Combine(Paths.Data, "app-settings.json");
    private static bool _keepInTray = true;
    private static bool _notifyMessages = true;
    private static string _language = Loc.Auto;
    private static string _theme = "system";
    private static bool _checkUpdates = true;
    private static string _notifiedVersion = "";
    private static bool _mascot;
    private static string _mascotSize = "medium";
    private static int? _mascotLeft, _mascotTop;
    private static string _quickKey = "ctrl+alt+m", _snipKey = "", _voiceKey = "", _actKey = "";
    private static bool _calls, _callHeadphones, _callVideo = true, _actOnly;

    /// <summary>Lo que Windows ejecuta al iniciar sesión: la app, directa a la bandeja.</summary>
    private static string StartupCommand => $"\"{Environment.ProcessPath}\" --tray";

    public static void Load()
    {
        try
        {
            using var document = JsonDocument.Parse(System.IO.File.ReadAllText(File));
            var saved = document.RootElement;
            if (saved.TryGetProperty("keep_in_tray", out var keep) &&
                keep.ValueKind is JsonValueKind.True or JsonValueKind.False)
            {
                _keepInTray = keep.GetBoolean();
            }
            if (saved.TryGetProperty("notify_messages", out var notify) &&
                notify.ValueKind is JsonValueKind.True or JsonValueKind.False)
            {
                _notifyMessages = notify.GetBoolean();
            }
            if (saved.TryGetProperty("theme", out var theme) && theme.ValueKind == JsonValueKind.String &&
                theme.GetString() is "light" or "dark")
            {
                _theme = theme.GetString()!;
            }
            if (saved.TryGetProperty("language", out var language) &&
                language.GetString() is Loc.Spanish or Loc.English or Loc.Japanese)
            {
                _language = language.GetString()!;
            }
            if (saved.TryGetProperty("check_updates", out var updates) &&
                updates.ValueKind is JsonValueKind.True or JsonValueKind.False)
            {
                _checkUpdates = updates.GetBoolean();
            }
            if (saved.TryGetProperty("notified_version", out var notified) &&
                notified.ValueKind is JsonValueKind.String)
            {
                _notifiedVersion = notified.GetString()!;
            }
            if (saved.TryGetProperty("mascot", out var mascot) && mascot.ValueKind is JsonValueKind.True or JsonValueKind.False)
            {
                _mascot = mascot.GetBoolean();
            }
            if (saved.TryGetProperty("mascot_size", out var size) && size.ValueKind == JsonValueKind.String &&
                size.GetString() is "small" or "medium" or "large")
            {
                _mascotSize = size.GetString()!;
            }
            if (saved.TryGetProperty("mascot_left", out var left) && left.ValueKind == JsonValueKind.Number && left.TryGetInt32(out var x) &&
                saved.TryGetProperty("mascot_top", out var top) && top.ValueKind == JsonValueKind.Number && top.TryGetInt32(out var y))
            {
                (_mascotLeft, _mascotTop) = (x, y);
            }
            foreach (var (name, put) in new (string, Action<bool>)[] { ("calls", value => _calls = value),
                         ("call_headphones", value => _callHeadphones = value), ("call_video", value => _callVideo = value),
                         ("act_only", value => _actOnly = value) })
            {
                if (saved.TryGetProperty(name, out var chosen) && chosen.ValueKind is JsonValueKind.True or JsonValueKind.False)
                {
                    put(chosen.GetBoolean());
                }
            }
            foreach (var (name, put) in new (string, Action<string>)[] { ("quick_key", value => _quickKey = value),
                         ("snip_key", value => _snipKey = value), ("voice_key", value => _voiceKey = value),
                         ("act_key", value => _actKey = value) })
            {
                if (saved.TryGetProperty(name, out var keys) && keys.ValueKind == JsonValueKind.String
                    && (keys.GetString() is "" || HotKeys.Parse(keys.GetString()) is not null))
                {
                    put(keys.GetString()!);
                }
            }
        }
        catch (Exception error) when (error is IOException or JsonException or UnauthorizedAccessException)
        {
        }
        // Si la app se movió de carpeta, el inicio con Windows debe apuntar a la nueva.
        if (StartWithWindows && !string.Equals(ReadStartup(), StartupCommand, StringComparison.OrdinalIgnoreCase))
        {
            StartWithWindows = true;
        }
    }

    /// <summary>Al cerrar la ventana, la app sigue en la bandeja con el PC conectado.</summary>
    public static bool KeepInTray
    {
        get => _keepInTray;
        set
        {
            _keepInTray = value;
            Save();
        }
    }

    /// <summary>Un aviso de Windows cuando Muse escribe y su ventana no está delante.</summary>
    public static bool NotifyMessages
    {
        get => _notifyMessages;
        set
        {
            _notifyMessages = value;
            Save();
        }
    }

    /// <summary>"auto" (el de Windows), "es", "en" o "ja". Se aplica al arrancar la app.</summary>
    public static string Language
    {
        get => _language;
        set
        {
            _language = value;
            Save();
        }
    }

    public static string Theme
    {
        get => _theme;
        set
        {
            _theme = value;
            Save();
            ThemeChanged?.Invoke();
        }
    }

    public static event Action? ThemeChanged;

    public static void ApplyTheme(Microsoft.UI.Xaml.Window window)
    {
        void Update()
        {
            ((Microsoft.UI.Xaml.FrameworkElement)window.Content).RequestedTheme = Theme switch
            {
                "light" => Microsoft.UI.Xaml.ElementTheme.Light,
                "dark" => Microsoft.UI.Xaml.ElementTheme.Dark,
                _ => Microsoft.UI.Xaml.ElementTheme.Default,
            };
            // Minimizar, maximizar y cerrar los pinta Windows: sin esto, en claro sobre un Windows oscuro no se ven.
            window.AppWindow.TitleBar.PreferredTheme = Theme switch
            {
                "light" => Microsoft.UI.Windowing.TitleBarTheme.Light,
                "dark" => Microsoft.UI.Windowing.TitleBarTheme.Dark,
                _ => Microsoft.UI.Windowing.TitleBarTheme.UseDefaultAppMode,
            };
        }
        Update();
        ThemeChanged += Update;
        window.Closed += (_, _) => ThemeChanged -= Update;
    }

    private static readonly Windows.UI.ViewManagement.AccessibilitySettings Accessibility = new();

    /// <summary>Un color de la app («Accent», «Red»…) según el tema del control que lo usa, que puede no ser el de Windows.</summary>
    public static Microsoft.UI.Xaml.Media.Brush LinkBrush(this Microsoft.UI.Xaml.FrameworkElement owner, string name)
    {
        var theme = Accessibility.HighContrast ? "HighContrast"
            : owner.ActualTheme == Microsoft.UI.Xaml.ElementTheme.Dark ? "Default" : "Light";
        var colors = (Microsoft.UI.Xaml.ResourceDictionary)Microsoft.UI.Xaml.Application.Current.Resources.ThemeDictionaries[theme];
        return (Microsoft.UI.Xaml.Media.Brush)colors["Link" + name];
    }

    /// <summary>Un aviso no hereda el tema de la ventana en la que sale: hay que dárselo.</summary>
    public static Windows.Foundation.IAsyncOperation<Microsoft.UI.Xaml.Controls.ContentDialogResult> ShowThemed(
        this Microsoft.UI.Xaml.Controls.ContentDialog dialog)
    {
        if (dialog.XamlRoot?.Content is Microsoft.UI.Xaml.FrameworkElement root)
        {
            dialog.RequestedTheme = root.ActualTheme;
        }
        return dialog.ShowAsync();
    }

    /// <summary>Preguntar a GitHub, una vez al día, si hay una versión nueva de la app.</summary>
    public static bool CheckUpdates
    {
        get => _checkUpdates;
        set
        {
            _checkUpdates = value;
            Save();
        }
    }

    /// <summary>La versión nueva de la que ya se avisó, para no repetir el aviso.</summary>
    public static string NotifiedVersion
    {
        get => _notifiedVersion;
        set
        {
            _notifiedVersion = value;
            Save();
        }
    }

    /// <summary>La mascota suelta en el escritorio cuando la ventana no está a la vista.</summary>
    public static bool Mascot
    {
        get => _mascot;
        set
        {
            _mascot = value;
            Save();
            MascotChanged?.Invoke();
        }
    }

    /// <summary>"small", "medium" o "large".</summary>
    public static string MascotSize
    {
        get => _mascotSize;
        set
        {
            _mascotSize = value;
            Save();
            MascotChanged?.Invoke();
        }
    }

    /// <summary>Lo que mide, en píxeles a escala 100 %.</summary>
    public static int MascotPixels => _mascotSize switch { "small" => 72, "large" => 168, _ => 112 };

    public static event Action? MascotChanged;

    /// <summary>El atajo que abre el chat rápido desde cualquier programa; vacío es apagado.</summary>
    public static string QuickKey { get => _quickKey; set => SetKey(ref _quickKey, value); }

    /// <summary>El que recorta un trozo de pantalla para preguntarle a Muse por él.</summary>
    public static string SnipKey { get => _snipKey; set => SetKey(ref _snipKey, value); }

    /// <summary>El que abre el chat rápido ya dictando con la voz.</summary>
    public static string VoiceKey { get => _voiceKey; set => SetKey(ref _voiceKey, value); }

    public static event Action? HotKeysChanged;

    /// <summary>La llamada de voz con Muse desde el chat rápido. Apagada de fábrica: durante una llamada el micrófono
    /// de este PC se envía a Muse.</summary>
    public static bool Calls
    {
        get => _calls;
        set
        {
            _calls = value;
            Save();
            CallsChanged?.Invoke();
        }
    }

    /// <summary>El dueño oye a Muse por auriculares: el micrófono sigue abierto mientras Muse habla y puede interrumpirle.</summary>
    public static bool CallHeadphones
    {
        get => _callHeadphones;
        set
        {
            _callHeadphones = value;
            Save();
        }
    }

    /// <summary>En la llamada, la mascota enseña el vídeo en directo de Muse hablando. Baja de Muse; de aquí no sube
    /// ninguna imagen.</summary>
    public static bool CallVideo
    {
        get => _callVideo;
        set
        {
            _callVideo = value;
            Save();
        }
    }

    /// <summary>El modo «Solo actuar»: una llamada callada en la que Muse escucha y hace lo que se le dice, sin que
    /// su voz suene. Apagado de fábrica: mientras está abierto, el micrófono de este PC se envía a Muse.</summary>
    public static bool ActOnly
    {
        get => _actOnly;
        set
        {
            _actOnly = value;
            Save();
            CallsChanged?.Invoke();
            HotKeysChanged?.Invoke();       // su atajo solo vale con el modo encendido
        }
    }

    /// <summary>El atajo que abre «Solo actuar», y lo cierra si está abierto.</summary>
    public static string ActKey { get => _actKey; set => SetKey(ref _actKey, value); }

    public static event Action? CallsChanged;

    private static void SetKey(ref string held, string value)
    {
        if (value.Length > 0 && HotKeys.Parse(value) is null) return;
        held = value;
        Save();
        HotKeysChanged?.Invoke();
    }

    /// <summary>Dónde la dejó el dueño; null si nunca la movió.</summary>
    public static (int? Left, int? Top) MascotPlace
    {
        get => (_mascotLeft, _mascotTop);
        set
        {
            (_mascotLeft, _mascotTop) = value;
            Save();
        }
    }

    private static void Save()
    {
        try
        {
            System.IO.File.WriteAllText(File, JsonSerializer.Serialize(new
            {
                keep_in_tray = _keepInTray, notify_messages = _notifyMessages, language = _language, theme = _theme,
                check_updates = _checkUpdates, notified_version = _notifiedVersion,
                mascot = _mascot, mascot_size = _mascotSize, mascot_left = _mascotLeft, mascot_top = _mascotTop,
                quick_key = _quickKey, snip_key = _snipKey, voice_key = _voiceKey, act_key = _actKey,
                calls = _calls, call_headphones = _callHeadphones, call_video = _callVideo, act_only = _actOnly,
            }));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            Paths.LogAppError(error);
        }
    }

    /// <summary>Solo para este usuario de Windows; no necesita permisos de administrador.</summary>
    public static bool StartWithWindows
    {
        get => ReadStartup() is not null;
        set
        {
            try
            {
                using var key = Registry.CurrentUser.CreateSubKey(RunKey);
                if (value)
                {
                    key.SetValue(RunName, StartupCommand);
                }
                else
                {
                    key.DeleteValue(RunName, throwOnMissingValue: false);
                }
            }
            catch (Exception error) when (error is UnauthorizedAccessException or IOException or System.Security.SecurityException)
            {
                Paths.LogAppError(error);
            }
        }
    }

    private static string? ReadStartup()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(RunKey);
            return key?.GetValue(RunName) as string;
        }
        catch (Exception error) when (error is UnauthorizedAccessException or IOException or System.Security.SecurityException)
        {
            return null;
        }
    }
}
