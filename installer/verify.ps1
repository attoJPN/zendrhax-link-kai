# Comprueba que un instalador de Zendrhax Link descargado a mano lo firmó su autor.
# Checks that a Zendrhax Link installer you downloaded was signed by its author.
#
#   powershell -ExecutionPolicy Bypass -File verify.ps1 ZendrhaxLink-Setup-0.1.81.exe
#
# El .sig de la misma versión tiene que estar al lado del instalador. No instala ni abre nada.
# The .sig of the same version must be next to the installer. It installs and opens nothing.
#
# Es la misma firma que la app comprueba al actualizarse (app\Updater.cs). No es una firma de Windows
# (Authenticode): SmartScreen avisará igual. Y vale lo que valga esta copia del script: si la bajas del mismo
# sitio y a la vez que el instalador, quien hubiera cambiado uno pudo cambiar el otro.
param([Parameter(Mandatory = $true)][string]$Installer)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# La misma que app\UpdateKey.cs; una prueba comprueba que no se separan.
$public = 'MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEASeuRi3XjLVATs2jP4m/oB25b6J5frcLpEeS5YIHNj/oP4X++qaO5E4SW/Nc6l0vOFz2N6Qg5AsFJz4sI3t2EA=='

function Stop-Bad([string]$es, [string]$en) {
    Write-Host "NO VÁLIDO. $es" -ForegroundColor Red
    Write-Host "NOT VALID. $en" -ForegroundColor Red
    exit 1
}

$file = (Resolve-Path -LiteralPath $Installer).ProviderPath
$name = [IO.Path]::GetFileName($file)
if ($name -notmatch '^ZendrhaxLink-Setup-\d+\.\d+\.\d+\.exe$') {
    Stop-Bad 'La firma incluye el nombre: devuélvele el original, como ZendrhaxLink-Setup-0.1.81.exe.' `
             'The signature covers the name: give it back the original one, like ZendrhaxLink-Setup-0.1.81.exe.'
}
if (-not (Test-Path -LiteralPath "$file.sig")) {
    Stop-Bad "Falta $name.sig junto al instalador; se descarga de la misma página." `
             "$name.sig is missing next to the installer; download it from the same page."
}

$good = $false
try {
    $signature = [Convert]::FromBase64String([IO.File]::ReadAllText("$file.sig").Trim())
    $sha = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($file)
    try { $hash = ([BitConverter]::ToString($sha.ComputeHash($stream)) -replace '-', '').ToLowerInvariant() }
    finally { $stream.Dispose() }
    $signed = [Text.Encoding]::UTF8.GetBytes("zendrhax-link-update`n$name`n$hash")
    # Windows PowerShell 5.1 no lee la clave en su formato estándar: se le da como la quiere CNG
    # ("ECS1", 32 y los 64 bytes del punto, que son los últimos de la clave).
    $spki = [Convert]::FromBase64String($public)
    [byte[]]$blob = [byte[]](0x45, 0x43, 0x53, 0x31, 32, 0, 0, 0) + $spki[($spki.Length - 64)..($spki.Length - 1)]
    $cng = [Security.Cryptography.CngKey]::Import($blob, [Security.Cryptography.CngKeyBlobFormat]::EccPublicBlob)
    $key = New-Object Security.Cryptography.ECDsaCng($cng)
    $good = $key.VerifyData($signed, $signature, [Security.Cryptography.HashAlgorithmName]::SHA256)
}
catch [FormatException] { $good = $false }
catch [Security.Cryptography.CryptographicException] { $good = $false }
if (-not $good) {
    Stop-Bad 'La firma no corresponde a este archivo. No lo abras.' 'The signature does not match this file. Do not open it.'
}

Write-Host "CORRECTO: $name lo firmó el autor de Zendrhax Link." -ForegroundColor Green
Write-Host "OK: $name was signed by the author of Zendrhax Link." -ForegroundColor Green
Write-Host "SHA-256: $hash"
exit 0
