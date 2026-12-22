#!/bin/bash
cd "$(dirname "$0")"
set -e
if [ ! -d .venv ]; then
    python3.12 -m venv .venv
fi
source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn frontend.web:app --reload --port 8000
