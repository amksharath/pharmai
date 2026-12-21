#!/bin/sh
# PharmAI - start the server (Waitress). First time:
#   python3 -m venv venv && venv/bin/pip install -r requirements.txt
#   venv/bin/python manage.py init-db && venv/bin/python manage.py create-admin
cd "$(dirname "$0")"
exec venv/bin/python manage.py serve
