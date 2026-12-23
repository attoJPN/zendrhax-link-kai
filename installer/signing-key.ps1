# La clave que firma las actualizaciones de Zendrhax Link.
#
# La app solo instala una actualización si su instalador viene firmado con esta clave. Quien entre en la
# cuenta de GitHub no puede publicar una versión que se instale sola: le falta la clave, que no está en
# GitHub sino en este PC (cifrada para tu usuario de Windows) y en tu copia de seguridad (cifrada con tu
# contraseña).
#
#   pwsh -File installer\signing-key.ps1              crea la clave (una sola vez)
#   pwsh -File installer\signing-key.ps1 -Restore F   la recupera de la copia F en este PC o en otro
#   pwsh -File installer\signing-key.ps1 -Sign F      firma el nombre y la huella de F (lo usa build.ps1): deja F.sig
#
# Nunca muestra ni guarda la clave privada sin cifrar.
param(
    [string]$Restore,
    [string]$Sign
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($PSVersionTable.PSVersion.Major -lt 7) { throw 'Ejecútalo con PowerShell 7: pwsh -File installer\signing-key.ps1' }

$root = Split-Path $PSScriptRoot -Parent
$store = Join-Path $env:USERPROFILE '.zendrhax-signing'
$keyFile = Join-Path $store 'update-key.dpapi'
$publicFile = Join-Path $root 'app\UpdateKey.cs'

function Save-Private([byte[]]$pkcs8) {
    # Cifrada con DPAPI: solo tu usuario de Windows, en este PC, puede descifrarla.
    New-Item -ItemType Directory -Force $store | Out-Null
    $secure = ConvertTo-SecureString ([Convert]::ToBase64String($pkcs8)) -AsPlainText -Force
    Set-Content -Path $keyFile -Value (ConvertFrom-SecureString $secure) -Encoding ascii -NoNewline
}

function Read-Private {
    if (-not (Test-Path $keyFile)) {
        throw "No hay clave de firma en este PC ($keyFile). Créala o recupérala: pwsh -File installer\signing-key.ps1 [-Restore copia]"
    }
    $secure = ConvertTo-SecureString (Get-Content $keyFile -Raw)
    $key = [System.Security.Cryptography.ECDsa]::Create()
    $key.ImportPkcs8PrivateKey([Convert]::FromBase64String([Net.NetworkCredential]::new('', $secure).Password), [ref]0)
    return $key
}

function Public-Of($key) { [Convert]::ToBase64String($key.ExportSubjectPublicKeyInfo()) }

function Embedded-Public {
    if (-not (Test-Path $publicFile)) { return '' }
    $match = [regex]::Match((Get-Content $publicFile -Raw), 'Public = "([^"]*)"')
    if ($match.Success) { return $match.Groups[1].Value } else { return '' }
}

function Write-Public([string]$public) {
    $text = @"
namespace MuseWindows;

/// <summary>
/// La parte pública de la clave que firma las actualizaciones (installer\signing-key.ps1). La app solo
/// instala un instalador cuya firma se comprueba con ella. Cambiarla deja de aceptar las versiones
/// firmadas con la anterior: solo se cambia si la clave se pierde o se roba.
/// </summary>
internal static class UpdateKey
{
    public const string Public = "$public";
}
"@
    Set-Content -Path $publicFile -Value $text -Encoding utf8
    # verify.ps1 lleva la misma clave escrita: si no se actualiza a la vez, comprueba con la anterior
    # y rechaza lo recién firmado (Kai: la clave de upstream quedó ahí tras generar la de Kai).
    $verifyFile = Join-Path $PSScriptRoot 'verify.ps1'
    if (Test-Path $verifyFile) {
        $verify = [IO.File]::ReadAllText($verifyFile)
        $updated = [regex]::Replace($verify, "(?m)^\$public = '[^']*'", "`$public = '$public'")
        if ($updated -ne $verify) {
            # Con BOM: lo lee Windows PowerShell 5.1.
            [IO.File]::WriteAllText($verifyFile, $updated, [Text.UTF8Encoding]::new($true))
        }
    }
}

function Read-Password([string]$prompt) {
    $secure = Read-Host $prompt -AsSecureString
    return [Net.NetworkCredential]::new('', $secure).Password
}

if ($Sign) {
    $key = Read-Private
    if ((Public-Of $key) -ne (Embedded-Public)) {
        throw 'La clave de este PC no es la que lleva la app (app\UpdateKey.cs). No se firma.'
    }
    # Se firma el nombre (con su versión) y la huella: igual que lo comprueba Updater.SignedText.
    $file = (Resolve-Path $Sign).Path
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash.ToLowerInvariant()
    $text = [Text.Encoding]::UTF8.GetBytes("zendrhax-link-update`n" + [IO.Path]::GetFileName($file) + "`n" + $hash)
    $signature = $key.SignData($text, [System.Security.Cryptography.HashAlgorithmName]::SHA256)
    Set-Content -Path "$Sign.sig" -Value ([Convert]::ToBase64String($signature)) -Encoding ascii -NoNewline
    Write-Host "署名完了 / Signed: $Sign.sig"
    exit 0
}

if ($Restore) {
    $text = Get-Content $Restore -Raw
    $body = ($text -split "`n" | Where-Object { $_ -notmatch '^(-----|#)' -and $_.Trim() }) -join ''
    $password = Read-Password 'Contraseña de la copia'
    $key = [System.Security.Cryptography.ECDsa]::Create()
    $key.ImportEncryptedPkcs8PrivateKey($password, [Convert]::FromBase64String($body), [ref]0)
    $embedded = Embedded-Public
    if ($embedded -and (Public-Of $key) -ne $embedded) {
        throw 'Esta copia no es la clave que lleva la app (app\UpdateKey.cs). No se guarda.'
    }
    Save-Private $key.ExportPkcs8PrivateKey()
    if (-not $embedded) { Write-Public (Public-Of $key) }
    Write-Host 'Clave recuperada y guardada cifrada para tu usuario en este PC.'
    exit 0
}

if ((Test-Path $keyFile) -or (Embedded-Public)) {
    throw 'Ya hay una clave de firma (en este PC o en la app). No se crea otra: cambiarla rompería las actualizaciones. Para traerla a este PC: -Restore copia.'
}
Write-Host 'La copia de seguridad se cifra con una contraseña. Sin ella la copia no sirve: apúntala aparte.'
$password = Read-Password 'Contraseña para la copia (mínimo 12 caracteres)'
if ($password.Length -lt 12) { throw 'La contraseña es demasiado corta.' }
if ((Read-Password 'Repítela') -ne $password) { throw 'Las contraseñas no coinciden.' }

$key = [System.Security.Cryptography.ECDsa]::Create([System.Security.Cryptography.ECCurve+NamedCurves]::nistP256)
$pbe = [System.Security.Cryptography.PbeParameters]::new(
    [System.Security.Cryptography.PbeEncryptionAlgorithm]::Aes256Cbc,
    [System.Security.Cryptography.HashAlgorithmName]::SHA256, 600000)
$encrypted = [Convert]::ToBase64String($key.ExportEncryptedPkcs8PrivateKey($password, $pbe), 'InsertLineBreaks')
$backup = Join-Path ([Environment]::GetFolderPath('Desktop')) 'zendrhax-link-clave-de-firma.txt'
@(
    '# Copia de seguridad de la clave que firma las actualizaciones de Zendrhax Link.',
    '# Cifrada con tu contraseña. Guárdala fuera de este PC. Para recuperarla:',
    '#   pwsh -File installer\signing-key.ps1 -Restore <este archivo>',
    '-----BEGIN ENCRYPTED PRIVATE KEY-----',
    $encrypted,
    '-----END ENCRYPTED PRIVATE KEY-----'
) | Set-Content -Path $backup -Encoding ascii

Save-Private $key.ExportPkcs8PrivateKey()
Write-Public (Public-Of $key)
Write-Host ''
Write-Host "Hecho. Copia de seguridad: $backup"
Write-Host '1. Súbela a tu Google Drive.'
Write-Host '2. Borra ese archivo del escritorio.'
Write-Host '3. Guarda la contraseña aparte (por ejemplo, en tu gestor de contraseñas).'
