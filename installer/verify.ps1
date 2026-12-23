# 手動でダウンロードした Zendrhax Link Kai インストーラーが作者の署名付きか確認します。
# Checks that a Zendrhax Link Kai installer you downloaded was signed by its author.
#
#   powershell -ExecutionPolicy Bypass -File verify.ps1 ZendrhaxLink-Kai-Setup-0.1.143-kai.1.exe
#
# 同じバージョンの .sig がインストーラーの隣に必要です。インストールや起動はしません。
# The .sig of the same version must be next to the installer. It installs and opens nothing.
#
# アプリが更新時に確認する署名と同じです (app\Updater.cs)。Windows の Authenticode 署名ではないため
# SmartScreen の警告は出ます。また、このスクリプト自体をインストーラーと同じ場所から取得した場合、
# 両方を改変されていれば検出できません。
# This is the same signature the app checks when updating (app\Updater.cs). It is not a Windows
# Authenticode signature, so SmartScreen will still warn. If you downloaded this script from the same
# place as the installer, whoever changed one could have changed the other.
param([Parameter(Mandatory = $true)][string]$Installer)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# app\UpdateKey.cs と同じ公開鍵。テストで不一致を検出します。
$public = 'MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE/qW9g8v1pF2O2olKg0j+IddZkRKPj6uzSlTyN8v6DKYBUKz/lHCqjxW8rAU8smFoPy6XSpxqwKFyHL64YjvHCA=='

function Stop-Bad([string]$ja, [string]$en) {
    Write-Host "無効です。$ja" -ForegroundColor Red
    Write-Host "NOT VALID. $en" -ForegroundColor Red
    exit 1
}

$file = (Resolve-Path -LiteralPath $Installer).ProviderPath
$name = [IO.Path]::GetFileName($file)
# Kai: «ZendrhaxLink-Kai-Setup-0.1.143-kai.1.exe»（本家ベース＋Kai連番）。
# 連番なしの本家形式の名前も受け付けます。
if ($name -notmatch '^ZendrhaxLink-Kai-Setup-\d+\.\d+\.\d+-kai\.\d+\.exe$' -and
    $name -notmatch '^ZendrhaxLink-Setup-\d+\.\d+\.\d+\.exe$') {
    Stop-Bad '署名にはファイル名が含まれます。ZendrhaxLink-Kai-Setup-0.1.143-kai.1.exe のような元の名前に戻してください。' `
             'The signature covers the name: give it back the original one, like ZendrhaxLink-Kai-Setup-0.1.143-kai.1.exe.'
}
if (-not (Test-Path -LiteralPath "$file.sig")) {
    Stop-Bad "インストーラーの隣に $name.sig がありません。同じページからダウンロードしてください。" `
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
    # Windows PowerShell 5.1 は標準形式の鍵を読めないため、CNG 形式に変換します
    # ("ECS1"、32、鍵末尾の64バイトの点)。
    $spki = [Convert]::FromBase64String($public)
    [byte[]]$blob = [byte[]](0x45, 0x43, 0x53, 0x31, 32, 0, 0, 0) + $spki[($spki.Length - 64)..($spki.Length - 1)]
    $cng = [Security.Cryptography.CngKey]::Import($blob, [Security.Cryptography.CngKeyBlobFormat]::EccPublicBlob)
    $key = New-Object Security.Cryptography.ECDsaCng($cng)
    $good = $key.VerifyData($signed, $signature, [Security.Cryptography.HashAlgorithmName]::SHA256)
}
catch [FormatException] { $good = $false }
catch [Security.Cryptography.CryptographicException] { $good = $false }
if (-not $good) {
    Stop-Bad '署名がこのファイルと一致しません。開かないでください。' 'The signature does not match this file. Do not open it.'
}

Write-Host "正常です: $name は Zendrhax Link Kai の作者が署名しています。" -ForegroundColor Green
Write-Host "OK: $name was signed by the author of Zendrhax Link Kai." -ForegroundColor Green
Write-Host "SHA-256: $hash"
exit 0
