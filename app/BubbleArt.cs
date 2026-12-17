namespace MuseWindows;

/// <summary>
/// El globo de cómic con el que la mascota «habla» (<c>MascotBubble</c>). Aquí solo se calcula: dónde va, cuánto dura y
/// cada uno de sus puntos. Las letras llegan ya dibujadas, como cuánto cubren.
/// </summary>
public static class BubbleArt
{
    // En píxeles a escala 100 %.
    public const double Wide = 270, TitleSize = 12, TextSize = 14;
    private const double Air = 14, Round = 17, Pad = 14, PadTop = 10, Line = 2, TailLong = 18, TailWide = 13, BarHigh = 4, Between = 3;
    private const int MaxChars = 170;

    /// <summary>Dónde va en la pantalla; si sale por encima de la mascota, y en qué punto de su ancho está el pico.</summary>
    public readonly record struct Spot(int Left, int Top, bool Above, int Tip);

    public readonly record struct Colors(int Fill, int Edge, int Title, int Text, int Track)
    {
        public static Colors For(bool dark) => dark
            ? new(0x242A32, 0x55E6C4, 0x55E6C4, 0xF4F7FA, 0x3C4651)
            : new(0xFFFFFF, 0x17332D, 0x006C5B, 0x1A1F24, 0xD9E3E0);
    }

    /// <summary>Lo que cabe en un globo: las primeras frases, cortadas entre palabras.</summary>
    public static string Short(string text)
    {
        text = string.Join('\n', text.Split('\n', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries).Take(4));
        if (text.Length <= MaxChars)
        {
            return text;
        }
        var cut = text.LastIndexOf(' ', MaxChars);
        cut = cut > MaxChars / 2 ? cut : MaxChars;
        if (char.IsHighSurrogate(text[cut - 1]))
        {
            cut--;                  // que no se quede medio emoji
        }
        return text[..cut].TrimEnd(' ', ',', '.', ';', ':', '\n') + "…";
    }

    /// <summary>Lo que se tarda en leerlo, con un mínimo para verlo y un máximo para no estorbar.</summary>
    public static double Seconds(string text) => Math.Clamp(3.5 + text.Length * 0.06, 5, 14);

    /// <summary>Lo que ocupa la ventana: el globo, su pico y el aire para la sombra.</summary>
    public static (int Width, int Height) Size(int textWide, int textHigh, double scale) =>
        ((int)Math.Ceiling(textWide + 2 * (Pad + Air) * scale),
         (int)Math.Ceiling(textHigh + (PadTop + Pad + BarHigh + 9 + TailLong + 2 * Air) * scale));

    /// <summary>Encima de la mascota, con el pico hacia ella; debajo si arriba no cabe. Siempre entero en su pantalla.</summary>
    public static Spot Place(Box mascot, int width, int height, double scale, Box[] screens)
    {
        int middle = mascot.Left + mascot.Width / 2, center = mascot.Top + mascot.Height / 2;
        var screen = screens.FirstOrDefault(one => middle >= one.Left && middle < one.Right && center >= one.Top && center < one.Bottom);
        if (screen.Width == 0)
        {
            screen = screens.Length > 0 ? screens[0] : new Box(0, 0, 1920, 1080);
        }
        int air = (int)(Air * scale), near = (int)(Between * scale);
        var top = mascot.Top - near - height + air;
        var above = top + air >= screen.Top;
        if (!above)
        {
            top = Math.Min(mascot.Bottom + near - air, screen.Bottom - height + air);
        }
        // El pico, algo a un lado del centro del globo: así parece que habla, y no un letrero colgado.
        var left = middle - (int)(width * (middle > screen.Left + screen.Width / 2 ? 0.68 : 0.32));
        left = Math.Max(Math.Min(left, screen.Right - width + air), screen.Left - air);
        var corner = (int)((Air + Round + TailWide) * scale);
        return new Spot(left, top, above, Math.Clamp(middle - left, corner, Math.Max(corner, width - corner)));
    }

    /// <summary>El globo entero, sin la barra de tiempo.</summary>
    public static Sprite Draw(int width, int height, Spot spot, double scale, Colors colors,
        (int Width, int Height, int[] Pixels) title, (int Width, int Height, int[] Pixels) text)
    {
        var pixels = new int[width * height];
        double line = Line * scale, soft = 9 * scale, drop = 3 * scale;
        Parallel.For(0, height, y =>
        {
            for (var x = 0; x < width; x++)
            {
                var far = Distance(x + 0.5, y + 0.5, width, height, spot, scale);
                var shadow = Math.Clamp(1 - Distance(x + 0.5, y + 0.5 - drop, width, height, spot, scale) / soft, 0, 1);
                var shape = Math.Clamp(0.5 - far, 0, 1);
                var inside = Math.Clamp(0.5 - far - line, 0, 1);
                var point = Over(0, 0x000000, 0.28 * shadow * shadow);
                point = Over(point, colors.Edge, shape);
                pixels[y * width + x] = Over(point, colors.Fill, inside);
            }
        });
        int left = (int)((Air + Pad) * scale), top = (int)(BodyTop(spot, scale) + PadTop * scale);
        Write(pixels, width, height, title, left, top, colors.Title);
        Write(pixels, width, height, text, left, top + title.Height + (title.Height > 0 ? (int)(2 * scale) : 0), colors.Text);
        return new Sprite(width, height, pixels);
    }

