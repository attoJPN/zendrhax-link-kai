namespace MuseWindows;

/// <summary>Un dibujo: cada punto, por filas, en ARGB con el color ya multiplicado por su opacidad.</summary>
public sealed record Sprite(int Width, int Height, int[] Pixels);

/// <summary>
/// Lo que se ve en el cursor de Muse: una flecha verde y, a su lado, su mascota. Sin una sola palabra.
/// Aquí solo se calculan los dibujos; los pone en pantalla <c>MuseCursor</c>.
/// </summary>
public static class CursorArt
{
    public const double MascotSize = 52, Gap = 13, Away = 5;      // en píxeles a escala 100 %
    private const double ArrowWide = 21, ArrowHigh = 24, Pad = 7, Edge = 1.7, Soft = 2.2, Glow = 6;
    private const int Red = 0x26, Green = 0xE8, Blue = 0xA0;        // el verde de la marca (Overlay)

    // El hueso de la flecha; por fuera lleva Soft de grosor, que es lo que le redondea las esquinas. La punta, casi en 0,0.
    private static readonly (double X, double Y)[] Arrow = [(2, 2), (8.2, 20.2), (11.4, 13.2), (18.2, 9.8)];

    /// <summary>
    /// Deja solo la figura de una imagen. Quita el fondo liso (blanco, o negro) que toca el filo, no lo blanco de dentro.
    /// Si el fondo no es liso, se queda un círculo: mejor eso que un recorte a medias.
    /// </summary>
    /// <param name="bgra">Cuatro bytes por punto, sin multiplicar por la opacidad.</param>
    public static Sprite Figure(byte[] bgra, int width, int height) => Figure(bgra, width, height, GroundOf(bgra, width, height));

    /// <summary>Los cuadros de un vídeo, todos recortados igual: si en alguno la figura toca el borde, todos en su círculo.</summary>
    public static Sprite[] Figures(IReadOnlyList<(byte[] Bgra, int Width, int Height)> frames)
    {
        var grounds = frames.Select(frame => GroundOf(frame.Bgra, frame.Width, frame.Height)).Distinct().ToArray();
        return [.. frames.Select(frame => Figure(frame.Bgra, frame.Width, frame.Height, grounds is [var one] ? one : Ground.Picture))];
    }

    /// <summary>El fondo liso de un cuadro: 1 si es blanco, 2 si es negro, 0 si no lo tiene.</summary>
    public static int PlainGround(byte[] bgra, int width, int height) => GroundOf(bgra, width, height) switch
    {
        Ground.White => 1,
        Ground.Black => 2,
        _ => 0,
    };

    /// <summary>La figura de un cuadro cuyo fondo ya se sabe (<see cref="PlainGround"/>). Para el vídeo en directo:
    /// si la figura toca el borde en un cuadro, ese cuadro se recorta igual que los demás y no salta a un círculo.</summary>
    public static Sprite Figure(byte[] bgra, int width, int height, int plainGround) => Figure(bgra, width, height,
        plainGround == 1 ? Ground.White : plainGround == 2 ? Ground.Black : Ground.Picture);

    private enum Ground { Clear, White, Black, Picture }

    private static bool OnEdge(int at, int width, int height) =>
        at % width == 0 || at % width == width - 1 || at < width || at >= width * (height - 1);

    private static Ground GroundOf(byte[] bgra, int width, int height)
    {
        int border = 0, clear = 0, white = 0, black = 0;
        for (var at = 0; at < width * height; at++)
        {
            if (!OnEdge(at, width, height))
            {
                continue;
            }
            border++;
            clear += bgra[at * 4 + 3] < 250 ? 1 : 0;
            white += White(bgra, at) ? 1 : 0;
            black += Black(bgra, at) ? 1 : 0;
        }
        return clear * 2 > border ? Ground.Clear : white >= border * 0.98 ? Ground.White
            : black >= border * 0.98 ? Ground.Black : Ground.Picture;
    }

