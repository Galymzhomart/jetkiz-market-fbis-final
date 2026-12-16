@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   Jetkiz Market - starting the demo
echo ============================================

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python is not installed or not in PATH.
  echo Install Python 3.12 from python.org and tick "Add python.exe to PATH".
  pause
  exit /b
)

if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
  mkdir "%USERPROFILE%\.streamlit" 2>nul
  > "%USERPROFILE%\.streamlit\credentials.toml" echo [general]
  >> "%USERPROFILE%\.streamlit\credentials.toml" echo email = ""
)

if not exist ".venv\Scripts\activate.bat" (
  echo.
  echo First start: installing libraries, this takes 2-4 minutes...
  python -m venv .venv
  call .venv\Scripts\activate.bat
  python -m pip install --upgrade pip
  pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)

echo.
echo Opening the app: http://localhost:8501   (on a phone in the same Wi-Fi: use the Network URL below)
echo Demo accounts: customer1/customer123, customer2/customer123, staff1/staff123, manager1/manager123
echo Do NOT close this window while you use the app. Press Ctrl+C to stop.
python -m streamlit run streamlit_app.py
pause
