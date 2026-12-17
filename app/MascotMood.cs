namespace MuseWindows;

/// <summary>
/// Qué animación le toca a la mascota según lo que hace Muse. Los nombres de las animaciones y los códigos de lo que
/// hace son los de Meta (``agent.status`` del chat), y no todos los Muse tienen todas.
/// </summary>
internal sealed class MascotMood
{
    public const string Resting = "online";
    public const string Idle = "idle", Working = "working", Waking = "waking", Party = "milestone_level_up";

    /// <summary>Lo que tiene que haber durado un trabajo para celebrarlo al acabar.</summary>
    public static readonly TimeSpan LongWork = TimeSpan.FromSeconds(30);

    private DateTimeOffset? _busySince;
    private string _code = Resting;
    private bool _woke;

    /// <summary>La que se ve una sola vez antes de seguir con la de siempre; vacío si no hay.</summary>
    public string Once { get; private set; } = "";

    /// <summary>Muse trabaja: ni en reposo, ni esperando al dueño, ni sin saldo.</summary>
    public static bool Busy(string code) => code is not (Resting or Idle or "" or "needs_approval" or "out_of_credits");

    public void Now(string code, DateTimeOffset when)
    {
        if (Busy(code))
        {
            _busySince ??= when;
            Once = "";
        }
        else
        {
            if (code == Resting && _busySince is { } since && when - since >= LongWork)
            {
                Once = Party;
            }
            _busySince = code == "needs_approval" ? _busySince : null;      // a medias: sigue cuando el dueño conteste
        }
        _code = code;
    }

    /// <summary>Acaba de salir al escritorio: se despierta, una vez por arranque.</summary>
    public void WakeUp()
    {
        if (!_woke && !Busy(_code))
        {
            (_woke, Once) = (true, Waking);
        }
    }

    public void Finished() => Once = "";

    /// <summary>La animación de ahora, de las que tiene ese Muse. Vacío si no tiene ninguna que valga.</summary>
    public string Pick(Func<string, bool> has)
    {
        if (Once.Length > 0)
        {
            if (has(Once))
            {
                return Once;
            }
            Once = "";
        }
        string[] wished = Busy(_code) ? [_code, Working, Idle] : [Idle];
        return wished.FirstOrDefault(has) ?? "";
    }
}
