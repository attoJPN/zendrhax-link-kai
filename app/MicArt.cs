namespace MuseWindows;

/// <summary>Qué pasa con el micrófono de este PC en una llamada o en «Solo actuar».</summary>
public enum MicSign
{
    /// <summary>No hay llamada: el micrófono no va a ninguna parte.</summary>
    None,

    /// <summary>Se está abriendo.</summary>
    Opening,

    /// <summary>Muse escucha (o habla): el micrófono va hacia Muse.</summary>
    Listening,

    /// <summary>Muse trabaja, y sigue oyendo.</summary>
    Working,

    /// <summary>El dueño lo silenció: a Muse le llega silencio.</summary>
    Muted,

    /// <summary>No pudo empezar, o se cortó por un fallo: el micrófono NO está abierto. Solo sale un rato, en la pastilla.</summary>
    Failed,
}

/// <summary>
/// La señal de que el micrófono está abierto: una insignia suelta pegada a la mascota por fuera (nada se pinta encima
/// de ella: ni la figura ni sus animaciones se tapan) y, si la mascota no está a la vista, una pastilla junto al reloj. Solo dibuja, punto a punto (ARGB con el color ya multiplicado por su opacidad);
/// no sabe nada de ventanas.
/// </summary>
public static class MicArt
{
    private const int White = 0xFFFFFF;

    /// <summary>Lo que toca enseñar, según cómo va la llamada (<c>EngineClient.CallState</c>) y si el dueño silenció su micrófono.</summary>
    public static MicSign Of(string callState, bool micOff) => callState switch
    {
        "" => MicSign.None,
        _ when micOff => MicSign.Muted,
        "connecting" => MicSign.Opening,
        "working" => MicSign.Working,
        _ => MicSign.Listening,
    };

    /// <summary>Verde: te escucha. Azul: trabaja. Rojo: silenciado. Ámbar: falló. Gris: abriendo.</summary>
    public static int Color(MicSign sign) => sign switch
    {
        MicSign.Listening => 0x10A050,
        MicSign.Working => 0x0F6CBD,
        MicSign.Muted => 0xC42B1C,
        MicSign.Failed => 0xB86A00,
        _ => 0x6E6E6E,
    };

    /// <summary>Lo que mide la insignia suelta junto a una mascota de ese lado.</summary>
    public static int DotSize(int side) => (int)Math.Clamp(side * 0.2, 22, 44);

    /// <summary>La insignia suelta: un círculo del color de la señal, con su borde blanco y su dibujo.</summary>
    public static Sprite Dot(int size, MicSign sign)
    {
        var pixels = new int[size * size];
        Disc(pixels, size, size, size / 2.0, size / 2.0, size / 2.0 / 1.18 - 0.5, sign, rim: true);
        return new Sprite(size, size, pixels);
    }

    /// <summary>Dónde va la insignia: FUERA de la mascota, para no taparle nada, pegada a su esquina de abajo a la
    /// derecha; a la izquierda si ahí no cabe en su pantalla.</summary>
    public static (int Left, int Top) Beside(Box mascot, int size, Box[] screens)
    {
        int x = mascot.Left + mascot.Width / 2, y = mascot.Top + mascot.Height / 2;
        var screen = screens.FirstOrDefault(one => x >= one.Left && x < one.Right && y >= one.Top && y < one.Bottom,
            screens.Length > 0 ? screens[0] : mascot);
        var left = mascot.Right + 2;
        if (left + size > screen.Right)
        {
            left = mascot.Left - size - 2;
        }
        return (left, mascot.Bottom - size);
    }

    /// <summary>Lo que mide la pastilla con ese texto.</summary>
    public static (int Width, int Height) PillSize(int textWide, double scale) =>
        ((int)Math.Ceiling((8 + 22 + 8 + 8 + 18 + 8) * scale) + textWide, (int)Math.Ceiling(34 * scale));

