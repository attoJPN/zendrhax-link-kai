using Microsoft.Win32;
using Windows.Data.Xml.Dom;
using Windows.UI.Notifications;

namespace MuseWindows;

/// <summary>
/// Las notificaciones de Windows de la app. Son las modernas: con «No molestar»
/// activado no saltan, pero quedan en el centro de notificaciones (los avisos
/// antiguos del icono de bandeja se pierden).
///
/// Una app sin empaquetar necesita darse a conocer a Windows con un nombre y un
/// icono; se apuntan en el registro del usuario y el desinstalador los quita.
/// </summary>
internal sealed class Toasts
{
    /// <summary>La identidad de la app para Windows. El instalador la borra al desinstalar.</summary>
    public const string AppId = "MuseWindows.App";

    private const string Key = @"Software\Classes\AppUserModelId\" + AppId;

    private readonly ToastNotifier _notifier;
    private readonly Action _clicked;

    private Toasts(ToastNotifier notifier, Action clicked)
    {
        _notifier = notifier;
        _clicked = clicked;
    }

    /// <summary>
    /// Las pone en marcha; <paramref name="clicked"/> se llama (en otro hilo) cuando el usuario
    /// pulsa una. Devuelve null si este Windows no las admite.
    /// </summary>
    public static Toasts? TryStart(Action clicked)
    {
        try
        {
            using (var key = Registry.CurrentUser.CreateSubKey(Key))
            {
                key.SetValue("DisplayName", Loc.T("Zendrhax Link Kai"));
                key.SetValue("IconUri", Paths.Icon);
            }
            return new Toasts(ToastNotificationManager.CreateToastNotifier(AppId), clicked);
        }
        catch (Exception error)
        {
            Paths.LogAppError(error);
            return null;
        }
    }

    /// <summary>El dueño tiene puesto «No molestar»: entonces tampoco habla la mascota.</summary>
    public static bool Quiet
    {
        get
        {
            try
            {
                return Windows.Foundation.Metadata.ApiInformation.IsPropertyPresent(
                        "Windows.UI.Notifications.ToastNotificationManagerForUser", "NotificationMode")
                    && ToastNotificationManager.GetDefault().NotificationMode != ToastNotificationMode.Unrestricted;
            }
            catch (Exception error) when (error is System.Runtime.InteropServices.COMException or UnauthorizedAccessException)
            {
                return false;       // no se sabe: como siempre
            }
        }
    }

    /// <summary>Un aviso saltaría ahora a la vista: Windows se los deja a esta app y no hay «No molestar».</summary>
    public bool Pops
    {
        get
        {
            try
            {
                return _notifier.Setting == NotificationSetting.Enabled && !Quiet;
            }
            catch (Exception)
            {
                return false;
            }
        }
    }

    /// <summary>
    /// Una notificación con título y texto. Devuelve false si Windows no la aceptó.
    /// <paramref name="clicked"/> sustituye, para este aviso, a lo que se hace al pulsarlo. Con <paramref name="silent"/> no
    /// salta: queda en el centro de notificaciones, por si el dueño no estaba delante.
    /// </summary>
    public bool Show(string title, string text, Action? clicked = null, bool silent = false)
    {
        try
        {
            var content = new XmlDocument();
            content.LoadXml("<toast><visual><binding template=\"ToastGeneric\"><text/><text/></binding></visual></toast>");
            var lines = content.GetElementsByTagName("text");
            lines[0].InnerText = title;
            lines[1].InnerText = text;
            var toast = new ToastNotification(content) { SuppressPopup = silent };
            toast.Activated += (_, _) => (clicked ?? _clicked)();
            _notifier.Show(toast);
            return true;
        }
        catch (Exception error)
        {
            Paths.LogAppError(error);
            return false;
        }
    }
}
