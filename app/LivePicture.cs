namespace MuseWindows;

/// <summary>
/// De un cuadro del vídeo en directo de Muse (la videollamada) al dibujo que lleva la mascota. Aquí solo hay cuentas:
/// el vídeo lo abre <c>LiveVideo</c> y lo pone en pantalla <c>DeskMascot</c>.
/// </summary>
public static class LivePicture
{
    /// <summary>La parte del cuadro donde está la figura, de arriba abajo: el resto es aire. Siempre la misma, o la
    /// figura bailaría de un cuadro a otro.</summary>
    public const double Top = 0.15, Bottom = 0.88;

    /// <summary>El recorte, en líneas del vídeo, y el tamaño al que se encoge para una mascota de ese lado.</summary>
    public static (int CropTop, int CropHeight, int Width, int Height) Fit(int width, int height, int side)
    {
        int top = (int)(height * Top), high = Math.Max(1, (int)(height * Bottom) - top);
        var shrink = side / (double)Math.Max(width, high);
        return (top, high, Math.Clamp((int)Math.Round(width * shrink), 1, side), Math.Clamp((int)Math.Round(high * shrink), 1, side));
    }

    /// <summary>
    /// Un cuadro NV12 (la luz, línea a línea, y detrás el color a media resolución) recortado y encogido a BGRA opaco.
    /// </summary>
    /// <param name="stride">Bytes por línea en el cuadro, que puede traer relleno a la derecha.</param>
    /// <param name="rows">Líneas de luz que trae el cuadro (las del vídeo, o más si viene con relleno abajo).</param>
    public static byte[] Bgra(byte[] nv12, int stride, int rows, int width, int cropTop, int cropHeight, int outWidth, int outHeight)
    {
        if (stride < width || width < 1 || cropTop < 0 || cropHeight < 1 || cropTop + cropHeight > rows
            || nv12.Length < stride * rows + stride * ((rows + 1) / 2))
        {
            throw new InvalidDataException("The frame is shorter than it says");
        }
        var bgra = new byte[outWidth * outHeight * 4];
        var colour = stride * rows;
        for (var y = 0; y < outHeight; y++)
        {
            int top = cropTop + y * cropHeight / outHeight, bottom = Math.Max(top + 1, cropTop + (y + 1) * cropHeight / outHeight);
            for (var x = 0; x < outWidth; x++)
            {
                int left = x * width / outWidth, right = Math.Max(left + 1, (x + 1) * width / outWidth);
                var light = 0;
                for (var row = top; row < bottom; row++)
                {
                    for (var at = row * stride + left; at < row * stride + right; at++)
                    {
                        light += nv12[at];
                    }
                }
                light /= (bottom - top) * (right - left);
                var tint = colour + (top + bottom - 1) / 2 / 2 * stride + (left + right - 1) / 2 / 2 * 2;
                // Vídeo de rango corto (16 es negro, 235 blanco), que es como lo manda Muse.
                int c = 298 * (light - 16) + 128, u = nv12[tint] - 128, v = nv12[tint + 1] - 128, to = (y * outWidth + x) * 4;
                bgra[to] = (byte)Math.Clamp((c + 516 * u) >> 8, 0, 255);
                bgra[to + 1] = (byte)Math.Clamp((c - 100 * u - 208 * v) >> 8, 0, 255);
                bgra[to + 2] = (byte)Math.Clamp((c + 409 * v) >> 8, 0, 255);
                bgra[to + 3] = 255;
            }
        }
        return bgra;
    }

    /// <summary>La figura de ese cuadro, sin su fondo y de pie en un cuadrado de <paramref name="side"/>: como las
    /// demás animaciones de la mascota, para que no cambie de sitio ni de tamaño al empezar a hablar.</summary>
    /// <param name="ground">El fondo del vídeo, que se averigua con el primer cuadro que lo tenga liso y ya no cambia
    /// en toda la llamada (0 al empezar): la figura mueve los brazos y a ratos toca el borde.</param>
    public static Sprite Figure(byte[] nv12, int stride, int rows, int width, int height, int side, ref int ground)
    {
        var (top, high, wide, tall) = Fit(width, height, side);
        var bgra = Bgra(nv12, stride, rows, width, top, high, wide, tall);
        ground = ground != 0 ? ground : CursorArt.PlainGround(bgra, wide, tall);
        return CursorArt.Stand([CursorArt.Figure(bgra, wide, tall, ground)], side)[0];
    }

    /// <summary>Si ese trozo de vídeo trae un cuadro entero (clave): por uno así hay que empezar.</summary>
    public static bool IsKey(ReadOnlySpan<byte> unit)
    {
        for (var at = 0; at + 3 < unit.Length; at++)
        {
            if (unit[at] == 0 && unit[at + 1] == 0 && unit[at + 2] == 1 && (unit[at + 3] & 0x1F) == 5)
            {
                return true;
            }
        }
        return false;
    }
}
