namespace MuseWindows;

/// <summary>Lo que la app dice de una llamada de voz. Los códigos son los de <c>voice_talk.py</c> del motor.</summary>
internal static class CallTexts
{
    public const string Phone = "\uE717", HangUp = "\uE778", Mic = "\uE720", MicOff = "\uEC54", Sound = "\uE767", SoundOff = "\uE74F";

    /// <summary>Cómo va la llamada. Con el micrófono silenciado se dice siempre: es lo que el dueño necesita saber.</summary>
    public static string State(string state, bool micOff, string name) => state switch
    {
        "connecting" => Loc.T("Llamando a {0}…", name),
        _ when micOff => Loc.T("Tu micrófono está silenciado"),
        "speaking" => Loc.T("{0} habla", name),
        "working" => Loc.T("{0} está trabajando…", name),
        _ => Loc.T("{0} te escucha", name),
    };

    /// <summary>Por qué acabó o no pudo empezar; vacío si se colgó sin más y no hay nada que contar.</summary>
    public static string Ended(string problem, string end) => problem switch
    {
        "" => end switch
        {
            "idle_timeout" => Loc.T("La llamada se colgó sola tras un minuto sin que nadie hablara."),
            "overall_timeout" => Loc.T("La llamada llegó a los 30 minutos y se colgó."),
            _ => "",
        },
        "unpaired" => Loc.T("Este PC no está vinculado con Muse."),
        "offline" => Loc.T("No se pudo conectar la llamada. Comprueba que Muse está conectado."),
        "microphone" => Loc.T("No se pudo usar el micrófono o los altavoces. En Windows, mira Configuración → Privacidad y seguridad → Micrófono y permite el acceso a las aplicaciones de escritorio."),
        "no_audio" => Loc.T("A esta instalación le falta el componente de sonido. Vuelve a instalar la app."),
        _ => Loc.T("La llamada se cortó por un fallo. Prueba otra vez."),
    };

    public static string TurnedOff => Loc.T("La llamada de voz está apagada. Enciéndela en Configuración.");
}
