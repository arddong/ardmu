@echo off
rem Builds dist\ArdMusic_Setup_<version>.exe  (PyInstaller folder build -> Inno Setup 6/7)
rem Override PY / ISCC before running if yours live elsewhere:  set PY=C:\path\python.exe
cd /d "%~dp0"
if "%PY%"=="" set PY=python
if "%ISCC%"=="" set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe
"%PY%" -m PyInstaller --noconfirm --clean --distpath _build\dist --workpath _build\work ArdMusic.spec || (echo [ERROR] PyInstaller failed & exit /b 1)
"%ISCC%" ArdMusic.iss || (echo [ERROR] Inno Setup failed & exit /b 1)
echo OK - see dist\
