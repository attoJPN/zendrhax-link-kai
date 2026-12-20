using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;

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

    private void Show()
    {
        List.Children.Clear();
        var all = Routines.Load();
        AddButton.IsEnabled = all.Count < Routines.Most;
        foreach (var routine in all)
        {
            var row = new Grid
            {
                ColumnSpacing = 8,
                Padding = new Thickness(16, 12, 16, 12),
                CornerRadius = new CornerRadius(6),
                Background = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["CardBackgroundFillColorDefaultBrush"],
            };
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            for (var column = 0; column < 3; column++) row.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            var text = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            text.Children.Add(new TextBlock { Text = routine.Name, TextWrapping = TextWrapping.Wrap,
                Style = (Style)Application.Current.Resources["BodyStrongTextBlockStyle"] });
            // La que cambió por fuera se enseña entera: el dueño tiene que poder leerla antes de darla por suya.
            text.Children.Add(new TextBlock { Text = routine.Text, Opacity = .8, MaxLines = routine.Strange ? 0 : 2,
                TextWrapping = TextWrapping.Wrap, TextTrimming = TextTrimming.CharacterEllipsis, IsTextSelectionEnabled = routine.Strange });
            if (routine.Steps.Length > 0)
            {
                // Los pasos se ven siempre enteros: es lo que el PC hará cuando Muse la lance.
                text.Children.Add(new TextBlock
                {
                    Text = Loc.T("Pasos que hace el PC cuando Muse la lanza:") + "\n" + string.Join("\n", RoutineSteps.Describe(routine.Steps)),
                    TextWrapping = TextWrapping.Wrap, IsTextSelectionEnabled = true, Margin = new Thickness(0, 4, 0, 4),
                    Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"],
                });
            }
            if (routine.RunsAlone)
            {
                // Se dice en la tarjeta: es la única rutina que el PC puede hacer sin que nadie se lo pida en ese momento.
                text.Children.Add(new TextBlock
                {
                    Text = Loc.T("Puede lanzarse sola: si Muse deja un aviso con esta rutina, el PC hace sus pasos cuando salte, sin esperar a que nadie se lo pida."),
                    TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 4),
                    Foreground = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["SystemFillColorCautionBrush"],
                    Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"],
                });
            }
            text.Children.Add(new TextBlock
            {
                Text = routine.Timed ? Loc.T("Cada día a las {0}", routine.At) : Loc.T("Solo cuando la mandes tú"),
                Opacity = .72, Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"],
            });
            if (routine.State is Routine.Pending or Routine.Failed && routine.LastRun.Length > 0)
            {
                // Lo que no se sabe si llegó se dice: sola no se repite, para no pedirle a Muse lo mismo dos veces.
                text.Children.Add(new TextBlock
                {
                    Text = routine.State == Routine.Failed
                        ? Loc.T("La última vez ({0}) no llegó al chat de Muse. Puedes mandarla a mano.", routine.LastRun)
                        : Loc.T("La última vez ({0}) se mandó, pero no llegó la confirmación de que Muse la recibió. Mira el chat antes de mandarla otra vez.", routine.LastRun),
                    TextWrapping = TextWrapping.Wrap, Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"],
                    Foreground = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["SystemFillColorCautionBrush"],
                });
            }
            if (routine.Strange)
            {
                text.Children.Add(new TextBlock
                {
                    Text = Loc.T("Esta rutina no se guardó desde la app, o cambió por fuera. No se manda a Muse hasta que la leas entera y digas que es tuya; si no la reconoces, quítala."),
                    TextWrapping = TextWrapping.Wrap, Style = (Style)Application.Current.Resources["CaptionTextBlockStyle"],
                    Foreground = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["SystemFillColorCriticalBrush"],
                });
            }
            row.Children.Add(text);
            var id = routine.Id;
            var run = new Button { Content = routine.Strange ? Loc.T("Es mía") : Loc.T("Mandar ahora"),
                Style = (Style)Application.Current.Resources["AccentButtonStyle"] };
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
            var edit = new Button { Content = Loc.T("Cambiar") };
            edit.Click += async (_, _) => await Edit(routine);
            var remove = new Button { Content = Loc.T("Quitar") };
            remove.Click += (_, _) =>
            {
                if (!Routines.Save(Routines.Load().Where(other => other.Id != id))) Tell(Loc.T("No se pudo guardar el cambio."));
            };
            foreach (var (button, column) in new[] { (run, 1), (edit, 2), (remove, 3) })
            {
                button.VerticalAlignment = VerticalAlignment.Center;
                Grid.SetColumn(button, column);
                row.Children.Add(button);
            }
            List.Children.Add(row);
        }
        if (all.Count == 0)
        {
            List.Children.Add(new TextBlock { Text = Loc.T("Ninguna rutina todavía."), Opacity = .72 });
        }
    }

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
