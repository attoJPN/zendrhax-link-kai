using Microsoft.UI;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.Web.WebView2.Core;

namespace MuseWindows;

/// <summary>
/// La ventana principal: el chat oficial de Muse y, en el menú de la izquierda,
/// la actividad, los permisos y la configuración.
/// </summary>
public sealed partial class MainWindow : Window
{
    private const string ChatAddress = "https://muse.ai";

    // Lo que tarda en soltarse el chat con la ventana cerrada: reabrirla enseguida no lo recarga.
    private static readonly TimeSpan ReleaseAfter = TimeSpan.FromSeconds(60);

    // Desde este ancho el menú se queda desplegado (ExpandedModeThresholdWidth en el XAML).
    private const double WideWindow = 1000;

    private readonly EngineClient _engine;
    private readonly Microsoft.UI.Dispatching.DispatcherQueueTimer _releaseTimer;
    private WebView2? _web;
    private readonly ChatRescue _rescue = new();
    private bool _closeForReal;
    private bool _setupOffered;
    private bool _fittingMenu;
    private bool _menuFolded;
    private bool _ownerClosedMenu;
    private readonly Windows.UI.ViewManagement.UISettings _system = new();
    private int _pending;
    public event Action? ReviewRequested;

    /// <summary>Lo más pequeña que se deja poner la ventana: por debajo, el chat y las pestañas se desfiguran.</summary>
    public const int MinWidthDip = 560, MinHeightDip = 760;

    public MainWindow(EngineClient engine)
    {
        _engine = engine;
        InitializeComponent();
        AppSettings.ApplyTheme(this);
        Loc.Apply(Content);
        _releaseTimer = DispatcherQueue.CreateTimer();
        _releaseTimer.Interval = ReleaseAfter;
        _releaseTimer.IsRepeating = false;
        _releaseTimer.Tick += (_, _) => ReleaseChat();

        ExtendsContentIntoTitleBar = true;
        SetTitleBar(AppTitleBar);
        AppWindow.TitleBar.PreferredHeightOption = TitleBarHeightOption.Tall;
        AppWindow.SetIcon(Paths.Icon);
        Win32.ResizeAndCenter(this, 1280, 850);
        Win32.KeepAtLeast(this, MinWidthDip, MinHeightDip);
        DeviceItem.Content = Environment.MachineName;
        Shell.ActualThemeChanged += (_, _) => UpdateThemeButton();
        UpdateThemeButton();
        AppWindow.Closing += OnClosing;
        // Al avisar, Windows aún puede dar por delante la ventana de antes: se mira justo después.
        Activated += (_, _) => DispatcherQueue.TryEnqueue(TellChat);
        AppWindow.Changed += (_, change) => { if (change.DidVisibilityChange) TellChat(); };

        HomePage.Initialize(engine);
        HomePage.PageRequested += Show;
        HomePage.ReviewRequested += () => ReviewRequested?.Invoke();
        HomePage.ProfileRequested += PermissionsPage.ChooseProfile;
        ActivityPage.Initialize(engine);
        PermissionsPage.Initialize(engine);
        ProjectsPage.Initialize(engine, this);
        RunningPage.Initialize(engine);
        WatchPage.Initialize(engine);
        SettingsPage.Initialize(engine);
        DiagnosisPage.Initialize(engine);
        DiagnosisPage.PageRequested += Show;
        SetupPage.Initialize(engine);
        SetupPage.ChatRequested += () => Show("chat");
        SetupPage.GuideRequested += () => ShowGuide(true);
        GuidePage.BackRequested += () => ShowGuide(false);
        SettingsPage.SetupRequested += () => Show("setup");
        engine.SetupChanged += OnSetupChanged;
        engine.StatusChanged += ShowStatus;
        engine.PermissionsChanged += ShowPermissionStatus;
        engine.PauseChanged += ShowPause;
        ShowStatus();
        ShowPause();
        engine.Sessions.CollectionChanged += (_, _) => ShowRunning();
        engine.JobsChanged += ShowRunning;
        ShowRunning();
        ShowPending(0);
        Show("home");
    }

    /// <summary>El menú dice cuántas cosas tiene Muse en marcha: comandos en segundo plano y terminales.</summary>
    private void ShowRunning()
    {
        var count = _engine.Sessions.Count + _engine.Jobs.Count(job => job.IsRunning);
        RunningItem.Content = count > 0 ? Loc.T("En marcha ({0})", count) : Loc.T("En marcha");
    }

