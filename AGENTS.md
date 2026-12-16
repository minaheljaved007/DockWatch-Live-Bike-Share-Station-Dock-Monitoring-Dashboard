# DockWatch Agent Rules

- Follow `docs/DockWatch_PRD_v1.2.pdf` exactly. Do not change technologies, services, interfaces, or behavior without approval.
- Work on one PRD phase at a time.
- Before changing files or runtime configuration, audit the relevant code and state, explain proven findings, and propose the smallest fix.
- Wait for explicit user approval before implementing proposed fixes.
- Preserve existing behavior and tests. Never weaken, skip, mock, or delete tests; ask before changing a test that conflicts with the PRD.
- Run the relevant tests before claiming completion, and report actual results honestly.
- Never reveal, commit, or copy secrets outside `.env`.
- Never run `docker compose down -v`, delete Docker volumes/data, or remove unrelated containers.
- Record symptoms, proven root causes, fixes, and changed files in `docs/PROGRESS.md` and `docs/ERRORS.md`.
