# AGENTS.md — Document Intelligence System

Guide for AI coding agents (and humans) working in this repo.

## Layout
- `backend/` — FastAPI API, arq worker, processing/extraction/validation/search (Python 3.12)
- `frontend/` — Next.js (App Router, TypeScript, Tailwind)
- `specs/` — one spec per feature with **measurable acceptance criteria**
- `tasks/` — `todo.md` (upcoming), `progress.md` (current + blockers), `completed.md` (done + verification)
- `docs/` — architecture, schema, evaluation report, test results, AI disclosure

## Commands
| Purpose | Command |
|---|---|
| Install everything | `make setup` |
| Create DBs + pgvector | `make db` |
| Run API (port 8000) | `make api` |
| Run worker | `make worker` |
| Run web (port 3000) | `make web` |
| All tests | `make test` |
| Backend tests only | `make test-backend` |
| Evaluation | `make eval` |

## Workflow (spec → test → code → verify)
1. Read the spec in `specs/` for the feature. Acceptance criteria are the contract.
2. Write a failing test for the expected behavior; run it and confirm *why* it fails.
3. Implement the smallest change; rerun; then run the whole suite.
4. Check the feature in a browser when it has UI.
5. Record what passed, what failed, what is untested in `tasks/completed.md`.

## Conventions
- Python: type hints everywhere, `ruff` clean, no network in unit tests (use `HeuristicProvider`/fakes, `HashEmbedder`).
- Never invent extracted values: a value not present in the source must be `null`.
- Errors that a user can act on carry a stable code (`CORRUPT_FILE`, `ENCRYPTED_PDF`, …).
- Money is `Decimal`, never float. Tolerance `max(0.01, 0.5%)`.
- Secrets only in `backend/.env` (git-ignored). Never log API keys or document contents at INFO.