    private static Sprite Figure(byte[] bgra, int width, int height, Ground ground)
    {
        var pixels = new int[width * height];
        var alpha = new double[pixels.Length];
        if (ground == Ground.Clear)
        {
            for (var at = 0; at < alpha.Length; at++)
            {
                alpha[at] = bgra[at * 4 + 3] / 255.0;       // ya viene recortada
            }
        }
        else if (ground is Ground.White or Ground.Black)
        {
            Cut(bgra, width, height, alpha, ground == Ground.White, at => OnEdge(at, width, height));
        }
        else
        {
            double middleX = width / 2.0, middleY = height / 2.0, round = Math.Min(width, height) / 2.0;
            for (var at = 0; at < alpha.Length; at++)
            {
                var away = Math.Sqrt(Math.Pow(at % width + 0.5 - middleX, 2) + Math.Pow(at / width + 0.5 - middleY, 2));
                alpha[at] = Math.Clamp(round - away, 0, 1);
            }
        }
        for (var at = 0; at < pixels.Length; at++)
        {
            var seen = alpha[at];
            if (seen <= 0)
            {
                continue;
            }
            // En el filo, el color lleva mezclado el del fondo: se le quita, o quedaría un cerco.
            double Clean(byte value) => seen >= 1 || ground is not (Ground.White or Ground.Black) ? value
                : Math.Clamp(ground == Ground.White ? (value - (1 - seen) * 255) / seen : value / seen, 0, 255);
            pixels[at] = (int)(seen * 255) << 24 | (int)(seen * Clean(bgra[at * 4 + 2])) << 16
                | (int)(seen * Clean(bgra[at * 4 + 1])) << 8 | (int)(seen * Clean(bgra[at * 4]));
        }
        return new(width, height, pixels);
    }

    private static int Low(byte[] bgra, int at) => Math.Min(bgra[at * 4], Math.Min(bgra[at * 4 + 1], bgra[at * 4 + 2]));

    private static int High(byte[] bgra, int at) => Math.Max(bgra[at * 4], Math.Max(bgra[at * 4 + 1], bgra[at * 4 + 2]));

    private static bool White(byte[] bgra, int at) => Low(bgra, at) >= 236;

    private static bool Black(byte[] bgra, int at) => High(bgra, at) <= 18;

    private static void Cut(byte[] bgra, int width, int height, double[] alpha, bool white, Func<int, bool> filo)
    {
        Array.Fill(alpha, 1);
        var reached = new Queue<int>();
        void Reach(int at)
        {
            if (alpha[at] > 0 && (white ? White(bgra, at) : Black(bgra, at)))
            {
                alpha[at] = 0;
                reached.Enqueue(at);
            }
        }
        for (var at = 0; at < alpha.Length; at++)
        {
            if (filo(at))
            {
                Reach(at);
            }
        }
        while (reached.TryDequeue(out var at))
        {
            if (at % width > 0) Reach(at - 1);
            if (at % width < width - 1) Reach(at + 1);
            if (at >= width) Reach(at - width);
            if (at < width * (height - 1)) Reach(at + width);
        }
        for (var at = 0; at < alpha.Length; at++)
        {
            if (alpha[at] > 0 && !filo(at) && (alpha[at - 1] == 0 || alpha[at + 1] == 0 || alpha[at - width] == 0 || alpha[at + width] == 0))
            {
                // Ni figura ni fondo: cuanto más se parece al fondo, menos se ve. Nunca cero, que eso es «fondo».
                alpha[at] = Math.Clamp(white ? (255 - Low(bgra, at)) / 60.0 : High(bgra, at) / 60.0, 0.02, 1);
            }
        }
    }

