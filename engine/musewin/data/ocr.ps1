# Entrada PNG en memoria. Solo se devuelve texto, sin escribir la imagen en disco.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and
    $_.GetParameters().Count -eq 1 -and $_.GetGenericArguments().Count -eq 1
} | Select-Object -First 1
function Get-OperationResult($operation, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    $task.GetAwaiter().GetResult()
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) { exit 3 }
$bytes = New-Object System.IO.MemoryStream
[Console]::OpenStandardInput().CopyTo($bytes)
$bytes.Position = 0
$inputStream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($bytes)
$decoder = Get-OperationResult ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($inputStream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Get-OperationResult ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$result = Get-OperationResult ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
foreach ($line in $result.Lines) {
    # Delante, donde esta en pixeles de la imagen: izquierda, arriba, ancho y alto. Dos botones a la misma
    # altura salen en una sola linea: un hueco grande entre palabras la parte.
    $words = @(); $left = 0.0; $top = 0.0; $right = 0.0; $bottom = 0.0
    foreach ($word in $line.Words) {
        $box = $word.BoundingRect
        if ($words.Count -and ($box.X - $right) -gt 1.6 * ($bottom - $top)) {
            [Console]::WriteLine("$([int]$left),$([int]$top),$([int]($right - $left)),$([int]($bottom - $top)) $($words -join ' ')")
            $words = @()
        }
        if (-not $words.Count) { $left = $box.X; $top = $box.Y; $right = 0.0; $bottom = 0.0 }
        $words += $word.Text
        $left = [Math]::Min($left, $box.X); $top = [Math]::Min($top, $box.Y)
        $right = [Math]::Max($right, $box.X + $box.Width); $bottom = [Math]::Max($bottom, $box.Y + $box.Height)
    }
    if ($words.Count) {
        [Console]::WriteLine("$([int]$left),$([int]$top),$([int]($right - $left)),$([int]($bottom - $top)) $($words -join ' ')")
    }
}
