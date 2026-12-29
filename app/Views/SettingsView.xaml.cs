using System.Diagnostics;
using System.Globalization;
using System.Net;
using System.Reflection;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Windows.ApplicationModel.DataTransfer;

namespace MuseWindows.Views;

/// <summary>Ajustes generales de la app y el estado de la conexión de este PC con Muse.</summary>
public sealed partial class SettingsView : UserControl
{
    private EngineClient _engine = null!;
    private bool _showing;
    private bool _updating;         // buscando o descargando una actualización
    private bool _checkFailed;      // la última consulta a GitHub no salió
    private CancellationTokenSource? _download;
    private string _updateProblem = "";
    private int _windowsRequest;    // la última lista de ventanas pedida; las anteriores se ignoran
    private IReadOnlyList<EngineClient.WindowChoice>? _lastWindows;   // la última lista recibida
    private int _ttsSaveRequest, _ttsTestRequest, _ttsVoicesRequest, _ttsLaunchRequest;
    private bool _ttsDirty;         // hay cambios sin guardar: el estado del motor no pisa el formulario
    private bool _ttsClearKey;      // borrar la clave guardada al guardar
    private bool _ttsKeySet, _ttsKeyKnown;
    private (string Command, bool Auto) _ttsSaveLaunch;     // lo que se está guardando, para persistirlo al sí
    private string _ttsSavePreset = "custom";               // el ajuste predefinido elegido al guardar
    private readonly DispatcherTimer _ttsServiceTimer = new();
    private int _ttsServicePending;         // la petición al motor que espera respuesta; 0 si ninguna
    private string _ttsServicePendingKind = "";   // "start", "stop" o "state"
    private bool _ttsServiceHeard;          // el motor ya contestó algo de esta petición (está vivo)
    private bool _ttsServiceExtended;       // ya se dio el margen largo de arranque
    private bool _ttsServiceStale;          // el motor no contestó: puede ser antiguo
    private string _chatVisibilitySig = "\0";   // última lista dibujada; si no cambia, no se redibuja

    public SettingsView()
    {
        InitializeComponent();
        Loc.Apply(Content);
        _ttsServiceTimer.Tick += OnTtsServiceTimeout;
    }

    /// <summary>El usuario quiere abrir «Conexión».</summary>
    public event Action? SetupRequested;

    public void Initialize(EngineClient engine)
    {
        _engine = engine;
        _showing = true;
        ShowTheme();
        AppSettings.ThemeChanged += ShowTheme;
        StartupSwitch.IsOn = AppSettings.StartWithWindows;
        ExplorerSwitch.IsOn = ShowToMuse.InExplorer;
        ShowMuses();
        TraySwitch.IsOn = AppSettings.KeepInTray;
        NotifySwitch.IsOn = AppSettings.NotifyMessages;
        UpdatesSwitch.IsOn = AppSettings.CheckUpdates;
        MascotSwitch.IsOn = AppSettings.Mascot;
        CallsSwitch.IsOn = CallHeadphonesBox.IsEnabled = CallVideoBox.IsEnabled = AppSettings.Calls;
        CallVideoBox.IsChecked = AppSettings.CallVideo;
        ToolTipService.SetToolTip(CallVideoBox, Loc.T("La mascota enseña en directo el vídeo de Muse durante la llamada, en vez de una animación. Gasta alrededor de 1 Mbit/s mientras dura. Solo con la mascota a la vista; si el vídeo no arranca, la llamada sigue solo con voz."));
        CallHeadphonesBox.IsChecked = AppSettings.CallHeadphones;
        ToolTipService.SetToolTip(CallHeadphonesBox, Loc.T("Con auriculares el micrófono sigue abierto mientras Muse habla, y puedes interrumpirle. Con altavoces se cierra mientras habla, para que no se oiga a sí mismo."));
        MascotSizeBox.SelectedItem = MascotSizeBox.Items.OfType<ComboBoxItem>().First(item => (string)item.Tag == AppSettings.MascotSize);
        MascotSizeBox.IsEnabled = MascotCustomPxBox.IsEnabled = AppSettings.Mascot;
        MascotCustomPxBox.Value = AppSettings.MascotCustomPx;
        ShowMascotCustomPx();
        ActSwitch.IsOn = ActKeyBox.IsEnabled = AppSettings.ActOnly;
        TenVoiceSwitch.IsOn = AppSettings.TenVoice;
        MicGateSwitch.IsOn = AppSettings.MicGate;
        ShowMicGateEnabled();
        KeepChatTargetSwitch.IsOn = AppSettings.KeepChatTarget;
        var tts = AppSettings.Tts;
        // El ajuste predefinido guardado manda aunque los valores se hayan editado
        // después de elegirlo; sin elección guardada se deduce de los valores.
        FillTts(tts.Provider, tts.Url, tts.Model, tts.Voice, tts.Speed, tts.Instructions,
            tts.Preset.Length > 0
                ? tts.Preset
                : InferTtsPreset(tts.Provider, tts.Url, tts.Model, tts.Voice, tts.Instructions));
        var launch = AppSettings.TtsLaunch;
        FillTtsLaunch(launch.Command, launch.Auto);
        ToolTipService.SetToolTip(ActKeyBox, Loc.T("Una combinación de teclas que abre «Solo actuar» desde cualquier programa, y lo cierra si ya está abierto."));
        foreach (var (box, keys) in new[]
                 {
                     (QuickKeyBox, AppSettings.QuickKey), (SnipKeyBox, AppSettings.SnipKey), (VoiceKeyBox, AppSettings.VoiceKey),
                     (ActKeyBox, AppSettings.ActKey),
                 })
        {
            box.Items.Clear();
            foreach (var choice in HotKeys.Choices.Concat(HotKeys.Choices.Contains(keys) ? [] : [keys]))
            {
                box.Items.Add(new ComboBoxItem { Content = choice.Length == 0 ? Loc.T("Apagado") : HotKeys.Label(choice), Tag = choice });
            }
            box.SelectedItem = box.Items.OfType<ComboBoxItem>().First(item => (string)item.Tag == keys);
        }
        ShowHotKeys();
        AppSettings.SavedChanged += () => DispatcherQueue.TryEnqueue(ShowUnsaved);
        ShowUnsaved();
        LanguageBox.SelectedItem = LanguageBox.Items.OfType<ComboBoxItem>()
            .First(item => (string)item.Tag == AppSettings.Language);
        _showing = false;
        var assembly = Assembly.GetExecutingAssembly();
        // Kai: la versión visible lleva la serie ("0.1.143-kai.1").
        var version = Updater.CurrentDisplay;
        var built = assembly.GetCustomAttributes<AssemblyMetadataAttribute>()
            .FirstOrDefault(data => data.Key == "BuildTime")?.Value;
        if (DateTimeOffset.TryParse(built, System.Globalization.CultureInfo.InvariantCulture,
                System.Globalization.DateTimeStyles.AssumeUniversal, out var when))
        {
            version = Loc.T("{0} (compilada el {1})", version, Loc.DayAndTime(when));
        }
        VersionText.Text = Loc.T("Zendrhax Link Kai {0}. App de la comunidad para Muse; no es un producto oficial de Meta.",
            version) + "\n" + Loc.T("Hecho por attoJPN (fork de Zendrhax Link, de rody8708).");
        engine.StatusChanged += ShowConnection;
        engine.SetupChanged += ShowConnection;
        engine.PairingChanged += ShowUpdate;
        engine.PermissionsChanged += ShowAwake;
        engine.StatusChanged += ShowAwake;
        engine.AwakeChanged += ShowAwake;
        engine.TenVoiceChanged += ShowTenVoice;
        ShowTenVoice();
        engine.TtsConfigChanged += OnTtsConfigChanged;
        engine.TtsTested += OnTtsTested;
        engine.TtsVoicesListed += OnTtsVoicesListed;
        engine.TtsServiceChanged += OnTtsServiceChanged;
        if (engine.Tts is not null)
        {
            OnTtsConfigChanged(0, true, "");
        }
        ShowTtsLaunchStatus();
        var stateRequest = engine.RequestTtsServiceState();
        if (engine.State is not (LinkState.Starting or LinkState.EngineMissing or LinkState.Stopped))
        {
            // Con el motor en marcha, si no contesta a esto en unos segundos es que
            // es antiguo y no conoce el servicio local: se dice, no se espera en silencio.
            ArmTtsServiceTimeout(stateRequest, "state", 10);
        }
        engine.WindowsListed += OnWindowsListed;
        ShowScreenshotWindows(null);        // lo guardado, hasta que se pida la lista de verdad
        engine.ChatsChanged += ShowCallChats;
        ShowCallChats();                    // lo guardado, hasta que el motor liste los chats
        engine.AllChatsChanged += ShowChatVisibility;
        ShowChatVisibility();               // vacío hasta que el motor liste los chats
        ShowAwake();
        ShowConnection();
        Updater.Changed += () => DispatcherQueue.TryEnqueue(ShowUpdate);
        ShowUpdate();
    }

