using Microsoft.UI;
using Microsoft.UI.Dispatching;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.ApplicationModel.DataTransfer;

namespace MuseWindows.Views;

/// <summary>
/// Diagnóstico: qué falla para que Muse use este PC y cómo se arregla. El motor
/// revisa lo suyo (token, vinculación, red, conexión, Bluetooth) y la app añade
/// lo que solo ella sabe (si el motor responde, el navegador del chat, la versión).
/// </summary>
public sealed partial class DiagnosisView : UserControl
{
    /// <summary>Lo que puede tardar el motor: mirar WSL y el Bluetooth lleva su tiempo.</summary>
    private static readonly TimeSpan EngineWait = TimeSpan.FromSeconds(90);

    private EngineClient _engine = null!;
    private DispatcherQueueTimer _timeout = null!;
    private bool _running;
    private bool _ranOnce;
    private bool _again;
    private bool _stale;        // lo que se arregló en otra página: al volver se comprueba de nuevo
    private string _report = "";

    /// <summary>Un arreglo está en otra página: "setup", "permissions" o "settings".</summary>
    public event Action<string>? PageRequested;

    public DiagnosisView()
    {
        InitializeComponent();
        Loc.Apply(Content);
    }

    public void Initialize(EngineClient engine)
    {
        _engine = engine;
        _timeout = DispatcherQueue.CreateTimer();
        _timeout.Interval = EngineWait;
        _timeout.IsRepeating = false;
        _timeout.Tick += (_, _) => Finish(null, "engine_silent");
        engine.Diagnosed += OnDiagnosed;
        engine.PauseChanged += RunAgainIfAsked;
        CopyButton.IsEnabled = false;
    }

    /// <summary>La página se abre: la primera vez comprueba sola.</summary>
    public void Open()
    {
        if (!_ranOnce || _stale)
        {
            _stale = false;
            Run();
        }
    }

    /// <summary>El color de cada estado. Lo usa la plantilla de la lista.</summary>
    public static Brush Brush(string state) => new SolidColorBrush(state switch
    {
        Diagnosis.Ok => Colors.MediumSeaGreen,
        Diagnosis.Warn => Colors.Goldenrod,
        Diagnosis.Fail => Colors.IndianRed,
        _ => Colors.SlateGray,
    });

    private void OnRun(object sender, RoutedEventArgs e) => Run();

    private void Run()
    {
        if (_running)
        {
            return;
        }
        _ranOnce = true;
        _running = true;
        RunButton.IsEnabled = false;
        Busy.IsActive = true;
        BusyText.Visibility = Visibility.Visible;
        CopiedBar.IsOpen = false;
        ReportedBar.IsOpen = false;
        // Sin motor no hay a quién preguntar: se cuenta eso, y lo que la app sabe por sí misma.
        var missing = _engine.State switch
        {
            LinkState.EngineMissing => "engine_missing",
            LinkState.Stopped => "engine_stopped",
            LinkState.Starting => "engine_starting",
            _ => "",
        };
        if (missing.Length > 0)
        {
            Finish(null, missing);
            return;
        }
        _timeout.Start();
        _engine.Diagnose();
    }

    private void OnDiagnosed(DiagnosisResult result)
    {
        if (!_running || result.Busy)
        {
            return;     // otra pasada sigue en marcha: su respuesta llegará
        }
        Finish(result, result.Failed ? "engine_failed" : "running");
    }

