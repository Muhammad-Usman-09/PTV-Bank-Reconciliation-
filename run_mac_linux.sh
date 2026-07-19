#!/bin/bash
echo "============================================"
echo "  PTV Bank Reconciliation System - Starting"
echo "============================================"
echo ""

if ! command -v python3 &> /dev/null; then
    echo "[ERROR] Python 3 is not installed."
    echo "Please install it from https://www.python.org/downloads/"
    exit 1
fi

echo "Checking / installing required packages, please wait..."
python3 -m pip install -r requirements.txt --quiet

echo ""
echo "Launching application in your browser..."
echo ""
python3 -m streamlit run app.py