    private void ShowUnsaved() => UnsavedBar.IsOpen = AppSettings.Unsaved;

    private void OnSaveAgain(object sender, RoutedEventArgs e) => AppSettings.Save();

    private void ShowTheme() => ThemeBox.SelectedItem = ThemeBox.Items.OfType<ComboBoxItem>()
        .First(item => (string)item.Tag == AppSettings.Theme);

    private void OnThemeChosen(object sender, SelectionChangedEventArgs e)
    {
        if (ThemeBox.SelectedItem is ComboBoxItem { Tag: string theme } && theme != AppSettings.Theme)
            AppSettings.Theme = theme;
    }

    /// <summary>Qué versión hay, si existe una más nueva y qué hace el botón.</summary>
    private void ShowUpdate()
    {
        ReconnectButton.IsEnabled = !PairingInProgress;
        if (_updating) return;
        var current = Updater.CurrentDisplay;
        if (!Updater.Enabled)
        {
            // Kai sin repositorio de distribución: no hay nada que consultar.
            // Se dice tal cual, sin botón ni error de conexión.
            UpdateCard.Description = Loc.T("Tienes la versión {0}.", current) + " "
                + Loc.T("Las actualizaciones automáticas están desactivadas.");
            UpdateButton.Visibility = Visibility.Collapsed;
            UpdateNotes.Visibility = Visibility.Collapsed;
            UpdatesSwitch.IsEnabled = false;
            return;
        }
        UpdateButton.Visibility = Visibility.Visible;
        UpdatesSwitch.IsEnabled = true;
        var latest = Updater.Latest;
        string status;
        if (Updater.Available)
        {
            status = Loc.T("Hay una versión nueva: {0}. Tienes la {1}.", latest!.Display, current);
            UpdateButton.Content = latest.CanInstall
                ? Loc.T("Actualizar a {0}", latest.Display)
                : Loc.T("Abrir la página de descarga");
        }
        else
        {
            status = latest is not null
                ? Loc.T("Tienes la última versión ({0}).", current)
                : Loc.T("Tienes la versión {0}.", current);
            if (_checkFailed)
            {
                status += " " + Loc.T("No se pudo consultar si hay una más nueva. Comprueba tu conexión a internet.");
            }
            UpdateButton.Content = Loc.T("Buscar actualizaciones");
        }
        UpdateCard.Description = _updateProblem.Length > 0 ? status + " " + _updateProblem : status;
        UpdateNotes.Visibility = Updater.Available ? Visibility.Visible : Visibility.Collapsed;
        UpdateButton.IsEnabled = !PairingInProgress;
        if (PairingInProgress) UpdateCard.Description = Loc.T("Espera a que termine la vinculación para actualizar.");
    }

    private bool PairingInProgress => _engine.Pairing.Busy || _engine.Pairing.Bluetooth is "lent" or "unknown";

    private void OnCancelDownload(object sender, RoutedEventArgs e) => _download?.Cancel();

    private void OnUpdateNotes(object sender, RoutedEventArgs e) => Updater.OpenPage(Updater.Latest);

