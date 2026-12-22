@echo off
rem NILM Viewer: live window for the ESP32-C3 monitor.
rem Close any Arduino/PlatformIO serial monitor first (only one program can use the port).
cd /d "%~dp0"
set "VENV=tools\.venv_viewer"
if exist "%VENV%\ready.txt" goto start
if exist "%VENV%\Scripts\pythonw.exe" "%VENV%\Scripts\python.exe" -c "import serial" 2>nul && goto ready
echo First start: installing the viewer (once, needs internet)...
python -m venv "%VENV%" || goto failed
"%VENV%\Scripts\python.exe" -m pip install -r tools\requirements.txt || goto failed
:ready
echo ok> "%VENV%\ready.txt"
:start
start "" "%VENV%\Scripts\pythonw.exe" "tools\nilm_viewer.py" --connect
exit /b 0
:failed
echo.
echo Could not install the viewer. Install Python 3.11 or newer from python.org
echo (tick "Add python.exe to PATH"), check the internet connection and try again.
pause
exit /b 1
