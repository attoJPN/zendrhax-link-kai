using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;

namespace MuseWindows.Views;

/// <summary>
/// La primera configuración: guardar el token de Muse y vincular el PC.
/// Windows no puede emitir el anuncio Bluetooth que la app de Muse busca, así
/// que la vinculación la hace el asistente del motor (pair_assistant.py) con un
/// Linux dentro de Windows; aquí se enseñan sus pasos y se le dan las órdenes.
/// Nada se instala ni se presta sin que el dueño pulse el botón.
/// </summary>
public sealed partial class SetupView : UserControl
{
    private const string TokenPage = "https://gadgets.muse.ai/settings/sdk-tokens";

    private EngineClient _engine = null!;
    private bool _changingToken;
    private bool _savingToken;
    private bool _checking;
    private string _pairProblem = "";
    private readonly PairAgain _again = new();     // ya vinculado, pero el dueño quiere vincular otra vez
    private bool _asked;            // el dueño ya pulsó algo: los problemas que salgan son de ahora

    public SetupView()
    {
        InitializeComponent();
        Loc.Apply(Content);
    }

    /// <summary>El usuario quiere ir al chat de Muse.</summary>
    public event Action? ChatRequested;

    /// <summary>El usuario quiere leer la guía para vincular el PC.</summary>
    public event Action? GuideRequested;

    public void Initialize(EngineClient engine)
    {
        _engine = engine;
        ActualThemeChanged += (_, _) => ShowSteps(_engine.Pairing);
        engine.SetupChanged += OnSetupChanged;
        engine.StatusChanged += Show;
        engine.TokenSaved += OnTokenSaved;
        engine.PairingChanged += Show;
        engine.PairingLogChanged += ShowLog;
        Show();
    }

    private void Show()
    {
        var ready = _engine.SetupKnown;
        IntroText.Text = Loc.T(!ready
            ? "Un momento, la app está arrancando…"
            : _engine.NeedsSetup
                ? "Dos pasos para que Muse pueda usar este PC. Solo se hacen una vez."
                : "Este PC ya está listo. Desde aquí puedes cambiar el token.");

        // Paso 1
        var editing = ready && (!_engine.HasToken || _changingToken);
        Badge(TokenBadge, TokenBadgeText, "1", _engine.HasToken);
        TokenDonePanel.Visibility = ShowIf(ready && !editing);
        TokenEditPanel.Visibility = ShowIf(editing);
        CancelTokenButton.Visibility = ShowIf(_engine.HasToken);
        TokenBox.IsEnabled = !_savingToken;
        SaveTokenButton.IsEnabled = !_savingToken && TokenBox.Password.Trim().Length > 0;

        // Paso 2
        var pairing = _engine.Pairing;
        var done = _engine.Paired;
        _again.See(pairing, done);
        var assistant = pairing.Problem is "linux_identity" || !done || _again.Open || pairing.Busy || pairing.Bluetooth != "ok";
        Badge(PairBadge, PairBadgeText, "2", done);
        PairDonePanel.Visibility = ShowIf(ready && !assistant);
        PairIdlePanel.Visibility = ShowIf(ready && assistant);
        RemoveLinuxLink.Visibility = ShowIf(pairing.Linux && !pairing.Busy);
        // usbipd comparte el adaptador hasta que se le diga lo contrario, también tras reiniciar.
        var unsharing = pairing.Busy && pairing.Stage == "unsharing";
        _unshared = !pairing.Shared && (_unshared || _unsharing);      // se retiró con la app abierta: se dice
        _unsharing = unsharing;
        SharedBar.Message = unsharing
            ? StageText(pairing)
            : _unshared
                ? Loc.T("El Bluetooth de este PC ya no está compartido.")
                : pairing.Problem == "unshare_declined" && pairing.ForcedShared
                    ? Loc.T("No aceptaste el aviso de administrador de Windows, así que el Bluetooth sigue compartido de la forma forzada y Windows no tiene este adaptador Bluetooth hasta que pulses «Dejar de compartirlo».")
                : pairing.Problem is "unshare_failed" or "unshare_declined"
                    ? ProblemText(pairing.Problem, pairing.ProblemDetail)
                : pairing.ForcedShared
                    ? Loc.T("El Bluetooth de este PC sigue compartido de la forma forzada, así que Windows no tiene este adaptador Bluetooth hasta que pulses «Dejar de compartirlo»: Windows te pedirá permiso de administrador.")
                    : Loc.T("El Bluetooth de este PC sigue compartido por la red local, y solo hace falta mientras se vincula. Deja de compartirlo: Windows te pedirá permiso de administrador.");
        SharedBar.Severity = unsharing ? InfoBarSeverity.Informational : _unshared ? InfoBarSeverity.Success : InfoBarSeverity.Warning;
        UnshareButton.Visibility = ShowIf(!unsharing && !_unshared);
        // También sin vincular: si el intento falló o se dejó a medias, sobra igual.
        Open(SharedBar, ready && (pairing.Bluetooth == "ok" || pairing.ForcedShared)
                        && (unsharing || (!pairing.Busy && (pairing.Shared || _unshared))));
        // Depende de que quede la copia, no del último problema: sigue a la vista aunque WSL no responda.
        CleanupBar.Message = ProblemText(pairing.Problem == "remove_failed" ? "remove_failed" : "cleanup_failed");
        Open(CleanupBar, ready && pairing.CopyLeft && !pairing.Busy);
        PairDoneText.Text = _engine.State == LinkState.Connected
            ? Loc.T("Vinculado. {0}.", _engine.StatusText)
            : Loc.T("Este PC ya está vinculado con tu Muse.");
        if (ready && assistant)
        {
            ShowAssistant(pairing);
        }
    }

