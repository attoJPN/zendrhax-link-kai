using Microsoft.UI.Dispatching;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;

namespace MuseWindows;

/// <summary>
/// La llamada de voz, en el chat rápido. Mientras dura, el micrófono de este PC va hacia Muse: por eso la barra de la
/// llamada se ve siempre que el chat rápido está a la vista, con cómo silenciarlo y cómo colgar. Lo que se dice sale en
/// la conversación de siempre (lo escribe Muse en el chat), no aquí.
/// </summary>
public sealed partial class QuickChatWindow
{
    private string _callNote = "";      // por qué acabó la última, hasta que el dueño la cierre o llame otra vez
    private int _windowListRequest;     // la lista de ventanas pedida para elegir qué fotografiar; 0 = ninguna
    private DispatcherQueueTimer? _windowListTimer;

    private void OnCall(object sender, RoutedEventArgs e) => Call();

    /// <summary>Llama a Muse por voz, si el dueño lo tiene encendido en Configuración y hay conexión.</summary>
    public void Call()
    {
        if (_engine.InCall)
        {
            return;
        }
        _callNote = !AppSettings.Calls ? CallTexts.TurnedOff
            : _engine.State != LinkState.Connected ? CallTexts.Ended("offline", "") : "";
        if (_callNote.Length == 0)
        {
            // El vídeo de Muse hablando solo tiene dónde verse si la mascota está puesta.
            _engine.StartCall(AppSettings.CallHeadphones, AppSettings.CallVideo && AppSettings.Mascot);
        }
        ShowCall();
    }

    private void OnAct(object sender, RoutedEventArgs e) => ActOnly();

    /// <summary>Abre «Solo actuar», si el dueño lo tiene encendido en Configuración y hay conexión: Muse escucha y
    /// hace, y su voz no suena. Si ya está abierto, lo cierra. Con una llamada normal en marcha no hace nada.</summary>
    public void ActOnly()
    {
        if (_engine.InCall)
        {
            if (_engine.CallQuiet)
            {
                _engine.StopCall();
            }
            return;
        }
        _callNote = !AppSettings.ActOnly ? CallTexts.ActOff
            : _engine.State != LinkState.Connected ? CallTexts.Ended("offline", "") : "";
        if (_callNote.Length == 0)
        {
            _engine.StartCall(AppSettings.CallHeadphones, quiet: true);
        }
        ShowCall();
    }

    /// <summary>Por qué no pudo empezar o se cortó una llamada que se pidió sin esta ventana a la vista (el atajo).</summary>
    public void Tell(string note)
    {
        if (!_engine.InCall && note.Length > 0)
        {
            _callNote = note;
            ShowCall();
        }
    }

    private void OnHangUp(object sender, RoutedEventArgs e) => _engine.StopCall();

    /// <summary>Cambiar de chat: el principal y los laterales que el motor conoce, con el
    /// destino actual marcado. Sirve igual en llamada (la mueve a ese chat) y sin ella
    /// (el destino del chat rápido y las capturas se mueve al momento, y la elección
    /// queda guardada para la próxima llamada).</summary>
    private void OnSwitchChat(object sender, RoutedEventArgs e)
    {
        var current = _engine.ChatTargetId;
        var menu = new MenuFlyout
        {
            Placement = Microsoft.UI.Xaml.Controls.Primitives.FlyoutPlacementMode.TopEdgeAlignedRight,
        };
        var choices = new List<(string Id, string Title)> { ("", "") };
        choices.AddRange(_engine.Chats.Select(chat => (chat.Id, chat.Title)));
        var (savedId, savedTitle) = AppSettings.CallChat;
        if (savedId.Length > 0 && choices.All(choice => choice.Id != savedId))
        {
            choices.Insert(1, (savedId, savedTitle));
        }
        foreach (var (id, title) in choices)
        {
            var item = new ToggleMenuFlyoutItem
            {
                Text = id.Length == 0 ? Loc.T("Chat principal")
                    : title.Length > 0 ? title : Loc.T("Chat sin título"),
                IsChecked = id == current,
            };
            item.Click += (_, _) => _engine.SelectCallChat(id, title);
            menu.Items.Add(item);
        }
        menu.ShowAt(sender as Button ?? SwitchChatButton);
    }

    /// <summary>El título del chat destino de ahora: el principal, o el lateral con su
    /// título (el de la lista del motor, o el guardado si aún no lo ha listado).</summary>
    private string ChatTargetTitle()
    {
        var id = _engine.ChatTargetId;
        if (id.Length == 0)
        {
            return Loc.T("Chat principal");
        }
        var (savedId, savedTitle) = AppSettings.CallChat;
        var title = _engine.Chats.FirstOrDefault(chat => chat.Id == id)?.Title
            ?? (savedId == id ? savedTitle : "");
        return title.Length > 0 ? title : Loc.T("Chat sin título");
    }

