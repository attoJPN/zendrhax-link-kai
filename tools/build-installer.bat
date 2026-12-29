@echo off
rem Zendrhax Link 改 インストーラーを作る（ワンクリック用）
rem 前提: .NET 10 SDK / Python（同梱用3.14.11は自動取得）/ Inno Setup 6.5+ / 7 / PowerShell
rem 結果: dist\ZendrhaxLink-Kai-Setup-<version>.exe
setlocal
cd /d "%~dp0.."

where dotnet >nul 2>nul
if errorlevel 1 (
  echo [不足] .NET SDK が見つかりません。https://dotnet.microsoft.com/download から .NET 10 SDK を入れてください。
  pause & exit /b 1
)

where py >nul 2>nul
if errorlevel 1 (
  echo [不足] Python ランチャー py が見つかりません。Python を入れてください（同梱用 3.14.11 は自動取得します）。
  pause & exit /b 1
)
rem 同梱用 Python（engine\.python-version で固定）を公式パッケージから取得
py -3 tools\get_python.py >nul
if errorlevel 1 (
  echo [不足] 同梱用 Python の取得に失敗しました。ネットワークを確認してください。
  pause & exit /b 1
)
for /f %%V in ('py -3 tools\get_python.py --version') do set PYVER=%%V

set ISCC=
for %%P in ("%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" "%ProgramFiles%\Inno Setup 7\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do (
  if exist %%P set ISCC=%%P
)
if not defined ISCC (
  echo [不足] Inno Setup 6.5+ / 7 が見つかりません。https://jrsoftware.org/isinfo.php から 6.5 以降を入れてください（日本語インストーラーに必要）。
  pause & exit /b 1
)

rem フォルダ移動などで venv が壊れている場合は作り直す
if exist engine\.venv\Scripts\python.exe (
  engine\.venv\Scripts\python.exe -m pip freeze >nul 2>nul
  if not errorlevel 1 engine\.venv\Scripts\python.exe -c "import platform,sys; sys.exit(0 if platform.python_version()=='%PYVER%' else 1)" >nul 2>nul
  if errorlevel 1 (
    echo == エンジン用 venv が壊れているため作り直します
    rmdir /s /q engine\.venv
  )
)

if not exist engine\.venv\Scripts\python.exe (
  echo == エンジン用 venv を作成します
  "engine\.python\%PYVER%\python.exe" -m venv engine\.venv
  if errorlevel 1 ( echo venv 作成に失敗しました。 & pause & exit /b 1 )
  engine\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r engine\requirements.txt
  if errorlevel 1 ( echo 依存パッケージのインストールに失敗しました。 & pause & exit /b 1 )
)

echo == インストーラーをビルドします（署名付き）
powershell -NoProfile -ExecutionPolicy Bypass -File installer\build.ps1
if errorlevel 1 (
  echo ビルドに失敗しました。上のメッセージを確認してください。
  pause & exit /b 1
)

echo.
echo 完了: dist フォルダの ZendrhaxLink-Kai-Setup-*.exe がインストーラーです。
pause
