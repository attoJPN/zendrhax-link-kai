using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using MuseWindows.Controls;

namespace MuseWindows.Views;

/// <summary>Qué puede hacer Muse en este PC, con un selector por cada tipo de acción.</summary>
public sealed partial class PermissionsView : UserControl
{
    private EngineClient _engine = null!;
    private PermissionCard[] _cards = [];
    private bool _showingPause;
    private bool _showingProfile;
    private bool _savingProfile;

    public PermissionsView()
    {
        InitializeComponent();
        Loc.Apply(Content);
    }

    public void Initialize(EngineClient engine)
    {
        _engine = engine;
        _cards = [RunCard, BrakeCard, SecretsCard, PressCard, VaultsCard, AdminCard, ScreenCard, InputCard, ReadCard, WriteCard, ClipboardCard, ControlsCard, PowerCard, StepRoutinesCard, HealthCard, IsolatedCard, ContainerCard, PersonalLockCard, SystemLockCard, ChatCard, ChatAdminCard, PauseTerminalsCard];
        foreach (var card in _cards)
        {
            card.ModeRequested += OnModeRequested;
        }
        RulesList.ItemsSource = engine.Rules;
        engine.Rules.CollectionChanged += (_, _) => ShowRulesHint();
        SessionsList.ItemsSource = engine.Sessions;
        engine.Sessions.CollectionChanged += (_, _) => ShowRulesHint();
        engine.PermissionsChanged += ShowModes;
        engine.StatusChanged += ShowAvailability;
        engine.PauseChanged += ShowPause;
        engine.PauseChanged += ShowFree;
        engine.FreeChanged += ShowFree;
        engine.PermissionsChanged += ShowFree;
        engine.StatusChanged += ShowFree;
        foreach (var minutes in FreeWhile.Minutes)
        {
            FreeBox.Items.Add(new ComboBoxItem { Content = FreeWhile.Length(minutes), Tag = minutes });
        }
        FreeBox.SelectedIndex = 1;
        // El final lo dice el motor, pero la app no espera a que avise para dejar de enseñarlo abierto.
        _freeClock = DispatcherQueue.CreateTimer();
        _freeClock.Interval = TimeSpan.FromSeconds(5);
        _freeClock.Tick += (_, _) => { if (_freeShown != _engine.FreeNow) ShowFree(); };
        _freeClock.Start();
        ShowFree();
        engine.ProfilesChanged += ShowProfile;
        engine.Projects.CollectionChanged += (_, _) => ShowProjects();
        engine.McpChanged += ShowMcp;
        engine.McpChanged += ShowIsolation;
        engine.IsolationChanged += ShowIsolation;
        engine.McpAddProblems += ShowMcpProblems;
        engine.McpTested += OnMcpTested;
        ShowModes();
        ShowMcp();
        ShowProfile();
        ShowPause();
        ShowRulesHint();
        ShowProjects();
    }

    /// <summary>
    /// Lo normal mientras el motor no ha dicho otra cosa: preguntar, el estado del PC
    /// permitido, y actuar como administrador y usar el ratón y el teclado apagados.
    /// </summary>
    private string Saved(PermissionCard card) =>
        _engine.Permissions.TryGetValue(card.Command, out var mode) ? mode
        : card.AlwaysAsks || card.Command is "screen.input" or "chat.approve" or "chat.approve.admin" or "pause.terminals" or "system.secrets" ? "deny"
        : card.CanAsk ? "ask" : "allow";

    private void ShowModes()
    {
        foreach (var card in _cards)
        {
            card.Show(Saved(card));
        }
        foreach (var card in _mcpCards)
        {
            card.Show(McpMode(card.Command));
        }
        ShowExclusions();
        ShowFolders();
        ShowRisk();
        ShowAvailability();
    }

    /// <summary>
    /// Cómo está el PC para Muse, de un vistazo: siempre a la vista, con lo que valen los permisos ahora mismo
    /// (un rato «sin preguntar» incluido) y qué tocar para dejarle menos.
    /// </summary>
    private void ShowRisk()
    {
        if (_engine.Permissions.Count == 0)
        {
            RiskBar.IsOpen = false;     // el motor aún no ha dicho los permisos: no se inventa un resumen
            return;
        }
        var free = _engine.FreeNow;
        var posture = PermissionProfiles.PostureOf(
            free ? FreeWhile.Effective(_engine.Permissions, _engine.FreeKinds) : _engine.Permissions,
            free ? _engine.FreeUntil : null);
        RiskBar.Title = posture.Title;
        RiskBar.Message = posture.Message;
        RiskBar.Severity = posture.Level switch
        {
            "open" => InfoBarSeverity.Warning,
            "asks" => InfoBarSeverity.Success,
            _ => InfoBarSeverity.Informational,
        };
        RiskBar.IsOpen = true;
    }

    private Microsoft.UI.Dispatching.DispatcherQueueTimer? _freeClock;
    private bool _freeShown;

    /// <summary>La tarjeta del rato «sin preguntar»: abierto, hasta cuándo y cómo cerrarlo; cerrado, qué abriría.</summary>
    private void ShowFree()
    {
        var free = _freeShown = _engine.FreeNow;
        var opens = FreeWhile.WouldOpen(_engine.Permissions);
        FreeBox.Visibility = free ? Visibility.Collapsed : Visibility.Visible;
        FreeButton.Content = free ? Loc.T("Volver a preguntar ya") : Loc.T("Empezar");
        FreeButton.IsEnabled = _engine.CanChangePermissions && (free || (opens.Count > 0 && !_engine.Paused));
        FreeBox.IsEnabled = FreeButton.IsEnabled;
        FreeCard.Description = free
            ? Loc.T("Abierto hasta las {0}: {1}. Después vuelve a preguntarse solo.", FreeWhile.Hour(_engine.FreeUntil!.Value),
                    _engine.FreeKinds.Count > 0 ? string.Join(", ", _engine.FreeKinds.Select(FreeWhile.KindName)) : Loc.T("nada"))
            : _engine.Paused ? Loc.T("Con Muse en pausa no se puede abrir.")
            : opens.Count == 0 ? Loc.T("No tienes nada en «preguntar»: no hay nada que abrir.")
            : Loc.T("Para una tarea: lo que tienes en «preguntar» deja de preguntarse el rato que elijas y vuelve solo. Lo apagado sigue apagado.");
        ShowRisk();
    }

