# AGENTS.md

## Test commands
- Backend, from `backend/`: `.venv/bin/python -m pytest -m "not integration"`
- Frontend, from `frontend/`: `npm run lint` and `npm run build`
- Plugin, from the root: `claude plugin validate --strict plugin`

Integration tests and `eval/` call paid or limited APIs: ask before running them.

## Loop conventions
- Report-only week one (L1) before enabling auto-fix (L2)
- See LOOP.md for cadence and human gates