    /// <summary>El chat destino, a la derecha del nombre de Muse en la cabecera, con el
    /// título entero en la etiqueta (en pantalla se recorta si es largo).</summary>
    private void LabelChatTarget()
    {
        var title = ChatTargetTitle();
        ChatNameText.Text = title;
        AutomationProperties.SetName(ChatNameText, title);
        ToolTipService.SetToolTip(ChatNameText, title);
    }

    /// <summary>Elegir qué se fotografía sin salir de la llamada, como en Configuración: se pide la
    /// lista de ventanas al motor y, al llegar, se enseña el menú. El menú se construye antes de
    /// mostrarlo (nunca se rehace con el desplegable cerrándose: eso revienta WinUI).</summary>
    private void OnScreenshotTarget(object sender, RoutedEventArgs e)
    {
        if (_windowListRequest != 0)
        {
            return;             // ya se pidió: el botón está apagado hasta que llegue o caduque
        }
        ScreenshotTargetButton.IsEnabled = false;
        _windowListRequest = _engine.ListWindows();
        _windowListTimer ??= CreateWindowListTimer();
        _windowListTimer.Stop();
        _windowListTimer.Start();
    }

    private DispatcherQueueTimer CreateWindowListTimer()
    {
        var timer = DispatcherQueue.CreateTimer();
        timer.Interval = TimeSpan.FromSeconds(5);
        timer.IsRepeating = false;
        timer.Tick += (_, _) =>
        {
            if (_windowListRequest != 0)
            {
                _windowListRequest = 0;
                ScreenshotTargetButton.IsEnabled = true;
                ShowScreenshotTargetMenu(null);     // el motor no contestó: se dice y se puede reintentar
            }
        };
        return timer;
    }

    private void OnWindowsListed(int id, bool ok, IReadOnlyList<EngineClient.WindowChoice> windows)
    {
        if (id != _windowListRequest)
        {
            return;
        }
        _windowListRequest = 0;
        _windowListTimer?.Stop();
        ScreenshotTargetButton.IsEnabled = true;
        ShowScreenshotTargetMenu(ok ? windows : null);
    }

    /// <summary>El menú de qué fotografiar: la pantalla entera y las ventanas abiertas (sin apps
    /// excluidas ni gestores de contraseñas, que el motor ya deja fuera), con lo guardado marcado.
    /// La guardada se queda aunque ya no esté abierta: nunca se vuelve sola a la pantalla entera.
    /// Con <paramref name="windows"/> a null no se pudo leer la lista.</summary>
    private void ShowScreenshotTargetMenu(IReadOnlyList<EngineClient.WindowChoice>? windows)
    {
        var (savedTitle, savedProcess) = AppSettings.ScreenshotWindow;
        var menu = new MenuFlyout
        {
            Placement = Microsoft.UI.Xaml.Controls.Primitives.FlyoutPlacementMode.TopEdgeAlignedRight,
        };
        void Choice(string text, string title, string process)
        {
            var item = new ToggleMenuFlyoutItem
            {
                Text = text,
                IsChecked = title == savedTitle && process == savedProcess,
            };
            item.Click += (_, _) =>
            {
                AppSettings.ScreenshotWindow = (title, process);
                LabelScreenshotTarget();
            };
            menu.Items.Add(item);
        }
        Choice(Loc.T("Pantalla entera (monitor principal)"), "", "");
        var savedOpen = false;
        if (windows is not null)
        {
            foreach (var window in windows)
            {
                savedOpen |= window.Title == savedTitle && window.Process == savedProcess;
                Choice(window.Process.Length > 0 ? $"{window.Title} ({window.Process})" : window.Title,
                    window.Title, window.Process);
            }
        }
        if (savedTitle.Length > 0 && !savedOpen)
        {
            // La elegida no está en la lista (cerrada, o no se pudo leer): se enseña marcada, como en Configuración.
            var item = new ToggleMenuFlyoutItem
            {
                Text = savedProcess.Length > 0 ? $"{savedTitle} ({savedProcess})" : savedTitle,
                IsChecked = true,
            };
            item.Click += (_, _) => LabelScreenshotTarget();
            menu.Items.Insert(1, item);
        }
        if (windows is null || windows.Count == 0)
        {
            menu.Items.Add(new MenuFlyoutItem
            {
                Text = windows is null
                    ? Loc.T("No se pudo leer la lista de ventanas. Prueba otra vez.")
                    : Loc.T("No hay ventanas para elegir."),
                IsEnabled = false,
            });
        }
        menu.Items.Add(new MenuFlyoutSeparator());
        var refresh = new MenuFlyoutItem { Text = Loc.T("Actualizar la lista") };
        refresh.Click += OnScreenshotTarget;
        menu.Items.Add(refresh);
        menu.ShowAt(ScreenshotTargetButton);
    }

