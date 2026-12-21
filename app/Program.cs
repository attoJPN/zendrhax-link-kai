using Microsoft.UI.Dispatching;
using Microsoft.UI.Xaml;
using Microsoft.Windows.AppLifecycle;

namespace MuseWindows;

public static class Program
{
    private const string InstanceKey = "MuseWindows.Main";

    [STAThread]
    private static int Main(string[] args)
    {
        WinRT.ComWrappersSupport.InitializeComWrappers();

        // Una sola app: abrirla otra vez solo trae al frente la que ya está en la bandeja.
        var main = AppInstance.FindOrRegisterForKey(Paths.IsSeparateCopy ? InstanceKey + "." + Paths.Data : InstanceKey);
        if (!main.IsCurrent)
        {
            var activation = AppInstance.GetCurrent().GetActivatedEventArgs();
            var redirect = new Thread(() => main.RedirectActivationToAsync(activation).AsTask().Wait());
            redirect.Start();
            redirect.Join();
            return 0;
        }

        using var running = Paths.IsSeparateCopy ? null : new Mutex(false, @"Local\ZendrhaxLink.Running");
        App.StartFiles = ShowToMuse.Files(args);
        // Desde el Explorador («Enseñar a Muse») con la app cerrada: arranca junto al reloj y abre solo el chat rápido.
        App.StartHidden = args.Contains("--tray") || App.StartFiles.Count > 0;
        Application.Start(_ =>
        {
            SynchronizationContext.SetSynchronizationContext(
                new DispatcherQueueSynchronizationContext(DispatcherQueue.GetForCurrentThread()));
            new App();
        });
        return 0;
    }
}
