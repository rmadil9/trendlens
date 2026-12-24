# Loop State — TrendLens

Last run: 2026-12-24 (manual, with the Claude, MCP and article check work)

## High Priority (loop is acting or waiting on human)

- **Nothing is backed up.** The Qdrant volume (`trendlens_qdrant_data`) and the
  SQLite DB both live in Docker volumes on a single VPS with no snapshot, no
  export, and no off-box copy. The corpus is re-ingestible from RSS, but only
  going forward — anything older than what the feeds currently serve would be
  permanently lost. Effort: small (a cron'd `qdrant` snapshot + `sqlite3
  .backup` to object storage).
- **No uptime monitoring.** If the stack stops serving, nothing notices. The
  containers have `restart: unless-stopped` and the backend has a HEALTHCHECK,
  but a container stuck in a crashloop, an expired certificate, or a full disk
  would all go unobserved until someone opened the site. Effort: small
  (external ping on `/api/health`, which now returns 503 when degraded).

## Watch List

- **Log rotation.** `logs/ingest.log` and `logs/embed.log` on the VPS grow
  unbounded — hourly cron, no logrotate config. Not urgent, will matter.
- **`MAX_ARTICLES_PER_RUN=5`** means ~120 articles/day. The feeds had a backlog
  at deploy time. Fine steady-state; raise temporarily if the corpus needs to
  catch up.
- **The eval judge is not checked by a person yet.** `python -m eval.hand_check`
  writes a sheet with 10 verdicts.
- **Search precision is not measured** in the new evals, only whether the right
  article was found.
- **The article check misses subtle orders.** It caught 1 of 5 written by hand,
  and does not cover the MCP server.
- **No deploy-on-merge.** Deployment is by hand on the VPS, with
  `docker-compose.vps.yml`. Steps are in `deploy/VPS.md`.

## Resolved since last run

- ~~Articles could give the AI orders, with only the prompt against it~~: Bedrock
  Guardrails now scans them first. It reduces the risk, it does not remove it.
- ~~No cost cap on the public API~~: Claude has a daily budget
  (`CLAUDE_DAILY_BUDGET_USD`), then Gemini's free tier answers.
- ~~Stale eval scoresheet~~: replaced by automated evals, `backend/eval/BENCHMARK.md`.
- ~~`pydantic-settings` pinned but unused~~: removed.
- ~~READMEs point to a missing diagram and GIF~~: the root README has a diagram.

- ~~Failing `tests/test_day2.py`~~ — that file no longer exists; the suite was
  reorganised into 7 unit files plus integration markers (`backend/tests/README.md`).
  56 unit tests pass.
- ~~"today" time-window returns zero results~~ — root cause was a dead corpus
  (no cron was ever installed; last ingest 2026-07-05). Fixed by the production
  deploy: hourly ingest/embed crontab is now installed and verified on the VPS.
- ~~No CI configured~~ — `.github/workflows/ci.yml` shipped 2026-07-18.
- ~~No production Docker build~~ — 4-container stack live at
  `https://trendlens.adil9.tech` since 2026-08-17. See `Design.md` §9.
- ~~Untracked loop scaffolding at repo root~~ — committed.

## Recent Noise (ignored this run)

---
Run log: `loop-run-log.md`
