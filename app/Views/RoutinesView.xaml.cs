using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using MuseWindows.Controls;

namespace MuseWindows.Views;

/// <summary>Las rutinas del dueño: encargos guardados que se mandan a Muse con un clic o a una hora.</summary>
public sealed partial class RoutinesView : UserControl
{
    public RoutinesView()
    {
        InitializeComponent();
        Loc.Apply(Content);
        Routines.Changed += () => DispatcherQueue.TryEnqueue(Show);
        Loaded += (_, _) => Show();
    }

    // Las que el dueño tiene desplegadas: la lista se rehace al cambiar algo, y no se le recogen.
    private readonly HashSet<string> _open = [];

    private void Show()
    {
        List.Children.Clear();
        var all = Routines.Load();
        AddButton.IsEnabled = all.Count < Routines.Most;
        // Las que hay que revisar, arriba: con muchas, abajo no se verían.
        foreach (var routine in all.OrderBy(routine => routine.Strange ? 0 : 1)) List.Children.Add(Row(routine));
        if (all.Count == 0)
        {
            List.Children.Add(new TextBlock { Text = Loc.T("Ninguna rutina todavía."), Opacity = .72 });
        }
    }

    private FoldRow Row(Routine routine)
    {
        var id = routine.Id;
        var row = new FoldRow();
        var failed = routine.State is Routine.Pending or Routine.Failed && routine.LastRun.Length > 0;
        row.Show(routine.Name, Routines.Line(routine),
            routine.Strange || failed ? "\uE7BA" : routine.Timed ? "\uE823" : routine.Steps.Length > 0 ? "\uE8FD" : "\uE8BD",
            routine.Strange ? FoldRow.Wrong : failed ? FoldRow.Caution : FoldRow.Plain);
        Fill(row, routine);
        // La que cambió por fuera sale ya desplegada: el dueño tiene que poder leerla entera antes de darla por suya.
        row.IsOpen = routine.Strange || _open.Contains(id);
        row.Folded += open => { if (open) _open.Add(id); else _open.Remove(id); };

        var run = new Button { Content = routine.Strange ? Loc.T("Es mía") : Loc.T("Mandar ahora") };
        if (routine.Strange)
        {
            run.Click += (_, _) => { if (!Routines.Accept(id)) Tell(Loc.T("No se pudo guardar el cambio.")); };
        }
        else
        {
            run.Click += (_, _) => Tell(Routines.Run(id, DateTime.Now, byHand: true)
                ? Loc.T("Mandada. La respuesta de Muse llega al chat.")
                : Loc.T("No se pudo mandar: Muse no está conectado ahora."));
        }
        var edit = new MenuFlyoutItem { Text = Loc.T("Cambiar") };
        edit.Click += async (_, _) => await Edit(routine);
        var remove = new MenuFlyoutItem { Text = Loc.T("Quitar") };
        remove.Click += (_, _) =>
        {
            if (!Routines.Save(Routines.Load().Where(other => other.Id != id))) Tell(Loc.T("No se pudo guardar el cambio."));
        };
        var menu = new MenuFlyout();
        menu.Items.Add(edit);
        menu.Items.Add(remove);
        var more = new Button { Content = new FontIcon { Glyph = "\uE712", FontSize = 14 }, Flyout = menu, Padding = new Thickness(9, 8, 9, 8) };
        AutomationProperties.SetName(more, Loc.T("Más opciones"));
        ToolTipService.SetToolTip(more, Loc.T("Más opciones"));
        row.Actions.Add(run);
        row.Actions.Add(more);
        return row;
    }

    /// <summary>Lo que se lee al desplegar una rutina: el encargo, sus pasos y lo que haya que saber de ella, entero.</summary>
    private static void Fill(FoldRow row, Routine routine)
    {
        if (routine.Strange)
        {
            Warn(row, Loc.T("Esta rutina no se guardó desde la app, o cambió por fuera. No se manda a Muse hasta que la leas entera y digas que es tuya; si no la reconoces, quítala."));
        }
        if (routine.State is Routine.Pending or Routine.Failed && routine.LastRun.Length > 0)
        {
            // Lo que no se sabe si llegó se dice: sola no se repite, para no pedirle a Muse lo mismo dos veces.
            Warn(row, routine.State == Routine.Failed
                ? Loc.T("La última vez ({0}) no llegó al chat de Muse. Puedes mandarla a mano.", routine.LastRun)
                : Loc.T("La última vez ({0}) se mandó, pero no llegó la confirmación de que Muse la recibió. Mira el chat antes de mandarla otra vez.", routine.LastRun));
        }
        row.Say(routine.Text, Loc.T("Lo que se le escribe a Muse"));
        if (routine.Steps.Length > 0)
        {
            row.Say(string.Join("\n", RoutineSteps.Describe(routine.Steps)), Loc.T("Pasos que hace el PC cuando Muse la lanza:"));
        }
        if (routine.RunsAlone)
        {
            // Es la única rutina que el PC puede hacer sin que nadie se lo pida en ese momento: también se dice en su línea.
            Warn(row, Loc.T("Puede lanzarse sola: si Muse deja un aviso con esta rutina, el PC hace sus pasos cuando salte, sin esperar a que nadie se lo pida."));
        }
    }