    /// <summary>La pastilla de junto al reloj: la insignia, el texto y una equis para cerrar.</summary>
    /// <param name="text">Como lo da <c>Overlay.Text</c>: lo claro que es cada punto dice cuánto lo cubre la letra.</param>
    public static Sprite Pill((int Width, int Height, int[] Pixels) text, double scale, MicSign sign, bool dark)
    {
        var (width, height) = PillSize(text.Width, scale);
        var pixels = new int[width * height];
        int fill = dark ? 0x242A32 : 0xFFFFFF, edge = Color(sign), ink = dark ? 0xF4F7FA : 0x1A1F24;
        double half = height / 2.0 - 1;
        for (var y = 0; y < height; y++)
        {
            for (var x = 0; x < width; x++)
            {
                // Un rectángulo con las puntas redondas: lo lejos que queda del tramo que va de una punta a la otra.
                var along = Math.Clamp(x + 0.5, half + 1, width - half - 1);
                var far = Math.Sqrt(Math.Pow(x + 0.5 - along, 2) + Math.Pow(y + 0.5 - height / 2.0, 2));
                Cover(ref pixels[y * width + x], edge, Math.Clamp(half - far + 0.5, 0, 1));
                Cover(ref pixels[y * width + x], fill, Math.Clamp(half - 1.5 * scale - far + 0.5, 0, 1));
            }
        }
        Disc(pixels, width, height, (8 + 11) * scale, height / 2.0, 11 * scale, sign, rim: false);
        int left = (int)((8 + 22 + 8) * scale), top = (height - text.Height) / 2;
        for (var y = 0; y < text.Height && top + y < height; y++)
        {
            for (var x = 0; x < text.Width && left + x < width; x++)
            {
                Cover(ref pixels[(top + y) * width + left + x], ink, (text.Pixels[y * text.Width + x] & 255) / 255.0);
            }
        }
        var (crossX, crossY, arm) = Close(width, height, scale);
        for (var y = 0; y < height; y++)
        {
            for (var x = (int)(crossX - arm - 2); x < width; x++)
            {
                double px = x + 0.5 - crossX, py = y + 0.5 - crossY;
                var far = Math.Min(Segment(px, py, -arm, -arm, arm, arm), Segment(px, py, -arm, arm, arm, -arm));
                Cover(ref pixels[y * width + x], ink, Math.Clamp(0.8 * scale - far + 0.5, 0, 1) * 0.75);
            }
        }
        return new Sprite(width, height, pixels);
    }

    /// <summary>Si ese punto de la pastilla cae en la equis (con margen para el dedo): ahí un clic cuelga.</summary>
    public static bool OnClose(int width, int height, int x, double scale) => x >= width - (8 + 18 + 6) * scale;

    private static (double X, double Y, double Arm) Close(int width, int height, double scale) =>
        (width - (8 + 9) * scale, height / 2.0, 4.2 * scale);

    /// <summary>Un círculo del color de la señal con su dibujo en blanco: un micrófono, tachado si está silenciado, un
    /// rayo si Muse trabaja, o una admiración si falló.</summary>
    private static void Disc(int[] pixels, int width, int height, double middleX, double middleY, double radius, MicSign sign, bool rim)
    {
        var color = Color(sign);
        double reach = radius * 1.18 + 2;
        for (var y = Math.Max(0, (int)(middleY - reach)); y < Math.Min(height, (int)(middleY + reach) + 1); y++)
        {
            for (var x = Math.Max(0, (int)(middleX - reach)); x < Math.Min(width, (int)(middleX + reach) + 1); x++)
            {
                double px = (x + 0.5 - middleX) / radius, py = (y + 0.5 - middleY) / radius;
                var far = Math.Sqrt(px * px + py * py) * radius;
                ref var pixel = ref pixels[y * width + x];
                if (rim)
                {
                    Cover(ref pixel, White, Math.Clamp(radius * 1.18 - far + 0.5, 0, 1));
                }
                Cover(ref pixel, color, Math.Clamp(radius - far + 0.5, 0, 1));
                if (sign == MicSign.Working)
                {
                    Cover(ref pixel, White, Bolt(px, py, radius));
                    continue;
                }
                if (sign == MicSign.Failed)
                {
                    var mark = Math.Min(Segment(px, py, 0, -0.5, 0, 0.1) - 0.1, Math.Sqrt(px * px + Math.Pow(py - 0.46, 2)) - 0.12);
                    Cover(ref pixel, White, Math.Clamp(0.5 - mark * radius, 0, 1));
                    continue;
                }
                Cover(ref pixel, White, Math.Clamp(0.5 - Mic(px, py) * radius, 0, 1));
                if (sign == MicSign.Muted)
                {
                    var slash = Segment(px, py, -0.52, -0.52, 0.52, 0.52) * radius;
                    Cover(ref pixel, color, Math.Clamp(radius * 0.17 - slash + 0.5, 0, 1));
                    Cover(ref pixel, White, Math.Clamp(radius * 0.075 - slash + 0.5, 0, 1));
                }
            }
        }
    }

