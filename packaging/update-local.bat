@echo off
REM Copy the freshly built onedir app (packaging\dist\whosathere) over the
REM installed copy in %LOCALAPPDATA%\Programs\WhoSatHere. The Inno Setup
REM uninstaller (unins000.exe/.dat) is left in place: nothing is purged,
REM files are only overwritten.
setlocal
set "SRC=%~dp0dist\whosathere"
set "DST=%LOCALAPPDATA%\Programs\WhoSatHere"

if not exist "%SRC%\whosathere.exe" (
    echo Khong tim thay ban build tai "%SRC%".
    echo Chay: pyinstaller packaging\whosathere.spec
    pause
    exit /b 1
)

echo Dang dong WhoSatHere...
taskkill /IM whosathere.exe /F >nul 2>&1
taskkill /IM whosathere-cli.exe /F >nul 2>&1
timeout /t 2 /nobreak >nul

echo Dang chep ban moi vao "%DST%"...
robocopy "%SRC%" "%DST%" /E /IS /IT /R:2 /W:2 >nul
if %ERRORLEVEL% GEQ 8 (
    echo LOI: chep that bai. Dong het WhoSatHere roi chay lai file nay.
    pause
    exit /b 1
)

echo Xong. Mo lai WhoSatHere tu Start Menu.
pause
