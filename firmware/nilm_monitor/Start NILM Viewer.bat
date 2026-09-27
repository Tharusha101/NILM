@echo off
rem NILM Viewer: live window for the ESP32-C3 monitor.
rem Close any Arduino/PlatformIO serial monitor first (only one program can use the port).
cd /d "%~dp0"
start "" "tools\.venv_viewer\Scripts\pythonw.exe" "tools\nilm_viewer.py" --connect
