@echo off
setlocal
chcp 65001 >nul
if not exist .venv\Scripts\python.exe (
  py -m venv .venv || exit /b 1
  .venv\Scripts\python.exe -m pip install --upgrade pip || exit /b 1
  .venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
)
.venv\Scripts\python.exe app.py
endlocal
