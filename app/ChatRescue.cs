namespace MuseWindows;

/// <summary>
/// Cuántas veces se vuelve a abrir solo el navegador del chat cuando se cae. Otros programas se meten dentro de él (los que
/// pintan los FPS encima de los juegos, por ejemplo) y a veces lo tumban al arrancar: casi siempre basta con abrirlo otra vez.
/// </summary>
public sealed class ChatRescue
{
    public const int Tries = 3;
    public static readonly TimeSpan Within = TimeSpan.FromMinutes(2);

    private readonly Queue<DateTimeOffset> _falls = new();

    /// <summary>Se ha caído: si se vuelve a abrir solo. Falso si ya van demasiadas seguidas.</summary>
    public bool Again(DateTimeOffset now)
    {
        while (_falls.TryPeek(out var first) && now - first > Within)
        {
            _falls.Dequeue();
        }
        _falls.Enqueue(now);
        return _falls.Count <= Tries;
    }

    /// <summary>Lo pide el dueño: se empieza a contar de cero.</summary>
    public void Forget() => _falls.Clear();
}