    // --- Paso 2: el asistente de vinculación ---------------------------------

    private void ShowAssistant(PairingState pairing)
    {
        PairNeedsToken.Visibility = ShowIf(!_engine.HasToken);
        ShowSteps(pairing);

        var phone = pairing.Stage == "phone" && pairing.PhoneName.Length > 0;
        PhoneBar.Title = pairing.PhoneAgain ? Loc.T("Ahora termina en el móvil") : Loc.T("Ahora, en el móvil");
        PhoneBar.Message = phone && pairing.PhoneAgain
            ? Loc.T("Aceptado en el PC. En el móvil, acepta también el código, si lo pide, y dale a continuar. Después sale una red wifi (puede llamarse «Use current connection»): déjala elegida y dale a continuar, porque hasta entonces no termina de vincularse. Tu wifi no cambia. Si la app de Muse da un error, vuelve a elegir «{0}» y dale a conectar.", pairing.PhoneName)
            : phone
            ? Loc.T("Abre la app de Muse › Ajustes › Dispositivos › Añadir dispositivo y elige «{0}». Si no aparece, activa «Allow community devices» en esa pantalla. Tienes unos minutos. El móvil pedirá emparejarse por Bluetooth y enseñará un código: compáralo con el que saldrá aquí.", pairing.PhoneName)
            : "";
        Open(PhoneBar, phone);
        var confirm = pairing.Busy && pairing.Stage == "confirm_phone";
        _phoneCode = confirm ? pairing.PhoneCode : "";
        PhoneCodeText.Text = _phoneCode.Length == 6 ? $"{_phoneCode[..3]} {_phoneCode[3..]}" : "";
        PhoneCodeText.Visibility = ShowIf(_phoneCode.Length > 0);
        ConfirmPhoneBar.Title = _phoneCode.Length > 0 ? Loc.T("¿Tu móvil enseña este código?") : Loc.T("¿Es tu móvil?");
        PhoneIsMineButton.Content = _phoneCode.Length > 0 ? Loc.T("Sí, es el mismo") : Loc.T("Sí, lo estoy vinculando yo");
        ConfirmPhoneBar.Message = _phoneCode.Length > 0
            ? Loc.T("Tu móvil debe enseñar ahora este mismo código. Si coincide, acéptalo primero aquí y luego en el móvil: tienes unos 25 segundos. Si es otro, o tu móvil no enseña ninguno, di que no.")
            : Loc.T("Un móvil que ya vinculaste antes con un código quiere volver a vincularse, y espera tu respuesta aquí: tienes un minuto. Si dices que sí, recibe tu token de Muse. Di que sí solo si lo estás haciendo tú ahora.");
        Open(ConfirmPhoneBar, confirm);

        var problem = _pairProblem.Length > 0 ? _pairProblem : pairing.Problem is "unshare_failed" or "unshare_declined" or "cleanup_failed" ? ""     // lo dicen sus barras
            : (_asked || pairing.Problem == "linux_identity") ? ProblemText(pairing.Problem, pairing.ProblemDetail) : "";
        PairProblem.Message = problem;
        PairProblem.Severity = pairing.Problem is "declined" or "cancelled" or "restart_needed" || _pairProblem.Length > 0
            ? InfoBarSeverity.Informational
            : InfoBarSeverity.Warning;
        Open(PairProblem, problem.Length > 0 && !pairing.Busy);
        LentBar.Message = pairing.Bluetooth == "unknown"
            ? Loc.T("No se pudo verificar el adaptador original. Comprueba la conexión y vuelve a intentarlo.")
            : Loc.T("El Bluetooth de este PC sigue prestado al Linux, así que Windows no lo tiene.");
        Open(LentBar, (pairing.Bluetooth is "lent" or "unknown") && !pairing.Busy);
        Open(BrokenBar, pairing.Bluetooth == "broken" && !pairing.Busy);

        var started = PairingState.StepIds.Any(id => pairing.Step(id) is "done" or "failed");
        PairButton.Content = Loc.T(!pairing.Known
            ? "Comprobando este PC…"
            : pairing.Prepared ? "Vincular ahora" : started ? "Continuar" : "Preparar este PC");
        PairButton.IsEnabled = pairing.Known && !pairing.Busy && _engine.HasToken && pairing.Bluetooth == "ok";
        CancelPairButton.Visibility = ShowIf(pairing.Busy && pairing.Running.Length > 0);
        CancelPairButton.IsEnabled = pairing.Stage != "returning";
        PairRing.IsActive = pairing.Busy;
        PairRing.Visibility = ShowIf(pairing.Busy);
        PairStageText.Text = pairing.Busy ? StageText(pairing) : "";

        LogExpander.Visibility = ShowIf(_engine.PairingLog.Count > 0);
        GuideButton.Visibility = ShowIf(Paths.PairingGuide() is not null && !pairing.Busy);
        CheckButton.Visibility = ShowIf(!_engine.Paired && !pairing.Busy);
        CheckButton.IsEnabled = !_checking;
        BackLink.Visibility = ShowIf(_engine.Paired && _again.Open && !pairing.Busy && pairing.Bluetooth == "ok");
    }

