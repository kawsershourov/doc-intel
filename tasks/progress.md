# Progress

## Current
- T2 File type detection

## Decisions / blockers
- Postgres 18 instead of 17: Homebrew's pgvector bottle only ships for PG 18/19.
- Redis must be addressed as `localhost` (127.0.0.1 TCP_NODELAY error under the sandbox).
- BLOCKER (needs user): no LLM credentials on this machine — ANTHROPIC_API_KEY is set but empty, no OPENAI_API_KEY. Needed for the live Claude smoke test (T8 step 5) and the measured LLM evaluation (T21). Fix: `ant auth login` or put ANTHROPIC_API_KEY in backend/.env.
