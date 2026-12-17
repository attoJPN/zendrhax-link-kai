using Windows.Graphics.Imaging;
using Windows.Storage.Streams;

namespace MuseWindows;

/// <summary>
/// Una imagen del dueño, lista para mandarla al chat. Siempre se vuelve a guardar desde sus puntos: así cabe en lo que
/// admite Muse y no viaja nada de lo que una foto lleva dentro, como el sitio donde se hizo o el modelo de la cámara.
/// </summary>
public static class ChatPicture
{
    private const int MaxBytes = 2 * 1024 * 1024;       // el tope de Meta para una imagen
    private const uint MaxEdge = 2048;

    public static readonly string[] Types = [".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic", ".tif", ".tiff"];

    /// <summary>PNG, o JPEG si en PNG no cabe. Null si Windows no sabe abrirla.</summary>
    public static async Task<byte[]?> ReadyAsync(IRandomAccessStream source)
    {
        var decoder = await BitmapDecoder.CreateAsync(source);
        uint wide = decoder.PixelWidth, high = decoder.PixelHeight;
        var smaller = Math.Min(1.0, (double)MaxEdge / Math.Max(wide, high));
        foreach (var (edge, quality) in new[] { (1.0, 0f), (1.0, 0.9f), (1.0, 0.75f), (0.6, 0.75f), (0.4, 0.6f) })
        {
            var shrink = new BitmapTransform
            {
                ScaledWidth = Math.Max(1, (uint)Math.Round(wide * smaller * edge)),
                ScaledHeight = Math.Max(1, (uint)Math.Round(high * smaller * edge)),
                InterpolationMode = BitmapInterpolationMode.Fant,
            };
            using var pixels = await decoder.GetSoftwareBitmapAsync(BitmapPixelFormat.Bgra8,
                quality > 0 ? BitmapAlphaMode.Ignore : BitmapAlphaMode.Premultiplied, shrink,
                ExifOrientationMode.RespectExifOrientation, ColorManagementMode.ColorManageToSRgb);
            using var target = new InMemoryRandomAccessStream();
            var encoder = quality > 0
                ? await BitmapEncoder.CreateAsync(BitmapEncoder.JpegEncoderId, target,
                    new BitmapPropertySet { ["ImageQuality"] = new(quality, Windows.Foundation.PropertyType.Single) })
                : await BitmapEncoder.CreateAsync(BitmapEncoder.PngEncoderId, target);
            encoder.SetSoftwareBitmap(pixels);
            await encoder.FlushAsync();
            if (target.Size is > 0 and <= MaxBytes)
            {
                target.Seek(0);
                var bytes = new byte[target.Size];
                using var reader = new DataReader(target);
                await reader.LoadAsync((uint)bytes.Length);
                reader.ReadBytes(bytes);
                return bytes;
            }
        }
        return null;
    }
}
