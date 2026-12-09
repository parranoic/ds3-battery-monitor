@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1

rem Locate an installed Python without triggering Python Manager or Store installs.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
set "_ds3_python_check=import sys; sys.exit(not (sys.implementation.name == 'cpython' and sys.version_info.major == 3 and sys.version_info.minor in range(11, 16)))"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "%_ds3_python_check%" >nul 2>nul
    if not errorlevel 1 goto use_venv
)

python -c "%_ds3_python_check%" >nul 2>nul
if not errorlevel 1 goto use_python

for %%V in (3.15 3.14 3.13 3.12 3.11) do (
    py -%%V -c "%_ds3_python_check%" >nul 2>nul
    if not errorlevel 1 (
        py -%%V scripts\setup_env.py %*
        goto finish
    )
)

echo Install CPython 3.11 through 3.15 and run setup.bat again.
echo https://www.python.org/downloads/windows/
goto failed

:use_venv
".venv\Scripts\python.exe" scripts\setup_env.py %*
goto finish

:use_python
python scripts\setup_env.py %*

:finish
if errorlevel 1 goto failed
popd
exit /b 0

:failed
popd
if /i not "%~1"=="--quiet" pause
exit /b 1