    /// <summary>La etiqueta del botón dice qué se fotografiará ahora.</summary>
    private void LabelScreenshotTarget()
    {
        var (title, _) = AppSettings.ScreenshotWindow;
        Label(ScreenshotTargetButton, title.Length == 0
            ? Loc.T("Ventana de la foto de pantalla")
            : Loc.T("Ventana de la foto de pantalla: {0}", title));
    }

    private void OnCallNoteClosed(object sender, RoutedEventArgs e)
    {
        _callNote = "";
        ShowCall();
    }

    private void OnCallMic(object sender, RoutedEventArgs e) => _engine.MuteMic(!_engine.MicWanted);

    private void OnCallSound(object sender, RoutedEventArgs e) => _engine.MuteSound(!_engine.SoundWanted);

    private void OnCallChanged()
    {
        if (!_engine.InCall)
        {
            _callNote = CallTexts.Ended(_engine.CallProblem, _engine.CallEnd, _engine.CallQuiet);
        }
        ShowCall();
    }

    private void ShowCall()
    {
        var live = _engine.InCall;
        var quiet = live && _engine.CallQuiet;
        // El botón pulsado va a desaparecer (llamar, colgar, cerrar el aviso): el foco, a la caja de escribir, y no al
        // botón de al lado, que enseñaría su etiqueta encima de la barra.
        var held = Content?.XamlRoot is { } root ? Microsoft.UI.Xaml.Input.FocusManager.GetFocusedElement(root) : null;
        var name = _engine.MuseName is { Length: > 0 } given ? given : "Muse";
        CallButton.Visibility = AppSettings.Calls && !live ? Visibility.Visible : Visibility.Collapsed;
        ActButton.Visibility = AppSettings.ActOnly && !live ? Visibility.Visible : Visibility.Collapsed;
        CallRow.Visibility = live || _callNote.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
        CallText.Text = live ? CallTexts.State(_engine.CallState, _engine.MicShownOff, name, quiet, _engine.MicChange) : _callNote;
        CallMicButton.Visibility = HangUpButton.Visibility = live ? Visibility.Visible : Visibility.Collapsed;
        ScreenshotButton.Visibility = live ? Visibility.Visible : Visibility.Collapsed;
        ScreenshotTargetButton.Visibility = live ? Visibility.Visible : Visibility.Collapsed;
        LabelScreenshotTarget();
        SwitchChatButton.Visibility = live || _callNote.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
        // Sin llamada ni aviso, el ⇄ va junto a los botones de llamar; la etiqueta
        // de ambos dice el destino actual.
        SwitchChatIdleButton.Visibility = live || _callNote.Length > 0 ? Visibility.Collapsed : Visibility.Visible;
        var switchLabel = Loc.T("Cambiar de chat: {0}", ChatTargetTitle());
        Label(SwitchChatButton, switchLabel);
        Label(SwitchChatIdleButton, switchLabel);
        LabelChatTarget();
        // En «Solo actuar» no hay voz que devolver: con altavoces Muse se oiría a sí mismo.
        CallSoundButton.Visibility = live && !quiet ? Visibility.Visible : Visibility.Collapsed;
        CallIcon.Glyph = quiet || (!live && _engine.CallQuiet) ? CallTexts.Act : CallTexts.Phone;
        Label(HangUpButton, quiet ? Loc.T("Cerrar «Solo actuar»") : Loc.T("Colgar"));
        CallNoteButton.Visibility = live ? Visibility.Collapsed : Visibility.Visible;
        CallIcon.Foreground = live ? new SolidColorBrush(Microsoft.UI.ColorHelper.FromArgb(255, 16, 160, 80))
            : (Brush)Application.Current.Resources["TextFillColorSecondaryBrush"];
        // El micrófono tachado, solo con el silencio confirmado por el motor (el del dueño o la puerta
        // automática de la lectura en voz alta); el botón dice lo que hará el clic.
        CallMicIcon.Glyph = _engine.MicShownOff || _engine.CallGateOff ? CallTexts.MicOff : CallTexts.Mic;
        CallSoundIcon.Glyph = _engine.SoundWanted ? CallTexts.SoundOff : CallTexts.Sound;
        Label(CallMicButton, _engine.MicWanted ? Loc.T("Activar mi micrófono") : Loc.T("Silenciar mi micrófono"));
        Label(CallSoundButton, _engine.SoundWanted ? Loc.T("Volver a oír a {0}", name) : Loc.T("Dejar de oír a {0}", name));
        if (held is Button { Visibility: Visibility.Collapsed } gone
            && (gone == CallButton || gone == ActButton || gone == HangUpButton || gone == CallNoteButton
                || gone == SwitchChatIdleButton))
        {
            InputBox.Focus(FocusState.Programmatic);
        }
        if (Showing)
        {
            DispatcherQueue.TryEnqueue(DispatcherQueuePriority.Low, Fit);
        }
    }

    private static void Label(Button button, string text)
    {
        AutomationProperties.SetName(button, text);
        ToolTipService.SetToolTip(button, text);
    }
}
