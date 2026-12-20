#!/bin/bash
cd "$(dirname "$0")"
python3 -c "import tkinter" 2>/dev/null || { echo "tkinter가 없습니다. python.org 에서 받은 Python을 쓰거나 'brew install python-tk' 를 실행하세요."; exit 1; }
python3 -m pip install --user -r requirements.txt
python3 typing_jazz.py
