# Zendrhax Link 日本語版 stream-companion グルーコードを、インストール済みアプリの
# engine へコピーする一回実行用スクリプト (冪等: 何度実行してもよい)。
#
# なぜ必要か: 日本語版 exe は MUSEWIN_ENGINE_DIR でインストール済みアプリの
# engine を指すため、ソース側 engine の変更はそのままでは使えない。
# 上流更新で engine/musewin の他ファイルや vendor SDK も変わるため、
# このスクリプトは engine\musewin の .py 全件 (+data) と
# vendor\muse-gadget-sdk\linux\src の .py 全件 (+data) を、
# バックアップ付きでインストール済みフォルダへコピーする。
# requirements.txt は上流 v0.1.132 でも変更なし (同梱 Python のまま)。
#
# 注意:
# - app 側 UI (画面写真ボタン / 読み上げトグル) は exe の再ビルドが別途必要。
#   このスクリプトはエンジン側だけを更新する。
# - インストール済みアプリを自動更新すると engine は上書きで戻る。その場合は
#   このスクリプトをもう一度実行すること (冪等なので安全)。
# - 実行前に Zendrhax Link を完全終了すること (トレイ常駐も含む)。起動中だと
#   古いエンジンがメモリに残り、コピーしても反映されない。
param(
    [string]$EngineDir = ""
)

$ErrorActionPreference = "Stop"

$repoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$sourceDir = Join-Path $repoRoot "engine\musewin"
$vendorSourceDir = Join-Path $repoRoot "vendor\muse-gadget-sdk\linux\src"

if (-not (Test-Path (Join-Path $sourceDir "service_win.py")) -or -not (Test-Path $vendorSourceDir)) {
    Write-Host "ソースが見つからない: $sourceDir / $vendorSourceDir" -ForegroundColor Red
    Write-Host "zip を展開したフォルダの中の tools\apply-engine-glue.bat から実行すること。"
    exit 1
}

# コピー先: 引数 > MUSEWIN_ENGINE_DIR > 既定のインストール先
if (-not $EngineDir) {
    if ($env:MUSEWIN_ENGINE_DIR) {
        $EngineDir = $env:MUSEWIN_ENGINE_DIR
    } else {
        $EngineDir = Join-Path $env:LOCALAPPDATA "Programs\ZendrhaxLink\engine"
    }
}
$targetDir = Join-Path $EngineDir "musewin"
if (-not (Test-Path (Join-Path $targetDir "__main__.py"))) {
    Write-Host "インストール済み engine が見つからない: $targetDir" -ForegroundColor Red
    Write-Host "Zendrhax Link がインストールされているか、MUSEWIN_ENGINE_DIR が正しいか確認すること。"
    Write-Host "別の場所にある場合は: apply-engine-glue.bat -EngineDir <engineフォルダのパス>"
    exit 1
}
Write-Host "コピー元: $sourceDir"
Write-Host "コピー先: $targetDir"
Write-Host ""

function Get-RunningApp {
    $found = @()
    foreach ($procName in @("ZendrhaxLink", "MuseWindows")) {
        $found += @(Get-Process -Name $procName -ErrorAction SilentlyContinue |
            ForEach-Object { "$procName.exe (PID $($_.Id))" })
    }
    # エンジン本体 (python -m musewin serve)。日本語版 exe も同じ engine を起動する。
    $found += @(Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match "-m\s+musewin" } |
        ForEach-Object { "engine python (PID $($_.ProcessId))" })
    return $found
}

while ($true) {
    $running = @(Get-RunningApp)
    if ($running.Count -eq 0) { break }
    Write-Host "Zendrhax Link がまだ起動している:" -ForegroundColor Yellow
    $running | ForEach-Object { Write-Host "  $_" }
    Write-Host "トレイ常駐も含めて完全終了すること (時計横のアイコンを右クリック -> 終了、"
    Write-Host "または設定画面の「Zendrhax Linkを完全に閉じる」)。ウィンドウを閉じただけでは常駐が残る。"
    $answer = Read-Host "終了したら Enter (中止は q)"
    if ($answer -eq "q") {
        Write-Host "中止した。何もコピーしていない。"
        exit 1
    }
}

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
# コピー対象: (ソース, コピー先) の組。engine/musewin の .py 全件 + data、
# vendor SDK の .py 全件 + data。bin\ (opus.dll 等) はインストール済みのまま触らない。
$appDir = Split-Path $EngineDir -Parent
$vendorTargetDir = Join-Path $appDir "vendor\muse-gadget-sdk\linux\src"
$pairs = @()
foreach ($file in Get-ChildItem $sourceDir -Filter "*.py" -File) {
    $pairs += ,@($file.FullName, (Join-Path $targetDir $file.Name))
}
foreach ($file in Get-ChildItem (Join-Path $sourceDir "data") -File -ErrorAction SilentlyContinue) {
    $pairs += ,@($file.FullName, (Join-Path $targetDir "data\$($file.Name)"))
}
foreach ($file in Get-ChildItem $vendorSourceDir -Recurse -File |
        Where-Object { $_.Extension -eq ".py" -or $_.Directory.Name -eq "data" }) {
    $relative = $file.FullName.Substring($vendorSourceDir.Length + 1)
    $pairs += ,@($file.FullName, (Join-Path $vendorTargetDir $relative))
}
$copied = 0; $skipped = 0
foreach ($pair in $pairs) {
    $src = $pair[0]; $dst = $pair[1]; $name = Split-Path $dst -Leaf
    $srcHash = (Get-FileHash $src -Algorithm SHA256).Hash
    if (Test-Path $dst) {
        if ((Get-FileHash $dst -Algorithm SHA256).Hash -eq $srcHash) { $skipped++; continue }
        Copy-Item $dst "$dst.bak-$stamp"
    }
    $dstDir = Split-Path $dst -Parent
    if (-not (Test-Path $dstDir)) { New-Item -ItemType Directory -Force $dstDir | Out-Null }
    Copy-Item $src $dst -Force
    $cache = Join-Path $dstDir "__pycache__"
    if (Test-Path $cache) {
        Get-ChildItem $cache -Filter "$([System.IO.Path]::GetFileNameWithoutExtension($name)).*.pyc" |
            Remove-Item -Force -ErrorAction SilentlyContinue
    }
    if ((Get-FileHash $dst -Algorithm SHA256).Hash -ne $srcHash) {
        Write-Host "コピー後のハッシュが一致しない: $dst" -ForegroundColor Red
        exit 1
    }
    $copied++
    Write-Host "コピー完了: $dst"
}
Write-Host "コピー $copied 件 / 変更なし $skipped 件"
Write-Host ""
Write-Host "完了。日本語版 ZendrhaxLink.exe を起動し直すと新しいエンジンで動く。" -ForegroundColor Green
Write-Host "確認: 設定の読み上げトグルと「画面写真の対象ウィンドウ」選択、通話バーと添付メニューの「画面の写真を送る」。"
Write-Host "(UI が見えない場合は exe が古い。app の再ビルドが必要で、このスクリプトでは直らない。)"