    private async void OnFree(object sender, RoutedEventArgs e)
    {
        if (!_engine.CanChangePermissions) return;
        if (_engine.FreeNow)
        {
            _engine.SetFree(0);
            return;
        }
        if (_freeAsking || (FreeBox.SelectedItem as ComboBoxItem)?.Tag is not int minutes) return;
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Dejar de preguntar durante {0}?", FreeWhile.Length(minutes)),
            Content = new ScrollViewer
            {
                Content = new TextBlock { Text = FreeWhile.Warning(_engine.Permissions, minutes, DateTime.Now), TextWrapping = TextWrapping.Wrap },
            },
            PrimaryButtonText = Loc.T("Empezar"),
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        // Con el aviso ya abierto, otra pulsación (teclado, lector de pantalla) no abre un segundo: WinUI no lo admite.
        _freeAsking = true;
        try
        {
            if (await dialog.ShowThemed() == ContentDialogResult.Primary && _engine.CanChangePermissions && !_engine.Paused)
            {
                _engine.SetFree(minutes);
            }
        }
        catch (Exception error) when (error is System.Runtime.InteropServices.COMException or InvalidOperationException)
        {
            Paths.LogAppError(error);       // había otro aviso de la app abierto: no se abre nada
        }
        finally
        {
            _freeAsking = false;
        }
    }

    private bool _freeAsking;

    /// <summary>Quien apaga algo aquí tiene que saber en qué carpetas sigue valiendo otra cosa.</summary>
    private void ShowProjects()
    {
        var own = _engine.Projects.Where(project => project.Access != "general").Select(project => project.Name).ToList();
        ProjectsBar.Message = own.Count > 0 ? Loc.T("Estos proyectos tienen permisos propios, que valen por encima de lo que elijas aquí: {0}.", string.Join(", ", own)) : "";
        ProjectsBar.IsOpen = own.Count > 0;
    }

    private bool BrakeOn => !_engine.Permissions.TryGetValue("system.brake", out var brake) || brake == "allow";

    private IEnumerable<string> Excluded() => _engine.Permissions
        .Where(pair => pair.Key.StartsWith("block.", StringComparison.Ordinal) && pair.Value == "deny")
        .Select(pair => pair.Key[6..]);

    private async void OnExclude(object sender, RoutedEventArgs args)
    {
        if (!_engine.CanChangePermissions) return;
        var app = await new ExcludeAppDialog(XamlRoot, Excluded()).Show();
        // El motor solo acepta un nombre de .exe; lo comprueba otra vez al guardarlo.
        if (app is not null && _engine.CanChangePermissions) _engine.SetPermission("block." + app.Exe, "deny");
    }