    private void OnShellSizeChanged(object sender, SizeChangedEventArgs args)
    {
        var narrow = args.NewSize.Width < 760;
        Brand.Visibility = ShowIf(args.NewSize.Width >= 522);
        PauseLabel.Visibility = ShowIf(!narrow);
        StatusBadge.Visibility = ShowIf(args.NewSize.Width >= 880);
        AppTitleBar.Margin = new Thickness(0, 0, narrow ? 300 : 416, 0);
        FitMenu();
    }

    private bool ChatInWideWindow =>
        Shell.ActualWidth >= WideWindow && ReferenceEquals(Nav.SelectedItem, ChatItem);

    /// <summary>
    /// En el chat el menú se recoge a los iconos, para que Muse tenga el sitio, y al salir se vuelve a abrir.
    /// Primero se cierra, que es lo que Windows anima, y solo después cambia de modo (OnMenuClosed): cambiar de
    /// modo con el menú abierto lo quita de golpe. En ese modo su botón lo despliega por encima, sin mover la página.
    /// </summary>
    private void FitMenu()
    {
        _fittingMenu = true;
        if (ChatInWideWindow)
        {
            _menuFolded = true;
            if (Nav.PaneDisplayMode != NavigationViewPaneDisplayMode.LeftCompact)
            {
                if (Nav.IsPaneOpen) Nav.IsPaneOpen = false;
                else Nav.PaneDisplayMode = NavigationViewPaneDisplayMode.LeftCompact;
            }
        }
        else
        {
            if (Nav.PaneDisplayMode != NavigationViewPaneDisplayMode.Auto)
            {
                Nav.PaneDisplayMode = NavigationViewPaneDisplayMode.Auto;
            }
            if (_menuFolded && Shell.ActualWidth >= WideWindow)
            {
                _menuFolded = false;
                Nav.IsPaneOpen = !_ownerClosedMenu;
            }
        }
        _fittingMenu = false;
    }

    private void OnMenuClosed(NavigationView sender, object args)
    {
        if (ChatInWideWindow)
        {
            Nav.PaneDisplayMode = NavigationViewPaneDisplayMode.LeftCompact;
        }
    }

    // Los títulos de las secciones se apagan con el menú recogido, pero conservan su sitio: los iconos no se mueven.
    private void OnMenuOpening(NavigationView sender, object args) => MenuMoves(true);

    private void OnMenuClosing(NavigationView sender, NavigationViewPaneClosingEventArgs args) => MenuMoves(false);

    private void MenuMoves(bool opens)
    {
        ControlHeader.Opacity = SystemHeader.Opacity = opens ? 1 : 0;
        // Si el dueño lo recoge con su botón fuera del chat, al volver del chat sigue recogido.
        if (!_fittingMenu && Shell.ActualWidth >= WideWindow && !ReferenceEquals(Nav.SelectedItem, ChatItem))
        {
            _ownerClosedMenu = !opens;
        }
    }

    /// <summary>En una ventana estrecha el botón del menú flota sobre la página: se le deja su sitio para que no tape el título.</summary>
    private void OnMenuModeChanged(NavigationView sender, NavigationViewDisplayModeChangedEventArgs args) =>
        Pages.Padding = new Thickness(0, args.DisplayMode == NavigationViewDisplayMode.Minimal ? 36 : 0, 0, 0);

    private void UpdateThemeButton()
    {
        var dark = Shell.ActualTheme == ElementTheme.Dark;
        ThemeIcon.Glyph = dark ? "\uE706" : "\uE708";
        Describe(ThemeButton, dark ? Loc.T("Tema claro") : Loc.T("Tema oscuro"));
    }

    private static void Describe(Button button, string text)
    {
        ToolTipService.SetToolTip(button, text);
        Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(button, text);
    }

    private void ChangeTheme(object sender, RoutedEventArgs args) =>
        AppSettings.Theme = Shell.ActualTheme == ElementTheme.Dark ? "light" : "dark";

    public void ShowPending(int count)
    {
        _pending = count;
        HomePage.ShowPending(count);
        PendingDot.Visibility = ShowIf(count > 0);
        Describe(Inbox, count > 0 ? Loc.T("Revisar solicitud") : Loc.T("Actividad reciente"));
    }

    private void Review(object sender, RoutedEventArgs args)
    {
        if (_pending > 0) ReviewRequested?.Invoke();
        else Show("activity");
    }

    public void Show(string page)
    {
        Nav.SelectedItem = page switch
        {
            "home" => HomeItem,
            "running" => RunningItem,
            "setup" => SetupItem,
            "activity" => ActivityItem,
            "permissions" => PermissionsItem,
            "projects" => ProjectsItem,
            "watch" => WatchItem,
            "routines" => RoutinesItem,
            "diagnosis" => DiagnosisItem,
            "settings" => SettingsItem,
            _ => ChatItem,
        };
    }

