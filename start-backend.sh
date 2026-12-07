#!/bin/bash
set -e
cd "$(dirname "$0")/backend"
pip install -r requirements.txt -q
python -m app.db.migrate
uvicorn main:app --reload --port 8000