    /// <summary>Recorta el aire que sobra, el mismo en todos los cuadros (si no, bailaría), y los encoge a ese tamaño.</summary>
    public static Sprite[] Fit(IReadOnlyList<Sprite> frames, int size)
    {
        if (frames.Count == 0 || frames.Any(frame => frame.Width != frames[0].Width || frame.Height != frames[0].Height))
        {
            return [];
        }
        int width = frames[0].Width, height = frames[0].Height, left = width, top = height, right = -1, bottom = -1;
        foreach (var frame in frames)
        {
            for (var at = 0; at < frame.Pixels.Length; at++)
            {
                if ((uint)frame.Pixels[at] >> 24 > 24)
                {
                    left = Math.Min(left, at % width);
                    right = Math.Max(right, at % width);
                    top = Math.Min(top, at / width);
                    bottom = Math.Max(bottom, at / width);
                }
            }
        }
        if (right - left < 4 || bottom - top < 4)
        {
            return [];          // no queda figura
        }
        int wide = right - left + 1, high = bottom - top + 1;
        var shrink = Math.Max(wide, high) / (double)size;
        return [.. frames.Select(frame => Resize(frame, left, top, wide, high,
            Math.Max(1, (int)Math.Round(wide / shrink)), Math.Max(1, (int)Math.Round(high / shrink))))];
    }

    /// <summary>Un cuadro de vídeo, opaco y con su lado mayor de <paramref name="side"/> como mucho.</summary>
    public static (byte[] Bgra, int Width, int Height) Shrink(byte[] bgra, int width, int height, int side)
    {
        var shrink = Math.Min(1, side / (double)Math.Max(width, height));
        int wide = Math.Max(1, (int)(width * shrink)), high = Math.Max(1, (int)(height * shrink));
        var small = new byte[wide * high * 4];
        for (var y = 0; y < high; y++)
        {
            int top = y * height / high, bottom = Math.Max(top + 1, (y + 1) * height / high);
            for (var x = 0; x < wide; x++)
            {
                int left = x * width / wide, right = Math.Max(left + 1, (x + 1) * width / wide);
                int blue = 0, green = 0, red = 0, all = (bottom - top) * (right - left);
                for (var row = top; row < bottom; row++)
                {
                    for (var at = (row * width + left) * 4; at < (row * width + right) * 4; at += 4)
                    {
                        blue += bgra[at];
                        green += bgra[at + 1];
                        red += bgra[at + 2];
                    }
                }
                var to = (y * wide + x) * 4;
                (small[to], small[to + 1], small[to + 2], small[to + 3]) =
                    ((byte)(blue / all), (byte)(green / all), (byte)(red / all), 255);
            }
        }
        return (small, wide, high);
    }

    /// <summary>Cambia de tamaño un trozo, con la media de lo que cae en cada punto.</summary>
    public static Sprite Resize(Sprite from, int left, int top, int wide, int high, int width, int height)
    {
        var pixels = new int[width * height];
        double stepX = wide / (double)width, stepY = high / (double)height;
        for (var y = 0; y < height; y++)
        {
            for (var x = 0; x < width; x++)
            {
                double startX = left + x * stepX, endX = startX + stepX, startY = top + y * stepY, endY = startY + stepY;
                double alpha = 0, red = 0, green = 0, blue = 0, total = 0;
                for (var row = (int)startY; row < Math.Min(endY, top + high); row++)
                {
                    var partY = Math.Min(endY, row + 1) - Math.Max(startY, row);
                    for (var column = (int)startX; column < Math.Min(endX, left + wide); column++)
                    {
                        var part = partY * (Math.Min(endX, column + 1) - Math.Max(startX, column));
                        var pixel = from.Pixels[row * from.Width + column];
                        total += part;
                        alpha += part * ((uint)pixel >> 24);
                        red += part * (pixel >> 16 & 255);
                        green += part * (pixel >> 8 & 255);
                        blue += part * (pixel & 255);
                    }
                }
                if (total > 0)
                {
                    pixels[y * width + x] = (int)(alpha / total + 0.5) << 24 | (int)(red / total + 0.5) << 16
                        | (int)(green / total + 0.5) << 8 | (int)(blue / total + 0.5);
                }
            }
        }
        return new(width, height, pixels);
    }

