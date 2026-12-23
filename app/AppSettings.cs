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
    private static bool _checkUpdates;   // 改: 配布リポジトリ未定のため既定OFF（Updater.Repository参照）
    private static string _notifiedVersion = "";
    private static bool _mascot;
    private static string _mascotSize = "medium";
    private static int _mascotCustomPx = 112;   // el tamaño «custom», en píxeles a escala 100 %
    private static int? _mascotLeft, _mascotTop;
    private static string _quickKey = "ctrl+alt+m", _snipKey = "", _voiceKey = "", _actKey = "";
    private static bool _calls, _callHeadphones, _callVideo = true, _actOnly, _tenVoice, _micGate = true,
        _keepChatTarget;
    // El chat de la llamada: identificador y título del lateral elegido; vacío es el principal.
    // El título se guarda para enseñarlo aunque el motor aún no lo haya listado en este arranque.
    private static string _callChatId = "", _callChatTitle = "";
    private static string _screenshotWindowTitle = "", _screenshotWindowProcess = "";
    // Sin registrar: todo vacío y _ttsRegistered falso. No hay destino por defecto:
    // sin registro la lectura en voz alta no funciona aunque el interruptor esté encendido.
    private static string _ttsProvider = "", _ttsUrl = "",
        _ttsModel = "", _ttsVoice = "", _ttsInstructions = "";
    private static double _ttsSpeed = 1.0;
    private static bool _ttsRegistered;
    // El ajuste predefinido que eligió el dueño ("irodori", "custom"…): solo es
    // lo que enseña el desplegable, el motor no lo usa. Editar los valores no lo
    // cambia; vacío es un guardado antiguo sin elección y se deduce al arrancar.
    private static string _ttsPreset = "";
    // Comando para arrancar el servicio de voz local y si se arranca solo al leer
    // en voz alta. Solo se usa con direcciones de este PC; lo ejecuta el motor
    // con los permisos del dueño, solo desde la app (nunca desde Muse).
    private static string _ttsLaunchCommand = "";
    private static bool _ttsLaunchAuto;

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
                size.GetString() is "small" or "medium" or "large" or "custom")
            {
                _mascotSize = size.GetString()!;
            }
            if (saved.TryGetProperty("mascot_custom_px", out var customPx) &&
                customPx.ValueKind == JsonValueKind.Number && customPx.TryGetInt32(out var px))
            {
                _mascotCustomPx = Math.Clamp(px, MascotCustomMin, MascotCustomMax);
            }
            if (saved.TryGetProperty("mascot_left", out var left) && left.ValueKind == JsonValueKind.Number && left.TryGetInt32(out var x) &&
                saved.TryGetProperty("mascot_top", out var top) && top.ValueKind == JsonValueKind.Number && top.TryGetInt32(out var y))
            {
                (_mascotLeft, _mascotTop) = (x, y);
            }
            foreach (var (name, put) in new (string, Action<bool>)[] { ("calls", value => _calls = value),
                         ("call_headphones", value => _callHeadphones = value), ("call_video", value => _callVideo = value),
                         ("act_only", value => _actOnly = value), ("ten_voice", value => _tenVoice = value),
                         ("mic_gate", value => _micGate = value),
                         ("keep_chat_target", value => _keepChatTarget = value) })
            {
                if (saved.TryGetProperty(name, out var chosen) && chosen.ValueKind is JsonValueKind.True or JsonValueKind.False)
                {
                    put(chosen.GetBoolean());
                }
            }
            if (saved.TryGetProperty("call_chat_id", out var callChatId) &&
                callChatId.ValueKind == JsonValueKind.String)
            {
                _callChatId = callChatId.GetString()!;
            }
            if (saved.TryGetProperty("call_chat_title", out var callChatTitle) &&
                callChatTitle.ValueKind == JsonValueKind.String)
            {
                _callChatTitle = callChatTitle.GetString()!;
            }
            if (saved.TryGetProperty("screenshot_window_title", out var shotTitle) &&
                shotTitle.ValueKind == JsonValueKind.String)
            {
                _screenshotWindowTitle = shotTitle.GetString()!;
            }
            if (saved.TryGetProperty("screenshot_window_process", out var shotProcess) &&
                shotProcess.ValueKind == JsonValueKind.String)
            {
                _screenshotWindowProcess = shotProcess.GetString()!;
            }
            foreach (var (name, put) in new (string, Action<string>)[] { ("tts_provider", value => _ttsProvider = value),
                         ("tts_url", value => _ttsUrl = value), ("tts_model", value => _ttsModel = value),
                         ("tts_voice", value => _ttsVoice = value),
                         ("tts_instructions", value => _ttsInstructions = value),
                         ("tts_preset", value => _ttsPreset = value) })
            {
                if (saved.TryGetProperty(name, out var tts) && tts.ValueKind == JsonValueKind.String)
                {
                    put(tts.GetString()!);
                }
            }
            // Registrado solo si hay proveedor válido y dirección: un guardado parcial
            // o de una versión anterior sin registrar no cuenta como registro.
            _ttsRegistered = _ttsProvider is "minimax" or "openai" or "voicevox" &&
                _ttsUrl.Trim().Length > 0;
            if (!_ttsRegistered)
            {
                (_ttsProvider, _ttsUrl, _ttsModel, _ttsVoice, _ttsInstructions, _ttsPreset) =
                    ("", "", "", "", "", "");
            }
            else if (_ttsPreset is not ("custom" or "voicevox" or "aivis" or "irodori" or
                         "openai" or "minimax"))
            {
                _ttsPreset = "";    // desconocido: se deduce de los valores al arrancar
            }
            if (_ttsRegistered && saved.TryGetProperty("tts_speed", out var ttsSpeed) &&
                ttsSpeed.ValueKind == JsonValueKind.Number &&
                ttsSpeed.TryGetDouble(out var speed) && speed is >= 0.25 and <= 4.0)
            {
                _ttsSpeed = speed;
            }
            if (saved.TryGetProperty("tts_launch_command", out var launchCommand) &&
                launchCommand.ValueKind == JsonValueKind.String)
            {
                _ttsLaunchCommand = launchCommand.GetString()!;
            }
            if (saved.TryGetProperty("tts_launch_auto", out var launchAuto) &&
                launchAuto.ValueKind is JsonValueKind.True or JsonValueKind.False)
            {
                _ttsLaunchAuto = launchAuto.GetBoolean();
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

    /// <summary>"small", "medium", "large" o "custom" (el tamaño en píxeles de <see cref="MascotCustomPx"/>).</summary>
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
    public static int MascotPixels => _mascotSize switch
    {
        "small" => 72, "large" => 168, "custom" => _mascotCustomPx, _ => 112,
    };

    /// <summary>Los límites del tamaño a medida: ni tan pequeña que no se vea ni tan grande
    /// que tape media pantalla.</summary>
    public const int MascotCustomMin = 48, MascotCustomMax = 512;

    /// <summary>El tamaño a medida de la mascota, en píxeles a escala 100 %. Se aplica al momento
    /// si es el tamaño elegido.</summary>
    public static int MascotCustomPx
    {
        get => _mascotCustomPx;
        set
        {
            _mascotCustomPx = Math.Clamp(value, MascotCustomMin, MascotCustomMax);
            Save();
            MascotChanged?.Invoke();
        }
    }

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

    /// <summary>Leer en voz alta, con el servicio de voz registrado, las respuestas escritas durante
    /// «Solo actuar» (stream-companion). Apagado de fábrica. Se le manda al motor en cada arranque y al
    /// cambiarlo (<c>ten_voice_set</c>); la variable MUSEWIN_TEN_VOICE también lo enciende y manda
    /// sobre este apagado.</summary>
    public static bool TenVoice
    {
        get => _tenVoice;
        set
        {
            _tenVoice = value;
            Save();
        }
    }

    /// <summary>Cerrar el micrófono mientras suena la lectura en voz alta en «Solo actuar»
    /// con altavoces, para que Muse no se oiga a sí mismo. Encendido de fábrica (lo de
    /// siempre); se le manda al motor en cada arranque y al cambiarlo (<c>mic_gate_set</c>).</summary>
    public static bool MicGate
    {
        get => _micGate;
        set
        {
            _micGate = value;
            Save();
        }
    }

    /// <summary>通話が終わっても宛先チャットを維持する: クイックチャット・スクリーン
    /// ショット・吹き出しが選んだサイドチャットのまま残り、メインへ戻らない。
    /// Apagado de fábrica (lo de siempre); se le manda al motor en cada arranque y al
    /// cambiarlo (<c>keep_chat_target_set</c>), junto con el chat guardado.</summary>
    public static bool KeepChatTarget
    {
        get => _keepChatTarget;
        set
        {
            _keepChatTarget = value;
            Save();
        }
    }

    public static event Action? CallsChanged;

    /// <summary>En qué chat habla Muse durante la llamada de voz y «Solo actuar»: el lateral
    /// elegido en Configuración (identificador y título), o vacío para el principal. El título
    /// se guarda con él para enseñarlo aunque el motor aún no lo haya listado en este arranque.</summary>
    public static (string Id, string Title) CallChat
    {
        get => (_callChatId, _callChatTitle);
        set
        {
            (_callChatId, _callChatTitle) = value;
            Save();
        }
    }

    /// <summary>El servicio de voz registrado para leer en voz alta: proveedor ("minimax", "openai" o
    /// "voicevox"), dirección, modelo, voz, velocidad y el ajuste predefinido elegido
    /// (solo lo que enseña el desplegable; vacío si aún no se guardó ninguna elección).
    /// Sin registrar va todo vacío y <see cref="TtsRegistered"/> es falso: no hay destino
    /// por defecto y la lectura no funciona. La clave API no va aquí: la guarda el motor
    /// cifrada con DPAPI y esta app solo sabe si hay una guardada. Las variables
    /// MUSEWIN_TTS_* mandan sobre esto.</summary>
    public static (string Provider, string Url, string Model, string Voice, double Speed,
        string Instructions, string Preset) Tts
    {
        get => (_ttsProvider, _ttsUrl, _ttsModel, _ttsVoice, _ttsSpeed, _ttsInstructions,
            _ttsPreset);
        set
        {
            (_ttsProvider, _ttsUrl, _ttsModel, _ttsVoice, _ttsSpeed, _ttsInstructions,
                _ttsPreset) = value;
            if (_ttsPreset is not ("custom" or "voicevox" or "aivis" or "irodori" or
                    "openai" or "minimax"))
            {
                _ttsPreset = "";
            }
            _ttsRegistered = _ttsProvider is "minimax" or "openai" or "voicevox" &&
                _ttsUrl.Trim().Length > 0;
            if (!_ttsRegistered)
            {
                (_ttsProvider, _ttsUrl, _ttsModel, _ttsVoice, _ttsInstructions, _ttsPreset) =
                    ("", "", "", "", "", "");
            }
            Save();
        }
    }

    /// <summary>Si hay un servicio de voz registrado en los ajustes. Sin registrar no se
    /// guardan los campos tts_* y la lectura en voz alta no envía nada a ningún sitio.</summary>
    public static bool TtsRegistered => _ttsRegistered;

    /// <summary>Cómo arrancar el servicio de voz local: el comando que escribió el dueño
    /// en Configuración y si se arranca automáticamente cuando la lectura en voz alta
    /// está encendida (apagado de fábrica). Solo vale con direcciones de este PC
    /// (127.0.0.1, localhost, ::1); con una dirección de internet no se arranca nada.
    /// El comando se ejecuta con los permisos del dueño y solo desde la app: Muse no
    /// puede escribirlo ni ejecutarlo. No pongas claves API en el comando.</summary>
    public static (string Command, bool Auto) TtsLaunch
    {
        get => (_ttsLaunchCommand, _ttsLaunchAuto);
        set
        {
            (_ttsLaunchCommand, _ttsLaunchAuto) = value;
            Save();
        }
    }

    /// <summary>La ventana que se fotografía al mandar una foto de la pantalla (stream-companion):
    /// título exacto y proceso, como se eligió en Configuración. Título vacío es la pantalla
    /// principal entera. Si la ventana elegida ya no está, el motor no fotografía la pantalla
    /// entera en su lugar: lo dice y no manda nada.</summary>
    public static (string Title, string Process) ScreenshotWindow
    {
        get => (_screenshotWindowTitle, _screenshotWindowProcess);
        set
        {
            (_screenshotWindowTitle, _screenshotWindowProcess) = value;
            Save();
        }
    }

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
            var saved = new Dictionary<string, object?>
            {
                ["keep_in_tray"] = _keepInTray, ["notify_messages"] = _notifyMessages,
                ["language"] = _language, ["theme"] = _theme,
                ["check_updates"] = _checkUpdates, ["notified_version"] = _notifiedVersion,
                ["mascot"] = _mascot, ["mascot_size"] = _mascotSize,
                ["mascot_custom_px"] = _mascotCustomPx,
                ["mascot_left"] = _mascotLeft, ["mascot_top"] = _mascotTop,
                ["quick_key"] = _quickKey, ["snip_key"] = _snipKey,
                ["voice_key"] = _voiceKey, ["act_key"] = _actKey,
                ["calls"] = _calls, ["call_headphones"] = _callHeadphones,
                ["call_video"] = _callVideo, ["act_only"] = _actOnly,
                ["ten_voice"] = _tenVoice, ["mic_gate"] = _micGate,
                ["keep_chat_target"] = _keepChatTarget,
                ["call_chat_id"] = _callChatId, ["call_chat_title"] = _callChatTitle,
                ["screenshot_window_title"] = _screenshotWindowTitle,
                ["screenshot_window_process"] = _screenshotWindowProcess,
            };
            if (_ttsRegistered)
            {
                // Solo con registro: sin él, guardar otros ajustes no debe crear un
                // registro fantasma que el motor lea como servicio elegido.
                saved["tts_provider"] = _ttsProvider;
                saved["tts_url"] = _ttsUrl;
                saved["tts_model"] = _ttsModel;
                saved["tts_voice"] = _ttsVoice;
                saved["tts_speed"] = _ttsSpeed;
                saved["tts_instructions"] = _ttsInstructions;
                if (_ttsPreset.Length > 0)
                {
                    saved["tts_preset"] = _ttsPreset;
                }
                saved["tts_launch_command"] = _ttsLaunchCommand;
                saved["tts_launch_auto"] = _ttsLaunchAuto;
            }
            System.IO.File.WriteAllText(File, JsonSerializer.Serialize(saved));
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
