@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1

call setup.bat --quiet --build
if errorlevel 1 goto failed

".venv\Scripts\python.exe" build_release.py
set "_ds3_exit_code=%errorlevel%"
popd
if not "%_ds3_exit_code%"=="0" pause
exit /b %_ds3_exit_code%

:failed
popd
pause
exit /b 1
