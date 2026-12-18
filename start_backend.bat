@echo off
if not exist .venv\Scripts\python.exe (
  echo Create the environment first: python -m venv .venv
  echo Then install dependencies: .venv\Scripts\python -m pip install -r requirements.txt
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
