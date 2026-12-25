@echo off
cd /d "%~dp0"
if not exist .venv\pronto (
  echo Prima installazione, qualche minuto...
  py -3 -m venv .venv || goto errore
  .venv\Scripts\python -m pip install -r requirements.txt || goto errore
  echo ok> .venv\pronto
)
.venv\Scripts\python -m tutor || goto errore
exit /b 0
:errore
echo.
echo Qualcosa non ha funzionato. Serve Python 3.10 o successivo da python.org
pause
