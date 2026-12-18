using System.Text;
using Microsoft.UI.Xaml;

namespace MuseWindows;

/// <summary>Una comprobación tal como la da el motor (o la app): qué se miró, cómo está y por qué.</summary>
public sealed record DiagnosisCheck(string Id, string State, string Code, IReadOnlyDictionary<string, double>? Args = null)
{
    public double Arg(string name) => Args is not null && Args.TryGetValue(name, out var value) ? value : 0;

    public bool Is(string name) => Arg(name) != 0;
}

/// <summary>Versiones y contadores para el informe. Nada que diga de quién es el PC.</summary>
public sealed record DiagnosisAbout(
    string Engine, string Python, string Windows, string Arch, int Warnings, int Errors, int Sessions,
    IReadOnlyDictionary<string, int> Kinds);

/// <summary>Lo que contesta el motor. Busy: ya había una pasada en marcha. Failed: no pudo terminarla.</summary>
public sealed record DiagnosisResult(bool Busy, bool Failed, IReadOnlyList<DiagnosisCheck> Checks, DiagnosisAbout? About);

/// <summary>Una comprobación contada al dueño: qué pasa, cómo se arregla y el botón que lo arregla.</summary>
public sealed class DiagnosisItem
{
    public string Id { get; init; } = "";
    public string State { get; init; } = Diagnosis.Info;
    public string Code { get; init; } = "";
    public string Title { get; init; } = "";
    public string Text { get; init; } = "";
    public string Fix { get; init; } = "";

    /// <summary>"setup", "permissions", "settings", "resume", "return_bt", "restart", "time" o vacío.</summary>
    public string Action { get; init; } = "";
    public string ActionLabel { get; init; } = "";

    public Visibility FixVisibility => Fix.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
    public Visibility ActionVisibility => Action.Length > 0 ? Visibility.Visible : Visibility.Collapsed;

    public string Glyph => State switch
    {
        Diagnosis.Ok => "",
        Diagnosis.Warn => "",
        Diagnosis.Fail => "",
        _ => "",
    };

    /// <summary>Para lectores de pantalla: el estado dicho con palabras.</summary>
    public string StateText => Diagnosis.StateName(State);
}

/// <summary>
/// La página «Diagnóstico» sin pantalla: convierte cada comprobación en un texto
/// para el dueño y arma el informe que se copia para pedir ayuda. El informe se
/// hace solo con identificadores, códigos, números y versiones: no puede llevar
/// nombres, rutas ni credenciales porque nada de eso llega hasta aquí.
/// </summary>
public static class Diagnosis
{
    public const string Ok = "ok", Warn = "warn", Fail = "fail", Info = "info";

    public static string StateName(string state) => state switch
    {
        Ok => Loc.T("Bien"),
        Warn => Loc.T("Aviso"),
        Fail => Loc.T("Falla"),
        _ => Loc.T("Nota"),
    };

    public static string Title(string id) => id switch
    {
        "engine" => Loc.T("Motor de la app"),
        "token" => Loc.T("Token de Muse"),
        "credentials" => Loc.T("Cifrado de las claves"),
        "paired" => Loc.T("Vinculación con Muse"),
        "internet" => Loc.T("Internet y servidor de Muse"),
        "link" => Loc.T("Conexión con Muse"),
        "pause" => Loc.T("Pausa"),
        "permissions" => Loc.T("Permisos"),
        "data" => Loc.T("Carpeta de datos"),
        "bluetooth" => Loc.T("Bluetooth"),
        "sharing" => Loc.T("Bluetooth en la red local"),
        "linux_copy" => Loc.T("Copia de las claves en el Linux"),
        "virtual" => Loc.T("Virtualización de Windows"),
        "tools" => Loc.T("Herramientas para vincular"),
        "webview" => Loc.T("Navegador del chat"),
        "update" => Loc.T("Versión de la app"),
        _ => id,
    };

    private static string ActionLabel(string action) => action switch
    {
        "setup" => Loc.T("Abrir Conexión"),
        "permissions" => Loc.T("Abrir Permisos"),
        "settings" => Loc.T("Abrir Configuración"),
        "resume" => Loc.T("Reanudar"),
        "return_bt" => Loc.T("Devolver el Bluetooth"),
        "unshare_bt" => Loc.T("Dejar de compartirlo"),
        "restart" => Loc.T("Reiniciar el motor"),
        "time" => Loc.T("Abrir fecha y hora"),
        _ => "",
    };