    /// <summary>True si el usuario tiene el chat a la vista: la ventana delante y en la página de Muse.</summary>
    public bool ChatInFront =>
        !_closeForReal && AppWindow.IsVisible && ReferenceEquals(Nav.SelectedItem, ChatItem) &&
        Win32.GetForegroundWindow() == Win32.Handle(this);

    /// <summary>Ya cerrada, la ventana no se puede mirar: Windows aún avisa de que cambió, y preguntarle hacía fallar la app al salir.</summary>
    private void TellChat()
    {
        if (!_closeForReal)
        {
            _engine.TellChatOpen(ChatInFront);
        }
    }

    /// <summary>True si esta ventana es la que el usuario tiene delante.</summary>
    public bool InFront => !_closeForReal && AppWindow.IsVisible && Win32.GetForegroundWindow() == Win32.Handle(this);

    /// <summary>True si el usuario tiene Configuración a la vista.</summary>
    public bool SettingsInFront =>
        !_closeForReal && AppWindow.IsVisible && ReferenceEquals(Nav.SelectedItem, SettingsItem) &&
        Win32.GetForegroundWindow() == Win32.Handle(this);

    /// <summary>La ventana se va a mostrar: el chat vuelve si se había soltado.</summary>
    public void Reveal()
    {
        _releaseTimer.Stop();
        if (_web is null)
        {
            ChatFallen.Visibility = Visibility.Collapsed;
            _web = new WebView2 { Source = new Uri(ChatAddress) };
            _web.CoreWebView2Initialized += OnChatReady;
            _web.CoreProcessFailed += OnChatFailed;
            WebHost.Children.Add(_web);
        }
    }

    /// <summary>
    /// El navegador del chat es otro programa y se puede caer solo. Sin él, la página se queda en blanco para siempre: hay
    /// que crear uno nuevo. Si solo se cayó la página, basta con recargarla; lo demás lo arregla él.
    /// </summary>
    private void OnChatFailed(WebView2 sender, CoreWebView2ProcessFailedEventArgs args)
    {
        var what = args.ProcessFailedKind;
        if (what is CoreWebView2ProcessFailedKind.BrowserProcessExited or CoreWebView2ProcessFailedKind.RenderProcessExited)
        {
            // Fuera de su propio aviso: ahí dentro no se le puede cerrar.
            DispatcherQueue.TryEnqueue(() => ChatFell(sender, what.ToString()));
        }
    }

    private async void ChatFell(WebView2 fallen, string why)
    {
        if (_closeForReal || !ReferenceEquals(_web, fallen))
        {
            return;             // ya se había soltado
        }
        Paths.LogAppNote("The chat's web view stopped: " + why);
        DropChat();
        if (!_rescue.Again(DateTimeOffset.Now))
        {
            ChatFallen.Visibility = Visibility.Visible;
            return;
        }
        await Task.Delay(1000);         // que el que se cayó termine de soltar su carpeta
        if (!_closeForReal && AppWindow.IsVisible)
        {
            Reveal();                   // con la ventana cerrada no hace falta: vuelve al abrirla
        }
    }

    private void DropChat()
    {
        if (_web is not { } web)
        {
            return;
        }
        _web = null;
        WebHost.Children.Remove(web);
        try
        {
            web.Close();
        }
        catch (Exception error) when (error is InvalidOperationException or System.Runtime.InteropServices.COMException)
        {
        }
    }

    private void ReopenChat(object sender, RoutedEventArgs args)
    {
        _rescue.Forget();
        Reveal();
    }

    private void OnChatReady(WebView2 sender, CoreWebView2InitializedEventArgs args)
    {
        if (args.Exception is { } error)
        {
            DispatcherQueue.TryEnqueue(() => ChatFell(sender, $"it did not start (0x{error.HResult:X8})"));
            return;
        }
        if (sender.CoreWebView2 is { } chat)
        {
            chat.NewWindowRequested += OnNewWindow;
            chat.NavigationStarting += OnChatNavigating;
            chat.FrameNavigationStarting += OnChatFrameNavigating;
            chat.NavigationCompleted += OnChatNavigated;
        }
    }