    /// <summary>A qué lado de la flecha va la mascota para no salirse de la pantalla.</summary>
    public static (bool Left, bool Up) Side(int x, int y, int right, int bottom, double scale)
    {
        var room = (Gap + MascotSize) * scale;
        return (x + room > right, y + room > bottom);
    }

    /// <summary>La flecha y la mascota juntas, y dónde queda la punta dentro del dibujo.</summary>
    public static (Sprite Art, int TipX, int TipY) Compose(Sprite? mascot, double scale, bool left, bool up)
    {
        var pad = (int)Math.Ceiling(Pad * scale);
        int wide = mascot?.Width ?? 0, high = mascot?.Height ?? 0;
        int away = (int)(Away * scale), gap = (int)(Gap * scale);
        int tipX = pad + (mascot is not null && left ? wide + away : 0), tipY = pad + (mascot is not null && up ? high + away : 0);
        int atX = left ? tipX - away - wide : tipX + gap, atY = up ? tipY - away - high : tipY + gap;
        int width = Math.Max(tipX + (int)Math.Ceiling(ArrowWide * scale), mascot is null ? 0 : atX + wide) + pad;
        int height = Math.Max(tipY + (int)Math.Ceiling(ArrowHigh * scale), mascot is null ? 0 : atY + high) + pad;
        var pixels = new int[width * height];
        if (mascot is not null)
        {
            for (var y = 0; y < high; y++)
            {
                Array.Copy(mascot.Pixels, y * wide, pixels, (atY + y) * width + atX, wide);
            }
        }
        for (var y = Math.Max(0, tipY - pad); y < Math.Min(height, tipY + (ArrowHigh + Pad) * scale); y++)
        {
            for (var x = Math.Max(0, tipX - pad); x < Math.Min(width, tipX + (ArrowWide + Pad) * scale); x++)
            {
                var away2 = FromArrow((x + 0.5 - tipX) / scale, (y + 0.5 - tipY) / scale) * scale;
                double all = Math.Clamp(Edge * scale - away2 + 0.5, 0, 1), inside = Math.Clamp(0.5 - away2, 0, 1);
                var under = pixels[y * width + x];
                var halo = Math.Clamp(1 - (away2 / scale - Edge) / (Glow - Edge), 0, 1);
                if (all < 1 && halo > 0)
                {
                    halo *= halo * 0.55;
                    int Over(int shift, double color) => (int)(halo * color + (1 - halo) * ((uint)under >> shift & 255));
                    under = pixels[y * width + x] = Over(24, 255) << 24 | Over(16, Red) << 16 | Over(8, Green) << 8 | Over(0, Blue);
                }
                if (all > 0)
                {
                    var rim = all - Math.Min(all, inside);      // blanco por fuera: se ve sobre cualquier color
                    int Mix(int shift, double color) => (int)(Math.Min(all, inside) * color + rim * 255 + (1 - all) * (under >> shift & 255));
                    pixels[y * width + x] = (int)(all * 255 + (1 - all) * ((uint)under >> 24)) << 24 | Mix(16, Red) << 16
                        | Mix(8, Green) << 8 | Mix(0, Blue);
                }
            }
        }
        return (new(width, height, pixels), tipX, tipY);
    }

    /// <summary>El sitio más cercano a ese en el que cabe entera en alguna pantalla.</summary>
    public static (int Left, int Top) Inside(int left, int top, int width, int height, Box[] screens)
    {
        if (screens.Length == 0)
        {
            return (left, top);
        }
        return screens.Select(screen => (Left: Math.Clamp(left, screen.Left, Math.Max(screen.Left, screen.Right - width)),
                Top: Math.Clamp(top, screen.Top, Math.Max(screen.Top, screen.Bottom - height))))
            .MinBy(place => Math.Pow((double)place.Left - left, 2) + Math.Pow((double)place.Top - top, 2));
    }

