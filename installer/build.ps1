# Monta el instalador de Zendrhax Link: la app, su motor y un Python propio,
# todo en un solo .exe. No descarga nada: usa lo que ya hay en este PC.
#
#   powershell -ExecutionPolicy Bypass -File installer\build.ps1
#
# Resultado: dist\ZendrhaxLink-Setup-<version>.exe
param(
    [switch]$FreshStage,  # conserva la carpeta de una compilación anterior
    [switch]$SkipInstaller  # solo prepara build\stage, sin compilar el instalador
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

# --- Versión: los dos primeros números, del proyecto; el tercero, uno más por commit ---
# Con cambios sin confirmar cuenta el commit que está por venir: así lo que se prueba hoy
# y lo que se confirme después llevan el mismo número. Sin git queda la del proyecto.
[xml]$project = Get-Content (Join-Path $root 'app\ZendrhaxLink.csproj')
$version = @($project.Project.PropertyGroup | ForEach-Object { $_.Version } | Where-Object { $_ })[0]
if (-not $version) { throw 'El proyecto de la app no tiene <Version>.' }
$before = $ErrorActionPreference
$ErrorActionPreference = 'Continue'     # lo que git escriba por el canal de errores no es un fallo
try {
    $commits = "$(& git -C $root rev-list --count HEAD 2>$null)".Trim()
    if ($LASTEXITCODE -eq 0 -and $commits -match '^\d+$') {
        $pending = @(& git -C $root status --porcelain 2>$null | Where-Object { $_ }).Count -gt 0
        $version = (($version -split '\.')[0..1] -join '.') + '.' + ([int]$commits + [int]$pending)
    }
} catch {
} finally {
    $ErrorActionPreference = $before
    $global:LASTEXITCODE = 0
}
Step "Zendrhax Link $version"

# --- Python del que se copia: el que creó el entorno del motor --------------
$home_line = Get-Content (Join-Path $venv 'pyvenv.cfg') | Where-Object { $_ -match '^home\s*=\s*(.+)$' }
if (-not $home_line) { throw "Falta el entorno del motor en $venv (python -m venv + pip install -r requirements.txt)." }
$python = ($home_line -replace '^home\s*=\s*', '').Trim()
if (-not (Test-Path (Join-Path $python 'python.exe'))) { throw "No encuentro Python en $python" }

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
    -p:Platform=x64 -p:PublishReadyToRun=false -p:DebugType=none -p:RestoreLockedMode=true "-p:Version=$version" --nologo -v q -o $stage
if ($LASTEXITCODE -ne 0) { throw 'Falló dotnet publish.' }
Get-ChildItem $stage -Filter *.pdb -Recurse | Remove-Item -Force
# Las pantallas van dentro de este archivo: sin él la app instalada no abre.
if (-not (Test-Path (Join-Path $stage 'ZendrhaxLink.pri')) -and -not (Test-Path (Join-Path $stage 'resources.pri'))) {
    throw 'La app publicada no trae sus pantallas (falta ZendrhaxLink.pri).'
}

# --- 2. Python, sin lo que el motor no usa ----------------------------------
Step "Copiando Python desde $python"
$py = Join-Path $stage 'python'
New-Item -ItemType Directory -Force $py | Out-Null
foreach ($file in 'python.exe', 'python3.dll', 'python313.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'LICENSE.txt') {
    $source = Join-Path $python $file
    if (Test-Path $source) { Copy-Item $source $py }
}
if (-not (Get-ChildItem $py -Filter 'python3*.dll')) { throw 'No se copió la DLL de Python.' }
Copy-Tree (Join-Path $python 'DLLs') (Join-Path $py 'DLLs') -skipFiles '_tkinter.pyd', 'tcl*.dll', 'tk*.dll', '*.ico', '*.pdb', '_test*.pyd', '_ctypes_test.pyd'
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

# --- 5. Comprobar que el motor arranca con el Python del paquete -------------
Step 'Probando el motor empaquetado'
$check = 'import sys, ssl, ctypes, musewin, musegadget, cryptography, websockets; from musewin import service_win, ble_server_win; print(sys.version.split()[0], sys.prefix)'
$old = $env:PYTHONPATH, $env:PYTHONHOME
$env:PYTHONPATH = $null; $env:PYTHONHOME = $null
Push-Location (Join-Path $stage 'engine')
try {
    & (Join-Path $py 'python.exe') -B -c $check
    if ($LASTEXITCODE -ne 0) { throw 'El motor empaquetado no arranca.' }
}
finally {
    Pop-Location
    $env:PYTHONPATH, $env:PYTHONHOME = $old
}

$size = (Get-ChildItem $stage -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Step ("Paquete listo: {0:N0} MB en {1}" -f $size, $stage)
if ($SkipInstaller) { return }

# --- 6. El instalador --------------------------------------------------------
$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Falta Inno Setup 6 (https://jrsoftware.org/isinfo.php).' }
Step 'Compilando el instalador'
& $iscc /Qp "/DAppVersion=$version" "/DStage=$stage" "/DOutput=$dist" (Join-Path $PSScriptRoot 'ZendrhaxLink.iss')
if ($LASTEXITCODE -ne 0) { throw 'Falló Inno Setup.' }
$setup = Get-Item (Join-Path $dist "ZendrhaxLink-Setup-$version.exe")
Step ("Instalador: {0} ({1:N0} MB)" -f $setup.FullName, ($setup.Length / 1MB))

# --- Firma: la app solo instala una actualización firmada con la clave de signing-key.ps1 ---
Remove-Item "$($setup.FullName).sig" -ErrorAction SilentlyContinue
& pwsh -NoProfile -File (Join-Path $PSScriptRoot 'signing-key.ps1') -Sign $setup.FullName
if ($LASTEXITCODE -ne 0) { throw 'No se pudo firmar el instalador: sin firma, la app no lo instalaría al actualizar.' }
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'verify.ps1') $setup.FullName
if ($LASTEXITCODE -ne 0) { throw 'La firma recién hecha no se comprueba con verify.ps1.' }
Step "Firma: $($setup.FullName).sig"
