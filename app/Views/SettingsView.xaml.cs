using System.Diagnostics;
using System.Reflection;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;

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

    public SettingsView()
    {
        InitializeComponent();
        Loc.Apply(Content);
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
        MascotSizeBox.IsEnabled = AppSettings.Mascot;
        ActSwitch.IsOn = ActKeyBox.IsEnabled = AppSettings.ActOnly;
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
        LanguageBox.SelectedItem = LanguageBox.Items.OfType<ComboBoxItem>()
            .First(item => (string)item.Tag == AppSettings.Language);
        _showing = false;
        var assembly = Assembly.GetExecutingAssembly();
        var version = assembly.GetName().Version?.ToString(3) ?? "";
        var built = assembly.GetCustomAttributes<AssemblyMetadataAttribute>()
            .FirstOrDefault(data => data.Key == "BuildTime")?.Value;
        if (DateTimeOffset.TryParse(built, System.Globalization.CultureInfo.InvariantCulture,
                System.Globalization.DateTimeStyles.AssumeUniversal, out var when))
        {
            version = Loc.T("{0} (compilada el {1})", version, Loc.DayAndTime(when));
        }
        VersionText.Text = Loc.T("Zendrhax Link {0}. App de la comunidad para Muse; no es un producto oficial de Meta.",
            version) + "\n" + Loc.T("Hecho por Zendrhax.");
        engine.StatusChanged += ShowConnection;
        engine.SetupChanged += ShowConnection;
        engine.PairingChanged += ShowUpdate;
        engine.PermissionsChanged += ShowAwake;
        engine.StatusChanged += ShowAwake;
        engine.AwakeChanged += ShowAwake;
        ShowAwake();
        ShowConnection();
        Updater.Changed += () => DispatcherQueue.TryEnqueue(ShowUpdate);
        ShowUpdate();
    }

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
        var current = Updater.Current.ToString(3);
        var latest = Updater.Latest;
        string status;
        if (Updater.Available)
        {
            status = Loc.T("Hay una versión nueva: {0}. Tienes la {1}.", latest!.Version.ToString(3), current);
            UpdateButton.Content = latest.CanInstall
                ? Loc.T("Actualizar a {0}", latest.Version.ToString(3))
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
            Title = Loc.T("¿Actualizar a la versión {0}?", release.Version.ToString(3)),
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
        }
    }

    private void OnMascotToggled(object sender, RoutedEventArgs e)
    {
        if (!_showing)
        {
            AppSettings.Mascot = MascotSizeBox.IsEnabled = MascotSwitch.IsOn;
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
}