    /// <summary>Los cuadros en un cuadrado de ese lado, con los pies abajo y en el centro: así la mascota no salta al cambiar de animación.</summary>
    public static Sprite[] Stand(IReadOnlyList<Sprite> frames, int side) => [.. frames.Select(frame =>
    {
        if (frame.Width == side && frame.Height == side || frame.Width > side || frame.Height > side)
        {
            return frame;
        }
        var pixels = new int[side * side];
        int left = (side - frame.Width) / 2, top = side - frame.Height;
        for (var y = 0; y < frame.Height; y++)
        {
            Array.Copy(frame.Pixels, y * frame.Width, pixels, (top + y) * side + left, frame.Width);
        }
        return new Sprite(side, side, pixels);
    })];

    /// <summary>El mismo cuadro con un punto verde arriba a la derecha: Muse ha escrito.</summary>
    public static int[] Dotted(Sprite frame)
    {
        var pixels = (int[])frame.Pixels.Clone();
        double radius = Math.Max(5, Math.Min(frame.Width, frame.Height) * 0.085), rim = radius * 1.35;
        double middleX = frame.Width - rim - 1, middleY = rim + 1;
        for (var y = 0; y < Math.Min(frame.Height, (int)(middleY + rim + 2)); y++)
        {
            for (var x = Math.Max(0, (int)(middleX - rim - 2)); x < frame.Width; x++)
            {
                var far = Math.Sqrt(Math.Pow(x + 0.5 - middleX, 2) + Math.Pow(y + 0.5 - middleY, 2));
                Cover(ref pixels[y * frame.Width + x], 255, 255, 255, Math.Clamp(rim - far + 0.5, 0, 1));
                Cover(ref pixels[y * frame.Width + x], Red, Green, Blue, Math.Clamp(radius - far + 0.5, 0, 1));
            }
        }
        return pixels;
    }

    private static void Cover(ref int pixel, int red, int green, int blue, double amount)
    {
        if (amount <= 0)
        {
            return;
        }
        uint under = (uint)pixel;
        int Mix(int shift, int over) => (int)Math.Round((under >> shift & 0xFF) * (1 - amount) + over * amount);
        pixel = Mix(24, 255) << 24 | Mix(16, red) << 16 | Mix(8, green) << 8 | Mix(0, blue);
    }

    /// <summary>Dónde va el globo: a un lado de la mascota (el que tenga sitio), con la base a su altura, y siempre entero.</summary>
    public static (int Left, int Top) Beside(Box mascot, int width, int height, int gap, Box[] screens)
    {
        int x = mascot.Left + mascot.Width / 2, y = mascot.Top + mascot.Height / 2;
        var screen = screens.FirstOrDefault(one => x >= one.Left && x < one.Right && y >= one.Top && y < one.Bottom, screens[0]);
        var left = mascot.Left - gap - width;
        if (left < screen.Left)
        {
            left = mascot.Right + gap;
        }
        return Inside(left, mascot.Bottom - height, width, height, [screen]);
    }

    /// <summary>Lo que salta al pulsar, con el centro en la punta: un destello, un aro que se abre y unas rayitas, como en un cómic.</summary>
    /// <param name="part">Cuánto ha pasado, de 0 a 1.</param>
    public static Sprite Burst(double scale, double part)
    {
        var size = (int)(76 * scale);
        var pixels = new int[size * size];
        part = Math.Clamp(part, 0, 1);
        double open = 1 - Math.Pow(1 - part, 3), fade = 1 - part * part;
        double radius = (5 + 19 * open) * scale, line = (3.4 - 2.2 * open) * scale;
        double from = (13 + 16 * open) * scale, to = from + 9 * scale * Math.Sin(Math.PI * Math.Min(1, part * 1.15));
        for (var at = 0; at < pixels.Length; at++)
        {
            double x = at % size + 0.5 - size / 2.0, y = at / size + 0.5 - size / 2.0;
            var away = Math.Sqrt(x * x + y * y);
            var ring = Math.Clamp(line / 2 - Math.Abs(away - radius) + 0.5, 0, 1);
            var flash = part < 0.45 ? Math.Clamp(1 - away / (12 * scale), 0, 1) * (1 - part / 0.45) * 0.6 : 0;
            // Ocho rayas: cada punto mira solo la suya, la más cercana en ángulo.
            var turn = Math.Atan2(y, x) / (Math.PI / 4);
            var aside = away * Math.Abs(Math.Sin((turn - Math.Round(turn)) * Math.PI / 4));
            var ray = to - from < 0.5 ? 0 : Math.Clamp(1.2 * scale - Math.Max(aside, Math.Max(from - away, away - to)) + 0.5, 0, 1);
            pixels[at] = PointMark.Color(Math.Max(flash, Math.Max(ring, ray)) * fade, Red, Green, Blue);
        }
        return new(size, size, pixels);
    }

