using System.Runtime.InteropServices.WindowsRuntime;
using Windows.Graphics.Imaging;
using Windows.Media.Editing;
using Windows.Storage;
using Windows.Storage.Streams;

namespace MuseWindows;

/// <summary>Abre la imagen y la animación del Muse del dueño, con los códecs de Windows, y saca solo la figura.</summary>
internal static class MusePicture
{
    public const int CursorSize = 160;              // el del cursor a escala 300 %
    private const int MaxFrames = 72;
    private const double FrameMs = 90;

    /// <summary>La imagen fija. Ninguna si Windows no sabe abrirla.</summary>
    public static async Task<Sprite[]> Still(byte[] image, int size = CursorSize)
    {
        try
        {
            using var stream = new InMemoryRandomAccessStream();
            await stream.WriteAsync(image.AsBuffer());
            return CursorArt.Fit([await Figure(stream, Source(size))], size);
        }
        catch (Exception error)
        {
            Paths.LogAppNote($"The picture of the Muse could not be opened: {error.GetType().Name}");
            return [];
        }
    }

    /// <summary>La animación, en cuadros. El vídeo pasa por un archivo temporal, que se borra al momento.</summary>
    public static async Task<(Sprite[] Frames, double FrameMs)> Clip(byte[] video, int size = CursorSize)
    {
        var path = Path.Combine(Path.GetTempPath(), $"zendrhax-link-{Guid.NewGuid():N}.mp4");
        try
        {
            await File.WriteAllBytesAsync(path, video);
            var composition = new MediaComposition();
            composition.Clips.Add(await MediaClip.CreateFromFileAsync(await StorageFile.GetFileFromPathAsync(path)));
            var lasts = composition.Duration.TotalMilliseconds;
            var count = (int)Math.Clamp(lasts / FrameMs, 1, MaxFrames);
            var times = Enumerable.Range(0, count).Select(at => TimeSpan.FromMilliseconds(at * FrameMs)).ToArray();
            var frames = new List<Sprite>();
            foreach (var picture in await composition.GetThumbnailsAsync(times, (int)Source(size), 0, VideoFramePrecision.NearestFrame))
            {
                using (picture)
                {
                    frames.Add(await Figure(picture, Source(size)));
                }
            }
            return (CursorArt.Fit(frames, size), FrameMs);
        }
        catch (Exception error)
        {
            Paths.LogAppNote($"The animation of the Muse could not be opened: {error.GetType().Name}");
            return ([], FrameMs);
        }
        finally
        {
            try { File.Delete(path); }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
        }
    }

    /// <summary>El icono de la app, por si ese Muse no tiene imagen o aún no ha llegado.</summary>
    public static async Task<Sprite[]> Icon(int size)
    {
        try
        {
            using var stream = new InMemoryRandomAccessStream();
            await stream.WriteAsync((await File.ReadAllBytesAsync(Paths.Icon)).AsBuffer());
            stream.Seek(0);
            var decoder = await BitmapDecoder.CreateAsync(stream);
            BitmapFrame? best = null;       // un .ico trae el dibujo en varios tamaños
            for (uint at = 0; at < decoder.FrameCount; at++)
            {
                var frame = await decoder.GetFrameAsync(at);
                best = best is null || frame.PixelWidth > best.PixelWidth ? frame : best;
            }
            var pixels = await best!.GetPixelDataAsync(BitmapPixelFormat.Bgra8, BitmapAlphaMode.Straight, new BitmapTransform(),
                ExifOrientationMode.IgnoreExifOrientation, ColorManagementMode.DoNotColorManage);
            return CursorArt.Fit([CursorArt.Figure(pixels.DetachPixelData(), (int)best.PixelWidth, (int)best.PixelHeight)], size);
        }
        catch (Exception error)
        {
            Paths.LogAppNote($"The icon could not be opened: {error.GetType().Name}");
            return [];
        }
    }

    /// <summary>Alrededor de la figura hay aire que luego se recorta: se abre algo más grande de lo que se va a ver.</summary>
    private static uint Source(int size) => (uint)Math.Clamp(size * 1.6, 256, 720);

    private static async Task<Sprite> Figure(IRandomAccessStream stream, uint source)
    {
        stream.Seek(0);
        var decoder = await BitmapDecoder.CreateAsync(stream);
        var shrink = Math.Min(1, source / (double)Math.Max(decoder.PixelWidth, decoder.PixelHeight));
        uint width = Math.Max(1, (uint)(decoder.PixelWidth * shrink)), height = Math.Max(1, (uint)(decoder.PixelHeight * shrink));
        var pixels = await decoder.GetPixelDataAsync(BitmapPixelFormat.Bgra8, BitmapAlphaMode.Straight,
            new BitmapTransform { ScaledWidth = width, ScaledHeight = height, InterpolationMode = BitmapInterpolationMode.Fant },
            ExifOrientationMode.IgnoreExifOrientation, ColorManagementMode.DoNotColorManage);
        return CursorArt.Figure(pixels.DetachPixelData(), (int)width, (int)height);
    }
}
