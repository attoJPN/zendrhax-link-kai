using Microsoft.UI.Dispatching;
using Microsoft.UI.Xaml;
using Microsoft.Windows.AppLifecycle;

namespace MuseWindows;

/// <summary>
/// La app vive en la bandeja: lanza el motor, muestra la ventana de Muse y
/// pregunta al usuario cada vez que Muse quiere hacer algo en el PC.
/// </summary>
public partial class App : Application
{
    /// <summary>Arrancar solo en la bandeja, sin abrir la ventana (inicio con Windows).</summary>
    public static bool StartHidden { get; set; }

    private readonly Dictionary<string, ApprovalWindow> _approvals = new();
    private DispatcherQueue _ui = null!;
    private EngineClient _engine = null!;
    private MainWindow _main = null!;
    private TrayIcon _tray = null!;
    private Toasts? _toasts;
    private bool _quitting;
    private bool _checkingSave;

    public App()
    {
        Paths.EnsureDataFolder();
        AppSettings.Load();
        Loc.Use(AppSettings.Language);
        Win32.LetMenusFollowTheTheme();
        // Lo que WebView2 lee del entorno, y cualquier programa del usuario puede poner con setx: argumentos
        // del navegador (un puerto de depuración abriría el chat de muse.ai a otros programas), otro navegador...
        foreach (var name in new[] { "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "WEBVIEW2_BROWSER_EXECUTABLE_FOLDER",
                                     "WEBVIEW2_RELEASE_CHANNEL_PREFERENCE", "WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER",
                                     "WEBVIEW2_WAIT_FOR_SCRIPT_DEBUGGER", "WEBVIEW2_CHANNEL_SEARCH_KIND" })
        {
            Environment.SetEnvironmentVariable(name, null);
        }
        // muse.ai guarda su sesión aquí, no junto al .exe.
        Environment.SetEnvironmentVariable("WEBVIEW2_USER_DATA_FOLDER", Paths.WebViewData);
        InitializeComponent();
        UnhandledException += (_, e) => Paths.LogAppError(e.Exception);
        AppDomain.CurrentDomain.UnhandledException += (_, e) =>
        {
            if (e.ExceptionObject is Exception error) Paths.LogAppError(error);
        };
        System.Threading.Tasks.TaskScheduler.UnobservedTaskException += (_, e) =>
            Paths.LogAppError(e.Exception);
    }

