@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Resetting the demo database (synthetic data, seed 42). Close the app first.
if exist ".venv\Scripts\activate.bat" call .venv\Scripts\activate.bat
python db\generate_data.py
echo Done. Start the app with start_demo.bat
pause