    /// <summary>Qué le pasa a esa pieza, cómo se arregla y con qué botón.</summary>
    public static DiagnosisItem Describe(DiagnosisCheck check, string detail = "")
    {
        // Los números y las piezas que faltan, fuera de las llamadas a Loc.T: dentro solo va el texto a traducir.
        int minutes = (int)check.Arg("minutes"), allowed = (int)check.Arg("allowed"),
            asking = (int)check.Arg("asking"), denied = (int)check.Arg("denied");
        var linux = Loc.T("el Linux de vinculación");
        var missing = string.Join(", ", new[]
        {
            check.Is("wsl") ? "WSL" : "", check.Is("linux") ? linux : "", check.Is("usbipd") ? "usbipd" : "",
        }.Where(name => name.Length > 0));
        var (text, fix, action) = (check.Id, check.Code) switch
        {
            ("engine", "running") => (Loc.T("Está en marcha."), "", ""),
            ("engine", "engine_missing") => (
                Loc.T("No se encuentra el motor de la app."),
                Loc.T("Vuelve a instalar Zendrhax Link; instalar encima no borra tus datos."), ""),
            ("engine", "engine_stopped") => (
                Loc.T("El motor se detuvo y la app lo está reiniciando."),
                Loc.T("Espera unos segundos y vuelve a comprobar. Si sigue igual, reinícialo."), "restart"),
            ("engine", "engine_other_copy") => (
                Loc.T("El motor no arranca: hay otra copia suya abierta en este PC."),
                Loc.T("Cierra Zendrhax Link del todo (icono junto al reloj, «Salir») y ábrelo otra vez. Si sigue igual, reinicia el PC."), ""),
            ("engine", "engine_blocked") => (
                Loc.T("Windows no dejó arrancar el motor (código {0}).", detail),
                Loc.T("Suele ser el antivirus: mira si ha bloqueado o puesto en cuarentena el python.exe de Zendrhax Link y permítelo. Después instala Zendrhax Link encima; no borra tus datos."), ""),
            ("engine", "engine_no_start") => (
                Loc.T("El motor se cierra antes de arrancar (código {0}).", detail),
                Loc.T("Instala Zendrhax Link encima; no borra tus datos. Si sigue igual, mira si el antivirus bloquea el python.exe de Zendrhax Link."), ""),
            ("engine", "engine_crash") => (
                Loc.T("El motor falla al arrancar ({0}).", detail),
                Loc.T("Copia este informe y mándaselo al autor. El detalle está en el archivo engine.log de la carpeta de datos de la app."), ""),
            ("engine", "engine_unknown") => (
                Loc.T("El motor se detuvo (código {0}).", detail),
                Loc.T("Copia este informe y mándaselo al autor. El detalle está en el archivo engine.log de la carpeta de datos de la app."), ""),
            ("engine", "engine_starting") => (
                Loc.T("El motor está arrancando."), Loc.T("Espera unos segundos y vuelve a comprobar."), ""),
            ("engine", "engine_silent") => (
                Loc.T("El motor no respondió a tiempo."), Loc.T("Reinícialo y vuelve a comprobar."), "restart"),
            ("engine", "engine_failed") => (
                Loc.T("El motor no pudo terminar la comprobación."), Loc.T("Reinícialo y vuelve a comprobar."), "restart"),

            ("token", "saved") => (Loc.T("Hay un token guardado."), "", ""),
            ("token", "missing") => (
                Loc.T("No hay ningún token guardado."), Loc.T("Créalo en Muse y pégalo en Conexión."), "setup"),
            ("token", "not_a_token") => (
                Loc.T("Lo que hay guardado no tiene el formato de un token de Muse."),
                Loc.T("Crea uno nuevo en Muse y pégalo en Conexión."), "setup"),

            ("credentials", "encrypted") => (Loc.T("Las claves se guardan cifradas con Windows."), "", ""),
            ("credentials", "plain") => (
                Loc.T("Hay claves guardadas sin cifrar: Windows no pudo cifrarlas."), Loc.T("La app lo sigue intentando sola. Si dentro de un rato sigue igual, reinicia el PC."), ""),
            ("credentials", "unreadable") => (
                Loc.T("Windows no deja leer ahora mismo un archivo de claves, así que no se sabe si está cifrado."),
                Loc.T("Suele ser el antivirus o una copia de seguridad que lo tiene cogido. La app lo sigue intentando sola: vuelve a comprobarlo en un momento."), ""),
            ("credentials", "waiting") => (
                Loc.T("Windows no dejó guardar cifradas las claves renovadas de la vinculación, así que de momento solo están en la memoria."),
                Loc.T("La app lo reintenta sola. Si se cierra antes de conseguirlo, puede que haya que vincular este PC otra vez."), ""),

            ("paired", "paired") => (Loc.T("Este PC está vinculado con tu Muse."), "", ""),
            ("paired", "not_paired") => (
                Loc.T("Este PC todavía no está vinculado con tu Muse."),
                Loc.T("Vincúlalo en Conexión; se hace una sola vez."), "setup"),
            ("paired", "pairing_broken") => (
                Loc.T("La vinculación guardada está dañada o es de otro token."),
                Loc.T("Vuelve a vincular en Conexión."), "setup"),

            ("internet", "reachable") => (
                check.Is("proxy") ? Loc.T("Se llega al servidor de Muse, a través del proxy del sistema.")
                    : Loc.T("Se llega al servidor de Muse."), "", ""),
            ("internet", "no_internet") => (
                Loc.T("Windows dice que este PC no tiene Internet."),
                Loc.T("Revisa el Wi-Fi o el cable y vuelve a comprobar."), ""),
            ("internet", "dns") => (
                Loc.T("Hay Internet, pero no se encuentra el servidor de Muse."),
                Loc.T("Falla la resolución de nombres (DNS). Prueba con otra red; algunas redes de empresa o de escuela lo bloquean."), ""),
            ("internet", "blocked") => (
                Loc.T("Hay Internet, pero algo corta la conexión con el servidor de Muse."),
                Loc.T("Suele ser un cortafuegos, un antivirus, una VPN o un proxy. Desactiva la VPN o prueba con otra red."), ""),
            ("internet", "cert" or "tls") => (
                Loc.T("La conexión segura con el servidor de Muse falla."),
                Loc.T("Comprueba la fecha y la hora del PC. Si están bien, un antivirus o un proxy está inspeccionando la conexión: excluye esta app."), "time"),
            ("internet", "clock") => (
                Loc.T("El reloj del PC está desajustado unos {0} minutos.", minutes),
                Loc.T("Activa la hora automática en Windows; con el reloj mal, Muse rechaza la conexión."), "time"),

            ("link", "connected") => (Loc.T("Conectado: Muse puede usar este PC."), "", ""),
            ("link", "not_ready") => (Loc.T("Faltan los pasos de arriba; después se conecta solo."), "", ""),
            ("link", "removed") => (
                Loc.T("Tu Muse ya no reconoce este PC: se quitó de su lista de dispositivos."),
                Loc.T("Vuelve a vincularlo en Conexión."), "setup"),
            ("link", "rejected") => (
                Loc.T("Muse rechaza las credenciales de este PC."),
                Loc.T("El token caducó o se revocó. Crea uno nuevo en Muse, pégalo en Conexión y vuelve a vincular."), "setup"),
            ("link", "forbidden") => (
                Loc.T("Muse reconoce este PC, pero ahora no le deja conectarse."),
                Loc.T("Mira en Muse que el dispositivo siga activo en tu cuenta y espera unos minutos: la app reintenta sola."), ""),
            ("link", "no_network") => (
                Loc.T("No se puede conectar porque no se llega al servidor de Muse."),
                Loc.T("Arregla primero lo que indica «Internet y servidor de Muse»."), ""),
            ("link", "connecting") => (
                Loc.T("Conectando con Muse…"), Loc.T("Suele tardar menos de un minuto. Vuelve a comprobar."), ""),
            ("link", "retrying") => (
                Loc.T("La conexión se cortó y la app la está reintentando."),
                Loc.T("Si no vuelve en unos minutos, reinicia el motor."), "restart"),

            ("pause", "running") => (Loc.T("No está en pausa."), "", ""),
            ("pause", "paused") => (
                Loc.T("La app está en pausa: Muse no puede hacer nada en este PC."),
                Loc.T("Reanúdala cuando quieras que vuelva a trabajar."), "resume"),

            ("permissions", "set") => (
                Loc.T("De lo que Muse puede hacer: {0} sin preguntar, {1} preguntándote y {2} sin permitir.",
                    allowed, asking, denied), "", ""),
            ("permissions", "all_denied") => (
                Loc.T("Todo está en «Bloquear»: Muse se conecta, pero no puede hacer nada."),
                Loc.T("Elige en Permisos qué le dejas hacer."), "permissions"),

            ("data", "writable") => (Loc.T("La app puede guardar sus datos."), "", ""),
            ("data", "not_writable") => (
                Loc.T("La app no puede escribir en su carpeta de datos."),
                Loc.T("Suele ser un antivirus o la protección de carpetas de Windows. Permite Zendrhax Link y reinicia la app."), ""),

            ("bluetooth", "working") => (Loc.T("Funciona."), "", ""),
            ("bluetooth", "unknown") => (Loc.T("No se pudo comprobar."), "", ""),
            ("bluetooth", "busy") => (Loc.T("La vinculación está en marcha; se comprueba al terminar."), "", ""),
            ("bluetooth", "lent") => (
                Loc.T("El Bluetooth sigue prestado al Linux de vinculación: Windows no lo tiene."),
                Loc.T("Devuélvelo a Windows."), "return_bt"),
            ("bluetooth", "broken") => (
                Loc.T("Windows tiene el adaptador Bluetooth, pero no arranca."),
                Loc.T("Reinicia el PC. Si sigue igual, desactívalo y vuelve a activarlo en el Administrador de dispositivos."), ""),
            ("bluetooth", "unsure") => (
                Loc.T("No se sabe si el Bluetooth volvió a Windows tras la última vinculación."),
                Loc.T("Devuélvelo desde aquí o reinicia el PC."), "return_bt"),
            ("bluetooth", "none") => check.State == Fail
                ? (Loc.T("Este PC no tiene Bluetooth."),
                   Loc.T("Para vincular hace falta un adaptador Bluetooth; uno USB sirve."), "")
                : (Loc.T("Ahora mismo no hay Bluetooth, pero este PC ya está vinculado y no lo necesita."), "", ""),

            ("sharing", "private") => (Loc.T("No está compartido con otros equipos."), "", ""),
            ("sharing", "shared") => (
                Loc.T("El adaptador Bluetooth sigue compartido: el programa usbipd lo ofrece a los equipos de tu red local. Solo hace falta mientras se vincula."),
                Loc.T("Deja de compartirlo; Windows te pedirá permiso de administrador. Si lo compartes a propósito para otra cosa, déjalo así."), "unshare_bt"),

            ("linux_copy", "left") => (
                Loc.T("No se pudo confirmar que se borró la copia de las claves que la vinculación dejó en su Linux."),
                Loc.T("La app lo sigue intentando sola. Si no quieres esperar, quita ese Linux en Conexión: la vinculación se conserva."), "setup"),

            ("virtual", "ready") => (Loc.T("Activada: el Linux integrado de Windows puede arrancar."), "", ""),
            ("virtual", "feature_off") => (Loc.T("A Windows le falta activar «Plataforma de máquina virtual», que su Linux integrado necesita."), Loc.T("El asistente de Conexión la activa por ti; después hay que reiniciar el PC."), "setup"),
            ("virtual", "firmware_off") => (Loc.T("La virtualización está apagada en la BIOS/UEFI de este PC. Sin ella no se puede vincular."), Loc.T("Reinicia, entra en la configuración de la BIOS/UEFI y actívala (suele llamarse Intel VT-x, AMD-V o SVM)."), ""),
            ("virtual", "not_running") => (Loc.T("Windows tiene la virtualización activada, pero no la ha puesto en marcha."), Loc.T("Reinicia el PC. Si sigue igual, puede que el hipervisor de Windows esté desactivado: el asistente de Conexión dice cómo volver a activarlo en «Detalles técnicos»."), "setup"),
            ("virtual", "unavailable") => (Loc.T("Este Windows no puede arrancar máquinas virtuales, y la vinculación las necesita."), Loc.T("Si este Windows es a su vez una máquina virtual, activa en ella la virtualización anidada."), ""),

            ("tools", "ready") => (Loc.T("WSL, el Linux de vinculación y usbipd están listos."), "", ""),
            ("tools", "not_needed") => (Loc.T("Solo hacen falta para vincular, y este PC ya está vinculado."), "", ""),
            ("tools", "missing") => (
                Loc.T("Falta por instalar: {0}.", missing),
                Loc.T("El asistente de Conexión lo instala por ti."), "setup"),

            ("webview", "installed") => (Loc.T("WebView2 {0}.", detail), "", ""),
            ("webview", "missing") => (
                Loc.T("Falta WebView2, el componente de Microsoft que muestra el chat dentro de la app."),
                Loc.T("Instala «WebView2 Runtime» desde la web de Microsoft y reinicia la app. Lo demás funciona sin él."), ""),

            ("update", "current") => (Loc.T("Tienes la {0}.", detail), "", ""),
            ("update", "available") => (
                Loc.T("Hay una versión más nueva que la {0}.", detail),
                Loc.T("Actualiza en Configuración › Actualizaciones."), "settings"),

            _ => (Loc.T("Resultado que esta versión de la app no conoce."), "", ""),
        };
        return new DiagnosisItem
        {
            Id = check.Id, State = check.State, Code = check.Code, Title = Title(check.Id),
            Text = text, Fix = fix, Action = action, ActionLabel = ActionLabel(action),
        };
    }