    private void Finish(DiagnosisResult? result, string engine)
    {
        _timeout.Stop();
        _running = false;
        RunButton.IsEnabled = true;
        Busy.IsActive = false;
        BusyText.Visibility = Visibility.Collapsed;

        // Detenido varias veces seguidas ya no es «espera»: se dice por qué, con lo que la app vio al cerrarse.
        var stop = engine == "engine_stopped" && _engine.Stops >= 2 ? _engine.LastStop : null;
        var engineState = engine switch
        {
            "running" => Diagnosis.Ok,
            "engine_starting" => Diagnosis.Warn,
            "engine_stopped" when stop is null => Diagnosis.Warn,
            _ => Diagnosis.Fail,
        };
        var items = new List<DiagnosisItem>
        {
            stop is null
                ? Diagnosis.Describe(new DiagnosisCheck("engine", engineState, engine))
                : Diagnosis.Describe(new DiagnosisCheck("engine", engineState, "engine_" + stop.Kind),
                    stop.Kind == EngineStop.Crash ? stop.Error : stop.Shown),
        };
        if (result is not null && !result.Failed)
        {
            items.AddRange(result.Checks.Select(check => Diagnosis.Describe(check)));
        }
        var webview = WebViewVersion();
        items.Add(Diagnosis.Describe(
            new DiagnosisCheck("webview", webview.Length > 0 ? Diagnosis.Ok : Diagnosis.Fail,
                webview.Length > 0 ? "installed" : "missing"), webview));
        var version = Updater.Current.ToString(3);
        items.Add(Diagnosis.Describe(
            Updater.Available ? new DiagnosisCheck("update", Diagnosis.Info, "available")
                : new DiagnosisCheck("update", Diagnosis.Ok, "current"), version));

        Checks.ItemsSource = items;
        SummaryBar.Message = Diagnosis.Summary(items);
        SummaryBar.Severity = Diagnosis.Worst(items) switch
        {
            Diagnosis.Fail => InfoBarSeverity.Error,
            Diagnosis.Warn => InfoBarSeverity.Warning,
            _ => InfoBarSeverity.Success,
        };
        SummaryBar.IsOpen = true;
        _report = Diagnosis.Report(items, result?.About, version, Loc.Language, webview, DateTimeOffset.Now);
        ReportText.Text = _report;
        ReportExpander.Visibility = Visibility.Visible;
        CopyButton.IsEnabled = true;
    }

    /// <summary>La versión de WebView2 instalada, o vacío si falta.</summary>
    private static string WebViewVersion()
    {
        try
        {
            return Microsoft.Web.WebView2.Core.CoreWebView2Environment.GetAvailableBrowserVersionString() ?? "";
        }
        catch (Exception)
        {
            return "";      // sin WebView2, preguntar por su versión lanza
        }
    }

    /// <summary>Dónde se cuenta un problema: el formulario del repositorio. La dirección no lleva nada del usuario.</summary>
    private const string ReportPage = "https://github.com/rody8708/zendrhax-link/issues/new?template=bug.yml";

    /// <summary>Copia el informe y abre el formulario en el navegador: el usuario lo pega y decide si lo manda.</summary>
    private void OnReport(object sender, RoutedEventArgs e)
    {
        OnCopy(sender, e);
        CopiedBar.IsOpen = false;
        try
        {
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(ReportPage) { UseShellExecute = true });
            ReportedBar.IsOpen = true;
        }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            Paths.LogAppError(error);
            ReportExpander.IsExpanded = true;
        }
    }

    private void OnCopy(object sender, RoutedEventArgs e)
    {
        if (_report.Length == 0)
        {
            return;
        }
        var package = new DataPackage();
        package.SetText(_report);
        try
        {
            Clipboard.SetContent(package);
            CopiedBar.IsOpen = true;
        }
        catch (Exception error) when (error is System.Runtime.InteropServices.COMException or UnauthorizedAccessException)
        {
            // Otro programa tiene el portapapeles: el informe sigue a la vista para copiarlo a mano.
            ReportExpander.IsExpanded = true;
        }
    }

    private async void OnAction(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.DataContext is not DiagnosisItem item)
        {
            return;
        }
        switch (item.Action)
        {
            case "setup" or "permissions" or "settings":
                PageRequested?.Invoke(item.Action);
                break;
            case "resume":
                _again = true;
                _engine.SetPaused(false);
                break;
            case "return_bt":
                _engine.ReturnBluetooth();
                PageRequested?.Invoke("setup");     // allí se ve cómo vuelve
                break;
            case "unshare_bt":
                _stale = true;
                _engine.StopSharingBluetooth();
                PageRequested?.Invoke("setup");     // allí se ve el resultado
                break;
            case "restart":
                _engine.Restart();
                break;
            case "time":
                await Windows.System.Launcher.LaunchUriAsync(new Uri("ms-settings:dateandtime"));
                break;
        }
    }

    private void RunAgainIfAsked()
    {
        if (_again)
        {
            _again = false;
            Run();
        }
    }
}
