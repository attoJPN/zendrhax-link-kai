# Una imagen o una pagina de un PDF, lista para que Muse la mire: reducida, sobre blanco y en JPEG.
#
# El archivo entra por la entrada estandar, ya leido por el motor: aqui no se abre ninguna ruta ni se escribe nada
# en disco. Sale una linea JSON con la foto en base64 y sus medidas. La foto se dibuja de nuevo, asi que no lleva
# los datos que el archivo guardaba dentro (donde y con que se hizo).
#
# Codigos de salida: 2, no se pudo abrir (no es una imagen, esta danada o falta su codec); 3, PDF con contrasena;
# 4, esa pagina no existe (la linea de error dice cuantas hay); 5, el recorte queda vacio.
param(
    [switch]$Pdf,
    [int]$Page = 1,
    [int]$MaxSide = 2000,
    [int]$MaxBytes = 1900000,
    [double]$Left = 0, [double]$Top = 0, [double]$Right = 100, [double]$Bottom = 100
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
Add-Type -AssemblyName System.Drawing
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapEncoder, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapFrame, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapTransform, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.PixelDataProvider, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType=WindowsRuntime]
[void][Windows.Data.Pdf.PdfPageRenderOptions, Windows.Data.Pdf, ContentType=WindowsRuntime]
[void][Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$methods = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
$asTask = $methods | Where-Object { $_.IsGenericMethodDefinition -and $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$asAction = $methods | Where-Object { -not $_.IsGenericMethodDefinition -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' } | Select-Object -First 1
function Wait-Result($operation, $type) { $asTask.MakeGenericMethod($type).Invoke($null, @($operation)).GetAwaiter().GetResult() }
function Wait-Done($action) { [void]$asAction.Invoke($null, @($action)).GetAwaiter().GetResult() }
function Stop-With($code, $text) { [Console]::Error.WriteLine($text); exit $code }
# Cuanto se puede dibujar de una vez sin llenar la memoria.
$MaxDrawn = 24000000

$bytes = New-Object System.IO.MemoryStream
[Console]::OpenStandardInput().CopyTo($bytes)
$bytes.Position = 0
$source = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($bytes)
$drawn = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
$share = [Math]::Max(($Right - $Left), ($Bottom - $Top)) / 100.0
if ($share -le 0) { Stop-With 5 'the area is empty' }

if ($Pdf) {
    try { $document = Wait-Result ([Windows.Data.Pdf.PdfDocument]::LoadFromStreamAsync($source)) ([Windows.Data.Pdf.PdfDocument]) }
    catch {
        # 0x8007052B: la contrasena no vale, que es lo que dice Windows de un PDF protegido.
        if ("$($_.Exception.InnerException.HResult)" -eq '-2147023573' -or "$($_.Exception.HResult)" -eq '-2147023573') { Stop-With 3 'password' }
        Stop-With 2 'not a PDF'
    }
    $pages = [int]$document.PageCount
    if ($Page -lt 1 -or $Page -gt $pages) { Stop-With 4 "pages=$pages" }
    $sheet = $document.GetPage($Page - 1)
    $wide = [double]$sheet.Size.Width; $high = [double]$sheet.Size.Height
    $scale = $MaxSide / ([Math]::Max($wide * ($Right - $Left), $high * ($Bottom - $Top)) / 100.0)
    $scale = [Math]::Min($scale, [Math]::Sqrt($MaxDrawn / ($wide * $high)))
    $options = New-Object Windows.Data.Pdf.PdfPageRenderOptions
    $options.DestinationWidth = [uint32][Math]::Max(1, [Math]::Round($wide * $scale))
    $options.DestinationHeight = [uint32][Math]::Max(1, [Math]::Round($high * $scale))
    Wait-Done ($sheet.RenderToStreamAsync($drawn, $options))
    $fullWide = [int][Math]::Round($wide); $fullHigh = [int][Math]::Round($high)
} else {
    try {
        $decoder = Wait-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($source)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $pages = [int]$decoder.FrameCount
        if ($Page -lt 1 -or $Page -gt $pages) { Stop-With 4 "pages=$pages" }
        $frame = Wait-Result ($decoder.GetFrameAsync([uint32]($Page - 1))) ([Windows.Graphics.Imaging.BitmapFrame])
        # Las medidas ya giradas, como se ve la foto; las de escalar van sin girar.
        $fullWide = [int]$frame.OrientedPixelWidth; $fullHigh = [int]$frame.OrientedPixelHeight
        $scale = $MaxSide / ([Math]::Max($fullWide * ($Right - $Left), $fullHigh * ($Bottom - $Top)) / 100.0)
        $scale = [Math]::Min(1.0, [Math]::Min($scale, [Math]::Sqrt($MaxDrawn / ([double]$fullWide * $fullHigh))))
        $transform = New-Object Windows.Graphics.Imaging.BitmapTransform
        $transform.ScaledWidth = [uint32][Math]::Max(1, [Math]::Round($frame.PixelWidth * $scale))
        $transform.ScaledHeight = [uint32][Math]::Max(1, [Math]::Round($frame.PixelHeight * $scale))
        $transform.InterpolationMode = [Windows.Graphics.Imaging.BitmapInterpolationMode]::Fant
        $pixels = Wait-Result ($frame.GetPixelDataAsync(
            [Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Straight, $transform,
            [Windows.Graphics.Imaging.ExifOrientationMode]::RespectExifOrientation,
            [Windows.Graphics.Imaging.ColorManagementMode]::ColorManageToSRgb)) ([Windows.Graphics.Imaging.PixelDataProvider])
        $turned = $frame.OrientedPixelWidth -ne $frame.PixelWidth
        $outWide = if ($turned) { $transform.ScaledHeight } else { $transform.ScaledWidth }
        $outHigh = if ($turned) { $transform.ScaledWidth } else { $transform.ScaledHeight }
        $encoder = Wait-Result ([Windows.Graphics.Imaging.BitmapEncoder]::CreateAsync([Windows.Graphics.Imaging.BitmapEncoder]::PngEncoderId, $drawn)) ([Windows.Graphics.Imaging.BitmapEncoder])
        $encoder.SetPixelData([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Straight,
                              [uint32]$outWide, [uint32]$outHigh, 96, 96, $pixels.DetachPixelData())
        Wait-Done ($encoder.FlushAsync())
    } catch { Stop-With 2 'not a picture' }
}

# Sobre blanco (un dibujo con fondo transparente se veria negro), solo el trozo pedido, y en JPEG hasta que quepa.
$drawn.Seek(0)
$whole = [System.Drawing.Image]::FromStream([System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($drawn))
$x = [int][Math]::Floor($whole.Width * $Left / 100.0); $y = [int][Math]::Floor($whole.Height * $Top / 100.0)
$w = [int][Math]::Ceiling($whole.Width * $Right / 100.0) - $x; $h = [int][Math]::Ceiling($whole.Height * $Bottom / 100.0) - $y
if ($w -lt 1 -or $h -lt 1) { Stop-With 5 'the area is empty' }
$fit = [Math]::Min(1.0, $MaxSide / [double][Math]::Max($w, $h))
$jpeg = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' } | Select-Object -First 1
$quality = 88
while ($true) {
    $tw = [Math]::Max(1, [int][Math]::Round($w * $fit)); $th = [Math]::Max(1, [int][Math]::Round($h * $fit))
    $canvas = New-Object System.Drawing.Bitmap $tw, $th, ([System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $pen = [System.Drawing.Graphics]::FromImage($canvas)
    $pen.Clear([System.Drawing.Color]::White)
    $pen.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $pen.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $edges = New-Object System.Drawing.Imaging.ImageAttributes
    $edges.SetWrapMode([System.Drawing.Drawing2D.WrapMode]::TileFlipXY)
    $pen.DrawImage($whole, (New-Object System.Drawing.Rectangle 0, 0, $tw, $th), $x, $y, $w, $h, [System.Drawing.GraphicsUnit]::Pixel, $edges)
    $pen.Dispose()
    $settings = New-Object System.Drawing.Imaging.EncoderParameters 1
    $settings.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality), ([long]$quality)
    $out = New-Object System.IO.MemoryStream
    $canvas.Save($out, $jpeg, $settings)
    $canvas.Dispose()
    if ($out.Length -le $MaxBytes -or ($tw -le 64 -and $th -le 64)) { break }
    if ($quality -gt 60) { $quality -= 14 } else { $fit *= 0.8 }
}
$told = '{{"width":{0},"height":{1},"full_width":{2},"full_height":{3},"pages":{4},"image":"{5}"}}' -f $tw, $th, $fullWide, $fullHigh, $pages, [Convert]::ToBase64String($out.ToArray())
[Console]::Out.WriteLine($told)