    /// <summary>Una frase con el resultado: cuántas cosas hay que arreglar.</summary>
    public static string Summary(IReadOnlyCollection<DiagnosisItem> items)
    {
        var failing = items.Count(item => item.State == Fail);
        var warnings = items.Count(item => item.State == Warn);
        if (failing == 1) return Loc.T("Hay 1 cosa que arreglar. Empieza por la primera en rojo.");
        if (failing > 1) return Loc.T("Hay {0} cosas que arreglar. Empieza por la primera en rojo.", failing);
        if (warnings == 1) return Loc.T("Funciona, con 1 aviso.");
        if (warnings > 1) return Loc.T("Funciona, con {0} avisos.", warnings);
        return Loc.T("Todo en orden.");
    }

    public static string Worst(IReadOnlyCollection<DiagnosisItem> items) =>
        items.Any(item => item.State == Fail) ? Fail : items.Any(item => item.State == Warn) ? Warn : Ok;

    /// <summary>Solo deja pasar lo que puede ser una versión o un nombre de tipo: letras, cifras, punto, guion.</summary>
    internal static string Plain(string? value, int limit = 40)
    {
        var kept = new StringBuilder();
        foreach (var c in value ?? "")
        {
            if (kept.Length >= limit) break;
            if (char.IsAsciiLetterOrDigit(c) || c is '.' or '-' or '_' or ' ') kept.Append(c);
        }
        return kept.ToString().Trim();
    }

