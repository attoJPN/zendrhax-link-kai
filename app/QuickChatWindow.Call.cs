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
        // En «Solo actuar» no hay voz que devolver: con altavoces Muse se oiría a sí mismo.
        CallSoundButton.Visibility = live && !quiet ? Visibility.Visible : Visibility.Collapsed;
        CallIcon.Glyph = quiet || (!live && _engine.CallQuiet) ? CallTexts.Act : CallTexts.Phone;
        Label(HangUpButton, quiet ? Loc.T("Cerrar «Solo actuar»") : Loc.T("Colgar"));
        CallNoteButton.Visibility = live ? Visibility.Collapsed : Visibility.Visible;
        CallIcon.Foreground = live ? new SolidColorBrush(Microsoft.UI.ColorHelper.FromArgb(255, 16, 160, 80))
            : (Brush)Application.Current.Resources["TextFillColorSecondaryBrush"];
        // El micrófono tachado, solo con el silencio confirmado por el motor; el botón dice lo que hará el clic.
        CallMicIcon.Glyph = _engine.MicShownOff ? CallTexts.MicOff : CallTexts.Mic;
        CallSoundIcon.Glyph = _engine.SoundWanted ? CallTexts.SoundOff : CallTexts.Sound;
        Label(CallMicButton, _engine.MicWanted ? Loc.T("Activar mi micrófono") : Loc.T("Silenciar mi micrófono"));
        Label(CallSoundButton, _engine.SoundWanted ? Loc.T("Volver a oír a {0}", name) : Loc.T("Dejar de oír a {0}", name));
        if (held is Button { Visibility: Visibility.Collapsed } gone
            && (gone == CallButton || gone == ActButton || gone == HangUpButton || gone == CallNoteButton))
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
