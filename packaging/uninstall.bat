@echo off
rem WhoSatHere uninstaller. Lives at the root of the packaged (PyInstaller)
rem folder next to whosathere.exe. Double-click to remove everything:
rem   1. stops any running WhoSatHere,
rem   2. runs "whosathere-cli.exe uninstall" (autostart entry, Credential
rem      Manager secrets, optional data folder, desktop shortcut),
rem   3. deletes this program folder via a helper script in %TEMP%
rem      (a batch file cannot delete the folder it is running from).
rem ASCII-only on purpose: cmd.exe garbles Vietnamese diacritics under the
rem default OEM codepage, so the Vietnamese lines are written without them.
setlocal
title WhoSatHere - Uninstall / Go cai dat

echo === WhoSatHere Uninstall / Go cai dat ===
echo.
choice /c YN /m "Remove WhoSatHere? / Go cai dat WhoSatHere?"
if errorlevel 2 exit /b 0

echo.
echo Delete data too? (enrolled faces, config, captured incidents)
choice /c YN /m "Xoa luon du lieu (khuon mat, config, bang chung)?"
if errorlevel 2 (set "DELDATA=") else (set "DELDATA=--delete-data")

echo.
echo Stopping WhoSatHere... / Dang tat WhoSatHere...
taskkill /im whosathere.exe /f >nul 2>&1
taskkill /im whosathere-cli.exe /f >nul 2>&1

"%~dp0whosathere-cli.exe" uninstall --yes %DELDATA%

set "DIR=%~dp0"
set "DIR=%DIR:~0,-1%"
set "CLEANER=%TEMP%\whosathere_uninstall_cleanup.bat"
> "%CLEANER%" echo @echo off
>>"%CLEANER%" echo timeout /t 2 /nobreak ^>nul
>>"%CLEANER%" echo rd /s /q "%DIR%"
>>"%CLEANER%" echo del "%%~f0"

echo.
echo Removing program folder... / Dang xoa thu muc chuong trinh...
echo Done. / Xong.
cd /d "%TEMP%"
start "" /min cmd /c "%CLEANER%"
endlocal
exit
