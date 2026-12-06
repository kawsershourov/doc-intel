# Progress

## Current
- T2 File type detection

## Decisions / blockers
- Postgres 18 instead of 17: Homebrew's pgvector bottle only ships for PG 18/19.
- Redis must be addressed as `localhost` (127.0.0.1 TCP_NODELAY error under the sandbox).
