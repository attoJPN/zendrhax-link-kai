using Microsoft.UI.Dispatching;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using MuseWindows.Controls;

namespace MuseWindows.Views;

/// <summary>Lo que Muse tiene en marcha sin ventana: los comandos en segundo plano y las terminales que dejó abiertas.</summary>
public sealed partial class RunningView : UserControl
{
    private EngineClient _engine = null!;
    private DispatcherQueueTimer? _clock;
    // Cada fila se conserva mientras exista lo que enseña: así no se recoge ni se mueve lo que el dueño está leyendo.
    private readonly Dictionary<string, (FoldRow Row, Button Stop)> _jobs = [];
    private readonly Dictionary<string, FoldRow> _sessions = [];

    public RunningView()
    {
        InitializeComponent();
        Loc.Apply(Content);
    }

    public void Initialize(EngineClient engine)
    {
        _engine = engine;
        engine.JobsChanged += ShowJobs;
        engine.Sessions.CollectionChanged += (_, _) => DispatcherQueue.TryEnqueue(ShowSessions);
        engine.PermissionsChanged += ShowSwitch;
        engine.StatusChanged += ShowSwitch;
        PauseTerminalsCard.ModeRequested += OnPauseTerminals;
        // El motor cuenta los cambios; los segundos que pasan los cuenta la app, y solo con la página a la vista.
        _clock = DispatcherQueue.CreateTimer();
        _clock.Interval = TimeSpan.FromSeconds(1);
        _clock.Tick += (_, _) => { if (Visibility == Visibility.Visible) ShowLines(); };
        _clock.Start();
        ShowJobs();
        ShowSessions();
        ShowSwitch();
    }

    private void ShowJobs()
    {
        var jobs = _engine.Jobs;
        foreach (var gone in _jobs.Keys.Where(id => jobs.All(job => job.Id != id)).ToList()) _jobs.Remove(gone);
        foreach (var job in jobs.Where(job => !_jobs.ContainsKey(job.Id))) _jobs[job.Id] = NewRow(job);
        Arrange(JobsList, jobs.Where(job => job.IsRunning).Select(job => _jobs[job.Id].Row));
        Arrange(EndedList, jobs.Where(job => !job.IsRunning).Select(job => _jobs[job.Id].Row));

        var running = jobs.Count(job => job.IsRunning);
        JobsHeading.Text = running > 0 ? Loc.T("Comandos en segundo plano ({0})", running) : Loc.T("Comandos en segundo plano");
        NoJobsText.Visibility = running == 0 ? Visibility.Visible : Visibility.Collapsed;
        ShowEnded();
        ShowLines();
        foreach (var job in jobs)
        {
            var (row, stop) = _jobs[job.Id];
            stop.Visibility = job.IsRunning ? Visibility.Visible : Visibility.Collapsed;
            stop.IsEnabled = !job.Stopping;
            row.ShowOutput(Loc.T("Lo último que escribió"), job.Last.Length > 0 ? job.Last : Loc.T("Nada todavía."));
        }
    }

    private (FoldRow, Button) NewRow(BackgroundJob job)
    {
        var row = new FoldRow();
        var stop = new Button { Content = Loc.T("Parar") };
        stop.Click += async (_, _) => { if (await ConfirmStop()) _engine.StopJob(job.Id); };
        row.Actions.Add(stop);
        row.Say(job.Command, Loc.T("El comando"), code: true);
        if (job.Folder.Length > 0) row.Say(job.Folder, Loc.T("En la carpeta"), code: true);
        return (row, stop);
    }

    /// <summary>La línea de cada comando: cuánto lleva o cómo acabó.</summary>
    private void ShowLines()
    {
        var now = DateTimeOffset.UtcNow;
        foreach (var job in _engine.Jobs)
        {
            if (!_jobs.TryGetValue(job.Id, out var shown)) continue;
            var (glyph, tone) = job.WentWrong ? ("\uE783", FoldRow.Caution)
                : job.State == BackgroundJob.Finished ? ("\uE73E", FoldRow.Fine) : ("\uE71A", FoldRow.Plain);
            shown.Row.Show(job.Title, job.Line(now), glyph, tone, busy: job.IsRunning, code: true);
        }
    }

    private void ShowEnded()
    {
        var ended = EndedList.Children.Count;
        var open = EndedList.Visibility == Visibility.Visible;
        EndedButton.Visibility = ended > 0 ? Visibility.Visible : Visibility.Collapsed;
        EndedButton.Content = open ? Loc.T("Ocultar los que terminaron") : Loc.T("Ver los que terminaron ({0})", ended);
        if (ended == 0) EndedList.Visibility = Visibility.Collapsed;
    }

