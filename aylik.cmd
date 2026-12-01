@echo off
rem Aylik rutin sihirbazi (aylik.py). Masaustune kisayol olarak eklenebilir.
rem Sanal ortamin Python'unu dogrudan cagirir (etkinlestirme gerekmez); ek argumanlar aynen
rem aylik.py'ye gecer (ornek: aylik.cmd fiyat, aylik.cmd on-bes, aylik.cmd --prova).
rem Pencere sonda her zaman bekler; ozet okunmadan kapanmaz.
setlocal
cd /d "%~dp0"
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo Sanal ortam bulunamadi: .venv\Scripts\python.exe
  echo README "Kurulum": python -m venv .venv ve pip install -r requirements-kilit.txt
  echo.
  echo Kapatmak icin bir tusa basin.
  pause >nul
  exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0aylik.py" %*
set KOD=%ERRORLEVEL%
echo.
echo Kapatmak icin bir tusa basin.
pause >nul
exit /b %KOD%
