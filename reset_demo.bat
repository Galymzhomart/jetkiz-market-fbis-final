@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python db\generate_data.py
echo Demo database reset. Now run start_demo.bat
pause