    /// <summary>Si la página del chat no carga (timeout, red caída), WebView2 deja una
    /// pantalla blanca con el error y nada más: se trata como una caída y se recarga solo,
    /// con el mismo límite de reintentos que las caídas del proceso.</summary>
    private void OnChatNavigated(CoreWebView2 sender, CoreWebView2NavigationCompletedEventArgs args)
    {
        if (args.IsSuccess || _web is not { } web || !ReferenceEquals(web.CoreWebView2, sender))
        {
            return;
        }
        DispatcherQueue.TryEnqueue(() => ChatFell(web, "navigation failed: " + args.WebErrorStatus));
    }

    /// <summary>La ventana del chat no tiene barra de direcciones: solo carga Muse, Meta o un inicio de sesión.</summary>
    private static void OnChatNavigating(CoreWebView2 sender, CoreWebView2NavigationStartingEventArgs args)
    {
        var (stay, outside) = ChatLinks.Navigate(args.Uri, args.IsUserInitiated);
        if (stay)
        {
            return;
        }
        args.Cancel = true;
        Paths.LogAppNote("The chat tried to leave Muse; " + (outside is null ? "not opened" : "opened in the browser"));
        if (outside is not null)
        {
            OpenOutside(outside);
        }
    }

    // Un marco dentro de la página puede ser de otro sitio (vídeos, inserciones), pero no un archivo ni un programa.
    private static void OnChatFrameNavigating(CoreWebView2 sender, CoreWebView2NavigationStartingEventArgs args)
    {
        if (!Uri.TryCreate(args.Uri, UriKind.Absolute, out var target)
            || target.Scheme is not ("https" or "about" or "blob" or "data"))
        {
            args.Cancel = true;
        }
    }

