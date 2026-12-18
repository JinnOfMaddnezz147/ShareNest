@echo off
REM One-click setup for Windows. Run from this folder: setup_and_run.bat
REM Existing data in db.sqlite3 is kept; new data is added alongside it.
if not exist venv (
    python -m venv venv
)
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate
REM Loads demo data only when the database has none (skipped otherwise).
python manage.py seed_demo
start "" http://127.0.0.1:8000/
python manage.py runserver
