@echo off
setlocal enableextensions
cd /d "%~dp0"

rem Usage:  build_windows.bat            -> dist\Vantablack\Vantablack.exe  (folder, fast start)
rem         build_windows.bat onefile    -> dist\Vantablack.exe             (single file, slower start)

set MODE=--onedir
if /I "%~1"=="onefile" set MODE=--onefile

rem ---- find Python: 3.15 first, then any installed Python 3 ------------------------------
set PYCMD=
if defined VB_PYTHON set PYCMD=%VB_PYTHON%
if defined PYCMD goto have_python
py -3.15 --version >nul 2>nul && set PYCMD=py -3.15
if not defined PYCMD (
  echo [!] Python 3.15 was not found, looking for another Python 3...
  py -3 --version >nul 2>nul && set PYCMD=py -3
)
if not defined PYCMD (
  echo Python launcher "py" or Python 3 was not found.
  echo Install 64-bit Python 3.15 from https://www.python.org/downloads/windows/ and tick "py launcher".
  call :wait
  exit /b 1
)
:have_python
%PYCMD% --version
%PYCMD% -c "import struct,sys; sys.exit(0 if struct.calcsize('P')==8 and sys.version_info>=(3,10) else 1)"
if errorlevel 1 (
  echo Need 64-bit Python 3.10 or newer.
  call :wait
  exit /b 1
)

rem ---- clean virtual environment -------------------------------------------------------
if not exist ".build-venv\Scripts\python.exe" (
  %PYCMD% -m venv .build-venv
  if errorlevel 1 ( echo Could not create the virtual environment. & call :wait & exit /b 1 )
)
call .build-venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install --upgrade -r requirements.txt
if errorlevel 1 (
  echo Installing the requirements failed. See the error above.
  call :wait
  exit /b 1
)

rem ---- build -----------------------------------------------------------------------------
pyinstaller --noconfirm --clean --windowed %MODE% ^
  --name Vantablack ^
  --icon logo.ico ^
  --add-data "logo.png;." ^
  --add-data "logo_mark.png;." ^
  --collect-all PyQt6 ^
  --collect-all PyQt6.QtWebEngineCore ^
  --collect-all PyQt6.QtWebEngineWidgets ^
  --collect-all cryptography ^
  --collect-submodules keyring.backends ^
  --hidden-import keyring.backends.Windows ^
  --hidden-import keyring.backends.fail ^
  main.py

if errorlevel 1 (
  echo Build failed. See the error above.
  call :wait
  exit /b 1
)

rem Bundle the Tor Expert Bundle next to the exe when it sits in this folder (tor\ and data\).
set OUT=dist\Vantablack
if /I "%~1"=="onefile" set OUT=dist
if exist "tor\tor.exe" (
  xcopy /E /I /Y "tor" "%OUT%\tor" >nul
  if exist "data\geoip" xcopy /E /I /Y "data" "%OUT%\data" >nul
  echo Tor Expert Bundle copied to %OUT%.
)

echo.
if /I "%~1"=="onefile" (
  echo Build complete: dist\Vantablack.exe
) else (
  echo Build complete: dist\Vantablack\Vantablack.exe
  echo Keep the whole dist\Vantablack folder together when moving the app.
)
call :wait
exit /b 0

rem Keep the window open after a double click, but never block an automated build.
:wait
if not defined CI pause
exit /b 0
