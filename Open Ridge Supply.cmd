@echo off
cd /d "%~dp0"
if exist "%USERPROFILE%\AppData\Local\Python\bin\python.exe" (
  "%USERPROFILE%\AppData\Local\Python\bin\python.exe" launch.py
) else (
  py launch.py
)
if errorlevel 1 pause

