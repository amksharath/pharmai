@echo off
rem PharmAI - start the server (Waitress). First time: venv\Scripts\python manage.py init-db
rem then: venv\Scripts\python manage.py create-admin
cd /d "%~dp0"
venv\Scripts\python.exe manage.py serve
