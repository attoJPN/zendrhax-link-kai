namespace MuseWindows;

/// <summary>
/// Un comando de Muse que pasó de los 90 segundos y sigue solo en segundo plano, tal como lo cuenta el motor
/// (<c>long_commands.for_owner</c>). El reloj lo lleva la app: el motor solo escribe cuando algo cambia.
/// </summary>
public sealed record BackgroundJob
{
    public const string Running = "running", Finished = "finished", StoppedByMuse = "stopped_by_you", StoppedByOwner = "stopped_by_owner";

    public string Id { get; init; } = "";
    public string Kind { get; init; } = "";
    public string State { get; init; } = "";
    public string Command { get; init; } = "";
    public string Folder { get; init; } = "";
    /// <summary>Lo último que escribió; en los terminados, el final.</summary>
    public string Last { get; init; } = "";
    /// <summary>El dueño ya pidió pararlo y aún no ha terminado de cerrarse.</summary>
    public bool Stopping { get; init; }
    public bool TimedOut { get; init; }
    /// <summary>Con qué código acabó; null si sigue en marcha o si no llegó a hacerse.</summary>
    public int? ExitCode { get; init; }
    /// <summary>Cuánto llevaba, o cuánto tardó, cuando el motor lo contó.</summary>
    public TimeSpan Took { get; init; }
    public TimeSpan EndedAgo { get; init; }
    public DateTimeOffset Told { get; init; }

    public bool IsRunning => State == Running;
    public bool AsAdministrator => Kind == "system.admin";
    /// <summary>Acabó, pero no como se esperaba: hay que mirarlo.</summary>
    public bool WentWrong => State == Finished && (TimedOut || ExitCode is not 0);

    /// <summary>El comando en una línea, para el listado. Entero sale al desplegarlo.</summary>
    public string Title => string.Join(' ', Command.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));

    /// <summary>La línea de debajo: cómo va o cómo acabó.</summary>
    public string Line(DateTimeOffset now)
    {
        var since = now > Told ? now - Told : TimeSpan.Zero;
        if (IsRunning)
        {
            var going = Stopping ? Loc.T("Parándose…") : Loc.T("Lleva {0}", Span(Took + since));
            return AsAdministrator ? going + " · " + Loc.T("como administrador") : going;
        }
        var how = State switch
        {
            StoppedByOwner => Loc.T("Lo paraste tú a los {0}", Span(Took)),
            StoppedByMuse => Loc.T("Lo paró Muse a los {0}", Span(Took)),
            _ when TimedOut => Loc.T("Se cortó al llegar a su límite, a los {0}", Span(Took)),
            _ when ExitCode is null => Loc.T("No se pudo hacer"),
            _ when ExitCode == 0 => Loc.T("Terminó bien en {0}", Span(Took)),
            _ => Loc.T("Terminó con un fallo (código {0}) en {1}", ExitCode, Span(Took)),
        };
        return how + " · " + Loc.T("hace {0}", Span(EndedAgo + since));
    }

    /// <summary>«45 s», «2 min 13 s», «1 h 5 min».</summary>
    public static string Span(TimeSpan span)
    {
        var seconds = (long)Math.Max(0, span.TotalSeconds);
        return seconds < 60 ? Loc.T("{0} s", seconds)
            : seconds < 3600 ? Loc.T("{0} min {1} s", seconds / 60, seconds % 60)
            : Loc.T("{0} h {1} min", seconds / 3600, seconds % 3600 / 60);
    }
}
