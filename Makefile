SHELL := /bin/bash
PY := backend/.venv/bin/python
PG_BIN := /opt/homebrew/opt/postgresql@18/bin

PROVIDER ?= anthropic

.PHONY: setup db api worker web test test-backend test-frontend e2e eval-data eval eval-llm lint

setup:
	cd backend && /opt/homebrew/opt/python@3.12/bin/python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"
	cd frontend && npm install

db:
	-$(PG_BIN)/createdb docintel
	-$(PG_BIN)/createdb docintel_test
	-$(PG_BIN)/createdb docintel_eval
	for d in docintel docintel_test docintel_eval; do $(PG_BIN)/psql -d $$d -qc 'CREATE EXTENSION IF NOT EXISTS vector'; done
	cd backend && .venv/bin/alembic upgrade head

api:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

worker:
	cd backend && .venv/bin/arq app.worker.tasks.WorkerSettings

web:
	cd frontend && npm run dev

test: test-backend test-frontend

test-backend:
	cd backend && .venv/bin/pytest --cov=app --cov-report=term-missing

test-frontend:
	cd frontend && npm test

e2e:
	cd frontend && npx playwright test

eval-data:
	cd backend && .venv/bin/python -m eval.generate_dataset --out eval/dataset --seed 42 --big-pages 1000 --sample 10

eval: eval-data  # offline baseline; needs no API key
	cd backend && .venv/bin/python -m eval.run_eval --dataset eval/dataset --provider heuristic
	cd backend && .venv/bin/python -m eval.run_eval --report

eval-llm:  # needs ANTHROPIC_API_KEY (or PROVIDER=openai with OPENAI_API_KEY); one API call per invoice
	cd backend && .venv/bin/python -m eval.run_eval --dataset eval/dataset --provider $(PROVIDER)
	cd backend && .venv/bin/python -m eval.run_eval --report

lint:
	cd backend && .venv/bin/ruff check app tests eval
