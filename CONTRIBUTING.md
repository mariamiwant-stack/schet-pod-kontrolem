# Contributing

1. Python 3.11+; create venv.
2. `pip install -r requirements-dev.txt`.
3. Copy `.env.example` to `.env`, fill dev values.
4. Run:
   - `ruff check app tests`
   - `mypy app --ignore-missing-imports`
   - `pytest -q`
5. Do not commit `.env`, `data/*.db`, logs or real keys.
6. For a new LLM provider, implement `Provider.complete`, add a factory branch and mocked tests.
7. For DB changes, add a migration and update repositories; keep tenant filters.
