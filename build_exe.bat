@echo off
rem  Builds dist\JARVIS.exe (one file, no console window).  Run it from this folder:   build_exe.bat
rem  Uses the Python that is active (your .venv if you activated it).  Takes several minutes.
cd /d "%~dp0"

python -m pip install --upgrade pyinstaller
if errorlevel 1 goto :fail

rem  Load ONNX Runtime first inside PyInstaller's helper process (see tools\pyi_preload\sitecustomize.py) - this is what stops
rem  "Isolated subprocess crashed while importing package 'openwakeword'".
set "PYTHONPATH=%~dp0tools\pyi_preload"

rem  Porcupine (optional wake word with your access key): bundled with its DLL only when it is installed in this Python.
set "EXTRA="
python -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('pvporcupine') else 1)" >nul 2>nul && set "EXTRA=--collect-all pvporcupine"

rem  The local AI engine (llama.cpp), Whisper (whisper.cpp) and the models are NOT bundled: Jarvis downloads them on demand into %%LOCALAPPDATA%%\Jarvis\Components,
rem  so the .exe stays small. (Python add-ons cannot be pip-installed inside the .exe, so openwakeword is bundled here.)
rem  Only the picture / voice resources are added as files; the Python code is found by PyInstaller itself.
rem  .env is NOT added on purpose: it holds your keys, and anything inside the .exe can be read out of it.
python -m PyInstaller --noconfirm --clean --onefile --windowed --name JARVIS ^
  --icon "Frontend\Graphics\Jarvis.ico" ^
  --add-data "Frontend\Icons;Frontend\Icons" ^
  --add-data "Frontend\Graphics;Frontend\Graphics" ^
  --add-data "Frontend\Voice;Frontend\Voice" ^
  --collect-data openwakeword %EXTRA% ^
  main.py
if errorlevel 1 goto :fail

echo.
echo  Done:  %~dp0dist\JARVIS.exe
echo  Your settings and data are kept in  %%LOCALAPPDATA%%\Jarvis  (not inside the .exe, not in Temp).
exit /b 0

:fail
echo.
echo  The build failed. If the message still mentions "openwakeword", run this instead (wake word then uses speech recognition):
echo      python -m PyInstaller --noconfirm --clean --onefile --windowed --name JARVIS --icon "Frontend\Graphics\Jarvis.ico" --add-data "Frontend\Icons;Frontend\Icons" --add-data "Frontend\Graphics;Frontend\Graphics" --add-data "Frontend\Voice;Frontend\Voice" --exclude-module openwakeword main.py
exit /b 1