    /// <summary>
    /// Si el puntero de Windows se esconde bajo el de Muse. Para esconderlo tiene que estar en el mismo punto; una vez
    /// escondido, se enseña en cuanto el dueño lo aparta un poco.
    /// </summary>
    public static bool Covers(bool hidden, double away, double scale) => away <= (hidden ? 8 : 3) * scale;

    /// <summary>Lo que mide el cursor al pulsar, de 0 a 1 del tiempo: se encoge, se pasa un poco al volver y se queda como estaba.</summary>
    public static double Press(double part) => part switch
    {
        <= 0 or >= 1 => 1,
        < 0.3 => 1 - 0.22 * Math.Sin(part / 0.3 * Math.PI / 2),
        < 0.7 => 0.78 + 0.27 * (1 - Math.Cos((part - 0.3) / 0.4 * Math.PI)) / 2,
        _ => 1.05 - 0.05 * (1 - Math.Cos((part - 0.7) / 0.3 * Math.PI)) / 2,
    };

    /// <summary>El mismo dibujo más grande o más pequeño, en el mismo lienzo y sin mover ese punto.</summary>
    public static void Scale(int[] from, int[] to, int width, int height, double aroundX, double aroundY, double size) =>
        Parallel.For(0, height, y =>
        {
            for (var x = 0; x < width; x++)
            {
                double sx = aroundX + (x + 0.5 - aroundX) / size - 0.5, sy = aroundY + (y + 0.5 - aroundY) / size - 0.5;
                int left = (int)Math.Floor(sx), top = (int)Math.Floor(sy);
                double across = sx - left, down = sy - top, a = 0, r = 0, g = 0, b = 0;
                for (var corner = 0; corner < 4; corner++)
                {
                    int cx = left + (corner & 1), cy = top + (corner >> 1);
                    if (cx < 0 || cy < 0 || cx >= width || cy >= height)
                    {
                        continue;
                    }
                    var part = ((corner & 1) == 0 ? 1 - across : across) * ((corner >> 1) == 0 ? 1 - down : down);
                    var point = from[cy * width + cx];
                    a += part * (point >>> 24);
                    r += part * (point >> 16 & 255);
                    g += part * (point >> 8 & 255);
                    b += part * (point & 255);
                }
                to[y * width + x] = (int)(a + 0.5) << 24 | (int)(r + 0.5) << 16 | (int)(g + 0.5) << 8 | (int)(b + 0.5);
            }
        });

    /// <summary>A qué distancia está un punto del filo de la flecha: negativa, dentro.</summary>
    private static double FromArrow(double x, double y)
    {
        double nearest = double.MaxValue;
        var inside = false;
        for (int at = 0, before = Arrow.Length - 1; at < Arrow.Length; before = at++)
        {
            var (ax, ay) = Arrow[before];
            var (bx, by) = Arrow[at];
            var along = Math.Clamp(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / (Math.Pow(bx - ax, 2) + Math.Pow(by - ay, 2)), 0, 1);
            nearest = Math.Min(nearest, Math.Sqrt(Math.Pow(x - ax - along * (bx - ax), 2) + Math.Pow(y - ay - along * (by - ay), 2)));
            if (ay > y != by > y && x < (bx - ax) * (y - ay) / (by - ay) + ax)
            {
                inside = !inside;
            }
        }
        return (inside ? -nearest : nearest) - Soft;
    }
}