    /// <summary>La barra que se va gastando, con una bolita en la punta. Se pinta encima, en <paramref name="pixels"/>.</summary>
    public static void Bar(int[] pixels, int width, int height, Spot spot, double scale, Colors colors, double left)
    {
        double from = (Air + Pad) * scale, to = width - from, high = BarHigh * scale;
        var middle = height - (Air + Pad * 0.8 + (spot.Above ? TailLong : 0)) * scale - high / 2;
        var tip = from + (to - from) * Math.Clamp(left, 0, 1);
        var ball = high * 0.95;
        for (var y = (int)(middle - ball - 1); y <= middle + ball + 1; y++)
        {
            for (var x = (int)(from - ball - 1); x <= to + ball + 1; x++)
            {
                if (x < 0 || y < 0 || x >= width || y >= height)
                {
                    continue;
                }
                double px = x + 0.5, py = y + 0.5;
                var track = Pill(px, py, from, to, middle, high / 2);
                var gone = Math.Min(Pill(px, py, from, tip, middle, high / 2), Math.Sqrt((px - tip) * (px - tip) + (py - middle) * (py - middle)) - ball);
                ref var point = ref pixels[y * width + x];
                point = Over(point, colors.Track, Math.Clamp(0.5 - track, 0, 1));
                point = Over(point, colors.Title, Math.Clamp(0.5 - gone, 0, 1));
            }
        }
    }

    /// <summary>El globo más pequeño o más grande, sin mover la punta del pico: así sale de la mascota y vuelve a ella.</summary>
    public static void Grow(int[] from, int[] to, int width, int height, Spot spot, double scale, double size) =>
        CursorArt.Scale(from, to, width, height, spot.Tip, spot.Above ? height - Air * scale : Air * scale, size);

    /// <summary>El tamaño al salir, de 0 a 1 del tiempo: se pasa un poco y vuelve, como un muelle.</summary>
    public static double Pop(double time)
    {
        time = Math.Clamp(time, 0, 1) - 1;
        const double spring = 1.1;                  // se pasa un 4 %: lo que cabe en el aire de alrededor
        return Math.Max(0.02, 1 + (spring + 1) * time * time * time + spring * time * time);
    }

    private static double BodyTop(Spot spot, double scale) => (Air + (spot.Above ? 0 : TailLong)) * scale;

    /// <summary>Lo que falta para llegar al globo; negativo, dentro.</summary>
    private static double Distance(double x, double y, int width, int height, Spot spot, double scale)
    {
        double air = Air * scale, round = Round * scale, tail = TailLong * scale;
        double top = BodyTop(spot, scale), bottom = height - air - (spot.Above ? tail : 0);
        double dx = Math.Abs(x - width / 2.0) - (width / 2.0 - air - round), dy = Math.Abs(y - (top + bottom) / 2) - ((bottom - top) / 2 - round);
        var body = Math.Sqrt(Math.Pow(Math.Max(dx, 0), 2) + Math.Pow(Math.Max(dy, 0), 2)) + Math.Min(Math.Max(dx, dy), 0) - round;
        // El pico: un gajo que se estrecha y se curva hasta la punta.
        var along = spot.Above ? (y - bottom) / tail : (top - y) / tail;
        if (along is < -0.6 or > 1.2)
        {
            return body;
        }
        var lean = spot.Tip < width / 2.0 ? 1 : -1;
        var way = Math.Clamp(along, 0, 1);
        var middle = spot.Tip + lean * 7 * scale * (1 - way) * (1 - way);
        var half = TailWide * scale * (1 - way) * (1 - 0.25 * way);
        var peak = Math.Max(Math.Abs(x - middle) - half, (along - 1) * tail);
        return Math.Min(body, Math.Max(peak * 0.85, -(along + 0.6) * tail));
    }

    private static double Pill(double x, double y, double from, double to, double middle, double half)
    {
        var across = Math.Max(Math.Max(from + half - x, x - (to - half)), 0);
        return Math.Sqrt(across * across + (y - middle) * (y - middle)) - half;
    }

    private static void Write(int[] pixels, int width, int height, (int Width, int Height, int[] Pixels) text, int left, int top, int color)
    {
        for (var y = 0; y < text.Height && top + y < height; y++)
        {
            for (var x = 0; x < text.Width && left + x < width; x++)
            {
                ref var point = ref pixels[(top + y) * width + left + x];
                point = Over(point, color, (text.Pixels[y * text.Width + x] & 255) / 255.0);
            }
        }
    }

    /// <summary>Un color encima de un punto ya multiplicado por su opacidad.</summary>
    private static int Over(int below, int color, double cover)
    {
        if (cover <= 0)
        {
            return below;
        }
        int Mix(int shift, int own) => (int)Math.Round(own * cover + (below >>> shift & 255) * (1 - cover));
        return Mix(24, 255) << 24 | Mix(16, color >> 16 & 255) << 16 | Mix(8, color >> 8 & 255) << 8 | Mix(0, color & 255);
    }
}
