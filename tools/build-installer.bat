@echo off
rem Zendrhax Link 改 インストーラーを作る（ワンクリック用）
rem 前提: .NET 10 SDK / Python 3.13 / Inno Setup 6.5+ / 7 / PowerShell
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
  echo [不足] Python ランチャー py が見つかりません。Python 3.13 を入れてください。
  pause & exit /b 1
)
py -3.13 -c "import sys" >nul 2>nul
if errorlevel 1 (
  echo [不足] Python 3.13 が見つかりません。エンジンの依存は 3.13 用に固定されています。
  pause & exit /b 1
)

set ISCC=
for %%P in ("%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" "%ProgramFiles%\Inno Setup 7\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do (
  if exist %%P set ISCC=%%P
)
if not defined ISCC (
  echo [不足] Inno Setup 6.5+ / 7 が見つかりません。https://jrsoftware.org/isinfo.php から 6.5 以降を入れてください（日本語インストーラーに必要）。
  pause & exit /b 1
)

if not exist engine\.venv\Scripts\python.exe (
  echo == エンジン用 venv を作成します
  py -3.13 -m venv engine\.venv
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
