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

    private static SettingsFile _file = null!;

    /// <summary>El archivo de ajustes venía estropeado o no se dejó leer: algunos han vuelto a lo de fábrica.</summary>
    public static bool Recovered { get; private set; }

    /// <summary>Lo último que se cambió no se pudo guardar: vale solo hasta cerrar la app.</summary>
    public static bool Unsaved => _file.Unsaved;

    /// <summary>Un cambio se quedó sin guardar, o por fin se guardó.</summary>
    public static event Action? SavedChanged;

    public static void Load()
    {
        var saved = _file = SettingsFile.Open(File, Paths.LogAppError);
        _keepInTray = saved.Flag("keep_in_tray", _keepInTray);
        _theme = saved.Text("theme", _theme, value => value is "light" or "dark");
        _language = saved.Text("language", _language, value => value is Loc.Spanish or Loc.English or Loc.Japanese);
        _checkUpdates = saved.Flag("check_updates", _checkUpdates);
        _notifiedVersion = saved.Text("notified_version", _notifiedVersion, _ => true);
        _mascot = saved.Flag("mascot", _mascot);
        _mascotSize = saved.Text("mascot_size", _mascotSize, value => value is "small" or "medium" or "large" or "custom");
        if (saved.Number("mascot_custom_px") is { } customPx) _mascotCustomPx = Math.Clamp(customPx, MascotCustomMin, MascotCustomMax);
        if (saved.Number("mascot_left") is { } left && saved.Number("mascot_top") is { } top) (_mascotLeft, _mascotTop) = (left, top);
        _calls = saved.Flag("calls", _calls);
        _callHeadphones = saved.Flag("call_headphones", _callHeadphones);
        _callVideo = saved.Flag("call_video", _callVideo);
        _actOnly = saved.Flag("act_only", _actOnly);
        _tenVoice = saved.Flag("ten_voice", _tenVoice);
        _micGate = saved.Flag("mic_gate", _micGate);
        _keepChatTarget = saved.Flag("keep_chat_target", _keepChatTarget);
        _callChatId = saved.Text("call_chat_id", _callChatId, _ => true);
        _callChatTitle = saved.Text("call_chat_title", _callChatTitle, _ => true);
        _screenshotWindowTitle = saved.Text("screenshot_window_title", _screenshotWindowTitle, _ => true);
        _screenshotWindowProcess = saved.Text("screenshot_window_process", _screenshotWindowProcess, _ => true);
        _ttsProvider = saved.Text("tts_provider", _ttsProvider, _ => true);
        _ttsUrl = saved.Text("tts_url", _ttsUrl, _ => true);
        _ttsModel = saved.Text("tts_model", _ttsModel, _ => true);
        _ttsVoice = saved.Text("tts_voice", _ttsVoice, _ => true);
        _ttsInstructions = saved.Text("tts_instructions", _ttsInstructions, _ => true);
        _ttsPreset = saved.Text("tts_preset", _ttsPreset, _ => true);
        // Registrado solo si hay proveedor válido y dirección: un guardado parcial no cuenta.
        _ttsRegistered = _ttsProvider is "minimax" or "openai" or "voicevox" && _ttsUrl.Trim().Length > 0;
        if (!_ttsRegistered)
        {
            (_ttsProvider, _ttsUrl, _ttsModel, _ttsVoice, _ttsInstructions, _ttsPreset) = ("", "", "", "", "", "");
        }
        else if (_ttsPreset is not ("custom" or "voicevox" or "aivis" or "irodori" or "openai" or "minimax"))
        {
            _ttsPreset = "";
        }
        if (_ttsRegistered && saved.Real("tts_speed") is { } speed && speed is >= 0.25 and <= 4.0) _ttsSpeed = speed;
        _ttsLaunchCommand = saved.Text("tts_launch_command", _ttsLaunchCommand, _ => true);
        _ttsLaunchAuto = saved.Flag("tts_launch_auto", _ttsLaunchAuto);
        static bool Keys(string value) => value.Length == 0 || HotKeys.Parse(value) is not null;
        _quickKey = saved.Text("quick_key", _quickKey, Keys);
        _snipKey = saved.Text("snip_key", _snipKey, Keys);
        _voiceKey = saved.Text("voice_key", _voiceKey, Keys);
        _actKey = saved.Text("act_key", _actKey, Keys);
        _notifyMessages = saved.Flag("notify_messages", _notifyMessages, damaged: false);
        Recovered = saved.State is SettingsFile.Condition.Damaged or SettingsFile.Condition.Unreadable;
        if (!Paths.IsSeparateCopy && StartWithWindows && !string.Equals(ReadStartup(), StartupCommand, StringComparison.OrdinalIgnoreCase))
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

    /// <summary>Guarda todo lo de ahora; también sirve para volver a intentar lo que no se pudo guardar.</summary>
    public static bool Save()
    {
        var before = _file.Unsaved;
        Func<string> make = () =>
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
                saved["tts_provider"] = _ttsProvider;
                saved["tts_url"] = _ttsUrl;
                saved["tts_model"] = _ttsModel;
                saved["tts_voice"] = _ttsVoice;
                saved["tts_speed"] = _ttsSpeed;
                saved["tts_instructions"] = _ttsInstructions;
                if (_ttsPreset.Length > 0) saved["tts_preset"] = _ttsPreset;
                saved["tts_launch_command"] = _ttsLaunchCommand;
                saved["tts_launch_auto"] = _ttsLaunchAuto;
            }
            return JsonSerializer.Serialize(saved);
        };
        var done = _file.Save(make());
        if (before == done) SavedChanged?.Invoke();
        return done;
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
