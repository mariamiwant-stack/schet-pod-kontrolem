.PHONY: install run test seed smoke fmt

install:
	python -m pip install -r requirements.txt

run:
	uvicorn app.main:app --reload --port 8000

test:
	pytest -q

seed:
	python scripts/seed.py

smoke:
	python scripts/smoke_mcp.py

fmt:
	python -m compileall -q app