    private static void OpenOutside(string target)
    {
        try
        {
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(target) { UseShellExecute = true });
        }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            Paths.LogAppError(error);
        }
    }

    /// <summary>
    /// Un enlace externo del chat se abre en el navegador del dueño. Sin esto, el
    /// navegador interno abre una ventana suelta que no tiene sus sesiones.
    /// </summary>
    private static void OnNewWindow(CoreWebView2 sender, CoreWebView2NewWindowRequestedEventArgs args)
    {
        var features = args.WindowFeatures;
        var (target, why) = ChatLinks.Decide(args.Uri, args.IsUserInitiated, features.HasSize || features.HasPosition);
        if (target is null)
        {
            if (!ChatLinks.MayStay(args.Uri))
            {
                // Ni la pidió el dueño ni es de Muse, Meta o un inicio de sesión: no se abre en ningún sitio.
                args.Handled = true;
                Paths.LogAppNote("A window from the chat was not opened: " + why);
                return;
            }
            Paths.LogAppNote("A window from the chat stays in the app: " + why);
            return;
        }
        try
        {
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(target) { UseShellExecute = true });
            args.Handled = true;
        }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            // Sin navegador que lo abra, se queda como antes: en una ventana de la app.
            Paths.LogAppError(error);
        }
    }

    /// <summary>Suelta el chat (y la memoria de su navegador) mientras la ventana sigue cerrada.</summary>
    private void ReleaseChat()
    {
        if (_web is null || AppWindow.IsVisible)
        {
            return;
        }
        DropChat();
    }

    public void ShowShutdown()
    {
        Nav.IsEnabled = false;
        Tools.Visibility = Visibility.Collapsed;
        RetrySave.Visibility = Visibility.Collapsed;
        SaveNotice.Severity = InfoBarSeverity.Informational;
        SaveNotice.Message = Loc.T("Cerrando Zendrhax Link y finalizando las tareas pendientes…");
        SaveNotice.IsOpen = true;
    }

    private void RetryPermission(object sender, RoutedEventArgs args) => _engine.RetryPermission();

    private void ResumeMuse(object sender, RoutedEventArgs args) => _engine.SetPaused(false);

    private void TogglePause(object sender, RoutedEventArgs args) => _engine.SetPaused(!_engine.Paused);

    private void ShowPause()
    {
        PauseNotice.IsOpen = _engine.Paused;
        PauseIcon.Glyph = _engine.Paused ? "\uE768" : "\uE769";
        PauseLabel.Text = _engine.Paused ? Loc.T("Reanudar a Muse") : Loc.T("Pausar a Muse");
        Describe(PauseButton, PauseLabel.Text);
        ShowStatus();
    }

    private void ShowPermissionStatus()
    {
        if (!Nav.IsEnabled) return;
        RetrySave.Visibility = ShowIf(_engine.PermissionError && _engine.Permissions.Count > 0);
        SaveNotice.Severity = _engine.SavingPermission ? InfoBarSeverity.Informational : InfoBarSeverity.Warning;
        SaveNotice.Message = _engine.SavingPermission ? Loc.T("Guardando permiso…")
            : Loc.T("No se confirmó el permiso. Reintenta antes de cerrar. Al reiniciar se usarán los últimos permisos guardados.");
        SaveNotice.IsOpen = _engine.SavingPermission || _engine.PermissionError;
    }

    public void CloseForReal()
    {
        _closeForReal = true;
        Close();
    }

    private void OnClosing(AppWindow sender, AppWindowClosingEventArgs args)
    {
        if (_closeForReal)
        {
            return;
        }
        args.Cancel = true;
        if (AppSettings.KeepInTray)
        {
            sender.Hide();
            _releaseTimer.Start();
        }
        else
        {
            ((App)Application.Current).Quit();
        }
    }

    private void OnSelectionChanged(NavigationView sender, NavigationViewSelectionChangedEventArgs args)
    {
        var page = (args.SelectedItem as NavigationViewItem)?.Tag as string ?? "chat";
        TellChat();
        HomePage.Visibility = ShowIf(page == "home");
        WebHost.Visibility = ShowIf(page == "chat");
        ActivityPage.Visibility = ShowIf(page == "activity");
        PermissionsPage.Visibility = ShowIf(page == "permissions");
        if (page == "permissions") PermissionsPage.Open();
        RunningPage.Visibility = ShowIf(page == "running");
        ProjectsPage.Visibility = ShowIf(page == "projects");
        WatchPage.Visibility = ShowIf(page == "watch");
        RoutinesPage.Visibility = ShowIf(page == "routines");
        SettingsPage.Visibility = ShowIf(page == "settings");
        DiagnosisPage.Visibility = ShowIf(page == "diagnosis");
        if (page == "diagnosis")
        {
            DiagnosisPage.Open();
        }
        ReloadItem.Visibility = ShowIf(page == "chat");
        SetupPage.Visibility = ShowIf(page == "setup");
        GuidePage.Visibility = Visibility.Collapsed;
        FadeIn();
        FitMenu();
    }

    /// <summary>La página nueva aparece poco a poco, salvo que el dueño tenga las animaciones de Windows apagadas.</summary>
    private void FadeIn()
    {
        if (_system.AnimationsEnabled)
        {
            ((Microsoft.UI.Xaml.Media.Animation.Storyboard)Veil.Resources["Unveil"]).Begin();
        }
    }

    /// <summary>La guía para vincular ocupa el sitio de «Conexión» mientras se lee.</summary>
    private void ShowGuide(bool shown)
    {
        if (shown)
        {
            GuidePage.Open();
        }
        GuidePage.Visibility = ShowIf(shown);
        SetupPage.Visibility = ShowIf(!shown);
    }

    private void OnSetupChanged()
    {
        if (_engine.NeedsSetup)
        {
            if (!_setupOffered)
            {
                // Un PC sin configurar empieza por aquí, no por un chat que aún no puede usarlo.
                _setupOffered = true;
                Show("setup");
            }
        }
    }

    private void OnItemInvoked(NavigationView sender, NavigationViewItemInvokedEventArgs args)
    {
        if (ReferenceEquals(args.InvokedItemContainer, DeviceItem)) Show("setup");
        if (ReferenceEquals(args.InvokedItemContainer, SetupItem) && GuidePage.Visibility == Visibility.Visible)
            ShowGuide(false);
        if (ReferenceEquals(args.InvokedItemContainer, ReloadItem))
        {
            // Recién creado, el navegador aún no está listo y recargar lanza: ya está cargando, no hay nada que hacer.
            if (_web is null)
            {
                _rescue.Forget();       // se había caído
                Reveal();
            }
            else if (_web is { CoreWebView2: not null } web)
            {
                try
                {
                    web.Reload();
                }
                catch (Exception error) when (error is InvalidOperationException or System.Runtime.InteropServices.COMException)
                {
                }
            }
        }
    }

    private static Visibility ShowIf(bool shown) => shown ? Visibility.Visible : Visibility.Collapsed;

    private void ShowStatus()
    {
        PauseButton.IsEnabled = _engine.State is not (LinkState.Starting or LinkState.EngineMissing or LinkState.Stopped);
        StatusText.Text = _engine.StatusText;
        ToolTipService.SetToolTip(StatusBadge, StatusText.Text);
        StatusDot.Fill = new SolidColorBrush(_engine.State switch
        {
            LinkState.Connected when _engine.Paused => Colors.Goldenrod,
            LinkState.Connected => Colors.MediumSeaGreen,
            LinkState.Starting or LinkState.Connecting => Colors.Goldenrod,
            _ when _engine.Waiting => Colors.Goldenrod,
            _ => Colors.IndianRed,
        });
    }
}