    /// <summary>Lo lejos que queda un punto del micrófono (negativo: dentro), con el círculo de radio 1: la cápsula, el
    /// arco que la abraza por abajo, el pie y la base.</summary>
    private static double Mic(double x, double y)
    {
        var body = Segment(x, y, 0, -0.42, 0, -0.06) - 0.19;
        // El arco: media circunferencia hacia abajo; por arriba, lo que falte hasta sus dos puntas.
        var arc = y >= -0.04 ? Math.Abs(Math.Sqrt(x * x + Math.Pow(y + 0.04, 2)) - 0.37)
            : Math.Sqrt(Math.Pow(Math.Abs(x) - 0.37, 2) + Math.Pow(y + 0.04, 2));
        var stand = Math.Min(Segment(x, y, 0, 0.33, 0, 0.56), Segment(x, y, -0.2, 0.56, 0.2, 0.56));
        return Math.Min(body, Math.Min(arc, stand) - 0.055);
    }

    private static readonly (double X, double Y)[] BoltShape =
        [(0.14, -0.62), (-0.34, 0.08), (-0.03, 0.08), (-0.14, 0.62), (0.34, -0.08), (0.03, -0.08)];

    /// <summary>Cuánto cubre el rayo ese punto, de 0 a 1: se mira en nueve sitios de dentro del punto.</summary>
    private static double Bolt(double x, double y, double radius)
    {
        var inside = 0;
        for (var part = 0; part < 9; part++)
        {
            double px = x + (part % 3 - 1) / (3 * radius), py = y + (part / 3 - 1) / (3 * radius);
            var odd = false;
            for (int at = 0, before = BoltShape.Length - 1; at < BoltShape.Length; before = at++)
            {
                var (ax, ay) = BoltShape[at];
                var (bx, by) = BoltShape[before];
                if (ay > py != by > py && px < (bx - ax) * (py - ay) / (by - ay) + ax)
                {
                    odd = !odd;
                }
            }
            inside += odd ? 1 : 0;
        }
        return inside / 9.0;
    }

    /// <summary>Lo lejos que queda un punto de un tramo.</summary>
    private static double Segment(double x, double y, double fromX, double fromY, double toX, double toY)
    {
        double alongX = toX - fromX, alongY = toY - fromY;
        var part = Math.Clamp(((x - fromX) * alongX + (y - fromY) * alongY) / (alongX * alongX + alongY * alongY), 0, 1);
        return Math.Sqrt(Math.Pow(x - fromX - alongX * part, 2) + Math.Pow(y - fromY - alongY * part, 2));
    }

    /// <summary>Un color encima de un punto ya multiplicado por su opacidad.</summary>
    private static void Cover(ref int pixel, int color, double amount)
    {
        if (amount <= 0)
        {
            return;
        }
        var under = (uint)pixel;
        int Mix(int shift, int over) => (int)Math.Round((under >> shift & 0xFF) * (1 - amount) + over * amount);
        pixel = Mix(24, 255) << 24 | Mix(16, color >> 16 & 255) << 16 | Mix(8, color >> 8 & 255) << 8 | Mix(0, color & 255);
    }
}