    private static void Warn(FoldRow row, string text) => row.Body.Add(new InfoBar
    {
        Message = text, IsOpen = true, IsClosable = false, Severity = InfoBarSeverity.Warning,
    });

    private void Tell(string message)
    {
        NoticeBar.Message = message;
        NoticeBar.IsOpen = true;
    }

    private async void OnAdd(object sender, RoutedEventArgs e) => await Edit(null);

    /// <summary>El cuadro para crear una o cambiarla. No se cierra hasta que lo escrito valga.</summary>
    private async Task Edit(Routine? old)
    {
        var name = new TextBox { Header = Loc.T("Nombre"), Text = old?.Name ?? "", MaxLength = Routines.MostName,
            PlaceholderText = Loc.T("Por ejemplo: Resumen de la mañana") };
        var text = new TextBox { Header = Loc.T("Lo que se le escribe a Muse"), Text = old?.Text ?? "", AcceptsReturn = true,
            TextWrapping = TextWrapping.Wrap, MinHeight = 110, MaxHeight = 220, MaxLength = Routines.MostText };
        var at = new TextBox { Header = Loc.T("Hora de cada día (opcional)"), Text = old?.At ?? "", PlaceholderText = "08:30", MaxLength = 5, Width = 140,
            HorizontalAlignment = HorizontalAlignment.Left };
        var problem = new TextBlock { Foreground = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["SystemFillColorCriticalBrush"],
            TextWrapping = TextWrapping.Wrap, Visibility = Visibility.Collapsed };
        // Los pasos no se escriben a mano: los propone Muse y el dueño los acepta. Aquí solo se pueden quitar.
        var drop = new CheckBox { Content = Loc.T("Quitar sus pasos (queda como una rutina de texto)"),
            Visibility = old is { Steps.Length: > 0 } ? Visibility.Visible : Visibility.Collapsed };
        // Lanzarse sola: apagado de fábrica, y solo lo enciende el dueño aquí. Sin pasos no hay nada que lanzar.
        var hasSteps = old is { Steps.Length: > 0 } ? Visibility.Visible : Visibility.Collapsed;
        var alone = new CheckBox { Content = Loc.T("Puede lanzarse sola cuando salte un aviso de Muse"), IsChecked = old?.RunsAlone == true,
            Visibility = hasSteps };
        var aloneNote = new TextBlock
        {
            Text = Loc.T("Muse puede dejar un aviso (cuando acabe una descarga, a una hora…) que lance esta rutina: el PC hará sus pasos sin nadie delante, puede que mientras trabajas. Cada paso sigue pasando por tus permisos, y mover el ratón o pausar a Muse la para. Como mucho 6 a la hora."),
            TextWrapping = TextWrapping.Wrap, Opacity = .72, Margin = new Thickness(28, -8, 0, 0), Visibility = hasSteps,
            Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"],
        };
        drop.Checked += (_, _) => { alone.IsChecked = false; alone.IsEnabled = false; };
        drop.Unchecked += (_, _) => alone.IsEnabled = true;
        var panel = new StackPanel { Spacing = 12, MinWidth = 380 };
        foreach (var part in new UIElement[] { name, text, at, drop, alone, aloneNote, problem }) panel.Children.Add(part);
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = old is null ? Loc.T("Nueva rutina") : Loc.T("Cambiar la rutina"),
            Content = panel,
            PrimaryButtonText = Loc.T("Guardar"),
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Primary,
        };
        dialog.PrimaryButtonClick += (_, args) =>
        {
            var wrong = Routines.Problem(name.Text, text.Text, at.Text);
            if (wrong is null) return;
            args.Cancel = true;
            problem.Text = wrong switch
            {
                "name" => Loc.T("Ponle un nombre."),
                "text" => Loc.T("Escribe lo que quieres pedirle a Muse."),
                "hour" => Loc.T("La hora se escribe así: 08:30 o 17:05. Déjala vacía para mandarla solo a mano."),
                _ => Loc.T("Es demasiado largo."),
            };
            problem.Visibility = Visibility.Visible;
        };
        if (await dialog.ShowThemed() != ContentDialogResult.Primary) return;
        var all = Routines.Load();
        var saved = new Routine(old?.Id ?? Guid.NewGuid().ToString("N"), name.Text.Trim(), text.Text.Trim(), Routines.Hour(at.Text) ?? "",
            // Con otra hora, hoy vuelve a contar; con la misma, no se repite.
            old is not null && old.At == (Routines.Hour(at.Text) ?? "") ? old.LastRun : "",
            old is not null && old.At == (Routines.Hour(at.Text) ?? "") ? old.State : "")
            { Steps = drop.IsChecked == true ? "" : old?.Steps ?? "", Alone = drop.IsChecked != true && alone.IsChecked == true && old is { Steps.Length: > 0 } };
        var index = all.FindIndex(other => other.Id == saved.Id);
        if (index >= 0) all[index] = saved; else all.Add(saved);
        if (!Routines.Save(all)) Tell(Loc.T("No se pudo guardar el cambio."));
    }
}
