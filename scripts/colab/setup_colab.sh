#!/usr/bin/env bash
# AutoLab one-shot setup for Google Colab (or any Linux box).
# Usage:  bash setup_colab.sh
set -e
echo "== AutoLab setup =="
pip install -q -r requirements.txt
python scripts/check_env.py
echo ""
echo "Setup finished. Next steps:"
echo "  1. put your datasets under data/raw/  (see docs/DATA_CONTRACTS.md)"
echo "  2. calibrate detectors:  python scripts/calibrate_detectors.py --csv <your.csv>"
echo "  3. launch the GUI:       python -m autolab.gui.app"
