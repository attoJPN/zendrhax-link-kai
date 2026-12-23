using System.Text.Json;

namespace MuseWindows;

/// <summary>Un rectángulo en píxeles de la pantalla.</summary>
public readonly record struct Box(int Left, int Top, int Width, int Height)
{
    public int Right => Left + Width;
    public int Bottom => Top + Height;
}

/// <summary>Lo que Muse señala en la pantalla (<c>screen.point</c>): dónde, con qué texto y cuánto dura.</summary>
public sealed record PointMark(int Id, Box Target, string Text, int Seconds)
{
    public const double Gap = 5, Line = 3.5, Glow = 14, Round = 9;       // el recuadro, en píxeles a escala 100 %
    public const double Tail = 10, Margin = 8;                          // la punta del letrero y lo que se aparta del filo

    /// <summary>La marca que cuenta el motor; null si el mensaje no se entiende o la quita.</summary>
    public static PointMark? Parse(JsonElement message)
    {
        int Number(string name) =>
            message.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.Number && value.TryGetInt32(out var number) ? number : 0;
        var target = new Box(Number("left"), Number("top"), Number("width"), Number("height"));
        if (target.Width < 1 || target.Height < 1 || message.TryGetProperty("off", out _))
        {
            return null;
        }
        return new(Number("id"), target, ActivityEntry.Text(message, "text"), Math.Clamp(Number("seconds"), 2, 30));
    }

    /// <summary>Dónde va el letrero: debajo de lo señalado; si no cabe, encima; si tampoco, dentro. Nunca fuera de la pantalla.</summary>
    /// <param name="width">El ancho del letrero.</param>
    /// <param name="height">Su alto, sin contar la punta.</param>
    /// <returns>El sitio, y hacia dónde va la punta: -1 arriba, 1 abajo, 0 sin punta.</returns>
    public static (Box Place, int Tail) Label(Box target, int width, int height, Box screen, double scale)
    {
        int away = (int)Math.Ceiling((Gap + Line + Tail + 2) * scale), margin = (int)Math.Ceiling(Margin * scale);
        var left = Math.Clamp(target.Left + target.Width / 2 - width / 2, screen.Left + margin,
            Math.Max(screen.Left + margin, screen.Right - margin - width));
        if (target.Bottom + away + height <= screen.Bottom - margin)
        {
            return (new(left, target.Bottom + away, width, height), -1);
        }
        if (target.Top - away - height >= screen.Top + margin)
        {
            return (new(left, target.Top - away - height, width, height), 1);
        }
        return (new(left, Math.Min(target.Bottom, screen.Bottom) - margin - height, width, height), 0);
    }

    /// <summary>A qué distancia está un punto del filo de un rectángulo de esquinas redondas: negativa, dentro.</summary>
    public static double Distance(double x, double y, double left, double top, double width, double height, double round)
    {
        var dx = Math.Abs(x - left - width / 2) - width / 2 + round;
        var dy = Math.Abs(y - top - height / 2) - height / 2 + round;
        return Math.Sqrt(Math.Pow(Math.Max(dx, 0), 2) + Math.Pow(Math.Max(dy, 0), 2)) + Math.Min(Math.Max(dx, dy), 0) - round;
    }

    /// <summary>Lo opaco que es el recuadro a esa distancia de su filo: una línea y un resplandor por fuera. Por dentro, nada.</summary>
    public static double Frame(double distance, double scale)
    {
        if (distance < -0.5)
        {
            return 0;
        }
        var line = Line * scale;
        if (distance <= line)
        {
            return Math.Min(1, distance + 0.5);
        }
        var rest = 1 - (distance - line) / ((Glow - Line) * scale);
        return rest <= 0 ? 0 : 0.55 * rest * rest;
    }

    /// <summary>Un color con su opacidad, como lo quiere Windows: ya multiplicado por ella.</summary>
    public static int Color(double alpha, int red, int green, int blue) =>
        (int)(alpha * 255) << 24 | (int)(alpha * red) << 16 | (int)(alpha * green) << 8 | (int)(alpha * blue);
}
