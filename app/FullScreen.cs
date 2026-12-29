namespace MuseWindows;

/// <summary>
/// Si de verdad hay algo a pantalla completa. Windows lo dice (<c>SHQueryUserNotificationState</c>), pero también cuando
/// lo que cubre la pantalla es la capa transparente de otro programa (un cursor de adorno, un medidor de cuadros), y esas
/// se quedan puestas todo el día: la mascota no volvía a salir. Aquí se miran las ventanas.
/// </summary>
public static class FullScreen
{
    /// <summary>Una ventana a la vista, sin su título ni de quién es.</summary>
    /// <param name="Passive">No se puede pulsar o no coge el foco: una capa, no algo que el dueño esté usando.</param>
    /// <param name="Framed">Maximizada y con su marco: con la barra de tareas oculta también llena la pantalla.</param>
    /// <param name="Above">Siempre encima, como un aviso o un reloj: no cuenta como lo que hay en esa pantalla.</param>
    public readonly record struct Seen(Box Area, bool Passive, bool Framed, bool Above);

    /// <summary>La primera ventana de verdad de alguna pantalla la llena entera.</summary>
    /// <param name="windows">De la de más arriba a la de más abajo, sin el escritorio ni las de esta app.</param>
    public static bool Any(IEnumerable<Seen> windows, IReadOnlyCollection<Box> screens)
    {
        var free = screens.ToList();        // las pantallas en las que aún no se ha visto nada
        foreach (var window in windows.Where(window => !window.Passive))
        {
            if (!window.Framed && free.Any(screen => Covers(window.Area, screen)))
            {
                return true;
            }
            if (!window.Above)
            {
                free.RemoveAll(screen => Middle(window.Area, screen));
            }
        }
        return false;
    }

    private static bool Covers(Box window, Box screen) => window.Left <= screen.Left && window.Top <= screen.Top
        && window.Left + window.Width >= screen.Left + screen.Width && window.Top + window.Height >= screen.Top + screen.Height;

    private static bool Middle(Box window, Box screen)
    {
        int x = window.Left + window.Width / 2, y = window.Top + window.Height / 2;
        return x >= screen.Left && x < screen.Left + screen.Width && y >= screen.Top && y < screen.Top + screen.Height;
    }
}