    /// <summary>El informe para pedir ayuda: se copia tal cual. Sin nombres, rutas, tokens ni conversaciones.</summary>
    public static string Report(IEnumerable<DiagnosisItem> items, DiagnosisAbout? about, string appVersion,
        string language, string webview, DateTimeOffset when)
    {
        var report = new StringBuilder();
        report.Append("Zendrhax Link ").Append(Plain(appVersion)).Append(" · ").Append(Loc.T("informe de diagnóstico"))
            .Append(" · ").AppendLine(when.ToString("yyyy-MM-dd HH:mm"));
        var line = new List<string> { Loc.T("idioma") + " " + Plain(language, 8) };
        if (about is not null)
        {
            line.Insert(0, "Windows " + Plain(about.Windows) + " (" + Plain(about.Arch, 12) + ")");
            line.Add(Loc.T("motor") + " " + Plain(about.Engine));
            line.Add("Python " + Plain(about.Python));
        }
        line.Add("WebView2 " + (webview.Length > 0 ? Plain(webview) : "-"));
        report.AppendLine(string.Join(" · ", line)).AppendLine();
        foreach (var item in items)
        {
            report.Append('[').Append(StateName(item.State).ToUpperInvariant()).Append("] ").Append(item.Title)
                .Append(": ").Append(item.Text).Append(" (").Append(item.Id).Append('/').Append(item.Code).AppendLine(")");
        }
        report.AppendLine();
        if (about is not null)
        {
            report.Append(Loc.T("Desde que arrancó el motor: {0} conexiones, {1} avisos y {2} errores en su registro.",
                about.Sessions, about.Warnings, about.Errors));
            // Solo nombres de tipo de error (TimeoutError…): lo que no sea un identificador se queda fuera entero.
            var kinds = about.Kinds
                .Where(kind => kind.Key.Length is > 0 and <= 40 && kind.Key.All(c => char.IsAsciiLetterOrDigit(c) || c == '_'))
                .Select(kind => kind.Key + " ×" + kind.Value).ToList();
            if (kinds.Count > 0) report.Append(" (").Append(string.Join(", ", kinds)).Append(')');
            report.AppendLine();
        }
        report.Append(Loc.T("Este informe no lleva nombres, rutas, tokens ni conversaciones."));
        return report.ToString();
    }
}