    private void OnEnded(object sender, RoutedEventArgs args)
    {
        EndedList.Visibility = EndedList.Visibility == Visibility.Visible ? Visibility.Collapsed : Visibility.Visible;
        ShowEnded();
    }

    private void ShowSessions()
    {
        var sessions = _engine.Sessions.ToList();
        foreach (var gone in _sessions.Keys.Where(key => sessions.All(session => Key(session) != key)).ToList()) _sessions.Remove(gone);
        foreach (var session in sessions)
        {
            if (!_sessions.TryGetValue(Key(session), out var row))
            {
                _sessions[Key(session)] = row = new FoldRow();
                var view = new Button { Content = Loc.T("Ver") };
                view.Click += (_, _) => TerminalWindow.Show(_engine, session);
                var close = new Button { Content = Loc.T("Cerrar") };
                close.Click += (_, _) => _engine.StopSession(session.Name);
                row.Actions.Add(view);
                row.Actions.Add(close);
            }
            row.Show(session.Title, session.Subtitle, "\uE756", session.Busy ? FoldRow.Fine : FoldRow.Plain);
            row.Body.Clear();
            if (session.Last.Length > 0) row.Say(session.Last, session.Busy ? Loc.T("Ejecutando") : Loc.T("Lo último que ejecutó"), code: true);
            if (session.Cwd.Length > 0) row.Say(session.Cwd, Loc.T("En la carpeta"), code: true);
        }
        Arrange(SessionsList, sessions.Select(session => _sessions[Key(session)]));
        SessionsHeading.Text = sessions.Count > 0 ? Loc.T("Terminales ({0})", sessions.Count) : Loc.T("Terminales");
        NoSessionsText.Visibility = sessions.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    private static string Key(MuseSession session) => session.Kind + ":" + session.Name;

    /// <summary>Deja en la lista esas filas y en ese orden, sin tocarla si ya está así.</summary>
    private static void Arrange(StackPanel list, IEnumerable<FoldRow> rows)
    {
        var wanted = rows.ToList();
        if (list.Children.SequenceEqual(wanted)) return;
        list.Children.Clear();
        foreach (var row in wanted)
        {
            (row.Parent as StackPanel)?.Children.Remove(row);       // pasa de «en marcha» a «terminados»
            list.Children.Add(row);
        }
    }

    private void ShowSwitch()
    {
        PauseTerminalsCard.Show(_engine.Permissions.TryGetValue(PauseTerminalsCard.Command, out var mode) ? mode : "deny");
        PauseTerminalsCard.SetEnabled(_engine.CanChangePermissions);
    }

    private async void OnPauseTerminals(PermissionCard card, string mode)
    {
        if (mode == "allow" && _engine.Paused && _engine.Sessions.Count > 0 && !await ConfirmCloseTerminalsNow())
        {
            ShowSwitch();
            return;
        }
        _engine.SetPermission(card.Command, mode);
    }

    /// <summary>Un comando a medias puede dejar algo a medio instalar o a medio copiar: se dice antes de pararlo.</summary>
    private Task<bool> ConfirmStop() => Confirm(
        Loc.T("¿Parar este comando?"),
        Loc.T("Se corta donde esté, con todo lo que haya arrancado; lo que ya hizo no se deshace. El PC le dirá a Muse que lo paraste tú."),
        Loc.T("Parar"));

    /// <summary>Encenderlo ya en pausa cierra las terminales abiertas en ese momento: se avisa antes.</summary>
    private Task<bool> ConfirmCloseTerminalsNow() => Confirm(
        Loc.T("¿Cerrar ahora las terminales abiertas?"),
        Loc.T("Muse está en pausa, así que al encenderlo se cierran ya las terminales que dejó abiertas, con lo que esté en marcha dentro. No se puede deshacer."),
        Loc.T("Cerrarlas"));

    private async Task<bool> Confirm(string title, string text, string yes)
    {
        var dialog = new ContentDialog
        {
            XamlRoot = XamlRoot,
            Title = title,
            Content = new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap },
            PrimaryButtonText = yes,
            CloseButtonText = Loc.T("Cancelar"),
            DefaultButton = ContentDialogButton.Close,
        };
        return await dialog.ShowThemed() == ContentDialogResult.Primary;
    }
}
