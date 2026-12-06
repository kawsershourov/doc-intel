# Progress

## Current
- T2 File type detection

## Decisions / blockers
- Postgres 18 instead of 17: Homebrew's pgvector bottle only ships for PG 18/19.
- Redis must be addressed as `localhost` (127.0.0.1 TCP_NODELAY error under the sandbox).
- BLOCKER (needs user): no LLM credentials on this machine — ANTHROPIC_API_KEY is set but empty, no OPENAI_API_KEY. Needed for the live Claude smoke test (T8 step 5) and the measured LLM evaluation (T21). Fix: `ant auth login` or put ANTHROPIC_API_KEY in backend/.env.

## Frontend design direction (Task 17)
Operations console for accounts-payable clerks: calm and data-dense, with no card grids.
- **Palette:** carbon-copy paper `#EEF2F5`, white sheets, ink navy `#16263A`, one carbon-blue action colour `#2747C8`. Status colours (done `#0F7B6C`, review `#A35F00`, failed `#B42318`) are used only for status.
- **Type:** Public Sans, a civic and data-dense face, on a 14 px base with a 1.2 scale. Tabular numerals are on everywhere so amounts line up.
- **The one expressive element:** status shown as a rubber stamp (a double-ruled outline, slightly tilted). Everything else is quiet tables with row dividers.
- **Metrics:** a single strip of figures separated by vertical rules, not tiles.