    /// <summary>Una barra cerrada tampoco ocupa su hueco entre las demás.</summary>
    private static void Open(InfoBar bar, bool open)
    {
        bar.IsOpen = open;
        bar.Visibility = ShowIf(open);
    }

    private void ShowSteps(PairingState pairing)
    {
        StepList.Children.Clear();
        foreach (var id in PairingState.StepIds.Append("return"))
        {
            // La devolución forma parte de «pair» en el motor. No inferir éxito solo por estar vinculado.
            var state = id == "return" ? pairing.ReturnState(_again.Open)
                : pairing.Known ? pairing.Step(id) : "todo";
            if (id == "pair" && _again.Open && state == "done")
            {
                state = "todo";         // vincular otra vez: este paso está por hacer
            }
            var (title, detail) = StepText(id, pairing);
            var row = new Grid { ColumnSpacing = 12 };
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(20) });
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            FrameworkElement mark = state == "running"
                ? new ProgressRing { Width = 16, Height = 16, IsActive = true }
                : new FontIcon
                {
                    FontSize = 16,
                    Glyph = state switch { "done" => "\uE73E", "failed" => "\uE783", _ => "\uEA3A" },
                };
            // Lo pendiente queda con el color del texto, más suave.
            if (state is "done" or "failed") ((FontIcon)mark).Foreground = this.LinkBrush(state == "done" ? "Accent" : "Red");
            else if (mark is FontIcon) mark.Opacity = .6;
            mark.VerticalAlignment = VerticalAlignment.Top;
            mark.Margin = new Thickness(0, 2, 0, 0);
            var text = new StackPanel { Spacing = 2 };
            text.Children.Add(new TextBlock
            {
                Text = title,
                TextWrapping = TextWrapping.Wrap,
                FontWeight = state is "done" or "running" ? Microsoft.UI.Text.FontWeights.SemiBold : Microsoft.UI.Text.FontWeights.Normal,
            });
            if (state != "done" && detail.Length > 0)
            {
                text.Children.Add(new TextBlock
                {
                    Text = detail,
                    TextWrapping = TextWrapping.Wrap,
                    Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"],
                    Opacity = .8,
                });
            }
            Grid.SetColumn(text, 1);
            row.Children.Add(mark);
            row.Children.Add(text);
            StepList.Children.Add(row);
        }
    }

    private static (string Title, string Detail) StepText(string id, PairingState pairing) => id switch
    {
        "wsl" => (Loc.T("Preparar Windows"),
                  Loc.T("Instala o actualiza WSL, el Linux integrado de Windows, y activa la virtualización de Windows si le falta. Pide permiso de administrador y, si Windows lo necesita, reiniciar el PC.")),
        "linux" => (Loc.T("Instalar Ubuntu en WSL"),
                    Loc.T("Un Ubuntu aparte, solo para vincular: no toca tus archivos ni otros Linux que tengas. Es una descarga de varios cientos de MB.")),
        "usbipd" => (Loc.T("Instalar usbipd-win"),
                     Loc.T("El programa gratuito que presta dispositivos USB a ese Linux. Lo instala Windows y puede pedir permiso de administrador.")),
        "share" => (Loc.T("Permitir que se preste el Bluetooth"),
                    pairing.Adapter.Length > 0
                        ? Loc.T("Marca «{0}» como prestable. Pide permiso de administrador; el Bluetooth sigue funcionando en Windows. Al terminar, salga bien o mal, se desmarca y Windows vuelve a pedir permiso.", pairing.Adapter)
                        : Loc.T("Marca el adaptador Bluetooth como prestable. Pide permiso de administrador; el Bluetooth sigue funcionando en Windows. Al terminar, salga bien o mal, se desmarca y Windows vuelve a pedir permiso.")),
        "return" => (Loc.T("Devolver el Bluetooth a Windows"),
                     Loc.T("Al terminar, la app devuelve el adaptador y retira el permiso que creó para compartirlo.")),
        _ => (Loc.T("Vincular con el móvil"),
              Loc.T("Presta el Bluetooth al Linux unos minutos, vinculas desde la app de Muse y vuelve a Windows. Antes te pide confirmación.")),
    };

    private static string StageText(PairingState pairing) => pairing.Stage switch
    {
        "lending" => Loc.T("Prestando el Bluetooth al Linux…"),
        "preparing" => Loc.T("Preparando el Bluetooth en el Linux… La primera vez tarda un par de minutos."),
        "phone" => Loc.T("Esperando a que vincules desde el móvil…"),
        "confirm_phone" => Loc.T("Esperando tu respuesta: ¿es tu móvil?"),
        "returning" => Loc.T("Devolviendo el Bluetooth a Windows…"),
        "share_force" => Loc.T("No se pudo compartir el Bluetooth de la forma normal. Se va a intentar de la forma forzada: Windows puede quedarse sin este adaptador Bluetooth hasta que la app lo devuelva. Acepta el aviso de administrador."),
        "unsharing" => Loc.T("Dejando de compartir el Bluetooth… Acepta el aviso de administrador de Windows."),
        _ => pairing.Running switch
        {
            "wsl" => Loc.T("Preparando Windows… Acepta el aviso de administrador."),
            "linux" => Loc.T("Descargando el Linux… Puede tardar varios minutos."),
            "usbipd" => Loc.T("Instalando usbipd… Acepta el aviso de Windows si aparece."),
            "share" => Loc.T("Acepta el aviso de administrador de Windows."),
            _ => Loc.T("Comprobando este PC…"),
        },
    };

    private static string ProblemText(string problem, string detail = "") => problem switch
    {
        "" => "",
        "no_token" => Loc.T("Guarda antes el token del paso 1: la vinculación lo necesita."),
        "declined" => Loc.T("No aceptaste el aviso de administrador de Windows, así que no se cambió nada. Pulsa otra vez cuando quieras."),
        "cancelled" => Loc.T("Cancelado."),
        "restart_needed" => Loc.T("Windows tiene que reiniciarse para terminar de instalar su Linux integrado. Reinicia el PC, abre esta app y pulsa «Continuar»."),
        "wsl_failed" => Loc.T("No se pudo instalar o actualizar WSL, el Linux integrado de Windows. Mira «Detalles técnicos»."),
        "vm_feature_off" => Loc.T("A Windows le falta activar «Plataforma de máquina virtual», que su Linux integrado necesita para arrancar. Pulsa «Continuar»: la app la activa (pide permiso de administrador) y después habrá que reiniciar el PC."),
        "vm_firmware_off" => Loc.T("La virtualización está apagada en la BIOS/UEFI de este PC, y el Linux integrado de Windows la necesita. Reinicia, entra en la configuración de la BIOS/UEFI y actívala (suele llamarse Intel VT-x, AMD-V o SVM). Después abre esta app y pulsa «Continuar»."),
        "vm_not_running" => Loc.T("Windows tiene la virtualización activada, pero no la ha puesto en marcha. Reinicia el PC, abre esta app y pulsa «Continuar». Si ya reiniciaste y sigue igual, puede que el hipervisor de Windows esté desactivado (algunos juegos y emuladores lo piden): mira «Detalles técnicos»."),
        "vm_unavailable" => Loc.T("El Linux integrado de Windows dice que este equipo no puede arrancar máquinas virtuales. Comprueba que la virtualización está activada en la BIOS/UEFI; si este Windows es a su vez una máquina virtual, activa en ella la virtualización anidada. Mira «Detalles técnicos»."),
        "vm_failed" => Loc.T("No se pudo activar «Plataforma de máquina virtual». Actívala a mano en «Activar o desactivar las características de Windows», reinicia el PC y pulsa «Continuar»."),
        "linux_identity" => Loc.T("No se pudo verificar que este Linux pertenezca a Zendrhax Link. Se ha conservado."),
        "admin_failed" => Loc.T("No se pudo hacer este paso como administrador. Vuelve a intentarlo; si se repite, mira «Detalles técnicos»."),
        "linux_missing" => Loc.T("Windows dijo que había instalado el Linux de vinculación, pero no aparece. Reinicia el PC, abre esta app y pulsa «Continuar». Si sigue igual, mira «Detalles técnicos»."),
        "linux_unreadable" => Loc.T("El Linux de vinculación se descargó, pero Windows no deja comprobar que es el de esta app. Reinicia el PC y pulsa «Continuar»: no se descargará otra vez. Si sigue igual, mira «Detalles técnicos»."),
        "cleanup_failed" => Loc.T("No se pudo borrar la copia de las claves que la vinculación dejó en su Linux. La app lo vuelve a intentar sola; si no quieres esperar, pulsa «Quitar el Linux de vinculación» y se borra entera."),
        "return_pending" => Loc.T("Primero hay que devolver el adaptador Bluetooth original."),
        "no_encryption" => Loc.T("Windows no puede cifrar las claves de la vinculación, y sin cifrar no se guardan. Reinicia el PC y vuelve a intentarlo."),
        "keys_pending" => Loc.T("Otro programa, quizá el antivirus, tiene cogido el archivo de las claves, así que aún no se sabe si quedaron cifradas. La app lo sigue intentando sola: espera un momento antes de vincular otra vez."),
        "keys_unreadable" => Loc.T("Windows no deja leer el archivo de las claves que ya tenía este PC: otro programa, quizá el antivirus, lo tiene cogido. No se ha empezado a vincular. Vuelve a intentarlo en un momento."),
        "remove_failed" => Loc.T("No se pudo quitar el Linux de vinculación. Reinicia el PC y vuelve a intentarlo."),
        "unshare_declined" => Loc.T("No aceptaste el aviso de administrador de Windows, así que el Bluetooth sigue compartido por la red local."),
        "unshare_failed" => Loc.T("No se pudo dejar de compartir el Bluetooth: sigue compartido por la red local. Vuelve a intentarlo."),
        "linux_failed" => Loc.T("No se pudo descargar el Linux de vinculación. Comprueba la conexión a internet y el espacio libre en el disco."),
        "no_winget" => Loc.T("Este Windows no tiene el instalador de aplicaciones (winget). Instala «usbipd-win» a mano desde su página y pulsa «Continuar»."),
        "usbipd_failed" => Loc.T("No se pudo instalar usbipd. Mira «Detalles técnicos»."),
        "no_bluetooth" => Loc.T("Este PC no tiene Bluetooth, o está desactivado. Actívalo o conecta un adaptador Bluetooth USB y pulsa otra vez."),
        "not_usb" => Loc.T("El Bluetooth de este PC no va por USB, así que no se puede prestar. Conecta un adaptador Bluetooth USB y pulsa otra vez."),
        "share_failed" => Loc.T("No se pudo dar permiso para prestar el Bluetooth. Mira «Detalles técnicos»."),
        "lend_failed" => Loc.T("No se pudo prestar el Bluetooth al Linux. Cierra los programas que puedan estar usándolo, como Steam o los juegos, y vuelve a intentarlo. Si sigue igual, mira «Detalles técnicos»."),
        "lend_blocked" => PairingTexts.Blocked(detail),
        "linux_asleep" => Loc.T("El Linux de vinculación no arranca. Reinicia el PC y vuelve a intentarlo; si sigue igual, mira «Detalles técnicos»."),
        "packages_failed" => Loc.T("El Linux no pudo instalar lo que necesita. Comprueba la conexión a internet y vuelve a intentarlo."),
        "no_btusb" => Loc.T("El Linux integrado de este Windows no trae el controlador de Bluetooth. Actualiza WSL y vuelve a intentarlo."),
        "no_controller" => Loc.T("El Linux no consiguió poner en marcha este adaptador Bluetooth. Puede que no sea compatible: prueba con otro adaptador USB."),
        "window_closed" => Loc.T("Se acabó el tiempo sin que el móvil vinculara este PC. Ten la app de Muse abierta en «Añadir dispositivo» y vuelve a intentarlo. Si el móvil ya tenía este PC en sus ajustes de Bluetooth, olvídalo allí antes."),
        "invalid_token" => Loc.T("Muse no aceptó el token. Crea uno nuevo, guárdalo en el paso 1 y vuelve a intentarlo."),
        "phone_declined" => Loc.T("No se vinculó: dijiste que no era tu móvil, o no respondiste a tiempo. Tu token no salió de este PC. Vuelve a intentarlo cuando quieras."),
        "pair_failed" => Loc.T("La vinculación no se completó. Vuelve a intentarlo; si se repite, mira «Detalles técnicos»."),
        "bad_location" => Loc.T("La app está en una carpeta que el Linux no puede leer. Instálala en un disco de este PC."),
        _ => Loc.T("Algo no salió bien. Mira «Detalles técnicos» y vuelve a intentarlo."),
    };

    private void ShowLog()
    {
        LogExpander.Visibility = ShowIf(_engine.PairingLog.Count > 0);
        LogText.Text = string.Join("\n", _engine.PairingLog.TakeLast(120));
        LogScroll.UpdateLayout();
        LogScroll.ChangeView(null, LogScroll.ScrollableHeight, null, true);
    }

    private async void OnPairAction(object sender, RoutedEventArgs e)
    {
        var pairing = _engine.Pairing;
        _pairProblem = "";
        _asked = true;
        _again.Act();
        if (!pairing.Prepared)
        {
            _engine.StartPairing(lend: false, force: false);     // se para antes de prestar el Bluetooth
            return;
        }
        if (await ConfirmLending())
        {
            _engine.StartPairing(lend: true, force: _again.Open);
        }
    }

    private async Task<bool> ConfirmLending()
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Prestar el Bluetooth unos minutos?"),
            Content = new TextBlock
            {
                Text = Loc.T("Mientras dura la vinculación, Windows se queda sin Bluetooth: un ratón, teclado o auriculares Bluetooth dejarán de funcionar hasta que termine.\n\nTen el móvil a mano, con su Bluetooth encendido y la app de Muse abierta.\n\nCierra antes Steam y los juegos: si están usando el Bluetooth, Windows no deja prestarlo.\n\nEn algunos PC el Bluetooth no vuelve solo al terminar. Si pasa, se arregla apagando el equipo del todo y desenchufándolo un minuto."),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Vincular"),
            CloseButtonText = Loc.T("Ahora no"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }

    private void OnCancelPair(object sender, RoutedEventArgs e) => _engine.CancelPairing();

    private string _phoneCode = "";       // el que el dueño tiene delante: su respuesta vale solo para ese

    private void OnPhoneIsMine(object sender, RoutedEventArgs e) => _engine.ConfirmPhone(true, _phoneCode);

    private void OnPhoneIsNotMine(object sender, RoutedEventArgs e) => _engine.ConfirmPhone(false, _phoneCode);

    private void OnReturnBluetooth(object sender, RoutedEventArgs e) => _engine.ReturnBluetooth();

    private bool _unsharing;
    private bool _unshared;

    private void OnStopSharing(object sender, RoutedEventArgs e) => _engine.StopSharingBluetooth();

    private void OnPairAgain(object sender, RoutedEventArgs e)
    {
        _again.Start();
        _asked = false;
        _pairProblem = "";
        _engine.RefreshPairing();
        Show();
    }

    private void OnBackFromPairing(object sender, RoutedEventArgs e)
    {
        _again.Close();
        Show();
    }

    private async void OnRemoveLinux(object sender, RoutedEventArgs e)
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = Loc.T("¿Quitar el Linux de vinculación?"),
            Content = new TextBlock
            {
                Text = Loc.T("Se eliminará permanentemente la distribución {0} con todos sus archivos. La vinculación actual se conserva. Si algún día vuelves a vincular y el móvil falla, olvida antes este PC en los ajustes de Bluetooth del teléfono.", _engine.Pairing.Distro),
                TextWrapping = TextWrapping.Wrap,
            },
            PrimaryButtonText = Loc.T("Quitar"),
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        if (await dialog.ShowThemed() == ContentDialogResult.Primary)
        {
            _asked = true;
            _engine.RemovePairingLinux();
        }
    }

    private void OnSetupChanged()
    {
        if (_checking)
        {
            _checking = false;
            _pairProblem = _engine.Paired
                ? ""
                : Loc.T("Este PC todavía no aparece vinculado. Si acabas de hacerlo a mano, revisa el último paso de la guía.");
        }
        Show();
    }

    private static void Badge(Border badge, TextBlock text, string number, bool done)
    {
        text.FontFamily = done
            ? (FontFamily)Application.Current.Resources["SymbolThemeFontFamily"]
            : FontFamily.XamlAutoFontFamily;
        text.Text = done ? "" : number;
        text.FontSize = done ? 14 : 13;
        badge.Opacity = done ? 0.75 : 1;
    }

    private static Visibility ShowIf(bool shown) => shown ? Visibility.Visible : Visibility.Collapsed;

    // --- Paso 1: el token ----------------------------------------------------

    private async void OnOpenTokenPage(object sender, RoutedEventArgs e) =>
        await Windows.System.Launcher.LaunchUriAsync(new Uri(TokenPage));

    private void OnChangeToken(object sender, RoutedEventArgs e)
    {
        _changingToken = true;
        TokenError.IsOpen = false;
        Show();
        TokenBox.Focus(FocusState.Programmatic);
    }

    private void OnCancelToken(object sender, RoutedEventArgs e)
    {
        _changingToken = false;
        TokenBox.Password = "";
        TokenError.IsOpen = false;
        Show();
    }

    private void OnTokenChanged(object sender, RoutedEventArgs e) =>
        SaveTokenButton.IsEnabled = !_savingToken && TokenBox.Password.Trim().Length > 0;

    private void OnTokenKeyDown(object sender, KeyRoutedEventArgs e)
    {
        if (e.Key == Windows.System.VirtualKey.Enter && SaveTokenButton.IsEnabled)
        {
            OnSaveToken(sender, e);
        }
    }

    private void OnSaveToken(object sender, RoutedEventArgs e)
    {
        var token = TokenBox.Password.Trim();
        if (token.Length == 0)
        {
            return;
        }
        _savingToken = true;
        TokenError.IsOpen = false;
        _engine.SetToken(token);
        Show();
    }

    private void OnTokenSaved(bool saved, string problem)
    {
        _savingToken = false;
        if (saved)
        {
            _changingToken = false;
            TokenBox.Password = "";
        }
        else
        {
            TokenError.Message = problem switch
            {
                "no_encryption" => Loc.T("Windows no pudo cifrar el token, y sin cifrar no se guarda. Reinicia el PC y vuelve a intentarlo."),
                "not_saved" => Loc.T("No se pudo guardar el token en este PC. Inténtalo de nuevo."),
                _ => Loc.T("Eso no parece un token de Muse. Cópialo entero desde la página de tokens (empieza por mgst_) y pégalo otra vez."),
            };
            TokenError.IsOpen = true;
        }
        Show();
    }

    // --- Paso 2: a mano, con la guía -----------------------------------------

    private void OnOpenGuide(object sender, RoutedEventArgs e) => GuideRequested?.Invoke();

    private void OnCheckPairing(object sender, RoutedEventArgs e)
    {
        _checking = true;
        _pairProblem = "";
        _engine.RefreshSetup();
        Show();
    }

    private void OnGoToChat(object sender, RoutedEventArgs e) => ChatRequested?.Invoke();
}
