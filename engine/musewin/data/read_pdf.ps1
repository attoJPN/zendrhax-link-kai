# El texto de unas paginas de un PDF, leido con el reconocimiento de texto de Windows.
#
# Windows sabe dibujar un PDF pero no dar su texto, asi que cada pagina se dibuja en memoria y se lee como una
# foto. El archivo entra por la entrada estandar, ya leido por el motor: aqui no se abre ninguna ruta ni se
# escribe nada en disco. Sale una linea JSON: cuantas paginas tiene y el texto de las pedidas.
#
# Codigos de salida: 2, no se pudo abrir; 3, PDF con contrasena; 4, esa pagina no existe (la linea de error dice
# cuantas hay); 6, Windows no tiene reconocimiento de texto para los idiomas del usuario.
param(
    [int]$First = 1,
    [int]$Count = 1,
    [int]$Side = 2600
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType=WindowsRuntime]
[void][Windows.Data.Pdf.PdfPageRenderOptions, Windows.Data.Pdf, ContentType=WindowsRuntime]
[void][Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$methods = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
$asTask = $methods | Where-Object { $_.IsGenericMethodDefinition -and $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$asAction = $methods | Where-Object { -not $_.IsGenericMethodDefinition -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' } | Select-Object -First 1
function Wait-Result($operation, $type) { $asTask.MakeGenericMethod($type).Invoke($null, @($operation)).GetAwaiter().GetResult() }
function Wait-Done($action) { [void]$asAction.Invoke($null, @($action)).GetAwaiter().GetResult() }
function Stop-With($code, $text) { [Console]::Error.WriteLine($text); exit $code }

$bytes = New-Object System.IO.MemoryStream
[Console]::OpenStandardInput().CopyTo($bytes)
$bytes.Position = 0
$source = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($bytes)
try { $document = Wait-Result ([Windows.Data.Pdf.PdfDocument]::LoadFromStreamAsync($source)) ([Windows.Data.Pdf.PdfDocument]) }
catch {
    # 0x8007052B: la contrasena no vale, que es lo que dice Windows de un PDF protegido.
    if ("$($_.Exception.InnerException.HResult)" -eq '-2147023573' -or "$($_.Exception.HResult)" -eq '-2147023573') { Stop-With 3 'password' }
    Stop-With 2 'not a PDF'
}
$pages = [int]$document.PageCount
if ($First -lt 1 -or $First -gt $pages) { Stop-With 4 "pages=$pages" }
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) { Stop-With 6 'no text recognition' }
# El reconocimiento de Windows no admite fotos de mas lado que este.
$limit = [Math]::Min($Side, [int][Windows.Media.Ocr.OcrEngine]::MaxImageDimension)

$read = @()
$last = [Math]::Min($pages, $First + [Math]::Max(1, $Count) - 1)
for ($number = $First; $number -le $last; $number++) {
    $sheet = $document.GetPage($number - 1)
    $wide = [double]$sheet.Size.Width; $high = [double]$sheet.Size.Height
    $scale = $limit / [Math]::Max($wide, $high)
    $options = New-Object Windows.Data.Pdf.PdfPageRenderOptions
    $options.DestinationWidth = [uint32][Math]::Max(1, [Math]::Round($wide * $scale))
    $options.DestinationHeight = [uint32][Math]::Max(1, [Math]::Round($high * $scale))
    $drawn = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    Wait-Done ($sheet.RenderToStreamAsync($drawn, $options))
    $drawn.Seek(0)
    $decoder = Wait-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($drawn)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Wait-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result = Wait-Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $lines = @(foreach ($line in $result.Lines) { $line.Text })
    $read += @{ page = $number; text = ($lines -join "`n") }
    $bitmap.Dispose(); $drawn.Dispose(); $sheet.Dispose()
}
[Console]::WriteLine((@{ pages = $pages; read = @($read); language = "$($engine.RecognizerLanguage.LanguageTag)" } | ConvertTo-Json -Compress -Depth 4))
