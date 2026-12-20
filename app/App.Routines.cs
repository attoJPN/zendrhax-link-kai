using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;

namespace MuseWindows;

/// <summary>
/// Las rutinas de pasos y Muse. Muse puede ver las del dueño y lanzarlas por su nombre, y puede PROPONER una; quien
/// la guarda es el dueño, aquí, después de leer cada paso. Muse no tiene otra forma de dejar una rutina.
/// </summary>
public partial class App
{
    /// <summary>Lo que tiene el dueño para leer una propuesta: algo menos de lo que el motor la espera.</summary>
    private static readonly TimeSpan ProposalOpen = TimeSpan.FromSeconds(110);
    private bool _proposing;

    private void WatchStepRoutines()
    {
        _engine.RoutinesWanted += id => _ui.TryEnqueue(() => _engine.SendRoutines(id, _quitting ? [] : Routines.Offered()));
        _engine.RoutineProposed += (id, name, steps) => _ui.TryEnqueue(() => _ = ProposeRoutine(id, name, steps));
    }

    private async Task ProposeRoutine(int id, string name, string steps)
    {
        if (_quitting || _engine.Paused)
        {
            _engine.AnswerRoutine(id, false, "paused");
            return;
        }
        if (_proposing)
        {
            _engine.AnswerRoutine(id, false, "busy");
            return;
        }
        name = string.Join(' ', name.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        var text = Loc.T("Lanza la rutina de pasos «{0}» y dime cómo fue.", name);
        if (RoutineSteps.Canon(steps) is not { } canon || Routines.Problem(name, text, "") is not null)
        {
            _engine.AnswerRoutine(id, false, "invalid");
            return;
        }
        var same = Routines.Named(name);
        if (same is null && Routines.Load().Count >= Routines.Most)
        {
            _engine.AnswerRoutine(id, false, "full");
            return;
        }
        _proposing = true;
        try
        {
            _main.Show("routines");
            ShowMain();
            var panel = new StackPanel { Spacing = 12, MinWidth = 420 };
            panel.Children.Add(new TextBlock
            {
                Text = Loc.T("Si la guardas, Muse podrá lanzarla por su nombre y este PC hará estos pasos seguidos, sin consultarle entre uno y otro. Léelos: es exactamente lo que se ejecutará."),
                TextWrapping = TextWrapping.Wrap,
            });
            panel.Children.Add(new TextBlock { Text = name, TextWrapping = TextWrapping.Wrap,
                Style = (Style)Current.Resources["BodyStrongTextBlockStyle"] });
            panel.Children.Add(new ScrollViewer
            {
                MaxHeight = 300,
                Content = new TextBlock { Text = string.Join("\n", RoutineSteps.Describe(canon)), TextWrapping = TextWrapping.Wrap,
                    IsTextSelectionEnabled = true },
            });
            panel.Children.Add(new TextBlock
            {
                Text = (same is null ? "" : (same.Steps.Length > 0
                        ? Loc.T("Ya tienes una rutina con ese nombre: sus pasos se cambian por estos.")
                        : Loc.T("Ya tienes una rutina con ese nombre: estos pasos son para ella.")) + " ")
                    + Loc.T("Una rutina no da ningún permiso: cada paso se permite, se pregunta o se niega igual que si Muse lo mandara suelto."),
                TextWrapping = TextWrapping.Wrap, Opacity = .8, Style = (Style)Current.Resources["CaptionTextBlockStyle"],
            });
            var dialog = new ContentDialog
            {
                XamlRoot = _main.Content.XamlRoot,
                Title = Loc.T("Muse propone guardar una rutina de pasos"),
                Content = panel,
                PrimaryButtonText = Loc.T("Guardar"),
                CloseButtonText = Loc.T("No guardar"),
                DefaultButton = ContentDialogButton.Close,      // un Intro que iba para otra ventana no la guarda
            };
            // El motor deja de esperar a los dos minutos: la propuesta no se queda abierta sin que nadie la espere.
            var closes = _ui.CreateTimer();
            closes.Interval = ProposalOpen;
            closes.IsRepeating = false;
            closes.Tick += (_, _) => dialog.Hide();
            closes.Start();
            ContentDialogResult answer;
            try
            {
                answer = await dialog.ShowThemed();
            }
            finally
            {
                closes.Stop();
            }
            if (answer != ContentDialogResult.Primary)
            {
                _engine.AnswerRoutine(id, false, "declined");
                return;
            }
            var why = Routines.Keep(name, canon, text);
            _engine.AnswerRoutine(id, why is null, why ?? "");
            if (why is not null)
            {
                _tray.Notify(Loc.T("La rutina no se guardó"), Loc.T("No se pudo guardar el cambio."));
            }
        }
        catch (Exception error)
        {
            // Otra ventana de la app ya tiene un cuadro abierto, o la ventana no está lista: no se guarda nada.
            Paths.LogAppError(error);
            _engine.AnswerRoutine(id, false, "busy");
        }
        finally
        {
            _proposing = false;
        }
    }
}
