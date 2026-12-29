# Monta el instalador de Zendrhax Link Kai: la app, su motor y un Python propio,
# todo en un solo .exe. Lo que falte se baja de su sitio oficial, fijado por versión o huella.
#
#   powershell -ExecutionPolicy Bypass -File installer\build.ps1
#
# Resultado: dist\ZendrhaxLink-Kai-Setup-<version>.exe (y su .sig, salvo -SkipSigning)
param(
    [switch]$FreshStage,  # conserva la carpeta de una compilación anterior
    [switch]$SkipInstaller,  # solo prepara build\stage, sin compilar el instalador
    [switch]$SkipSigning  # 改: 署名鍵が無い間は署名なしで作る（自動更新は無効化済み）
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$root = Split-Path $PSScriptRoot -Parent
$stage = Join-Path $root 'build\stage'
if ($FreshStage) {
    $stage = Join-Path $root ("build\stage-" + [guid]::NewGuid().ToString('N'))
}
$dist = Join-Path $root 'dist'
$venv = Join-Path $root 'engine\.venv'

function Step($text) { Write-Host "== $text" }

function Copy-Tree($from, $to, [string[]]$skipDirs = @(), [string[]]$skipFiles = @()) {
    # robocopy devuelve 0-7 cuando ha ido bien.
    $arguments = @($from, $to, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:1', '/W:1')
    if ($skipDirs) { $arguments += '/XD'; $arguments += $skipDirs }
    if ($skipFiles) { $arguments += '/XF'; $arguments += $skipFiles }
    & robocopy @arguments | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "No se pudo copiar $from (robocopy $LASTEXITCODE)" }
    $global:LASTEXITCODE = 0
}

# --- Versión Kai: base de vanilla + serie Kai ("0.1.146-kai.1") -------------
# La fuente única es el csproj: <Version> es la base de vanilla y <KaiVersion>
# la serie de Kai. Al rebasar se actualiza la base y la serie vuelve a 1.
[xml]$project = Get-Content (Join-Path $root 'app\ZendrhaxLink.csproj')
$baseVersion = @($project.Project.PropertyGroup | ForEach-Object { $_.Version } | Where-Object { $_ })[0]
if (-not $baseVersion) { throw 'El proyecto de la app no tiene <Version>.' }
$kaiVersion = @($project.Project.PropertyGroup | ForEach-Object { $_.KaiVersion } | Where-Object { $_ })[0]
if (-not $kaiVersion) { $kaiVersion = '1' }
$version = "$baseVersion-kai.$kaiVersion"
$versionNumeric = "$baseVersion.$kaiVersion"
Step "Zendrhax Link Kai $version"

# --- Python del que se copia: el que creó el entorno del motor --------------
$home_line = Get-Content (Join-Path $venv 'pyvenv.cfg') | Where-Object { $_ -match '^home\s*=\s*(.+)$' }
if (-not $home_line) { throw "Falta el entorno del motor en $venv (python -m venv + pip install -r requirements.txt)." }
$python = ($home_line -replace '^home\s*=\s*', '').Trim()
if (-not (Test-Path (Join-Path $python 'python.exe'))) { throw "No encuentro Python en $python" }
# Tiene que ser el de engine\.python-version, con sus parches de seguridad: es el que han pasado las pruebas.
$pythonWanted = (Get-Content (Join-Path $root 'engine\.python-version') -Raw).Trim()
$pythonFound = "$(& (Join-Path $python 'python.exe') -I -c 'import platform; print(platform.python_version())')".Trim()
if ($pythonFound -ne $pythonWanted) {
    throw "El entorno del motor es de Python $pythonFound y se reparte el $pythonWanted. Ponlo con tools\get_python.py y vuelve a crear engine\.venv con él."
}
$pythonDll = 'python{0}{1}.dll' -f ($pythonWanted -split '\.')[0..1]

# Lo que se reparte tiene que ser lo que dice requirements.txt, versión por versión.
$installed = @{}
foreach ($line in & (Join-Path $venv 'Scripts\python.exe') -m pip freeze --disable-pip-version-check) {
    if ($line -match '^([^=\s]+)==(\S+)$') { $installed[($Matches[1] -replace '[-_.]+', '-').ToLower()] = $Matches[2] }
}
foreach ($line in Get-Content (Join-Path $root 'engine\requirements.txt')) {
    if ($line -match '^([A-Za-z][^=\s]*)==(\S+)') {
        $found = $installed[($Matches[1] -replace '[-_.]+', '-').ToLower()]
        if ($found -ne $Matches[2]) {
            throw "El entorno del motor tiene $($Matches[1]) '$found' y requirements.txt pide $($Matches[2])."
        }
    }
}

if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Force $stage, $dist | Out-Null

# --- 1. La app, con .NET incluido -------------------------------------------
Step 'Publicando la app'
& dotnet publish (Join-Path $root 'app') -c Release -r win-x64 --self-contained true `
    -p:Platform=x64 -p:PublishReadyToRun=false -p:DebugType=none -p:RestoreLockedMode=true "-p:Version=$baseVersion" "-p:KaiVersion=$kaiVersion" --nologo -v q -o $stage
if ($LASTEXITCODE -ne 0) { throw 'Falló dotnet publish.' }
Get-ChildItem $stage -Filter *.pdb -Recurse | Remove-Item -Force
# Las pantallas van dentro de este archivo: sin él la app instalada no abre.
if (-not (Test-Path (Join-Path $stage 'ZendrhaxLink.pri')) -and -not (Test-Path (Join-Path $stage 'resources.pri'))) {
    throw 'La app publicada no trae sus pantallas (falta ZendrhaxLink.pri).'
}
# El .NET que quedó dentro es el que pide el proyecto: en lo que declara la app y en el propio archivo.
$netWanted = "$($project.SelectSingleNode('/Project/PropertyGroup/ShippedNetVersion').InnerText)".Trim()
$net = (Get-Content (Join-Path $stage 'ZendrhaxLink.runtimeconfig.json') -Raw | ConvertFrom-Json).runtimeOptions.includedFrameworks
$netFound = @($net | Where-Object { $_.name -eq 'Microsoft.NETCore.App' } | ForEach-Object { $_.version })[0]
foreach ($file in 'System.Private.CoreLib.dll', 'hostfxr.dll', 'hostpolicy.dll') {
    # «10.0.16-servicing.…» o «10.0.16 @Commit: …»: cuenta el número.
    $inside = ((Get-Item (Join-Path $stage $file)).VersionInfo.ProductVersion -split '[-+ ]')[0]
    if (-not $netWanted -or $netFound -ne $netWanted -or $inside -ne $netWanted) {
        throw "La app lleva .NET $netFound ($file $inside) y tiene que llevar $netWanted."
    }
}

# --- 2. Python, sin lo que el motor no usa ----------------------------------
Step "Copiando Python desde $python"
$py = Join-Path $stage 'python'
New-Item -ItemType Directory -Force $py | Out-Null
foreach ($file in 'python.exe', 'python3.dll', $pythonDll, 'vcruntime140.dll', 'vcruntime140_1.dll', 'LICENSE.txt') {
    $source = Join-Path $python $file
    if (Test-Path $source) { Copy-Item $source $py }
}
if (-not (Test-Path (Join-Path $py $pythonDll))) { throw 'No se copió la DLL de Python.' }
Copy-Tree (Join-Path $python 'DLLs') (Join-Path $py 'DLLs') -skipFiles '_tkinter.pyd', 'tcl*.dll', 'tk*.dll', 'libtommath.dll', '*.ico', '*.pdb', '_test*.pyd', '_ctypes_test.pyd'
Copy-Tree (Join-Path $python 'Lib') (Join-Path $py 'Lib') `
    -skipDirs 'site-packages', 'test', 'tkinter', 'idlelib', 'turtledemo', 'ensurepip', 'venv', 'pydoc_data', '__pycache__' `
    -skipFiles '*.pyc'

# Solo las bibliotecas que el motor usa al funcionar (ni pip ni pytest).
$site = Join-Path $py 'Lib\site-packages'
New-Item -ItemType Directory -Force $site | Out-Null
$wanted = 'cryptography', 'cffi', 'pycparser', 'websockets', 'winrt', 'typing_extensions', '_cffi_backend',
    'sounddevice', '_sounddevice', '_sounddevice_data'
# De PortAudio (dentro de sounddevice) solo va la biblioteca de 64 bits corriente: ni las de otros sistemas ni la de ASIO.
$otherSound = '*.dylib', 'libportaudio32bit*.dll', 'libportaudioarm64*.dll', 'libportaudio*-asio.dll'
foreach ($item in Get-ChildItem (Join-Path $venv 'Lib\site-packages')) {
    $base = ($item.Name -split '[-.]')[0]
    if ($wanted -notcontains $base -and $item.Name -notmatch '^winrt_') { continue }
    if ($item.PSIsContainer) { Copy-Tree $item.FullName (Join-Path $site $item.Name) -skipDirs '__pycache__' -skipFiles (@('*.pyc') + $otherSound) }
    else { Copy-Item $item.FullName $site }
}

# --- 3. El motor y el SDK oficial -------------------------------------------
Step 'Copiando el motor'
# La biblioteca Opus de la videollamada (la mascota hablando en directo): se baja fijada por su huella y va con el motor.
& (Join-Path $venv 'Scripts\python.exe') -X utf8 (Join-Path $root 'tools\get_opus.py')
if ($LASTEXITCODE -ne 0) { throw 'No se pudo poner la biblioteca Opus (tools\get_opus.py).' }
# El ejecutor de contenedores de Microsoft (el nivel estricto del modo aislado): también fijado por su huella.
& (Join-Path $venv 'Scripts\python.exe') -X utf8 (Join-Path $root 'tools\get_mxc.py')
if ($LASTEXITCODE -ne 0) { throw 'No se pudo poner el ejecutor de contenedores de Microsoft (tools\get_mxc.py).' }
Copy-Tree (Join-Path $root 'engine\musewin') (Join-Path $stage 'engine\musewin') -skipDirs '__pycache__' -skipFiles '*.pyc'
if (-not (Test-Path (Join-Path $stage 'engine\musewin\bin\opus.dll'))) { throw 'El instalador se quedaría sin la biblioteca Opus.' }
if (-not (Test-Path (Join-Path $stage 'engine\musewin\bin\wxc-exec.exe'))) { throw 'El instalador se quedaría sin el ejecutor de contenedores de Microsoft.' }
Copy-Tree (Join-Path $root 'engine\tools') (Join-Path $stage 'engine\tools') -skipDirs '__pycache__' -skipFiles '*.pyc'
# De docs/ solo va la guía que la app muestra; la documentación técnica se queda en el repositorio.
Copy-Tree (Join-Path $root 'docs') (Join-Path $stage 'docs') -skipFiles '*.md'
$sdk = 'vendor\muse-gadget-sdk'
Copy-Tree (Join-Path $root "$sdk\linux\src") (Join-Path $stage "$sdk\linux\src") -skipDirs '__pycache__', '*.egg-info' -skipFiles '*.pyc'
Get-ChildItem (Join-Path $root $sdk) -File | Where-Object { $_.Name -match '^(LICENSE|NOTICE|README)' } |
    Copy-Item -Destination (Join-Path $stage $sdk)
# La licencia de la app, su aviso y los avisos de terceros van con ella.
Copy-Item (Join-Path $root 'LICENSE'), (Join-Path $root 'NOTICE'), (Join-Path $root 'THIRD-PARTY-NOTICES.md') -Destination $stage

# --- 4. Nada privado dentro del paquete -------------------------------------
$private = Get-ChildItem $stage -Recurse -File | Where-Object {
    $_.Name -match '^(pairing|identity)\.json$|sdk[_-]token|\.token$|^permissions\.json$|^always-allow\.json$|^activity\.jsonl$'
}
if ($private) { throw "Hay datos privados en el paquete: $($private.FullName -join ', ')" }
# 改: 同梱の略称辞書に実チャットIDが混入していないこと（配布用は空の例のみ）。
$seedAliases = Join-Path $stage 'engine\musewin\data\chat-aliases.example.json'
if ((Test-Path $seedAliases) -and (Get-Content $seedAliases -Raw) -match '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}') {
    throw 'chat-aliases.example.json に実チャットIDらしき値が含まれています。配布用は空にしてください。'
}

# --- 5. Comprobar que el motor arranca con el Python del paquete -------------
Step 'Probando el motor empaquetado'
$check = 'import sys, ssl, ctypes, musewin, musegadget, cryptography, websockets; from musewin import service_win, ble_server_win; print(sys.version.split()[0], sys.prefix)'
$old = $env:PYTHONPATH, $env:PYTHONHOME
$env:PYTHONPATH = $null; $env:PYTHONHOME = $null
Push-Location (Join-Path $stage 'engine')
try {
    & (Join-Path $py 'python.exe') -B -c $check
    if ($LASTEXITCODE -ne 0) { throw 'El motor empaquetado no arranca.' }
    $packed = "$(& (Join-Path $py 'python.exe') -B -c 'import platform; print(platform.python_version())')".Trim()
    if ($packed -ne $pythonWanted) { throw "El paquete lleva Python $packed y tiene que llevar $pythonWanted." }
    Step "Dentro del paquete: Python $packed y .NET $netFound"
}
finally {
    Pop-Location
    $env:PYTHONPATH, $env:PYTHONHOME = $old
}

$size = (Get-ChildItem $stage -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Step ("Paquete listo: {0:N0} MB en {1}" -f $size, $stage)
if ($SkipInstaller) { return }

# --- 6. El instalador --------------------------------------------------------
# Kai: Inno Setup 7 (per-user or machine) first, then 6.
$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 7\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Falta Inno Setup 6.5+ (https://jrsoftware.org/isinfo.php).' }
Step "Inno Setup: $iscc"
Step 'Compilando el instalador'
& $iscc /Qp "/DAppVersion=$version" "/DAppVersionNumeric=$versionNumeric" "/DStage=$stage" "/DOutput=$dist" (Join-Path $PSScriptRoot 'ZendrhaxLink.iss')
if ($LASTEXITCODE -ne 0) { throw 'Falló Inno Setup.' }
$setup = Get-Item (Join-Path $dist "ZendrhaxLink-Kai-Setup-$version.exe")
Step ("Instalador: {0} ({1:N0} MB)" -f $setup.FullName, ($setup.Length / 1MB))

# --- Firma: la app solo instala una actualización firmada con la clave de signing-key.ps1 ---
if ($SkipSigning) {
    Step '署名をスキップ（改: 署名鍵未作成。自動更新は無効のため配布・手動インストールには影響なし）'
    return
}
Remove-Item "$($setup.FullName).sig" -ErrorAction SilentlyContinue
& pwsh -NoProfile -File (Join-Path $PSScriptRoot 'signing-key.ps1') -Sign $setup.FullName
if ($LASTEXITCODE -ne 0) { throw 'インストーラーに署名できませんでした。署名がないとアプリは更新時にインストールしません。 / Could not sign the installer: without a signature, the app would not install it when updating.' }
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'verify.ps1') $setup.FullName
if ($LASTEXITCODE -ne 0) { throw '作成した署名が verify.ps1 で検証できませんでした。 / The new signature does not verify with verify.ps1.' }
Step "署名 / Signature: $($setup.FullName).sig"
