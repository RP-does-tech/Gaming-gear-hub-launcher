@echo off
setlocal
cd /d "%~dp0"
title Gaming Gear Hub (local)

where python >nul 2>nul
if %errorlevel%==0 (
    python server.py
    goto :end
)

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 server.py
    goto :end
)

echo.
echo Python 3 is required but was not found on PATH.
echo Install it from https://www.python.org/downloads/ and try again.
echo.
pause

:end
endlocal
