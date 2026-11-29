@echo off
rem Dashboard kisayolu (istege bagli). Masaustune kisayol olarak eklenebilir.
rem Proje klasorune gecer, sanal ortam varsa etkinlestirir ve "python baslat.py" calistirir.
rem Ek argumanlar aynen baslat.py komutuna gecer (ornek: dashboard.cmd --demo).
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
python baslat.py %*
if errorlevel 1 pause
