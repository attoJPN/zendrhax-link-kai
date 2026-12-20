namespace MuseWindows;

/// <summary>Lo que la app dice de una llamada de voz. Los códigos son los de <c>voice_talk.py</c> del motor.</summary>
internal static class CallTexts
{
    public const string Phone = "\uE717", HangUp = "\uE778", Mic = "\uE720", MicOff = "\uEC54", Sound = "\uE767", SoundOff = "\uE74F";

    /// <summary>El modo «Solo actuar»: la llamada callada, en la que Muse escucha y hace, y su voz no suena.</summary>
    public const string Act = "\uE945";

    /// <summary>Cómo va la llamada. Con el micrófono silenciado se dice siempre: es lo que el dueño necesita saber.</summary>
    /// <param name="quiet">Es «Solo actuar»: a Muse no se le oye, así que o escucha o trabaja.</param>
    /// <param name="micOff">El micrófono está silenciado y el motor lo ha confirmado.</param>
    /// <param name="micChange">"muting" u "opening" mientras el motor no confirma; "failed" si no confirmó;
    /// "unknown" si salió un «ábrelo» y no se sabe qué hizo el motor.</param>
    public static string State(string state, bool micOff, string name, bool quiet = false, string micChange = "") => state switch
    {
        // Pudo abrirse y el motor no lo ha dicho: ni «silenciado» ni «abierto». Se dice que no se sabe.
        _ when micChange == "unknown" => Loc.T("No se sabe si tu micrófono está abierto: puede estarlo. Silencíalo otra vez o cuelga."),
        // Sin confirmación no se dice «silenciado»: se dice que no se pudo, y cómo está de verdad.
        _ when micChange == "failed" => micOff ? Loc.T("No se pudo abrir tu micrófono: sigue silenciado. Prueba otra vez.")
            : Loc.T("No se pudo silenciar tu micrófono: sigue abierto. Prueba otra vez o cuelga."),
        _ when micChange == "muting" => Loc.T("Silenciando tu micrófono…"),
        _ when micChange == "opening" => Loc.T("Abriendo tu micrófono…"),
        "connecting" => quiet ? Loc.T("Abriendo «Solo actuar»…") : Loc.T("Llamando a {0}…", name),
        _ when micOff => Loc.T("Tu micrófono está silenciado"),
        "speaking" when !quiet => Loc.T("{0} habla", name),
        "working" => Loc.T("{0} está trabajando…", name),
        _ => quiet ? Loc.T("Solo actuar: {0} te escucha", name) : Loc.T("{0} te escucha", name),
    };

    /// <summary>Por qué acabó o no pudo empezar; vacío si se colgó sin más y no hay nada que contar.</summary>
    public static string Ended(string problem, string end, bool quiet = false) => problem switch
    {
        "" => end switch
        {
            "idle_timeout" => quiet ? Loc.T("«Solo actuar» se cerró solo tras 10 minutos sin que nadie hablara.")
                : Loc.T("La llamada se colgó sola tras un minuto sin que nadie hablara."),
            "overall_timeout" => quiet ? Loc.T("«Solo actuar» llegó a los 30 minutos y se cerró.")
                : Loc.T("La llamada llegó a los 30 minutos y se colgó."),
            "paused" => quiet ? Loc.T("«Solo actuar» se cerró al pausar a Muse.") : Loc.T("La llamada se colgó al pausar a Muse."),
            _ => "",
        },
        "unpaired" => Loc.T("Este PC no está vinculado con Muse."),
        "paused" => quiet ? Loc.T("Muse está en pausa. Reanúdalo para usar «Solo actuar».") : Loc.T("Muse está en pausa. Reanúdalo para llamar."),
        "offline" => Loc.T("No se pudo conectar la llamada. Comprueba que Muse está conectado."),
        "microphone" => Loc.T("No se pudo usar el micrófono o los altavoces. En Windows, mira Configuración → Privacidad y seguridad → Micrófono y permite el acceso a las aplicaciones de escritorio."),
        "no_audio" => Loc.T("A esta instalación le falta el componente de sonido. Vuelve a instalar la app."),
        _ => Loc.T("La llamada se cortó por un fallo. Prueba otra vez."),
    };

    public static string TurnedOff => Loc.T("La llamada de voz está apagada. Enciéndela en Configuración.");

    public static string ActOff => Loc.T("El modo «Solo actuar» está apagado. Enciéndelo en Configuración.");
}