    private void ShowExclusions()
    {
        Exclusions.Children.Clear();
        var excluded = Excluded().OrderBy(AppCatalog.NameOf, StringComparer.CurrentCultureIgnoreCase).ToList();
        foreach (var exe in excluded)
        {
            var row = new Grid
            {
                ColumnSpacing = 12,
                Padding = new Thickness(16, 12, 16, 12),
                CornerRadius = new CornerRadius(6),
                Background = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["CardBackgroundFillColorDefaultBrush"],
            };
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            var text = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            text.Children.Add(new TextBlock { Text = AppCatalog.NameOf(exe), TextWrapping = TextWrapping.Wrap });
            if (AppCatalog.NameOf(exe) != exe)
                text.Children.Add(new TextBlock { Text = exe, Opacity = .72,
                    Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"] });
            row.Children.Add(text);
            var key = "block." + exe;
            var remove = new Button { Content = Loc.T("Quitar exclusión") };
            remove.Click += (_, _) => _engine.SetPermission(key, "allow");
            Grid.SetColumn(remove, 1);
            row.Children.Add(remove);
            Exclusions.Children.Add(row);
        }
        if (excluded.Count == 0)
            Exclusions.Children.Add(new TextBlock { Text = Loc.T("Ninguna aplicación excluida"), Opacity = .72 });
        ExcludedTab.Text = excluded.Count > 0 ? Loc.T("Apps excluidas ({0})", excluded.Count) : Loc.T("Apps excluidas");
    }

    private IEnumerable<string> ClosedFolders() => _engine.Permissions
        .Where(pair => pair.Key.StartsWith("folder.", StringComparison.Ordinal) && pair.Value == "deny")
        .Select(pair => pair.Key[7..]);

    private bool _pickingFolder;

    private async void OnExcludeFolder(object sender, RoutedEventArgs args)
    {
        if (!_engine.CanChangePermissions || _pickingFolder) return;
        _pickingFolder = true;
        FolderBar.IsOpen = false;
        try
        {
            var picker = new Windows.Storage.Pickers.FolderPicker { SuggestedStartLocation = Windows.Storage.Pickers.PickerLocationId.ComputerFolder };
            picker.FileTypeFilter.Add("*");
            WinRT.Interop.InitializeWithWindow.Initialize(picker, Microsoft.UI.Win32Interop.GetWindowFromWindowId(XamlRoot.ContentIslandEnvironment.AppWindowId));
            var folder = await picker.PickSingleFolderAsync();
            var path = folder?.Path?.TrimEnd('\\', '/') ?? "";
            if (path.Length == 0 || !_engine.CanChangePermissions) return;
            if (PcTools.TooWide(path))
            {
                FolderBar.Message = Loc.T("Esa carpeta no se puede cerrar: lleva dentro cosas que la app, Muse o Windows necesitan para funcionar. Elige una carpeta más concreta.");
                FolderBar.IsOpen = true;
                return;
            }
            // El motor la comprueba otra vez antes de guardarla.
            _engine.SetPermission("folder." + path.ToLowerInvariant(), "deny");
        }
        finally
        {
            _pickingFolder = false;
        }
    }

    /// <summary>El modo aislado: qué cerró Windows, dónde puede escribir Muse y lo que queda abierto con los ajustes de ahora.</summary>
    private void ShowIsolation()
    {
        var state = _engine.Isolation;
        var on = _engine.Permissions.TryGetValue("lock.isolated", out var mode) && mode == "allow";
        FolderLimits.Text = on
            ? Loc.T("El modo aislado está encendido: Windows niega estas carpetas a los comandos, las terminales y los servidores MCP que arranca la app, lleguen como lleguen. Las carpetas del sistema no llevan esa marca: para ellas sigue solo el freno. Con «Usar el ratón y el teclado» encendido, Muse podría abrir un archivo de esas carpetas desde otro programa.")
            : Loc.T("En los archivos y las búsquedas el cierre es exacto. En los comandos y en MCP se reconoce la carpeta por su ruta o su nombre: frena, pero no es una garantía total, porque un comando rebuscado podría llegar sin nombrarla. El modo aislado lo cierra de verdad. Con «Usar el ratón y el teclado» encendido, Muse podría abrir un archivo de esas carpetas desde otro programa.");
        IsolatedTab.Text = on ? Loc.T("Modo aislado (encendido)") : Loc.T("Modo aislado");
        var strict = on && state.Strict && state.StrictOk;
        AppLimits.Text = strict
            ? Loc.T("El modo aislado está encendido en su nivel estricto: Windows niega a los comandos, las terminales y los servidores MCP que arranca la app las carpetas de estas apps y de los gestores de contraseñas, también donde están instaladas, lleguen como lleguen, y las apps siguen funcionando. Carpetas cerradas así: {0}. Un comando sí puede hacer una foto de la pantalla con su ventana a la vista.", state.Barred.Count)
            : on
            ? Loc.T("El modo aislado está encendido: Windows niega a los comandos, las terminales y los servidores MCP que arranca la app las carpetas de datos de estas apps y de los gestores de contraseñas, lleguen como lleguen, y las apps siguen funcionando. Carpetas cerradas así: {0}. Las carpetas donde están instaladas no se pueden cerrar así (no guardan tus datos). Un comando sí puede hacer una foto de la pantalla con su ventana a la vista.", state.Barred.Count)
            : Loc.T("Cubre la pantalla, los archivos, los comandos y los servidores MCP: tampoco puede abrir, cerrar ni leer los archivos o carpetas de esas apps. En archivos y comandos se reconocen por el nombre del programa y sus carpetas: frena, no es una garantía. El modo aislado lo cierra de verdad.");
        // Apagado también se avisa si alguna carpeta se quedó con la marca puesta.
        IsolationBar.IsOpen = on || state.Left.Count > 0 || state.Strict;
        var stuck = state.Left.Count == 0 ? null
            : Loc.T("Windows no dejó quitar la marca de: {0}. Sigue cerrada como estaba; se intenta otra vez al abrir la app y al cambiar el modo.", string.Join(", ", state.Left));
        if (!on)
        {
            IsolationBar.Severity = InfoBarSeverity.Warning;
            IsolationBar.Title = Loc.T("Modo aislado apagado");
            var idle = state.Strict ? Loc.T("El nivel estricto está encendido, pero no hace nada hasta que enciendas el modo aislado.") : null;
            IsolationBar.Message = string.Join("\n", new[] { stuck, idle }.Where(line => line is not null));
            return;
        }
        var lines = new List<string>();
        if (strict)
        {
            lines.Add(Loc.T("Nivel estricto encendido: lo que Muse lanza va dentro de un contenedor de Microsoft. Fuera de tus Proyectos, sus herramientas, Windows y los programas instalados no lee nada, y no llega a localhost ni a la red de casa."));
        }
        else if (state.Strict)
        {
            lines.Add(state.StrictWhy == "missing"
                ? Loc.T("El nivel estricto no está en marcha: a esta instalación le falta el ejecutor de contenedores de Microsoft. Sigue el modo aislado normal. Reinstala la app para recuperarlo.")
                : Loc.T("El nivel estricto no está en marcha: este Windows no tiene el contenedor de Microsoft (hace falta Windows 11 24H2 o posterior con las actualizaciones al día). Sigue el modo aislado normal."));
        }
        if (state.Failed.Count > 0)
        {
            lines.Add(Loc.T("Windows no aceptó la marca, o la dejó a medias, en: {0}. Pasa en unidades sin permisos de Windows (USB, red), con carpetas o archivos que no son tuyos (los creó otra cuenta o un programa abierto como administrador) y con archivos que otro programa protege. Si es un proyecto, puede que los comandos de Muse no puedan escribir en él.", string.Join(", ", state.Failed)));
        }
        if (state.Unsafe.Count > 0)
        {
            lines.Add(Loc.T("Muse no puede lanzar comandos, terminales ni servidores MCP: Windows no dejó proteger {0}, que tenía que quedar cerrada o de solo lectura. Arregla sus permisos, quítala de su lista (carpetas cerradas, apps excluidas o proyectos), o apaga el modo aislado. La app lo vuelve a intentar sola.", string.Join(", ", state.Unsafe)));
        }
        if (stuck is not null)
        {
            lines.Add(stuck);
        }
        if (state.Wide.Count > 0)
        {
            lines.Add(Loc.T("Demasiado amplias para cerrarlas con Windows, porque llevan dentro lo que Windows o la app necesitan: {0}. Siguen cerradas solo para las herramientas de archivos. Cierra subcarpetas concretas.", string.Join(", ", state.Wide)));
        }
        lines.Add(state.Closed.Count == 0
            ? Loc.T("Aún no hay ninguna carpeta cerrada: se eligen en la pestaña «Carpetas cerradas».")
            : Loc.T("Carpetas cerradas por Windows: {0}.", state.Closed.Count));
        lines.Add(Loc.T("Carpetas de apps excluidas y gestores de contraseñas cerradas por Windows: {0}.", state.Barred.Count));
        lines.Add(state.Open.Count == 0
            ? Loc.T("Los comandos de Muse no pueden escribir en ninguna carpeta: añade una en la página Proyectos.")
            : Loc.T("Los comandos de Muse solo escriben en: {0}.", string.Join(", ", state.Open)));
        var gaps = new List<string>();
        if (!_engine.Permissions.TryGetValue("screen.input", out var input) || input != "deny")
        {
            gaps.Add(Loc.T("con «Usar el ratón y el teclado» sin apagar, Muse puede abrir un archivo desde otro programa"));
        }
        // Un servidor MCP maneja un programa del dueño (Blender, Unity) o es una dirección: eso queda fuera.
        var servers = _engine.McpServers.Where(server => server.State != "off").Select(server => server.Name).ToList();
        if (servers.Count > 0)
        {
            gaps.Add(Loc.T("los programas tuyos que manejan los servidores MCP no van aislados ({0})", string.Join(", ", servers)));
        }
        gaps.Add(Loc.T("un comando puede hacer una foto de lo que haya en pantalla"));
        lines.Add(Loc.T("Lo que esto no cierra: {0}.", string.Join("; ", gaps)));
        IsolationBar.Severity = state.Unsafe.Count > 0 ? InfoBarSeverity.Error : state.Failed.Count + state.Left.Count + state.Wide.Count > 0 || (state.Strict && !state.StrictOk)
            ? InfoBarSeverity.Warning : InfoBarSeverity.Informational;
        IsolationBar.Title = state.Busy ? Loc.T("Poniendo las marcas de Windows…") : Loc.T("Modo aislado encendido");
        IsolationBar.Message = string.Join("\n", lines);
    }

    private void ShowFolders()
    {
        ShowIsolation();
        FolderExclusions.Children.Clear();
        var closed = ClosedFolders().OrderBy(path => path, StringComparer.CurrentCultureIgnoreCase).ToList();
        foreach (var path in closed)
        {
            var row = new Grid
            {
                ColumnSpacing = 12,
                Padding = new Thickness(16, 12, 16, 12),
                CornerRadius = new CornerRadius(6),
                Background = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["CardBackgroundFillColorDefaultBrush"],
            };
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            var text = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            text.Children.Add(new TextBlock { Text = System.IO.Path.GetFileName(path), TextWrapping = TextWrapping.Wrap });
            text.Children.Add(new TextBlock { Text = path, Opacity = .72, TextWrapping = TextWrapping.Wrap,
                Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"] });
            row.Children.Add(text);
            var key = "folder." + path;
            var remove = new Button { Content = Loc.T("Quitar exclusión") };
            remove.Click += (_, _) => _engine.SetPermission(key, "allow");
            Grid.SetColumn(remove, 1);
            row.Children.Add(remove);
            FolderExclusions.Children.Add(row);
        }
        if (closed.Count == 0)
            FolderExclusions.Children.Add(new TextBlock { Text = Loc.T("Ninguna carpeta excluida"), Opacity = .72 });
        // La pestaña dice cuántas cosas hay cerradas: las carpetas elegidas y cada interruptor encendido.
        var shut = closed.Count + new[] { "lock.personal", "lock.system" }.Count(name => _engine.Permissions.TryGetValue(name, out var mode) && mode == "allow");
        FoldersTab.Text = shut > 0 ? Loc.T("Carpetas cerradas ({0})", shut) : Loc.T("Carpetas cerradas");
    }

    private void ShowAvailability()
    {
        // Los permisos los guarda el motor: sin él, los selectores no harían nada.
        var ready = _engine.CanChangePermissions;
        foreach (var card in _cards.Concat(_mcpCards))
        {
            card.SetEnabled(ready);
        }
        ExcludeButton.IsEnabled = ready;
        ExcludeFolderButton.IsEnabled = ready;
        foreach (var row in Exclusions.Children.OfType<Grid>())
            foreach (var button in row.Children.OfType<Button>()) button.IsEnabled = ready;
        AddMcpButton.IsEnabled = ready;
        OfflineBar.IsOpen = !ready && !_engine.SavingPermission;
        ProfileBox.IsEnabled = ready && _engine.Profiles.Count > 0;
        SaveProfileButton.IsEnabled = ready;
        // La pausa también la guarda el motor.
        PauseSwitch.IsEnabled = _engine.State is not (LinkState.Starting or LinkState.EngineMissing or LinkState.Stopped);
    }

    /// <summary>El perfil que coincide con los permisos de ahora; si no coincide ninguno, «Personalizado».</summary>
    private void ShowProfile()
    {
        _showingProfile = true;
        MineItem.Visibility = _engine.Profiles.Any(profile => profile.Id == PermissionProfiles.Mine)
            ? Visibility.Visible : Visibility.Collapsed;
        ProfileBox.SelectedItem = ProfileBox.Items.OfType<ComboBoxItem>()
            .FirstOrDefault(item => (string)item.Tag == _engine.Profile && item.Visibility == Visibility.Visible);
        _showingProfile = false;
        ProfileCard.Description = PermissionProfiles.About(_engine.Profile) + " " +
            Loc.T("Un perfil no cambia el chat, la vigilancia ni lo demás.");
        // Guardar solo tiene sentido cuando lo de ahora no es ya un perfil.
        SaveProfileButton.Visibility = _engine.Profile.Length == 0 && _engine.Profiles.Count > 0
            ? Visibility.Visible : Visibility.Collapsed;
        if (_savingProfile && _engine.Profile == PermissionProfiles.Mine)
        {
            _savingProfile = false;
            ProfileSavedBar.IsOpen = true;
        }
        else if (_engine.Profile != PermissionProfiles.Mine)
        {
            ProfileSavedBar.IsOpen = false;
        }
        ShowAvailability();
    }

    private void OnSaveProfile(object sender, RoutedEventArgs e)
    {
        _savingProfile = true;
        _engine.SaveMyProfile();
    }

    /// <summary>Aplicar un perfil: lo que quita permisos se aplica ya; lo que da más, se confirma enseñando qué cambia.</summary>
    private void OnProfileChosen(object sender, SelectionChangedEventArgs e)
    {
        if (_showingProfile || (ProfileBox.SelectedItem as ComboBoxItem)?.Tag is not string chosen) return;
        ChooseProfile(chosen);
    }

    public async void ChooseProfile(string chosen)
    {
        if (!_engine.CanChangePermissions) return;
        var profile = _engine.Profiles.FirstOrDefault(known => known.Id == chosen);
        if (profile is null || chosen == _engine.Profile)
        {
            ShowProfile();
            return;
        }
        var changes = PermissionProfiles.Changes(_engine.Permissions, profile.Modes);
        if (changes.Any(change => change.Widens) && !await ConfirmProfile(chosen, changes))
        {
            ShowProfile();
            return;
        }
        _engine.SetProfile(chosen);
    }

    private async Task<bool> ConfirmProfile(string profile, List<ProfileChange> changes)
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Cambiar al perfil «{0}»?", PermissionProfiles.Name(profile)),
            Content = new TextBlock
            {
                Text = Loc.T("Este perfil deja a Muse hacer más que ahora. Cambia esto:") + "\n\n" +
                    PermissionProfiles.Explain(changes) + "\n\n" +
                    (changes.Any(change => change is { Command: "system.run", To: "allow" })
                        ? PermissionProfiles.RunRisk(BrakeOn) + " " +
                          Loc.T("Con los comandos sin preguntar, Muse puede cambiar cualquier archivo de este PC, incluidos estos permisos.") + "\n\n"
                        : "") +
                    (changes.Any(change => change is { Command: "screen.input", To: "allow" })
                        ? PermissionProfiles.InputRisk() + "\n\n"
                        : "") +
                    Loc.T("«Sin preguntar» quiere decir que Muse lo hará sin que lo veas antes. " +
                          "Todo seguirá apareciendo en Actividad, y puedes cambiar de perfil cuando quieras."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Aplicar el perfil"),
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    private void ShowPause()
    {
        _showingPause = true;
        PauseSwitch.IsOn = _engine.Paused;
        _showingPause = false;
    }

    private void OnPauseToggled(object sender, RoutedEventArgs e)
    {
        if (!_showingPause)
        {
            _engine.SetPaused(PauseSwitch.IsOn);
        }
    }

    private void ShowRulesHint()
    {
        NoRulesText.Visibility = _engine.Rules.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        NoSessionsText.Visibility = _engine.Sessions.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        ShowSectionNames();
    }

    /// <summary>Los nombres de las pestañas. Las que tienen lista dicen cuántas cosas hay, para no tener que entrar a mirar.</summary>
    private void ShowSectionNames()
    {
        ActionsTab.Text = Loc.T("Qué puede hacer");
        ChatTab.Text = Loc.T("Desde el chat");
        McpTab.Text = _engine.McpServers.Count > 0 ? Loc.T("Servidores MCP ({0})", _engine.McpServers.Count) : Loc.T("Servidores MCP");
        SessionsTab.Text = _engine.Sessions.Count > 0 ? Loc.T("Terminales ({0})", _engine.Sessions.Count) : Loc.T("Terminales");
        RulesTab.Text = _engine.Rules.Count > 0 ? Loc.T("Ya aceptado ({0})", _engine.Rules.Count) : Loc.T("Ya aceptado");
    }

    // El acceso directo y la pestaña comparten la misma lista y sus controladores.
    public void Open(bool sessions)
    {
        var general = sessions ? Visibility.Collapsed : Visibility.Visible;
        Heading.Text = sessions ? Loc.T("Terminales") : Loc.T("Permisos");
        Intro.Visibility = ProfileCard.Visibility = FreeCard.Visibility = PauseCard.Visibility = Sections.Visibility = general;
        ProfileSavedBar.Visibility = RiskBar.Visibility = ProjectsBar.Visibility = general;
        if (sessions || Sections.SelectedItem == SessionsTab)
            Sections.SelectedItem = sessions ? SessionsTab : ActionsTab;
        Scroller.ChangeView(null, 0, null, true);
    }

    private void OnOpenIsolated(object sender, RoutedEventArgs args) => Sections.SelectedItem = IsolatedTab;

    private void OnSectionChanged(SelectorBar sender, SelectorBarSelectionChangedEventArgs args)
    {
        var chosen = sender.SelectedItem;
        ActionsPanel.Visibility = chosen == ActionsTab ? Visibility.Visible : Visibility.Collapsed;
        ChatPanel.Visibility = chosen == ChatTab ? Visibility.Visible : Visibility.Collapsed;
        McpPanel.Visibility = chosen == McpTab ? Visibility.Visible : Visibility.Collapsed;
        ExcludedPanel.Visibility = chosen == ExcludedTab ? Visibility.Visible : Visibility.Collapsed;
        FoldersPanel.Visibility = chosen == FoldersTab ? Visibility.Visible : Visibility.Collapsed;
        IsolatedPanel.Visibility = chosen == IsolatedTab ? Visibility.Visible : Visibility.Collapsed;
        SessionsPanel.Visibility = chosen == SessionsTab ? Visibility.Visible : Visibility.Collapsed;
        RulesPanel.Visibility = chosen == RulesTab ? Visibility.Visible : Visibility.Collapsed;
        // En una ventana estrecha la pestaña elegida puede quedar a medias: se trae entera a la vista.
        chosen?.StartBringIntoView(new BringIntoViewOptions { AnimationDesired = true });
    }

    /// <summary>Sobre la fila de pestañas, si no caben todas, la rueda del ratón la mueve de lado.</summary>
    private void OnSectionsWheel(object sender, Microsoft.UI.Xaml.Input.PointerRoutedEventArgs args)
    {
        if (SectionsScroll.ScrollableWidth <= 0) return;      // caben: la rueda sigue moviendo la página
        var turned = args.GetCurrentPoint(SectionsScroll).Properties.MouseWheelDelta;
        SectionsScroll.ChangeView(SectionsScroll.HorizontalOffset - turned, null, null);
        args.Handled = true;
    }

    private void OnViewSession(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.DataContext is MuseSession session)
        {
            TerminalWindow.Show(_engine, session);
        }
    }

    private void OnStopSession(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.DataContext is MuseSession session)
        {
            _engine.StopSession(session.Name);
        }
    }

    private async void OnModeRequested(PermissionCard card, string mode)
    {
        var confirmed = mode switch
        {
            "ask" when card.Command == "system.admin" => await ConfirmAdministrator(),
            "ask" when card.Command == "screen.input" && Saved(card) == "deny" => await ConfirmInput(),
            "deny" when card.Command == "system.brake" => await ConfirmBrakeOff(),
            "deny" when card.Command == "screen.brake" => await ConfirmPressBrakeOff(),
            "deny" when card.Command == "system.vaults" => await ConfirmVaultsOff(),
            "allow" when card.Command == "chat.approve" => await ConfirmChat(),
            "allow" when card.Command == "chat.approve.admin" => await ConfirmChatAdministrator(),
            "allow" when card.Command == "pause.terminals" && _engine.Paused && _engine.Sessions.Count > 0
                => await ConfirmCloseTerminalsNow(),
            "allow" when card.Command == "system.secrets" && _engine.Sessions.Count > 0 => await ConfirmHideKeys(),
            "allow" when card.CanAsk => await ConfirmWithoutAsking(card),
            _ => true,
        };
        if (!confirmed)
        {
            card.Show(Saved(card));
            return;
        }
        _engine.SetPermission(card.Command, mode);
    }

    /// <summary>Sin el freno, con los comandos sin preguntar nadie ve antes lo que no tiene vuelta atrás: se dice al apagarlo.</summary>
    private async Task<bool> ConfirmBrakeOff()
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Dejar de preguntar lo que no tiene vuelta atrás?"),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "Con esto apagado y los comandos en «sin preguntar», Muse podrá borrar carpetas enteras, formatear " +
                    "un disco o desinstalar programas sin que nadie lo vea antes.\n\n" +
                    "Las copias de 14 días solo cubren lo que Muse cambia con sus herramientas de archivos, no lo " +
                    "que borra un comando."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Apagarlo"),
            CloseButtonText = Loc.T("Dejarlo encendido"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    /// <summary>Sin este freno, Muse puede pulsar «Borrar» o «Comprar» sin que nadie lo vea antes: se dice al apagarlo.</summary>
    private async Task<bool> ConfirmPressBrakeOff()
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Dejar de preguntar antes de borrar, enviar o comprar?"),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "Con esto apagado y el ratón en «sin preguntar», Muse podrá pulsar botones como «Borrar», " +
                    "«Empezar de cero», «Enviar» o «Comprar» sin que lo veas antes. Lo que pase en esa página o " +
                    "programa no lo puede deshacer esta app."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Apagarlo"),
            CloseButtonText = Loc.T("Dejarlo encendido"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    /// <summary>Quitar el bloqueo de fábrica deja a Muse llegar a las contraseñas: se dice antes.</summary>
    private async Task<bool> ConfirmVaultsOff()
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Dejar que Muse llegue a tus gestores de contraseñas?"),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "Muse podría ver sus ventanas, leer sus archivos y los de las contraseñas de tu navegador, y " +
                    "usarlos en comandos, según el resto de permisos.\n\n" +
                    "Una contraseña que llega al chat ya no se puede borrar de ahí."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Quitar el bloqueo"),
            CloseButtonText = Loc.T("Dejarlo bloqueado"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    /// <summary>Encenderlo ya en pausa cierra las terminales abiertas en ese momento: se avisa antes.</summary>
    /// <summary>Una terminal abierta nació con las claves: al ocultarlas se cierra.</summary>
    private async Task<bool> ConfirmHideKeys()
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Cerrar las terminales abiertas?"),
            Content = new TextBlock
            {
                Text = Loc.T("Las terminales que Muse tiene abiertas nacieron con tus claves a la vista. Al encenderlo se cierran, con lo que esté en marcha dentro. No se puede deshacer."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Cerrarlas"),
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    private async Task<bool> ConfirmCloseTerminalsNow()
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Cerrar ahora las terminales abiertas?"),
            Content = new TextBlock
            {
                Text = Loc.T("Muse está en pausa, así que al encenderlo se cierran ya las terminales que dejó abiertas, con lo que esté en marcha dentro. No se puede deshacer."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Cerrarlas"),
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    /// <summary>Como administrador Muse llega a todo el PC: se explica antes de encenderlo.</summary>
    private async Task<bool> ConfirmAdministrator()
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Dejar que Muse actúe como administrador?"),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "Como administrador, un comando puede cambiar cualquier cosa de este PC: instalar o quitar " +
                    "programas, cambiar ajustes de Windows o tocar archivos de otras personas que lo usan.\n\n" +
                    "Nada se hará sin ti. Verás cada petición en una ventana de Muse y, si la aceptas, " +
                    "Windows te pedirá confirmación otra vez. Puedes apagarlo cuando quieras."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Activar"),
            CloseButtonText = Loc.T("Dejarlo apagado"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    /// <summary>Responder por el chat es menos seguro que hacerlo en el PC: se explica antes de encenderlo.</summary>
    private async Task<bool> ConfirmChat()
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Responder a los permisos desde el chat?"),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "Cuando Muse necesite un permiso te lo pedirá él en el chat, al momento, y no saldrá la ventana del PC. " +
                    "Si tu siguiente mensaje es «sí» o «no», valdrá como pulsar el botón.\n\n" +
                    "Aprobarás lo que Muse te cuente, con sus palabras: la app no puede comprobar que lo describa " +
                    "bien, así que es menos seguro que responder en el PC. Lo que se ejecute queda en Actividad. " +
                    "Para actuar como administrador hay un permiso aparte. Puedes apagarlo cuando quieras."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Activar"),
            CloseButtonText = Loc.T("Dejarlo apagado"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    /// <summary>Un «sí» en el chat a un cambio como administrador: lo más abierto que se puede dejar esto.</summary>
    private async Task<bool> ConfirmChatAdministrator()
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Aprobar también administrador desde el chat?"),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "Como administrador, un comando puede cambiar cualquier cosa de este PC. Con esto encendido, " +
                    "tu «sí» en el chat bastará para que se ejecute, sin la ventana de Muse en el PC.\n\n" +
                    "Aprobarás lo que Muse te cuente, no el comando exacto. Si Windows está configurado para " +
                    "pedir confirmación, su aviso seguirá saliendo en el PC; si no lo está, tu «sí» será lo único " +
                    "que haya por medio. El comando que se ejecute queda en Actividad. Puedes apagarlo cuando quieras."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Activar"),
            CloseButtonText = Loc.T("Dejarlo apagado"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    /// <summary>Con el ratón y el teclado Muse actúa como el dueño en cualquier programa: se explica antes de encenderlo.</summary>
    private async Task<bool> ConfirmInput()
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Dejar que Muse use el ratón y el teclado?"),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "Muse podrá hacer clic y escribir en tus programas como si fueras tú: enviar un mensaje, " +
                    "aceptar un aviso, comprar o borrar algo.\n\n" +
                    "Te preguntará antes de cada acción y verás qué va a hacer. Mientras actúa, puedes pararlo " +
                    "moviendo el ratón. Puedes apagarlo cuando quieras."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Activar"),
            CloseButtonText = Loc.T("Dejarlo apagado"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    /// <summary>Dejar de preguntar es lo único que quita protección: se confirma, con «seguir preguntando» por defecto.</summary>
    private async Task<bool> ConfirmWithoutAsking(PermissionCard card)
    {
        var what = card.Command switch
        {
            "system.run" => Loc.T(
                "Muse podrá ejecutar cualquier comando en tu PC sin que lo veas antes: " +
                "abrir programas, borrar archivos o cambiar ajustes.") + "\n\n" +
                PermissionProfiles.RunRisk(BrakeOn) + "\n\n" + Loc.T(
                "Con los comandos sin preguntar, Muse puede cambiar cualquier archivo de este PC, incluidos estos permisos."),
            "screen.capture" => Loc.T(
                "Muse podrá mirar tu pantalla cuando quiera, sin avisarte antes. Verá lo que tengas a la vista " +
                "en ese momento, también lo privado."),
            "screen.input" => Loc.T(
                "Muse podrá hacer clic y escribir en tus programas sin que lo veas antes, como si fueras tú. " +
                "Podrás pararlo moviendo el ratón.") + "\n\n" + PermissionProfiles.InputRisk(),
            "file.write" => Loc.T("Muse podrá crear y cambiar cualquier archivo tuyo sin que lo veas antes."),
            "pc.clipboard" => Loc.T(
                "Muse podrá leer lo que tengas copiado en cualquier momento, sin avisarte antes, y cambiarlo por un texto suyo. " +
                "Lo que copies puede ser privado."),
            "pc.controls" => Loc.T(
                "Muse podrá cambiar el volumen y el brillo y bloquear tu sesión sin avisarte antes."),
            _ => Loc.T("Muse podrá leer cualquier archivo tuyo sin que lo veas antes."),
        };
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Dejar de preguntar?"),
            Content = new TextBlock
            {
                Text = what + "\n\n" + Loc.T(
                    "Todo lo que haga seguirá apareciendo en Actividad, y puedes volver a activar la pregunta cuando quieras."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Dejar de preguntar"),
            CloseButtonText = Saved(card) == "deny" ? Loc.T("Dejarlo apagado") : Loc.T("Seguir preguntando"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    // --- Servidores MCP ---

    private readonly List<PermissionCard> _mcpCards = [];
    private string _testing = "";

    /// <summary>Un servidor sin interruptor guardado está apagado.</summary>
    private string McpMode(string command) => _engine.Permissions.TryGetValue(command, out var mode) ? mode : "deny";

    /// <summary>Cada servidor: su interruptor, cómo está, y los botones para ver sus herramientas o quitarlo.</summary>
    private void ShowMcp()
    {
        foreach (var card in _mcpCards)
        {
            card.ModeRequested -= OnMcpModeRequested;
        }
        _mcpCards.Clear();
        McpList.Children.Clear();
        foreach (var server in _engine.McpServers)
        {
            var where = (server.Kind == "http" ? Loc.T("Dirección: {0}", server.Where) : Loc.T("Programa: {0}", server.Where)) +
                        (server.Keys.Count > 0 ? "\n" + Loc.T("Claves guardadas cifradas: {0}", string.Join(", ", server.Keys)) : "");
            var card = new PermissionCard
            {
                Command = server.Command,
                Glyph = "\uE943",
                Header = server.Name,
                Description = server.Status + "\n" + where,
                AskHeader = Loc.T("Preguntarme antes de cada herramienta"),
                AskDescription = Loc.T("Recomendado. Verás qué herramienta quiere usar y con qué datos."),
            };
            card.Show(McpMode(server.Command));
            card.ModeRequested += OnMcpModeRequested;
            _mcpCards.Add(card);

            var test = new Button { Content = _testing == server.Id ? Loc.T("Probando…") : Loc.T("Probar y ver herramientas"), IsEnabled = _testing.Length == 0, Tag = server };
            test.Click += OnTestMcp;
            var remove = new Button { Content = Loc.T("Quitar"), Tag = server };
            remove.Click += OnRemoveMcp;
            var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new Thickness(16, 0, 0, 4) };
            buttons.Children.Add(test);
            buttons.Children.Add(remove);
            var row = new StackPanel { Spacing = 6 };
            row.Children.Add(card);
            row.Children.Add(buttons);
            McpList.Children.Add(row);
        }
        NoMcpText.Visibility = _engine.McpServers.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        ShowSectionNames();
        ShowAvailability();
    }

    private void ShowMcpProblems(IReadOnlyList<string> problems)
    {
        McpProblemBar.Message = string.Join(" ", problems.Distinct().Select(problem => problem switch
        {
            "too_many" => Loc.T("Ya hay 12 servidores, el máximo: quita alguno antes de añadir otro."),
            "keys_not_saved" => Loc.T("No se pudieron cifrar sus claves, así que no se ha añadido."),
            "not_saved" => Loc.T("No se pudo guardar la lista."),
            _ => Loc.T("Eso no parece un servidor MCP: le falta el programa o la dirección."),
        }));
        McpProblemBar.IsOpen = true;
    }

    private async void OnMcpModeRequested(PermissionCard card, string mode)
    {
        var server = _engine.McpServers.FirstOrDefault(item => item.Command == card.Command);
        if (mode == "allow" && server is not null && !await ConfirmMcpWithoutAsking(server))
        {
            card.Show(McpMode(card.Command));
            return;
        }
        _engine.SetPermission(card.Command, mode);
    }

    private async Task<bool> ConfirmMcpWithoutAsking(McpServer server)
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Dejar que Muse use «{0}» sin preguntar?", server.Name),
            Content = new TextBlock
            {
                Text = Loc.T(
                    "Muse podrá usar las herramientas de este servidor sin que lo veas antes: lo que ese programa " +
                    "permita hacer, como crear o borrar cosas dentro de él.\n\n" +
                    "Las herramientas que ejecutan código que escribe Muse se seguirán preguntando, si tienes encendido " +
                    "«Preguntar siempre lo que no tiene vuelta atrás». Todo queda en Actividad."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Dejar de preguntar"),
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    private async void OnAddMcp(object sender, RoutedEventArgs e)
    {
        McpProblemBar.IsOpen = false;
        await new McpAddDialog(_engine, XamlRoot).Show();
    }

    private async void OnRemoveMcp(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.Tag is not McpServer server) return;
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Quitar «{0}»?", server.Name),
            Content = new TextBlock
            {
                Text = Loc.T("Muse dejará de ver sus herramientas y se borran las claves que guardaste para él. El programa no se toca."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Quitar"),
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        if (await dialog.ShowThemed() == ContentDialogResult.Primary)
        {
            _engine.RemoveMcp(server);
        }
    }

    private void OnTestMcp(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.Tag is not McpServer server) return;
        _testing = server.Id;
        _engine.TestMcp(server);
        ShowMcp();
    }

    /// <summary>Lo que da el servidor, antes de dárselo a Muse. Las que ejecutan código, marcadas.</summary>
    private async void OnMcpTested(string id, bool ok, string problem, IReadOnlyList<McpTool> tools)
    {
        if (id != _testing) return;
        _testing = "";
        ShowMcp();
        var name = _engine.McpServers.FirstOrDefault(server => server.Id == id)?.Name ?? id;
        var list = new StackPanel { Spacing = 10 };
        if (!ok)
        {
            list.Children.Add(new TextBlock
            {
                Text = Loc.T("No arrancó: {0}", McpServer.Explain(problem)) + "\n\n" +
                       Loc.T("Si es un puente a un programa, como Blender o Unity, ábrelo primero y activa su complemento."),
                TextWrapping = TextWrapping.Wrap,
            });
        }
        else if (tools.Count == 0)
        {
            list.Children.Add(new TextBlock { Text = Loc.T("Responde, pero no ofrece ninguna herramienta."), TextWrapping = TextWrapping.Wrap });
        }
        foreach (var tool in tools)
        {
            var item = new StackPanel { Spacing = 2 };
            item.Children.Add(new TextBlock { Text = tool.Original, FontFamily = new Microsoft.UI.Xaml.Media.FontFamily("Cascadia Mono, Consolas"), IsTextSelectionEnabled = true });
            if (tool.Code)
            {
                item.Children.Add(new TextBlock
                {
                    Text = Loc.T("Ejecuta código: se pregunta siempre"),
                    Foreground = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["LinkWarn"],
                    Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"],
                });
            }
            if (tool.Description.Length > 0)
            {
                item.Children.Add(new TextBlock
                {
                    Text = tool.Description,
                    TextWrapping = TextWrapping.Wrap,
                    Foreground = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["TextFillColorSecondaryBrush"],
                    Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"],
                });
            }
            list.Children.Add(item);
        }
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = ok ? Loc.T("Herramientas de «{0}» ({1})", name, tools.Count) : Loc.T("«{0}» no responde", name),
            Content = new ScrollViewer { Content = list, MaxHeight = 460 },
            CloseButtonText = Loc.T("Cerrar"),
        };
        await dialog.ShowThemed();
    }

    private void OnForgetRule(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.DataContext is AllowRule rule)
        {
            _engine.ForgetRule(rule);
        }
    }
}
