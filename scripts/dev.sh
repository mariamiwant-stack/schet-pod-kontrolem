#!/usr/bin/env bash
set -euo pipefail

python -m venv .venv
if [ -f .venv/bin/activate ]; then
  source .venv/bin/activate
else
  source .venv/Scripts/activate
fi

pip install -r requirements.txt
cp -n .env.example .env || true

echo "Готово. Заполни .env и запусти: make run"