    protected override void OnLaunched(LaunchActivatedEventArgs args)
    {
        _ui = DispatcherQueue.GetForCurrentThread();
        _engine = new EngineClient(_ui);
        _main = new MainWindow(_engine);
        _main.ReviewRequested += () => _approvals.Values.FirstOrDefault()?.Present();
        _tray = new TrayIcon(Paths.Icon, Loc.T("Zendrhax Link Kai"));

        _tray.Opened += ShowMain;
        _tray.MenuRequested += ShowTrayMenu;
        _tray.NotificationClicked += OpenChat;
        _tray.HotKeyPressed += OnHotKey;
        AppSettings.HotKeysChanged += ApplyHotKeys;
        ApplyHotKeys();
        _toasts = Toasts.TryStart(() => _ui.TryEnqueue(OpenChat));
        _engine.StatusChanged += ShowTrayTip;
        _engine.CallChanged += ShowTrayTip;
        _engine.MuseMessage += OnMuseMessage;
        _engine.Tampered += OnTampered;
        _border = new ScreenBorder(_ui);
        // Las rutinas del dueño: mandar una es escribir su texto en el chat, como desde el chat rápido.
        Routines.Runner = (routine, byHand) =>
        {
            // En pausa no sale ninguna sola (el reloj de arriba las retiene y las suelta al reanudar).
            if (_quitting || _engine.State != LinkState.Connected || (!byHand && _engine.Paused))
            {
                return null;
            }
            _talk.Say(routine.Text, null, []);
            return _engine.Say(routine.Text, null, auto: !byHand);
        };
        WatchStepRoutines();
        // El motor dice después si llegó al chat de Muse: hasta entonces la rutina queda «sin confirmar».
        _engine.SaySent += (which, arrived, _) => _ui.TryEnqueue(() => Routines.Confirm(which, arrived));
        _routineTimer = _ui.CreateTimer();
        _routineTimer.Interval = TimeSpan.FromSeconds(30);
        // Con sello: una rutina que aparezca o cambie por fuera no se manda, y se avisa.
        RoutineSeal.Use();
        WarnStrangeRoutines(Routines.Load());
        WarnUnsealedRoutines();
        _routineTimer.Tick += (_, _) =>
        {
            Routines.Begin();           // si el primer sello no se pudo guardar, se intenta otra vez
            var routines = Routines.Load();
            WarnStrangeRoutines(routines);
            var now = DateTime.Now;
            if (_engine.Paused)
            {
                Routines.Hold(Routines.Due(routines, now), now);    // la pausa lo para todo: salen al quitarla
                return;
            }
            foreach (var due in Routines.Due(routines, now).Concat(Routines.Freed(routines, now)).DistinctBy(routine => routine.Id))
            {
                // Sin conexión, o sin poder apuntarla, no cuenta: se intenta otra vez mientras siga en hora.
                Routines.Run(due.Id, now, byHand: false);
            }
        };
        _routineTimer.Start();
        _borderTimer = _ui.CreateTimer();
        _borderTimer.Interval = BorderStays;
        _borderTimer.IsRepeating = false;
        _borderTimer.Tick += (_, _) => { _border.Hide(); _cursor.Hide(); ShowMascot(); };
        _cursor = new MuseCursor(_ui);
        _engine.CursorMoved += (x, y, press) => { if (!_quitting) _cursor.Point(x, y, press); };
        _mascot = new DeskMascot(_ui);
        _mascot.Clicked += ToggleQuickChat;
        _mascot.Opened += ShowMain;
        _mascot.FilesDropped += ShowFiles;
        _mascot.MenuRequested += ShowTrayMenu;
        _mascot.Dropped += (left, top) =>
        {
            AppSettings.MascotPlace = (left, top);
            DressMascot();          // en otra pantalla puede tocar otro tamaño
            _quick?.Follow(_mascot.Area);
        };
        _bubble = new MascotBubble(_ui);
        _bubble.Clicked += () => OpenQuickChat();
        _mascot.Moved += () => _bubble.Follow(_mascot.Area);
        _pill = new MicPill(_ui);
        _pill.MicClicked += ToggleMic;
        _pill.Closed += () =>
        {
            if (_engine.InCall)
            {
                _engine.StopCall();
            }
            else
            {
                ForgetFail();           // era el aviso de un fallo: la equis lo quita
            }
        };
        _pill.Clicked += () =>
        {
            var note = _failNote;
            OpenQuickChat(always: true);
            _quick?.Tell(note);         // el porqué, entero
        };
        _muteTimer = _ui.CreateTimer();
        _muteTimer.Interval = EngineClient.MuteWait;
        _muteTimer.IsRepeating = false;
        _muteTimer.Tick += (_, _) => { _muteWatched = 0; _engine.MuteTimedOut(); };
        _failTimer = _ui.CreateTimer();
        _failTimer.Interval = TimeSpan.FromSeconds(12);
        _failTimer.IsRepeating = false;
        _failTimer.Tick += (_, _) => ForgetFail();
        _mascot.Changed += ShowMic;
        _mascot.Moved += ShowMic;
        _mascot.Finished += () => { _mood.Finished(); DressMascot(); };
        _engine.DoingChanged += () => { _mood.Now(_engine.Doing, DateTimeOffset.Now); DressMascot(); };
        _engine.CallChanged += () => { _mood.Call(_engine.CallState); DressMascot(); ShowMic(); TellCallEnd(); };
        WatchLive();
        _engine.MuseSaid += OnMuseSaid;
        _engine.OwnerSaid += (id, text) => { if (!_quitting) { _talk.Wrote(id, text); } };
        _engine.MuseShowed += OnMuseShowed;
        _engine.StatusChanged += () => { if (_engine.State == LinkState.NotPaired) _talk.Clear(); };
        AppSettings.MascotChanged += () => { DressMascot(); ShowMascot(); };
        _main.AppWindow.Changed += (_, _) => ShowMascot();
        _engine.PictureChanged += image =>
        {
            _face = image;
            _clips.Clear();
            DressCursor();
            DressMascot();
        };
        _engine.ClipArrived += (name, video) =>
        {
            _clips[name] = video;
            if (name == MascotMood.Working)
            {
                DressCursor();
            }
            else if (name == MascotMood.Waking && _mascot.Visible)
            {
                _mood.WakeUp();
            }
            DressMascot();
        };
        _engine.ScreenUseChanged += ShowScreenUse;
        _engine.PauseChanged += ShowScreenUse;
        _pointer = new ScreenPointer(_ui);
        _engine.MarkChanged += ShowMark;
        _engine.PairingChanged += TellIfBluetoothShared;
        _engine.Asked += ShowApproval;
        _engine.AskClosed += CloseApproval;
        _engine.ApprovalsInvalidated += CloseApprovals;
        // Abrirla otra vez la trae al frente; si venía del Explorador con «Enseñar a Muse», adjunta ese archivo.
        AppInstance.GetCurrent().Activated += (_, activation) =>
        {
            var files = ShowToMuse.Files(ShowToMuse.Split(
                (activation.Data as Windows.ApplicationModel.Activation.ILaunchActivatedEventArgs)?.Arguments));
            _ui.TryEnqueue(() => { if (files.Count > 0) ShowFiles(files); else ShowMain(); });
        };
        if (!Paths.IsSeparateCopy)
        {
            ShowToMuse.Refresh();       // una copia de prueba no toca la entrada de la app instalada
        }

        _engine.Start();
        if (!StartHidden)
        {
            ShowMain();
        }
        if (StartFiles.Count > 0)
        {
            _ui.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => ShowFiles(StartFiles));
        }
        DressMascot();
        ShowMascot();
        WatchUpdates();
        if (AppSettings.Recovered) TellRecovered();
    }

    /// <summary>Los ajustes venían estropeados: se dice, porque algunos ya no son los que el dueño eligió.</summary>
    private void TellRecovered()
    {
        var title = Loc.T("Los ajustes de la app estaban dañados");
        var text = Loc.T("Lo que no se pudo leer ha vuelto a lo de fábrica, y los avisos con el texto de Muse quedan apagados si no se sabe cómo los tenías. Revísalos en Configuración. Tus permisos no cambian.");
        if (_toasts?.Show(title, text, () => _ui.TryEnqueue(ShowMain)) != true)
        {
            _tray.Notify(title, text);
        }
    }

    /// <summary>Una vez al día, si el usuario no lo apagó, pregunta a GitHub si hay una versión nueva.</summary>
    private async void WatchUpdates()
    {
        Updater.CleanUp();
        Updater.Changed += () => _ui.TryEnqueue(NotifyUpdate);
        Updater.Changed += () => _ui.TryEnqueue(() => _engine.TellVersion());
        await Task.Delay(TimeSpan.FromSeconds(20));
        while (!_quitting)
        {
            if (AppSettings.CheckUpdates)
            {
                await Updater.CheckAsync();
            }
            await Task.Delay(TimeSpan.FromHours(24));
        }
    }

    /// <summary>Avisa de una versión nueva, una sola vez por versión. Instalarla es cosa del usuario.</summary>
    private void NotifyUpdate()
    {
        if (_quitting || !Updater.Available)
        {
            return;
        }
        var version = Updater.Latest!.Display;
        if (AppSettings.NotifiedVersion == version)
        {
            return;
        }
        AppSettings.NotifiedVersion = version;
        if (_main.SettingsInFront)      // ya lo está viendo
        {
            return;
        }
        var title = Loc.T("Hay una versión nueva de Zendrhax Link");
        var text = Loc.T("Versión {0}. Ábrela en Configuración para actualizar.", version);
        if (_toasts?.Show(title, text, () => _ui.TryEnqueue(OpenSettings)) != true)
        {
            _tray.Notify(title, text);
        }
    }

    private void OpenSettings()
    {
        if (!_quitting)
        {
            _main.Show("settings");
            ShowMain();
        }
    }

    private void ShowMain()
    {
        _main.Reveal();
        _main.AppWindow.Show();
        _main.Activate();
        Win32.SetForegroundWindow(Win32.Handle(_main));
    }

    private void ShowTrayMenu()
    {
        var choice = _tray.ShowMenu(
            (1, Loc.T("Abrir Zendrhax Link")),
            (6, Loc.T("Chat rápido")),
            // En llamada el micrófono va hacia Muse: colgar está siempre a mano, también sin el chat rápido a la vista.
            (_engine.InCall ? 7 : -1, _engine.CallQuiet ? Loc.T("Cerrar «Solo actuar»") : Loc.T("Colgar la llamada")),
            (2, Loc.T("Actividad")),
            (3, Loc.T("Permisos")),
            (4, Loc.T("Configuración")),
            (0, ""),
            (5, _engine.Paused ? Loc.T("Reanudar a Muse") : Loc.T("Pausar a Muse")),
            (0, ""),
            (9, Loc.T("Cerrar Zendrhax Link")));
        if (choice == 9)
        {
            Quit();
        }
        else if (choice == 5)
        {
            _engine.SetPaused(!_engine.Paused);
        }
        else if (choice == 6)
        {
            OpenQuickChat();
        }
        else if (choice == 7)
        {
            _engine.StopCall();
        }
        else if (choice != 0)
        {
            _main.Show(choice switch { 2 => "activity", 3 => "permissions", 4 => "settings", _ => "chat" });
            ShowMain();
        }
    }

    private void OpenChat()
    {
        if (!_quitting)
        {
            _main.Show("chat");
            ShowMain();
        }
    }

    private void OpenActivity()
    {
        if (!_quitting)
        {
            _main.Show("activity");
            ShowMain();
        }
    }

    // Muse va paso a paso y piensa entre uno y otro: el borde espera un poco para no parpadear.
    private static readonly TimeSpan BorderStays = TimeSpan.FromSeconds(6);
    private ScreenBorder _border = null!;
    private DispatcherQueueTimer _borderTimer = null!;
    private DispatcherQueueTimer _routineTimer = null!;

    /// <summary>El borde de color alrededor de la pantalla mientras Muse la usa. En pausa se quita al momento.</summary>
    private void ShowScreenUse()
    {
        ShowScreenBorder();
        ShowMascot();
    }

    private void ShowScreenBorder()
    {
        _borderTimer.Stop();
        if (_quitting || _engine.Paused)
        {
            _border.Hide();
            _cursor.Hide();
        }
        else if (_engine.ScreenInUse)
        {
            _border.Show();
        }
        else if (_border.Visible)
        {
            _borderTimer.Start();
        }
    }

    private MuseCursor _cursor = null!;
    private DeskMascot _mascot = null!;
    private MascotBubble _bubble = null!;
    private MicPill _pill = null!;
    private DispatcherQueueTimer _failTimer = null!;
    private DispatcherQueueTimer _muteTimer = null!;
    private int _muteWatched;
    private string _failText = "", _failNote = "";      // lo que dice la pastilla de un fallo, y el porqué entero
    private bool _wasInCall;
    private byte[] _face = [];              // lo que llegó del Muse del dueño: su imagen y sus animaciones
    private readonly Dictionary<string, byte[]> _clips = [];
    private readonly MascotMood _mood = new();
    private int _cursorTurn, _mascotTurn;   // una que se abra tarde no pisa a la de después
    private int _mascotPixels;
    private byte[]? _mascotWears;
    private (byte[] Video, int Pixels, Sprite[] Frames, double Each)? _resting;     // la de reposo, ya abierta: es a la que siempre vuelve
    private readonly QuickTalk _talk = new();
    private QuickChatWindow? _quick;

    /// <summary>La mascota junto a la flecha: trabajando si hay animación; si no, quieta; si tampoco, solo la flecha.</summary>
    private async void DressCursor()
    {
        var mine = ++_cursorTurn;
        var (face, video) = (_face, _clips.GetValueOrDefault(MascotMood.Working));
        var (frames, each) = video is null ? ([], 100) : await Task.Run(() => MusePicture.Clip(video));
        if (frames.Length == 0 && face.Length > 0)
        {
            frames = await Task.Run(() => MusePicture.Still(face));
        }
        if (mine == _cursorTurn && !_quitting)
        {
            _cursor.Dress(frames, each);
        }
    }

    /// <summary>
    /// La del escritorio, según lo que hace Muse (<see cref="MascotMood"/>). Sin animaciones, quieta; si ese Muse no tiene
    /// imagen, el icono de la app.
    /// </summary>
    private async void DressMascot()
    {
        if (!AppSettings.Mascot || _quitting)
        {
            return;
        }
        var (left, top) = AppSettings.MascotPlace;
        var pixels = (int)(AppSettings.MascotPixels * DeskMascot.DpiAt(left ?? 0, top ?? 0) / 96.0);
        var name = _mood.Pick(_clips.ContainsKey);
        var once = name.Length > 0 && name == _mood.Once;
        var (face, video) = (_face, _clips.GetValueOrDefault(name));
        if (_mascotPixels == pixels && ReferenceEquals(_mascotWears, video ?? face))
        {
            return;                 // ya la lleva puesta
        }
        (_mascotPixels, _mascotWears) = (pixels, video ?? face);
        var mine = ++_mascotTurn;
        var (frames, each) = video is null ? ([], 100)
            : _resting is { } kept && ReferenceEquals(kept.Video, video) && kept.Pixels == pixels ? (kept.Frames, kept.Each)
            : await Task.Run(() => MusePicture.Clip(video, pixels));
        if (name == MascotMood.Idle && video is not null && frames.Length > 0)
        {
            _resting = (video, pixels, frames, each);
        }
        if (frames.Length == 0 && face.Length > 0)
        {
            frames = await Task.Run(() => MusePicture.Still(face, pixels));
        }
        if (frames.Length == 0)
        {
            frames = await Task.Run(() => MusePicture.Icon(pixels));
        }
        if (mine == _mascotTurn && !_quitting)
        {
            _mascot.Dress(CursorArt.Stand(frames, pixels), each, once);
        }
    }

    /// <summary>La ventana de la app está cerrada o minimizada.</summary>
    private bool Away => !_main.AppWindow.IsVisible
        || _main.AppWindow.Presenter is Microsoft.UI.Windowing.OverlappedPresenter
            { State: Microsoft.UI.Windowing.OverlappedPresenterState.Minimized };

    /// <summary>Solo si la ventana no está a la vista, y nunca mientras Muse usa la pantalla: entonces está en su cursor.</summary>
    private void ShowMascot()
    {
        if (_quitting)
        {
            return;                 // ya se quitó, y la ventana por la que se pregunta se está cerrando
        }
        var (left, top) = AppSettings.MascotPlace;
        var away = Away;
        var inUse = _engine.ScreenInUse || _border.Visible;
        _mascot.Want(AppSettings.Mascot && !_quitting && away && !inUse, left, top);
        _quick?.StepAside(inUse);
        if (!away)
        {
            _quick?.Hide();         // la app está a la vista, con el chat entero
            _mascot.News = false;
        }
    }

    private void ToggleMic()
    {
        if (_engine.InCall && !_quitting)
        {
            _engine.MuteMic(!_engine.MicWanted);
        }
    }

    /// <summary>La señal de que el micrófono está abierto, en una llamada o en «Solo actuar»: una insignia pegada a la
    /// mascota por fuera (no le tapa nada) si está a la vista y, si no, una pastilla junto al reloj. Con el chat rápido
    /// delante lo dice su barra.</summary>
    private void ShowMic()
    {
        var sign = _quitting ? MicSign.None : MicArt.Of(_engine.CallState, _engine.MicShownOff || _engine.CallGateOff);
        // Se pidió silenciar y el motor no lo confirmó: el micrófono sigue abierto, y se dice en ámbar, no en rojo.
        var unsure = sign != MicSign.None && _engine.MicChange == "unknown";
        var unmuted = unsure || (sign != MicSign.None && _engine.MicChange == "failed" && !_engine.MicShownOff);
        if (unmuted)
        {
            sign = MicSign.Failed;
        }
        WatchMute();
        var dark = ((FrameworkElement)_main.Content).ActualTheme == ElementTheme.Dark;
        if (sign != MicSign.None || _quick?.Showing == true || _quitting)
        {
            (_failText, _failNote) = ("", "");          // otra llamada, o el chat rápido ya lo cuenta
            _failTimer.Stop();
        }
        if (sign == MicSign.None && _failText.Length > 0)
        {
            _pill.Show(MicSign.Failed, _failText, dark);         // no pudo empezar: se dice aunque no haya mascota ni avisos
            return;
        }
        if (sign == MicSign.None || _quick?.Showing == true)
        {
            _pill.Hide();
            return;
        }
        if (_mascot.Area is { } mascot)
        {
            _pill.Beside(sign, mascot);
            return;
        }
        var text = unsure ? Loc.T("Micrófono sin confirmar") : unmuted ? Loc.T("El micrófono no se silenció") : sign == MicSign.Muted ? Loc.T("Micrófono silenciado")
            : _engine.CallQuiet ? Loc.T("Solo actuar") : Loc.T("En llamada");
        _pill.Show(sign, text, dark);
    }

    /// <summary>Un silencio pedido espera la confirmación del motor: si no llega a tiempo, no se da por hecho.</summary>
    private void WatchMute()
    {
        if (!_engine.MutePending || _quitting)
        {
            _muteWatched = 0;
            _muteTimer.Stop();
        }
        else if (_muteWatched != _engine.MuteNumber)      // una petición nueva: el plazo cuenta desde ella
        {
            _muteWatched = _engine.MuteNumber;
            _muteTimer.Stop();
            _muteTimer.Start();
        }
    }

    private void ForgetFail()
    {
        (_failText, _failNote) = ("", "");
        _failTimer.Stop();
        ShowMic();
    }

    /// <summary>La llamada acabó sola o por un fallo y el chat rápido, que es quien lo cuenta, no está a la vista: lo
    /// dice la mascota o, si no está, un aviso de Windows. Un FALLO (no pudo empezar, se cortó) se dice siempre, también
    /// con «No molestar»: el dueño acaba de pedirlo y, si no, creería que el micrófono está abierto. Sin mascota lo dice
    /// un rato la pastilla de junto al reloj.</summary>
    private void TellCallEnd()
    {
        var was = _wasInCall;
        _wasInCall = _engine.InCall;
        if (_quitting || _engine.InCall || _quick?.Showing == true
            || CallTexts.Ended(_engine.CallProblem, _engine.CallEnd, _engine.CallQuiet) is not { Length: > 0 } text
            || (!was && _engine.CallProblem.Length == 0))
        {
            return;
        }
        var title = _engine.CallQuiet ? Loc.T("Solo actuar") : Loc.T("Llamada con Muse");
        var failed = _engine.CallProblem.Length > 0;
        var says = _mascot.Area is not null && (failed || !Toasts.Quiet);
        if (says && _mascot.Area is { } mascot)
        {
            _bubble.Say(title, text, mascot, ((FrameworkElement)_main.Content).ActualTheme == ElementTheme.Dark);
            says = _bubble.Visible;
        }
        // Sin mascota, un aviso de Windows que salte basta. Si no saltaría («No molestar», o los avisos de la app
        // apagados), lo dice la pastilla, y el aviso queda guardado sin saltar para no taparla.
        var pill = !says && failed && _toasts?.Pops != true;
        if (pill)
        {
            _failText = _engine.CallQuiet ? Loc.T("«Solo actuar» no se abrió") : Loc.T("La llamada no se abrió");
            _failNote = text;
            _failTimer.Stop();
            _failTimer.Start();
            ShowMic();
        }
        if (!says && _toasts?.Show(title, text, silent: pill) != true && !pill)
        {
            _tray.Notify(title, text);
        }
    }

    /// <summary>Lo que dice el icono junto al reloj al pasar el ratón. En llamada dice que el micrófono está abierto:
    /// en «Solo actuar» puede estarlo un buen rato sin el chat rápido a la vista.</summary>
    private void ShowTrayTip() => _tray.SetTooltip(Loc.T("Zendrhax Link Kai") + ": " + (!_engine.InCall ? _engine.StatusText
        : _engine.CallQuiet ? Loc.T("«Solo actuar» abierto; el micrófono va hacia Muse") : Loc.T("en llamada; el micrófono va hacia Muse")));

    /// <summary>Pone los atajos de teclado que el dueño eligió; anota los que otro programa ya tiene cogidos.</summary>
    private void ApplyHotKeys()
    {
        HotKeys.Taken.Clear();
        var used = new HashSet<string>();
        foreach (var (id, keys) in new[]
                 {
                     (HotKeys.Quick, AppSettings.QuickKey), (HotKeys.Snip, AppSettings.SnipKey), (HotKeys.Voice, AppSettings.VoiceKey),
                     (HotKeys.Act, AppSettings.ActOnly ? AppSettings.ActKey : ""),
                 })
        {
            // Dos atajos con la misma combinación: solo vale el primero.
            var repeated = keys.Length > 0 && !used.Add(keys);
            if (!_tray.SetHotKey(id, repeated ? "" : keys) || repeated)
            {
                HotKeys.Taken.Add(id);
            }
        }
    }

    private void OnHotKey(int id)
    {
        if (_quitting)
        {
            return;
        }
        if (id == HotKeys.Quick && _quick?.Showing == true)
        {
            _quick.Hide();
            return;
        }
        if (id == HotKeys.Act && _engine.InCall)
        {
            if (_engine.CallQuiet)
            {
                _engine.StopCall();         // el mismo atajo lo cierra, sin abrir nada
            }
            return;
        }
        if (id == HotKeys.Act && AppSettings.ActOnly && _engine.State == LinkState.Connected)
        {
            // Sin abrir nada: que el micrófono está abierto lo dice la insignia de la mascota, o la pastilla de junto al reloj.
            _engine.StartCall(AppSettings.CallHeadphones, quiet: true);
            return;
        }
        // El recorte y la voz van siempre al globo; el atajo del chat, con la app delante, abre el chat entero.
        OpenQuickChat(id == HotKeys.Quick ? _main.InFront : false, always: true);
        if (id == HotKeys.Snip)
        {
            _quick?.Snip();
        }
        else if (id == HotKeys.Voice)
        {
            _quick?.Dictate();
        }
        else if (id == HotKeys.Act)
        {
            _quick?.ActOnly();          // no se puede abrir: el chat rápido dice por qué
        }
    }

    /// <summary>Los archivos con los que se abrió la app desde el Explorador, si fue así.</summary>
    public static IReadOnlyList<string> StartFiles { get; set; } = [];

    /// <summary>El dueño quiere enseñarle archivos a Muse: quedan adjuntos en el chat rápido, sin mandar nada.</summary>
    private void ShowFiles(IReadOnlyList<string> files)
    {
        if (_quitting || files.Count == 0)
        {
            return;
        }
        OpenQuickChat(always: true);
        _quick?.Attach(files);
    }

    private void ToggleQuickChat()
    {
        if (_quick?.Showing == true)
        {
            _quick.Hide();
        }
        else
        {
            OpenQuickChat();
        }
    }

    /// <summary>El globo junto a la mascota, o abajo a la derecha si no está puesta. Con la app a la vista, el chat entero.</summary>
    /// <param name="always">Con un atajo de teclado: el globo sale aunque la app esté abierta detrás de otro programa.</param>
    private void OpenQuickChat(bool whole = false, bool always = false)
    {
        if (_quitting)
        {
            return;
        }
        if (always ? whole : !Away)
        {
            OpenChat();
            return;
        }
        if (_quick is null)
        {
            _quick = new QuickChatWindow(_engine, _talk);
            _quick.WholeRequested += OpenChat;
            _quick.ShowingChanged += ShowMic;
        }
        _mascot.News = false;
        _bubble.Hide();
        _quick.Open(_mascot.Area);
    }

    private void OnMuseSaid(string id, string text, bool done, bool more, IReadOnlyList<string> options)
    {
        if (_quitting)
        {
            return;
        }
        var line = _talk.Hear(id, text);
        line.Options = options;
        if (more)
        {
            line.Note = text.Length > 0 ? Loc.T("Hay más en el chat completo.") : Loc.T("Ha contestado con algo que aquí no se ve. Ábrelo en el chat completo.");
        }
        if (done)
        {
            TellNews();
        }
    }

    private void OnMuseShowed(string id, string kind, string name, string url, byte[]? picture)
    {
        if (!_quitting)
        {
            _talk.Show(id, kind, name, url, picture);
            TellNews();
        }
    }

    /// <summary>El punto verde de la mascota, si el dueño no está viendo el chat.</summary>
    private void TellNews()
    {
        if (_quick?.Showing != true && !_main.ChatInFront)
        {
            _mascot.News = true;
        }
    }

    private ScreenPointer _pointer = null!;

    /// <summary>El recuadro de lo que Muse señala. Se quita solo, y al momento si el motor lo dice o hay pausa.</summary>
    private void ShowMark()
    {
        if (_quitting || _engine.Mark is not { } mark)
        {
            _pointer.Hide();
        }
        else
        {
            _pointer.Show(mark, _engine.MuseName is { Length: > 0 } name ? name : "Muse");
        }
    }

    private bool _sharedTold;

    /// <summary>Quien vinculó con una versión anterior, o cerró la app a medias, tiene el Bluetooth compartido sin saberlo.</summary>
    private void TellIfBluetoothShared()
    {
        var pairing = _engine.Pairing;
        if (_quitting || _sharedTold || !pairing.Shared || pairing.Busy || pairing.Bluetooth != "ok")
        {
            return;
        }
        _sharedTold = true;     // una vez por arranque
        var title = Loc.T("El Bluetooth de este PC sigue compartido por la red local");
        var text = Loc.T("Solo hace falta mientras se vincula. Deja de compartirlo en Diagnóstico.");
        void Open()
        {
            if (!_quitting)
            {
                _main.Show("diagnosis");
                ShowMain();
            }
        }
        if (_toasts?.Show(title, text, () => _ui.TryEnqueue(Open)) != true)
        {
            _tray.Notify(title, text);
        }
    }

    /// <summary>Los ajustes cambiaron sin pasar por la app: el dueño tiene que saberlo siempre.</summary>
    private string _strangeTold = "";

    /// <summary>Hay rutinas que el dueño no guardó desde la app: se le dice una vez por cada lista distinta.</summary>
    /// <summary>El primer sello de las rutinas no se pudo guardar: las que tienen hora no salen solas, y se dice.</summary>
    private void WarnUnsealedRoutines()
    {
        if (_quitting || !Routines.Unsealed || !Routines.Load().Any(routine => routine.Timed))
        {
            return;
        }
        var title = Loc.T("Tus rutinas con hora no salen solas por ahora");
        var text = Loc.T("La app no pudo guardar el sello que las protege. Lo sigue intentando; mientras, puedes mandarlas a mano desde Rutinas.");
        if (_toasts?.Show(title, text, () => _ui.TryEnqueue(() => { if (!_quitting) { _main.Show("routines"); ShowMain(); } })) != true)
        {
            _tray.Notify(title, text);
        }
    }

    private void WarnStrangeRoutines(List<Routine> all)
    {
        var strange = string.Join("|", all.Where(routine => routine.Strange).Select(Routines.Print).Order());
        if (_quitting || strange == _strangeTold)
        {
            return;
        }
        _strangeTold = strange;
        Routines.Refresh();
        if (strange.Length == 0)
        {
            return;
        }
        var title = Loc.T("Hay rutinas que no guardaste desde Zendrhax Link");
        var text = Loc.T("Aparecieron o cambiaron por fuera de la app. No se mandan a Muse hasta que las revises en Rutinas.");
        if (_toasts?.Show(title, text, () => _ui.TryEnqueue(() => { if (!_quitting) { _main.Show("routines"); ShowMain(); } })) != true)
        {
            _tray.Notify(title, text);
        }
    }

    private void OnTampered(string what, bool closed)
    {
        if (_quitting)
        {
            return;
        }
        var title = Loc.T("Alguien cambió los ajustes de Zendrhax Link desde fuera");
        var text = (what, closed) switch
        {
            ("permissions", true) => Loc.T("Los permisos se cambiaron con la app cerrada y han vuelto a los de fábrica. Revísalos."),
            ("permissions_unread", true) => Loc.T("No se pudo comprobar que los permisos fueran los que guardaste. Se conserva lo que protege (carpetas cerradas, apps excluidas, bloqueos) y lo demás vuelve a lo de fábrica. Revísalos."),
            ("rules", true) => Loc.T("Las reglas de «permitir siempre» se cambiaron con la app cerrada y se han quitado."),
            ("projects", true) => Loc.T("La lista de proyectos se cambió con la app cerrada: ninguno trabaja ya sin preguntar. Revísala."),
            ("pause", true) => Loc.T("La pausa se cambió con la app cerrada: Muse sigue en pausa hasta que la quites."),
            _ => Loc.T("Se han dejado como estaban. Míralo en Actividad."),
        };
        if (_toasts?.Show(title, text, () => _ui.TryEnqueue(OpenActivity)) != true)
        {
            _tray.Notify(title, text);
        }
    }

    /// <summary>Muse ha escrito: se avisa salvo que el usuario ya tenga el chat delante.</summary>
    private void OnMuseMessage(string text)
    {
        if (!AppSettings.NotifyMessages || _quitting || _main.ChatInFront || _quick?.Showing == true)
        {
            return;
        }
        var title = string.IsNullOrEmpty(_engine.MuseName) ? "Muse" : _engine.MuseName;
        // Con la mascota a la vista lo dice ella, y el aviso de Windows queda guardado sin saltar.
        var says = _mascot.Area is not null && !Toasts.Quiet;
        if (says && _mascot.Area is { } mascot)
        {
            _bubble.Say(title, QuickTalk.Plain(text), mascot, ((FrameworkElement)_main.Content).ActualTheme == ElementTheme.Dark);
            says = _bubble.Visible;
        }
        if (_toasts?.Show(title, text, silent: says) != true && !says)
        {
            _tray.Notify(title, text);      // un Windows sin notificaciones modernas
        }
    }

    private void ShowApproval(AskRequest request)
    {
        var window = new ApprovalWindow(request);
        _approvals[request.Id] = window;
        window.Decided += decision =>
        {
            _approvals.Remove(request.Id);
            _main.ShowPending(_approvals.Count);
            _engine.Answer(request.Id, decision);
        };
        window.Closed += (_, _) =>
        {
            if (_approvals.Remove(request.Id)) _main.ShowPending(_approvals.Count);
        };
        _main.ShowPending(_approvals.Count);
        window.Present();
    }

    private void CloseApprovals()
    {
        foreach (var id in _approvals.Keys.ToArray()) CloseApproval(id);
    }

    private void CloseApproval(string id)
    {
        if (_approvals.Remove(id, out var window))
        {
            window.CloseWithoutAnswer();
            _main.ShowPending(_approvals.Count);
        }
    }

    private async Task<bool> CanCloseAsync()
    {
        if (_quitting || _checkingSave) return false;
        if (!_engine.SavingPermission && !_engine.PermissionError) return true;
        _checkingSave = true;
        try
        {
            ShowMain();
            var dialog = new Microsoft.UI.Xaml.Controls.ContentDialog
            {
                XamlRoot = _main.Content.XamlRoot,
                Title = Loc.T("¿Cerrar sin confirmar los permisos?"),
                Content = Loc.T("Al reiniciar pueden volver los permisos anteriores. Puedes cancelar y reintentar el guardado."),
                PrimaryButtonText = Loc.T("Cerrar de todos modos"),
                CloseButtonText = Loc.T("Cancelar"),
                DefaultButton = Microsoft.UI.Xaml.Controls.ContentDialogButton.Close,
            };
            return await dialog.ShowThemed() == Microsoft.UI.Xaml.Controls.ContentDialogResult.Primary;
        }
        catch (Exception error)
        {
            Paths.LogAppError(error);
            return false;
        }
        finally { _checkingSave = false; }
    }

    public async void RestartApp()
    {
        if (!await CanCloseAsync())
        {
            return;
        }
        await ShutdownAsync();
        var failure = AppInstance.Restart("");
        // Solo se llega aquí si Windows no pudo reiniciarla.
        Paths.LogAppError(new InvalidOperationException("no se pudo reiniciar la app: " + failure));
        Exit();
    }

    public async void Quit()
    {
        if (!await CanCloseAsync())
        {
            return;
        }
        await ShutdownAsync();
        _main.CloseForReal();
        Exit();
    }

    private async Task ShutdownAsync()
    {
        _quitting = true;
        if (AppSettings.Unsaved) AppSettings.Save();       // la última oportunidad de lo que no se pudo guardar
        EndLive();
        _main.ShowShutdown();
        _borderTimer.Stop();
        _border.Dispose();
        _pointer.Dispose();
        _cursor.Dispose();
        _bubble.Dispose();
        _pill.Dispose();
        _mascot.Dispose();
        _quick?.CloseForReal();
        _quick = null;
        await _engine.StopAsync();
        _routineTimer.Stop();
        Routines.Runner = null;
        _tray.Dispose();
    }
}