    private void OnUpdatesToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.CheckUpdates = UpdatesSwitch.IsOn;
        }
    }

    /// <summary>El botón busca una versión nueva o, si ya la hay, la descarga, la comprueba y la instala.</summary>
    private async void OnUpdate(object sender, RoutedEventArgs e)
    {
        if (_updating)
        {
            return;
        }
        _updateProblem = "";
        if (!Updater.Available)
        {
            _updating = true;
            UpdateButton.IsEnabled = false;
            UpdateButton.Content = Loc.T("Buscando…");
            _checkFailed = await Updater.CheckAsync() is null;
            _updating = false;
            ShowUpdate();
            return;
        }
        // Puede haberse publicado otra más nueva desde que se detectó esta: se vuelve a preguntar
        // para instalar siempre la última. Si no se puede consultar, vale la que ya se conocía.
        _updating = true;
        UpdateButton.IsEnabled = false;
        UpdateButton.Content = Loc.T("Buscando…");
        await Updater.CheckAsync();
        _updating = false;
        ShowUpdate();
        if (!Updater.Available)
        {
            return;
        }
        var release = Updater.Latest!;
        if (!release.CanInstall)
        {
            Updater.OpenPage(release);
            return;
        }
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Actualizar a la versión {0}?", release.Display),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "La app se cierra, se actualiza y vuelve a abrirse sola. Tu PC se desconecta de Muse " +
                    "alrededor de un minuto y las terminales que Muse tenga abiertas se cierran."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Actualizar ahora"),
            CloseButtonText = Loc.T("Más tarde"),
            DefaultButton = ContentDialogButton.Primary,
        };
        if (await dialog.ShowThemed() != ContentDialogResult.Primary || PairingInProgress)
        {
            return;
        }
        _updating = true;
        UpdateButton.IsEnabled = false;
        UpdateButton.Content = Loc.T("Descargando… {0} %", 0);
        using var download = new CancellationTokenSource();
        _download = download;
        CancelDownload.Visibility = Visibility.Visible;
        try
        {
            var shown = 0;
            var progress = new Progress<double>(done =>
            {
                var percent = (int)(done * 100);
                if (percent != shown && _updating)
                {
                    shown = percent;
                    UpdateButton.Content = Loc.T("Descargando… {0} %", percent);
                }
            });
            var installer = await Updater.DownloadAsync(release, progress, download.Token);
            download.Token.ThrowIfCancellationRequested();
            if (PairingInProgress || _engine.SavingPermission || _engine.PermissionError)
            {
                _updateProblem = Loc.T("Termina la vinculación y guarda los permisos antes de actualizar.");
                return;
            }
            UpdateButton.Content = Loc.T("Instalando…");
            Updater.Install(installer);
            ((App)Application.Current).Quit();
        }
        catch (OperationCanceledException)
        {
            _updateProblem = download.IsCancellationRequested ? Loc.T("Descarga cancelada.")
                : Loc.T("La descarga no avanzó. Vuelve a intentarlo.");
        }
        catch (Exception error) when (error is System.Net.Http.HttpRequestException or IOException
                                          or InvalidDataException
                                          or UnauthorizedAccessException or System.ComponentModel.Win32Exception)
        {
            Paths.LogAppError(error);
            _updateProblem = error is InvalidDataException
                ? Loc.T("La descarga no coincide con la versión publicada y no se instaló. Inténtalo más tarde.")
                : Loc.T("No se pudo descargar la actualización. Inténtalo más tarde o usa «Ver novedades» para bajarla a mano.");
        }
        finally
        {
            _download = null;
            CancelDownload.Visibility = Visibility.Collapsed;
            _updating = false;
            ShowUpdate();
        }
    }

    private void ShowConnection()
    {
        ConnectionCard.Description = string.IsNullOrEmpty(_engine.NodeId)
            ? _engine.StatusText
            : Loc.T("{0} · Dispositivo {1}", _engine.StatusText, _engine.NodeId);
        var help = _engine.State switch
        {
            LinkState.NotPaired => Loc.T(
                "Este PC todavía no está vinculado a tu cuenta de Muse. Abre «Token y vinculación» para ver cómo se hace."),
            LinkState.EngineMissing => Loc.T(
                "Falta una parte de la aplicación (el motor). Vuelve a instalar Zendrhax Link."),
            _ => "",
        };
        HelpBar.Message = help;
        HelpBar.IsOpen = help.Length > 0;
        UnpairCard.Visibility = _engine.Paired ? Visibility.Visible : Visibility.Collapsed;
    }

    private void OnOpenSetup(object sender, RoutedEventArgs e) => SetupRequested?.Invoke();

    private async void OnUnpair(object sender, RoutedEventArgs e)
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Desvincular este PC?"),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "Muse dejará de poder usar este PC. Para volver a usarlo tendrás que vincularlo otra vez " +
                    "con el móvil.\n\nQuítalo también en la app de Muse: Ajustes › Dispositivos."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Desvincular"),
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        if (await dialog.ShowThemed() == ContentDialogResult.Primary)
        {
            _engine.Unpair();
        }
    }

    // --- Varios Muse en este PC: solo el dueño, desde aquí, y cambiando se reinicia la app ---

    private MuseBook _muses = MuseBook.Empty;
    private bool _listingMuses;

    private string MuseName(string id) =>
        _muses.All(Loc.T("Principal")).FirstOrDefault(account => account.Id == id)?.Name ?? Loc.T("Principal");

    private void ShowMuses(string? note = null)
    {
        _muses = MuseAccounts.Load(Paths.Data);
        _listingMuses = true;
        MuseBox.Items.Clear();
        foreach (var account in _muses.All(Loc.T("Principal")))
        {
            MuseBox.Items.Add(new ComboBoxItem { Content = account.Name, Tag = account.Id });
        }
        MuseBox.SelectedItem = MuseBox.Items.OfType<ComboBoxItem>().FirstOrDefault(item => (string)item.Tag == Paths.Muse);
        _listingMuses = false;
        // Lo guardado manda al abrir la app: si no es el que se está usando, falta reiniciarla.
        note ??= _muses.Current != Paths.Muse
            ? Loc.T("Al abrir la app otra vez se usará «{0}».", MuseName(_muses.Current))
            : null;
        MuseBar.Message = note ?? "";
        MuseBar.IsOpen = note is not null;
    }

    private async Task<bool> AskMuse(string title, string text, string yes, UIElement? extra = null)
    {
        var body = new StackPanel { Spacing = 12, MaxWidth = 420 };
        body.Children.Add(new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap });
        if (extra is not null)
        {
            body.Children.Add(extra);
        }
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = title,
            Content = body,
            PrimaryButtonText = yes,
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        // Con un aviso ya abierto no se abre otro encima: WinUI no lo admite.
        if (_museAsking)
        {
            return false;
        }
        _museAsking = true;
        try
        {
            return await dialog.ShowThemed() == ContentDialogResult.Primary;
        }
        catch (Exception error) when (error is System.Runtime.InteropServices.COMException or InvalidOperationException)
        {
            Paths.LogAppError(error);
            return false;
        }
        finally
        {
            _museAsking = false;
        }
    }

    private bool _museAsking;

    private bool MuseBusy()
    {
        if (_engine.InCall)
        {
            ShowMuses(Loc.T("Cuelga la llamada antes de cambiar de Muse."));
            return true;
        }
        return false;
    }

    private void UseMuse(MuseBook book)
    {
        if (!MuseAccounts.Save(Paths.Data, book))
        {
            ShowMuses(Loc.T("No se ha podido guardar."));
            return;
        }
        ((App)Application.Current).RestartApp();
        ShowMuses();
    }

    private async void OnMuseChosen(object sender, SelectionChangedEventArgs e)
    {
        if (_listingMuses || MuseBox.SelectedItem is not ComboBoxItem { Tag: string id } || id == Paths.Muse)
        {
            return;
        }
        if (!MuseBusy() && await AskMuse(Loc.T("¿Cambiar a «{0}»?", MuseName(id)), Loc.T(
                "La app se reinicia y este PC se conecta a ese Muse. Lo que Muse esté haciendo ahora se corta y las " +
                "terminales que tenga abiertas se cierran.\n\nLos permisos no cambian: lo que tienes abierto para uno lo " +
                "está para el otro."), Loc.T("Cambiar y reiniciar")))
        {
            UseMuse(MuseAccounts.Switch(MuseAccounts.Load(Paths.Data), id));
            return;
        }
        ShowMuses(MuseBar.IsOpen ? MuseBar.Message : null);
    }

    private void OnMuseMore(object sender, RoutedEventArgs e)
    {
        var menu = new MenuFlyout();
        void Add(string text, Action act, bool enabled = true)
        {
            var item = new MenuFlyoutItem { Text = text, IsEnabled = enabled };
            item.Click += (_, _) => act();
            menu.Items.Add(item);
        }
        Add(Loc.T("Añadir otro Muse…"), AddMuse, _muses.Others.Count < MuseAccounts.Most);
        Add(Loc.T("Cambiar el nombre de este…"), RenameMuse);
        Add(Loc.T("Quitar uno de este PC…"), RemoveMuse, _muses.Others.Any(account => account.Id != Paths.Muse));
        menu.ShowAt(MuseMore);
    }

    private async void AddMuse()
    {
        if (MuseBusy())
        {
            return;
        }
        var box = new TextBox { PlaceholderText = Loc.T("Por ejemplo: Trabajo"), MaxLength = MuseAccounts.LongestName };
        if (!await AskMuse(Loc.T("Añadir otro Muse"), Loc.T(
                "Ponle un nombre para reconocerlo. Al añadirlo la app se reinicia sin vincular, como la primera vez: " +
                "tendrás que poner el token de ese Muse y vincular este PC desde su app.\n\nTu Muse de ahora no se toca: " +
                "puedes volver a él cuando quieras."), Loc.T("Añadir y reiniciar"), box))
        {
            return;
        }
        var book = MuseAccounts.Load(Paths.Data);
        var id = MuseAccounts.NewId(book);
        var added = MuseAccounts.Add(book, box.Text, id);
        if (ReferenceEquals(added, book))
        {
            ShowMuses(MuseAccounts.CleanName(box.Text).Length == 0
                ? Loc.T("Hace falta un nombre.")
                : Loc.T("Ya hay uno con ese nombre, o no caben más (como mucho {0}).", MuseAccounts.Most + 1));
            return;
        }
        UseMuse(MuseAccounts.Switch(added, id));
    }

    private async void RenameMuse()
    {
        var box = new TextBox { Text = MuseName(Paths.Muse), MaxLength = MuseAccounts.LongestName };
        if (!await AskMuse(Loc.T("Nombre de este Muse"), Loc.T(
                "Es solo para reconocerlo en esta lista: no cambia cómo se llama tu Muse."), Loc.T("Guardar"), box))
        {
            return;
        }
        var book = MuseAccounts.Load(Paths.Data);
        var renamed = MuseAccounts.Rename(book, Paths.Muse, box.Text);
        ShowMuses(ReferenceEquals(renamed, book)
            ? Loc.T("Ese nombre no vale o ya lo tiene otro.")
            : MuseAccounts.Save(Paths.Data, renamed) ? null : Loc.T("No se ha podido guardar."));
    }

    private async void RemoveMuse()
    {
        var which = new ComboBox { HorizontalAlignment = HorizontalAlignment.Stretch };
        foreach (var account in _muses.Others.Where(account => account.Id != Paths.Muse))
        {
            which.Items.Add(new ComboBoxItem { Content = account.Name, Tag = account.Id });
        }
        which.SelectedIndex = 0;
        if (!await AskMuse(Loc.T("Quitar un Muse de este PC"), Loc.T(
                "Se borran de este PC su vinculación y su inicio de sesión del chat. No se puede deshacer.\n\nEn la app " +
                "de Muse de esa cuenta, este PC seguirá en Dispositivos hasta que lo quites allí."), Loc.T("Quitar"), which)
            || which.SelectedItem is not ComboBoxItem { Tag: string id })
        {
            return;
        }
        var book = MuseAccounts.Load(Paths.Data);
        var left = MuseAccounts.Remove(book, id);
        if (ReferenceEquals(left, book) || !MuseAccounts.Save(Paths.Data, left))
        {
            ShowMuses(Loc.T("No se ha podido guardar."));
            return;
        }
        ShowMuses(MuseAccounts.Forget(Paths.Data, id)
            ? null
            : Loc.T("Ya no está en la lista, pero no se han podido borrar todos sus archivos: cierra la app y bórralos desde «Carpeta de registros»."));
    }

    private void OnExplorerToggled(object sender, RoutedEventArgs e)
    {
        if (_showing)
        {
            return;
        }
        ShowToMuse.InExplorer = ExplorerSwitch.IsOn;
        // Si Windows no dejó guardarlo, el interruptor vuelve a decir la verdad.
        _showing = true;
        ExplorerSwitch.IsOn = ShowToMuse.InExplorer;
        _showing = false;
    }

    private void OnStartupToggled(object sender, RoutedEventArgs e)
    {
        if (_showing)
        {
            return;
        }
        AppSettings.StartWithWindows = StartupSwitch.IsOn;
        // Si Windows no dejó guardarlo, el interruptor vuelve a decir la verdad.
        _showing = true;
        StartupSwitch.IsOn = AppSettings.StartWithWindows;
        _showing = false;
    }

    private void OnTrayToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.KeepInTray = TraySwitch.IsOn;
        }
    }

    private void OnCallsToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.Calls = CallHeadphonesBox.IsEnabled = CallVideoBox.IsEnabled = CallsSwitch.IsOn;
        }
    }

    private void OnActToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.ActOnly = ActKeyBox.IsEnabled = ActSwitch.IsOn;
            ShowHotKeys();
        }
    }

    private void OnTenVoiceToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.TenVoice = TenVoiceSwitch.IsOn;
            _engine.SetTenVoice(TenVoiceSwitch.IsOn);       // sin reiniciar el motor
            ShowTenVoice();
        }
    }

    /// <summary>Con auriculares la puerta automática no actúa (el motor no cierra el
    /// micrófono), así que la tarjeta se enseña apagada; el valor guardado no cambia.</summary>
    private void ShowMicGateEnabled()
    {
        var enabled = CallHeadphonesBox.IsChecked != true;
        MicGateCard.IsEnabled = MicGateSwitch.IsEnabled = enabled;
        MicGateCard.Opacity = enabled ? 1.0 : 0.5;
    }

    private void OnMicGateToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.MicGate = MicGateSwitch.IsOn;
            _engine.SetMicGate(MicGateSwitch.IsOn);       // sin reiniciar el motor
        }
    }

    private void OnKeepChatTargetToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.KeepChatTarget = KeepChatTargetSwitch.IsOn;
            _engine.SetKeepChatTarget();       // sin reiniciar el motor
        }
    }

    /// <summary>Con MUSEWIN_TEN_VOICE puesta, la lectura sigue encendida aunque el interruptor diga que no:
    /// se dice, para que lo que se ve no contradiga lo que se oye. Sin servicio registrado no
    /// suena nada aunque la variable esté puesta: eso lo dice el aviso de sin registrar.</summary>
    private void ShowTenVoice()
    {
        var configured = _engine.Tts?.Configured ?? AppSettings.TtsRegistered;
        TenVoiceEnvText.Visibility = _engine.TenVoiceEnvOn && !AppSettings.TenVoice && configured
            ? Visibility.Visible : Visibility.Collapsed;
        TtsUnconfiguredText.Visibility = configured
            ? Visibility.Collapsed : Visibility.Visible;
    }

    // --- Servicio de voz registrado (TTS) -----------------------------------
    // Lo no secreto se guarda en AppSettings al recibir el sí del motor; la clave
    // la guarda el motor cifrada y aquí solo se sabe si hay una guardada.

    private static readonly (string Tag, string Provider, string Url, string Model, string Voice,
        string Instructions)[] TtsPresets =
    [
        ("voicevox", "voicevox", "http://127.0.0.1:50021", "", "3", ""),
        ("aivis", "voicevox", "http://127.0.0.1:10101", "", "", ""),
        // irodori-cpu serve: la voz es el nombre registrado con --add-voice.
        ("irodori", "openai", "http://127.0.0.1:8080/v1", "irodori-tts-v5-pdd4", "muse", ""),
        ("openai", "openai", "https://api.openai.com/v1", "tts-1", "alloy", ""),
        ("minimax", "minimax", "https://api.minimax.io", "speech-2.8-hd", "", ""),
    ];

    private string TtsProviderTag =>
        TtsProviderBox.SelectedItem is ComboBoxItem { Tag: string provider } ? provider : "minimax";

    private string TtsPresetTag =>
        TtsPresetBox.SelectedItem is ComboBoxItem { Tag: string preset } ? preset : "custom";

    /// <summary>Solo para el primer arranque sin elección guardada: si los valores
    /// coinciden tal cual con un ajuste predefinido, ese; si no, «Personalizado».</summary>
    // Sin preset guardado (registros anteriores): se infiere solo por tipo y
    // dirección, que ya distinguen cada preset; la voz o el modelo editados
    // no convierten el registro en «personalizado».
    private static string InferTtsPreset(string provider, string url, string model, string voice,
        string instructions) =>
        TtsPresets.FirstOrDefault(candidate => candidate.Provider == provider &&
            candidate.Url == url).Tag ?? "custom";

    /// <summary>Rellena el formulario. El ajuste predefinido enseñado solo cambia si se
    /// pasa <paramref name="preset"/> (al arrancar o al elegir uno): editar valores o
    /// recibir el estado del motor no lo pasa a «Personalizado» por su cuenta.</summary>
    private void FillTts(string provider, string url, string model, string voice, double speed,
        string instructions, string? preset = null)
    {
        var showing = _showing;
        _showing = true;
        TtsProviderBox.SelectedItem = TtsProviderBox.Items.OfType<ComboBoxItem>()
            .FirstOrDefault(item => (string)item.Tag == provider) ?? TtsProviderBox.Items[0];
        TtsUrlBox.Text = url;
        TtsModelBox.Text = model;
        TtsVoiceBox.Text = voice;
        TtsInstructionsBox.Text = instructions;
        TtsSpeedBox.Text = speed.ToString("0.##", Loc.Culture);
        if (preset is not null)
        {
            TtsPresetBox.SelectedItem = TtsPresetBox.Items.OfType<ComboBoxItem>()
                .FirstOrDefault(item => (string)item.Tag == preset)
                ?? TtsPresetBox.Items.OfType<ComboBoxItem>()
                    .First(item => (string)item.Tag == "custom");
        }
        _showing = showing;
        UpdateTtsPanels();
        UpdateTtsKeyText();
        UpdateTtsWarnings();
    }

    private void OnTtsPresetChosen(object sender, SelectionChangedEventArgs e)
    {
        if (_showing || TtsPresetBox.SelectedItem is not ComboBoxItem { Tag: string tag })
        {
            return;
        }
        _ttsDirty = true;       // la elección se guarda al pulsar «Guardar y aplicar»
        if (tag == "custom")
        {
            return;             // elegir «Personalizado» a mano no toca los valores
        }
        var preset = TtsPresets.First(candidate => candidate.Tag == tag);
        FillTts(preset.Provider, preset.Url, preset.Model, preset.Voice, 1.0, preset.Instructions,
            tag);
        if (tag == "irodori")
        {
            // Plantilla para editar: con el hueco <…> sin rellenar no se arranca nada.
            // Los demás ajustes predefinidos no tocan el comando escrito.
            var showing = _showing;
            _showing = true;
            TtsLaunchCommandBox.Text = Loc.T(
                "wsl.exe -- bash -lc \"exec $HOME/.local/bin/irodori-cpu serve irodori-tts-v5-pdd4 --add-voice muse=<archivo-de-voz>\"");
            _showing = showing;
        }
        ShowTtsStatus("");
    }

    private void FillTtsLaunch(string command, bool auto)
    {
        var showing = _showing;
        _showing = true;
        TtsLaunchCommandBox.Text = command;
        TtsLaunchAutoBox.IsChecked = auto;
        _showing = showing;
        ShowTtsLaunchStatus();
    }

    private void OnTtsLaunchEdited(object sender, TextChangedEventArgs e)
    {
        if (!_showing)
        {
            _ttsDirty = true;       // editar el comando no cambia el ajuste predefinido elegido
        }
    }

    private void OnTtsLaunchAutoChanged(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            _ttsDirty = true;
        }
    }

    private void OnTtsLaunchStart(object sender, RoutedEventArgs e)
    {
        if (TryReadTtsForm(out var form))
        {
            TtsLaunchStartButton.IsEnabled = false;
            ShowTtsStatus(Loc.T("Arrancando el servicio local…"));
            _ttsLaunchRequest = _engine.StartTtsService(form);
            // El motor nuevo avisa enseguida de que está arrancando; si en 10 segundos
            // no llega nada, probablemente es un motor antiguo que no conoce esta
            // petición y nunca contestará.
            ArmTtsServiceTimeout(_ttsLaunchRequest, "start", 10);
        }
    }

    private void OnTtsLaunchStop(object sender, RoutedEventArgs e)
    {
        TtsLaunchStopButton.IsEnabled = false;
        _ttsLaunchRequest = _engine.StopTtsService();
        ArmTtsServiceTimeout(_ttsLaunchRequest, "stop", 20);
    }

    /// <summary>Abre en el Explorador la carpeta donde queda el registro del servicio
    /// local, con el archivo seleccionado si ya existe. La ruta no se enseña en pantalla:
    /// no se podía ni copiar.</summary>
    private void OnTtsLaunchOpenLog(object sender, RoutedEventArgs e)
    {
        var log = TtsServiceLogPath();
        var folder = Path.GetDirectoryName(log) is { Length: > 0 } parent ? parent : Paths.Data;
        Directory.CreateDirectory(folder);
        var start = new ProcessStartInfo("explorer.exe");
        start.ArgumentList.Add(File.Exists(log) ? $"/select,{log}" : folder);
        Process.Start(start);
    }

    /// <summary>Dónde quedó la salida del servicio local: lo que diga el motor, o la
    /// ruta de siempre en la carpeta de datos si el motor no ha dicho nada.</summary>
    private string TtsServiceLogPath() =>
        _engine.TtsService is { LogPath.Length: > 0 } service ? service.LogPath : Paths.TtsServiceLog;

    private void ArmTtsServiceTimeout(int request, string kind, int seconds)
    {
        _ttsServicePending = request;
        _ttsServicePendingKind = kind;
        _ttsServiceHeard = false;
        _ttsServiceExtended = false;
        _ttsServiceStale = false;
        _ttsServiceTimer.Stop();
        _ttsServiceTimer.Interval = TimeSpan.FromSeconds(seconds);
        _ttsServiceTimer.Start();
    }

    /// <summary>El motor no contestó a tiempo. Si ya había avisado de que el servicio
    /// estaba arrancando, se le da el margen de la espera de respuesta (hasta un
    /// minuto); si no llegó nada, se avisa de que el motor puede ser antiguo y se
    /// dejan los botones otra vez utilizables, en vez de quedarse en «arrancando…».</summary>
    private void OnTtsServiceTimeout(object? sender, object e)
    {
        _ttsServiceTimer.Stop();
        if (_ttsServicePending == 0)
        {
            return;
        }
        if (_ttsServicePendingKind == "start" && _ttsServiceHeard && !_ttsServiceExtended)
        {
            _ttsServiceExtended = true;
            _ttsServiceTimer.Interval = TimeSpan.FromSeconds(65);
            _ttsServiceTimer.Start();
            return;
        }
        _ttsServicePending = 0;
        _ttsServiceStale = true;
        ShowTtsLaunchStatus();
        ShowTtsStatus(Loc.T(
            "El motor no respondió sobre el servicio local. Puede que el motor instalado sea antiguo: cierra Zendrhax Link, vuelve a ejecutar apply-engine-glue y prueba otra vez. Revisa el registro con el botón «Abrir la carpeta del registro»."));
    }

    private void OnTtsServiceChanged(int id, bool ok, string problem)
    {
        _ttsServiceStale = false;       // el motor contesta: no es el antiguo
        if (id != 0 && id == _ttsServicePending)
        {
            _ttsServicePending = 0;
            _ttsServiceTimer.Stop();
        }
        else if (_ttsServicePending != 0)
        {
            _ttsServiceHeard = true;    // aviso de estado: el motor está vivo y en ello
        }
        ShowTtsLaunchStatus();
        if (id != 0 && id == _ttsLaunchRequest)
        {
            ShowTtsStatus(ok || problem.Length == 0 ? "" : TtsProblemText(
                problem.StartsWith("launch_") ? problem : "launch_" + problem));
        }
    }

    /// <summary>Estado del servicio local: sin arrancar, esperando respuesta, responde
    /// o terminó con su código. Con una dirección que no es de este PC el comando no
    /// se usa y se dice por qué. Parar solo vale para el que arrancó Zendrhax Link.</summary>
    private void ShowTtsLaunchStatus()
    {
        var external = Uri.TryCreate(TtsUrlBox.Text.Trim(), UriKind.Absolute, out var uri) &&
            uri.Scheme is "http" or "https" && !IsLoopback(uri.Host);
        var service = _engine.TtsService;
        TtsLaunchStartButton.IsEnabled = !external && (_ttsServiceStale || service?.State != "starting");
        TtsLaunchStopButton.IsEnabled = _ttsServiceStale ||
            service is { Owned: true, State: "starting" or "ready" };
        string status;
        if (external)
        {
            status = Loc.T(
                "El comando de arranque solo se usa con direcciones de este PC (127.0.0.1 o localhost); con esta dirección no se arranca nada.");
        }
        else if (_ttsServiceStale)
        {
            status = Loc.T(
                "El motor no respondió sobre el servicio local. Puede que el motor instalado sea antiguo: cierra Zendrhax Link, vuelve a ejecutar apply-engine-glue y prueba otra vez.");
        }
        else
        {
            status = service switch
            {
            null => Loc.T("Servicio local: sin arrancar."),
            { Problem: "placeholder" } => Loc.T(
                "El comando todavía tiene un hueco <…>: escribe la ruta real del archivo de voz."),
            { Problem: "no_command" } => Loc.T("Escribe primero el comando de arranque del servicio local."),
            { Problem: "timeout" } => Loc.T(
                "El servicio no respondió a tiempo. Revisa el registro con el botón «Abrir la carpeta del registro»."),
            { Problem: "spawn_failed" } => Loc.T(
                "No se pudo ejecutar el comando de arranque. Revisa el registro con el botón «Abrir la carpeta del registro»."),
            { State: "starting" } => Loc.T("Servicio local: arrancando, esperando respuesta…"),
            { State: "ready" } => Loc.T("Servicio local: el servicio responde."),
            { State: "exited" } => Loc.T(
                "Servicio local: terminó con código {0}. Revisa el registro con el botón «Abrir la carpeta del registro».",
                service.ExitCode?.ToString() ?? "?"),
            _ => Loc.T("Servicio local: sin arrancar."),
            };
        }
        TtsLaunchStatusText.Text = status;
    }

    // Editar valores o cambiar el tipo de servicio no cambia el ajuste
    // predefinido enseñado: solo lo cambia elegir otro en el desplegable.
    private void OnTtsProviderChosen(object sender, SelectionChangedEventArgs e)
    {
        if (!_showing)
        {
            _ttsDirty = true;
            UpdateTtsPanels();
            UpdateTtsWarnings();
        }
    }

    private void OnTtsEdited(object sender, TextChangedEventArgs e)
    {
        if (!_showing)
        {
            _ttsDirty = true;
            UpdateTtsWarnings();
        }
    }

    private void OnTtsKeyEdited(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            _ttsDirty = true;
            if (TtsKeyBox.Password.Length > 0)
            {
                _ttsClearKey = false;
            }
            UpdateTtsKeyText();
        }
    }

    private void OnTtsKeyDelete(object sender, RoutedEventArgs e)
    {
        _ttsClearKey = true;
        _ttsDirty = true;
        var showing = _showing;
        _showing = true;
        TtsKeyBox.Password = "";
        _showing = showing;
        UpdateTtsKeyText();
    }

    /// <summary>La dirección escrita es de este PC (127.0.0.1, localhost…): el
    /// servicio es local y el bloque de arranque tiene sentido. Con una dirección
    /// de internet (o aún sin escribir) ese bloque se esconde y se enseña la clave.</summary>
    private bool TtsUrlIsLoopback =>
        Uri.TryCreate(TtsUrlBox.Text.Trim(), UriKind.Absolute, out var uri) &&
        uri.Scheme is "http" or "https" && IsLoopback(uri.Host);

    private void UpdateTtsPanels()
    {
        var voicevox = TtsProviderTag == "voicevox";
        var local = TtsUrlIsLoopback;
        // El orden de la tarjeta sigue el orden de trabajo: con servicio local,
        // arrancar va tras la dirección y antes de la voz, y la clave se esconde
        // (en este PC no suele hacer falta; con dirección de internet vuelve).
        TtsLaunchPanel.Visibility = local ? Visibility.Visible : Visibility.Collapsed;
        TtsKeyPanel.Visibility = voicevox ? Visibility.Collapsed : Visibility.Visible;
        TtsModelPanel.Visibility = voicevox ? Visibility.Collapsed : Visibility.Visible;
        TtsInstructionsPanel.Visibility = TtsProviderTag == "openai"
            ? Visibility.Visible : Visibility.Collapsed;
        TtsVoiceLabel.Text = voicevox ? Loc.T("Voz / hablante (número)") : Loc.T("Voz");
        TtsVoiceBox.PlaceholderText = voicevox
            ? Loc.T("Número de hablante, por ejemplo 3")
            : Loc.T("Vacío: la voz por defecto del servicio");
    }

    private void UpdateTtsKeyText()
    {
        TtsKeyText.Text = _ttsClearKey
            ? Loc.T("La clave guardada se borrará al guardar.")
            : !_ttsKeyKnown
                ? Loc.T("La clave guardada, si la hay, no se enseña.")
                : _ttsKeySet
                    ? Loc.T("Hay una clave guardada (cifrada). Escribe otra para cambiarla.")
                    : Loc.T("No hay clave guardada.");
        TtsKeyDelete.Visibility = _ttsKeySet && !_ttsClearKey ? Visibility.Visible : Visibility.Collapsed;
    }

    /// <summary>Si la dirección sale de este PC, el texto de las respuestas va a ese servicio:
    /// se dice antes de guardar, y también si va por http sin cifrar.</summary>
    private void UpdateTtsWarnings()
    {
        var external = Uri.TryCreate(TtsUrlBox.Text.Trim(), UriKind.Absolute, out var uri) &&
            uri.Scheme is "http" or "https" && !IsLoopback(uri.Host);
        TtsExternalText.Text = external
            ? Loc.T("La dirección no es de este PC: el texto de las respuestas se enviará a ese servicio para convertirlo en voz.")
            : "";
        TtsExternalText.Visibility = external ? Visibility.Visible : Visibility.Collapsed;
        var insecure = external && uri!.Scheme == "http";
        TtsInsecureText.Text = insecure
            ? Loc.T("Además va por http sin cifrar: el texto y la clave API viajan en claro. Usa https si el servicio lo permite.")
            : "";
        TtsInsecureText.Visibility = insecure ? Visibility.Visible : Visibility.Collapsed;
        UpdateTtsPanels();      // local o de internet: qué bloques se enseñan
        UpdateTtsVoiceAvailability();
        ShowTtsLaunchStatus();      // con dirección externa el comando no se usa, y se dice
    }

    /// <summary>En un servidor compatible con OpenAI (irodori-cpu serve y demás) la
    /// voz es el nombre registrado en el servidor: el hueco lo dice. La lista se
    /// puede buscar igual (el motor la pide al servidor); si el servidor no la
    /// ofrece, se avisa y se escribe a mano. Se reevalúa al editar la dirección
    /// o cambiar el tipo de servicio.</summary>
    private void UpdateTtsVoiceAvailability()
    {
        var compatible = TtsProviderTag == "openai" &&
            !(Uri.TryCreate(TtsUrlBox.Text.Trim(), UriKind.Absolute, out var uri) &&
              uri.Host.Equals("api.openai.com", StringComparison.OrdinalIgnoreCase));
        if (compatible)
        {
            TtsVoiceBox.PlaceholderText = Loc.T(
                "Nombre de voz registrado en el servidor, por ejemplo muse");
        }
        else
        {
            UpdateTtsPanels();      // el hueco de la voz vuelve a su texto normal
        }
    }

    private static bool IsLoopback(string host) =>
        host.Equals("localhost", StringComparison.OrdinalIgnoreCase) ||
        (IPAddress.TryParse(host, out var address) && IPAddress.IsLoopback(address));

    private void ShowTtsStatus(string text)
    {
        TtsStatusText.Text = text;
        TtsStatusText.Visibility = text.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    private bool TryReadTtsForm(out EngineClient.TtsForm form)
    {
        if (TtsUrlBox.Text.Trim().Length == 0)
        {
            // Sin dirección no hay destino: nunca se manda a un sitio por defecto.
            form = null!;
            ShowTtsStatus(Loc.T("Escribe la dirección del servicio o elige un ajuste predefinido."));
            return false;
        }
        var speedText = TtsSpeedBox.Text.Trim();
        if ((!double.TryParse(speedText, NumberStyles.Float, Loc.Culture, out var speed) &&
             !double.TryParse(speedText, NumberStyles.Float, CultureInfo.InvariantCulture, out speed)) ||
            speed is < 0.25 or > 4.0)
        {
            form = null!;
            ShowTtsStatus(Loc.T("La velocidad debe ser un número entre 0,25 y 4."));
            return false;
        }
        form = new EngineClient.TtsForm(TtsProviderTag, TtsUrlBox.Text.Trim(), TtsModelBox.Text.Trim(),
            TtsVoiceBox.Text.Trim(), speed, TtsInstructionsBox.Text.Trim(),
            TtsKeyBox.Password, _ttsClearKey,
            TtsLaunchCommandBox.Text.Trim(), TtsLaunchAutoBox.IsChecked == true);
        return true;
    }

    private string TtsProblemText(string problem) => problem switch
    {
        "provider" => Loc.T("Elige un tipo de servicio válido."),
        "unconfigured" => Loc.T("No hay servicio de voz registrado: elige un ajuste predefinido o escribe la dirección y pulsa «Guardar y aplicar»."),
        "url" => Loc.T("La dirección debe ser una URL http o https válida, sin clave dentro."),
        "model" => Loc.T("El modelo no es válido."),
        "voice" => Loc.T("La voz no es válida. En VOICEVOX y AivisSpeech es el número de hablante."),
        "speed" => Loc.T("La velocidad debe ser un número entre 0,25 y 4."),
        "key" => Loc.T("La clave API no es válida."),
        "instructions" => Loc.T("Las instrucciones de estilo no son válidas."),
        "key_store" => Loc.T("No se pudo guardar la clave cifrada en este PC. No se guardó nada en claro."),
        "auth" => Loc.T("El servicio rechazó la clave API."),
        "unreachable" => Loc.T("No se pudo conectar con el servicio de voz. Comprueba que está en marcha y la dirección."),
        "http" => Loc.T("El servicio de voz devolvió un error."),
        "bad_response" => Loc.T("El servicio de voz devolvió algo que no se entiende."),
        "playback" => Loc.T("Se sintetizó la voz, pero no se pudo reproducir en este PC."),
        "voices_unavailable" => Loc.T("Este servidor no ofrece lista de voces: escribe en «Voz» el nombre de voz registrado en el servidor."),
        "launch_command" => Loc.T("El comando de arranque no es válido."),
        "launch_auto" => Loc.T("El arranque automático no es válido."),
        "launch_external_url" => Loc.T("El comando de arranque solo se usa con direcciones de este PC (127.0.0.1 o localhost); con esta dirección no se arranca nada."),
        "launch_placeholder" => Loc.T("El comando todavía tiene un hueco <…>: escribe la ruta real del archivo de voz."),
        "launch_no_command" => Loc.T("Escribe primero el comando de arranque del servicio local."),
        "launch_timeout" => Loc.T("El servicio no respondió a tiempo. Revisa el registro con el botón «Abrir la carpeta del registro»."),
        "launch_exited" => Loc.T("El servicio local terminó antes de responder. Revisa el registro con el botón «Abrir la carpeta del registro»."),
        "launch_spawn_failed" => Loc.T("No se pudo ejecutar el comando de arranque. Revisa el registro con el botón «Abrir la carpeta del registro»."),
        _ => Loc.T("No se pudo completar. Prueba otra vez."),
    };

    private void OnTtsSave(object sender, RoutedEventArgs e)
    {
        if (TryReadTtsForm(out var form))
        {
            TtsSaveButton.IsEnabled = false;
            ShowTtsStatus(Loc.T("Guardando…"));
            _ttsSaveLaunch = (form.LaunchCommand, form.LaunchAuto);
            _ttsSavePreset = TtsPresetTag;
            _ttsSaveRequest = _engine.SetTtsConfig(form);
        }
    }

    private void OnTtsConfigChanged(int id, bool ok, string problem)
    {
        if (_engine.Tts is not { } state)
        {
            return;
        }
        _ttsKeySet = state.KeySet;
        _ttsKeyKnown = true;
        ShowTenVoice();       // aviso de sin registrar, según el estado real del motor
        TtsEnvText.Text = state.EnvFields.Count > 0
            ? Loc.T("Ahora mismo mandan las variables de entorno MUSEWIN_TTS_* ({0}): esos valores tienen prioridad sobre lo guardado aquí.",
                string.Join(", ", state.EnvFields))
            : "";
        TtsEnvText.Visibility = state.EnvFields.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
        if (id != 0 && id == _ttsSaveRequest)
        {
            TtsSaveButton.IsEnabled = true;
            if (ok)
            {
                _ttsDirty = false;
                _ttsClearKey = false;
                var showing = _showing;
                _showing = true;
                TtsKeyBox.Password = "";
                _showing = showing;
                AppSettings.Tts = (state.Provider, state.Url, state.Model, state.Voice, state.Speed,
                    state.Instructions, _ttsSavePreset);
                AppSettings.TtsLaunch = _ttsSaveLaunch;
                FillTts(state.Provider, state.Url, state.Model, state.Voice, state.Speed, state.Instructions);
                FillTtsLaunch(_ttsSaveLaunch.Command, _ttsSaveLaunch.Auto);
                ShowTtsStatus(Loc.T("Guardado. La lectura ya usa este servicio."));
            }
            else
            {
                ShowTtsStatus(TtsProblemText(problem));
            }
        }
        else if (id == 0 && !_ttsDirty)
        {
            // Al arrancar manda lo que el motor leyó: se enseña tal cual, normalizado.
            // Solo se guarda si es un registro de la app: sin registrar (o solo por
            // variables de entorno) guardar crearía un registro que nadie eligió.
            if (state.Registered)
            {
                // El ajuste predefinido es solo de la app: se conserva el guardado,
                // el estado del motor no lo deduce ni lo cambia.
                AppSettings.Tts = (state.Provider, state.Url, state.Model, state.Voice, state.Speed,
                    state.Instructions, AppSettings.Tts.Preset);
            }
            FillTts(state.Provider, state.Url, state.Model, state.Voice, state.Speed, state.Instructions);
        }
        UpdateTtsKeyText();
        UpdateTtsWarnings();
    }

    private void OnTtsTest(object sender, RoutedEventArgs e)
    {
        if (TryReadTtsForm(out var form))
        {
            TtsTestButton.IsEnabled = false;
            ShowTtsStatus(Loc.T("Probando la voz…"));
            _ttsTestRequest = _engine.TestTts(form,
                Loc.T("Hola, soy Muse. Así sonará mi voz al leer las respuestas."));
        }
    }

    private void OnTtsTested(int id, bool ok, string problem)
    {
        if (id != _ttsTestRequest)
        {
            return;
        }
        TtsTestButton.IsEnabled = true;
        ShowTtsStatus(ok ? Loc.T("Se oyó la prueba: el servicio responde.") : TtsProblemText(problem));
    }

    private void OnTtsVoices(object sender, RoutedEventArgs e)
    {
        if (TryReadTtsForm(out var form))
        {
            TtsVoicesButton.IsEnabled = false;
            ShowTtsStatus(Loc.T("Buscando voces…"));
            _ttsVoicesRequest = _engine.ListTtsVoices(form);
        }
    }

    private void OnTtsVoicesListed(int id, bool ok, string problem,
        IReadOnlyList<EngineClient.TtsVoiceChoice> voices)
    {
        if (id != _ttsVoicesRequest)
        {
            return;
        }
        TtsVoicesButton.IsEnabled = true;
        if (!ok)
        {
            ShowTtsStatus(TtsProblemText(problem));
            return;
        }
        var showing = _showing;
        _showing = true;
        TtsVoicesBox.Items.Clear();
        foreach (var voice in voices)
        {
            TtsVoicesBox.Items.Add(new ComboBoxItem
            {
                Content = voice.Name.Length > 0 && voice.Name != voice.Id
                    ? $"{voice.Name} ({voice.Id})" : voice.Id,
                Tag = voice.Id,
            });
        }
        TtsVoicesBox.SelectedItem = TtsVoicesBox.Items.OfType<ComboBoxItem>()
            .FirstOrDefault(item => (string)item.Tag == TtsVoiceBox.Text.Trim());
        _showing = showing;
        TtsVoicesPanel.Visibility = voices.Count > 0
            ? Visibility.Visible : Visibility.Collapsed;
        ShowTtsStatus(voices.Count > 0
            ? Loc.T("Se encontraron {0} voces. Elige una para ponerla en «Voz».", voices.Count)
            : Loc.T("El servicio no devolvió ninguna voz."));
    }

    private void OnTtsVoiceChosen(object sender, SelectionChangedEventArgs e)
    {
        if (!_showing && TtsVoicesBox.SelectedItem is ComboBoxItem { Tag: string voice })
        {
            TtsVoiceBox.Text = voice;       // marca cambios sin guardar, como escribirla
        }
    }

    private void OnScreenshotWindowsRefresh(object sender, RoutedEventArgs e)
    {
        ScreenshotWindowsRefresh.IsEnabled = false;
        _windowsRequest = _engine.ListWindows();
    }

    private void OnWindowsListed(int id, bool ok, IReadOnlyList<EngineClient.WindowChoice> windows)
    {
        if (id != _windowsRequest)
        {
            return;
        }
        ScreenshotWindowsRefresh.IsEnabled = true;
        if (!ok)
        {
            ScreenshotWindowText.Text = Loc.T("No se pudo leer la lista de ventanas. Prueba otra vez.");
            ScreenshotWindowText.Visibility = Visibility.Visible;
            return;
        }
        _lastWindows = windows;
        ShowScreenshotWindows(windows);
    }

    /// <summary>La lista para elegir qué ventana se fotografía: la pantalla entera y las ventanas
    /// abiertas. La guardada se queda elegida aunque ya no esté abierta (con su aviso): nunca se
    /// vuelve sola a la pantalla entera. Con <paramref name="windows"/> a null aún no se ha pedido
    /// la lista: solo se enseña lo guardado.</summary>
    private void ShowScreenshotWindows(IReadOnlyList<EngineClient.WindowChoice>? windows)
    {
        var (savedTitle, savedProcess) = AppSettings.ScreenshotWindow;
        _showing = true;
        var savedOpen = false;
        try
        {
        ScreenshotWindowBox.Items.Clear();
        ScreenshotWindowBox.Items.Add(new ComboBoxItem
        {
            Content = Loc.T("Pantalla entera (monitor principal)"),
            Tag = ("", ""),
        });
        if (windows is not null)
        {
            foreach (var window in windows)
            {
                savedOpen |= window.Title == savedTitle && window.Process == savedProcess;
                ScreenshotWindowBox.Items.Add(new ComboBoxItem
                {
                    Content = window.Process.Length > 0 ? $"{window.Title} ({window.Process})" : window.Title,
                    Tag = (window.Title, window.Process),
                });
            }
        }
        if (savedTitle.Length > 0 && !savedOpen)
        {
            // La elegida no está en la lista (cerrada, o aún sin pedir): se enseña como guardada,
            // elegida, para que no parezca que se cambió sola a la pantalla entera.
            ScreenshotWindowBox.Items.Insert(1, new ComboBoxItem
            {
                Content = savedProcess.Length > 0 ? $"{savedTitle} ({savedProcess})" : savedTitle,
                Tag = (savedTitle, savedProcess),
            });
        }
        ScreenshotWindowBox.SelectedItem = ScreenshotWindowBox.Items.OfType<ComboBoxItem>()
            .FirstOrDefault(item => item.Tag is (string title, string process) &&
                                    title == savedTitle && process == savedProcess);
        }
        finally
        {
            _showing = false;
        }
        ScreenshotWindowText.Text = savedTitle.Length == 0
            ? ""
            : windows is null
                ? Loc.T("Ventana guardada: «{0}». Pulsa «Actualizar la lista» para ver las ventanas abiertas ahora.", savedTitle)
                : savedOpen
                    ? Loc.T("Solo se fotografiará la ventana «{0}».", savedTitle)
                    : Loc.T("La ventana guardada «{0}» no está abierta ahora: no se enviará ninguna foto hasta que la abras o elijas otra. Nunca se fotografiará la pantalla entera en su lugar.", savedTitle);
        ScreenshotWindowText.Visibility = ScreenshotWindowText.Text.Length > 0
            ? Visibility.Visible : Visibility.Collapsed;
    }

    private void OnScreenshotWindowChosen(object sender, SelectionChangedEventArgs e)
    {
        if (!_showing && ScreenshotWindowBox.SelectedItem is ComboBoxItem { Tag: (string title, string process) })
        {
            AppSettings.ScreenshotWindow = (title, process);
            // No reconstruir la lista al elegir: vaciar los Items con el desplegable
            // cerrándose revienta WinUI (COMException 0x80070490), ni siquiera difiriendo
            // un frame. La elección ya se ve en el desplegable; solo se actualiza el aviso.
            // La lista se rehace al pulsar «Actualizar la lista» o al abrir Ajustes.
            ScreenshotWindowText.Text = title.Length == 0
                ? ""
                : Loc.T("Solo se fotografiará la ventana «{0}».", title);
            ScreenshotWindowText.Visibility = ScreenshotWindowText.Text.Length > 0
                ? Visibility.Visible : Visibility.Collapsed;
        }
    }

    /// <summary>La lista para elegir el chat de la llamada: el principal y los laterales que
    /// el motor conoce. El guardado se queda elegido aunque aún no esté en la lista (con su
    /// título guardado): nunca se vuelve solo al principal.</summary>
    private void ShowCallChats()
    {
        var (savedId, savedTitle) = AppSettings.CallChat;
        _showing = true;
        CallChatBox.Items.Clear();
        CallChatBox.Items.Add(new ComboBoxItem
        {
            Content = Loc.T("Chat principal"),
            Tag = ("", ""),
        });
        var savedListed = false;
        foreach (var chat in _engine.Chats)
        {
            savedListed |= chat.Id == savedId;
            CallChatBox.Items.Add(new ComboBoxItem
            {
                Content = chat.Title.Length > 0 ? chat.Title : Loc.T("Chat sin título"),
                Tag = (chat.Id, chat.Title),
            });
        }
        if (savedId.Length > 0 && !savedListed)
        {
            CallChatBox.Items.Insert(1, new ComboBoxItem
            {
                Content = savedTitle.Length > 0 ? savedTitle : Loc.T("Chat sin título"),
                Tag = (savedId, savedTitle),
            });
        }
        CallChatBox.SelectedItem = CallChatBox.Items.OfType<ComboBoxItem>()
            .First(item => item.Tag is (string id, string _) && id == savedId);
        _showing = false;
    }

    private void OnCallChatChosen(object sender, SelectionChangedEventArgs e)
    {
        if (!_showing && CallChatBox.SelectedItem is ComboBoxItem { Tag: (string id, string title) })
        {
            if (_engine.InCall)
            {
                // 通話中はその通話の宛先を変えず、次回用に保存だけする。
                // 維持ONなら終了時にこの選択へ宛先が移るようエンジンにも伝える。
                AppSettings.CallChat = (id, title);
                _engine.SetKeepChatTarget();
            }
            else
            {
                // 通話外: 保存に加え、維持設定のON/OFFによらず宛先も即座に
                // 切り替わる (⇄メニューと同じ明示操作)。
                _engine.SelectCallChat(id, title);
            }
        }
    }

    /// <summary>La lista de chats laterales con su casilla: marcada es que sale en
    /// el menú de cambio y se puede elegir por voz. Solo se redibuja si la lista
    /// cambió, para no perder el sitio al desplazar.</summary>
    private void ShowChatVisibility()
    {
        var sig = string.Join("\n", _engine.AllChats.Select(
            chat => $"{chat.Id}\t{chat.Title}\t{chat.Hidden}"));
        if (sig == _chatVisibilitySig)
        {
            return;
        }
        _chatVisibilitySig = sig;
        _showing = true;
        ChatVisibilityList.Children.Clear();
        ChatVisibilityEmpty.Visibility =
            _engine.AllChats.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        foreach (var chat in _engine.AllChats)
        {
            var box = new CheckBox
            {
                Content = chat.Title.Length > 0 ? chat.Title : Loc.T("Chat sin título"),
                IsChecked = !chat.Hidden,
                MinWidth = 0,
                Tag = (chat.Id, chat.Title),
            };
            box.Click += OnChatVisibilityToggled;
            ChatVisibilityList.Children.Add(box);
        }
        _showing = false;
    }

    private void OnChatVisibilityToggled(object sender, RoutedEventArgs e)
    {
        // Optimista: la casilla ya cambió; el motor contesta con las listas
        // nuevas y, si no pudo guardarlo, la lista vuelve a como estaba.
        if (!_showing && sender is CheckBox { Tag: (string id, string title) } box)
        {
            _engine.SetChatHidden(id, title, box.IsChecked != true);
        }
    }

    private void OnCallVideo(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.CallVideo = CallVideoBox.IsChecked == true;
        }
    }

    private void OnCallHeadphones(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.CallHeadphones = CallHeadphonesBox.IsChecked == true;
            _engine.SetHeadphones(AppSettings.CallHeadphones);   // 通話中でもゲート判定へ即反映
            ShowMicGateEnabled();
        }
    }

    private void OnMascotToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.Mascot = MascotSizeBox.IsEnabled = MascotCustomPxBox.IsEnabled = MascotSwitch.IsOn;
        }
    }

    private void OnHotKeyChosen(object sender, SelectionChangedEventArgs e)
    {
        if (_showing || sender is not ComboBox { SelectedItem: ComboBoxItem { Tag: string keys }, Tag: string which })
        {
            return;
        }
        switch (which)
        {
            case "quick": AppSettings.QuickKey = keys; break;
            case "snip": AppSettings.SnipKey = keys; break;
            case "act": AppSettings.ActKey = keys; break;
            default: AppSettings.VoiceKey = keys; break;
        }
        ShowHotKeys();
    }

    /// <summary>Si Windows no dejó poner algún atajo (otro programa lo usa, o está repetido), se dice.</summary>
    private void ShowHotKeys()
    {
        HotKeyBar.IsOpen = HotKeys.Taken.Count > 0;
        HotKeyBar.Message = Loc.T("Alguna de esas combinaciones no se pudo activar: otro programa ya la usa, o la has elegido dos veces. Elige otra.");
    }

    private void OnMascotSizeChosen(object sender, SelectionChangedEventArgs e)
    {
        if (!_showing && MascotSizeBox.SelectedItem is ComboBoxItem { Tag: string size } && size != AppSettings.MascotSize)
        {
            AppSettings.MascotSize = size;
        }
        ShowMascotCustomPx();
    }

    /// <summary>La casilla de píxeles solo se ve con el tamaño personalizado elegido.</summary>
    private void ShowMascotCustomPx() => MascotCustomPxBox.Visibility =
        AppSettings.MascotSize == "custom" ? Visibility.Visible : Visibility.Collapsed;

    private void OnMascotCustomPxChanged(NumberBox sender, NumberBoxValueChangedEventArgs e)
    {
        // Vacía vale NaN: se espera a que haya un número; el rango lo recorta AppSettings.
        if (!_showing && !double.IsNaN(e.NewValue))
        {
            AppSettings.MascotCustomPx = (int)Math.Round(e.NewValue);
        }
    }

    private void OnNotifyToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.NotifyMessages = NotifySwitch.IsOn;
        }
    }

    /// <summary>El idioma se elige al arrancar: cambiarlo ofrece reiniciar la app.</summary>
    private async void OnLanguageChanged(object sender, SelectionChangedEventArgs e)
    {
        if (_showing || (LanguageBox.SelectedItem as ComboBoxItem)?.Tag is not string chosen)
        {
            return;
        }
        AppSettings.Language = chosen;
        var before = Loc.Language;
        Loc.Use(chosen);
        var after = Loc.Language;
        Loc.Use(before);        // la app sigue en el idioma con el que arrancó hasta reiniciarse
        if (after == before)
        {
            return;
        }
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Reiniciar Muse para cambiar el idioma?"),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "El idioma nuevo se aplica al reiniciar la app. Tu PC se desconecta de Muse unos segundos " +
                    "y las terminales que Muse tenga abiertas se cierran."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Reiniciar ahora"),
            CloseButtonText = Loc.T("Más tarde"),
            DefaultButton = ContentDialogButton.Primary,
        };
        if (await dialog.ShowThemed() == ContentDialogResult.Primary)
        {
            ((App)Application.Current).RestartApp();
        }
    }

    private void OnReconnect(object sender, RoutedEventArgs e) => _engine.Restart();

    private void OnOpenLogs(object sender, RoutedEventArgs e) =>
        Process.Start(new ProcessStartInfo("explorer.exe") { ArgumentList = { Paths.Data } });

    private void OnOpenBackups(object sender, RoutedEventArgs e)
    {
        Directory.CreateDirectory(Paths.Backups);
        Process.Start(new ProcessStartInfo("explorer.exe") { ArgumentList = { Paths.Backups } });
    }

    /// <summary>El interruptor lo guarda el motor, con los permisos; de fábrica está encendido.</summary>
    private void ShowAwake()
    {
        var on = !_engine.Permissions.TryGetValue("pc.awake", out var mode) || mode != "deny";
        _showing = true;
        AwakeSwitch.IsOn = on;
        _showing = false;
        AwakeSwitch.IsEnabled = _engine.Permissions.Count > 0 && !_engine.SavingPermission &&
            _engine.State is not (LinkState.Starting or LinkState.EngineMissing or LinkState.Stopped);
        AwakeNowText.Visibility = on && AwakeSwitch.IsEnabled && _engine.KeepingAwake
            ? Visibility.Visible : Visibility.Collapsed;
    }

    private void OnAwakeToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            _engine.SetPermission("pc.awake", AwakeSwitch.IsOn ? "allow" : "deny");
        }
    }

    private async void OnQuit(object sender, RoutedEventArgs e)
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Cerrar Zendrhax Link?"),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "Muse dejará de poder usar este PC hasta que vuelvas a abrir la app, y las terminales " +
                    "que tenga abiertas se cerrarán."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Cerrar Zendrhax Link"),
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        if (await dialog.ShowThemed() == ContentDialogResult.Primary)
        {
            ((App)Application.Current).Quit();
        }
    }
    private void OnCopySkillPrompt(object sender, RoutedEventArgs e)
    {
        var package = new DataPackage();
        package.SetText(Loc.T("Instala la skill de https://github.com/attoJPN/zendrhax-link-kai (carpeta skills/chat-aliases) y úsala para rellenar el diccionario de alias de mis chats laterales."));
        try
        {
            Clipboard.SetContent(package);
        }
        catch (Exception error) when (error is System.Runtime.InteropServices.COMException or UnauthorizedAccessException)
        {
            // Otro programa tiene el portapapeles: se puede copiar la dirección del repositorio a mano.
        }
    }

}
