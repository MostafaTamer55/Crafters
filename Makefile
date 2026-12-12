.PHONY: dev test lint docker-up docker-down

PYTHON ?= .venv/Scripts/python.exe
ifeq ($(wildcard $(PYTHON)),)
PYTHON := python
endif

dev:
	$(PYTHON) -m uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000

test:
	$(PYTHON) -m pytest -v

lint:
	$(PYTHON) -m ruff check .

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down
