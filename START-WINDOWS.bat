@echo off
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
if not exist venv\Scripts\python.exe %PY% -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt || goto end
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:5000/admin"
venv\Scripts\python.exe app.py
:end
pause
