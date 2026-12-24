# Project Progress

Last updated: 2026-12-24

## Current phase

**Phase 2 — Data import and entity resolution**

Status: **approved by the owner, not started**

Next approved task: **Phase 2**, including a table for the providers' original data.

| Phase | Version | Status |
|---|---|---|
| 0 — Repository audit and specification | — | Approved 2026-12-24 |
| 1 — Foundation and database | v1.0 | Approved 2026-12-24 |
| 2 — Data import and entity resolution | v1.0 | Approved to start |
| 3 — Feature engineering and baseline models | v1.0 | Not started |
| 4 — Dixon-Coles and backtesting | v1.0 | Not started |
| 5 — REST API and frontend MVP | v1.0 | Not started |
| 6 — Calibration and Monte Carlo | v1.1 | Not started |
| 7 — AI Research Agent | v1.1 | Not started |
| 8 — Advanced models and Post-MVP | v2.0 | Not started |

## Completed tasks

### Phase 1

- [x] Repository moved to `C:\dev\ai-sports-predictor`; Git and documentation verified after the move
- [x] Git configured: `.gitignore`, `.gitattributes`
- [x] Backend environment: Python 3.12 in `backend/.venv`, pinned `requirements.txt`
- [x] Environment variables: `.env.example`, validated settings
- [x] PostgreSQL 17 through Docker Compose on host port 5433
- [x] SQLAlchemy models for the nine initial tables
- [x] Alembic configured, initial migration `0001` created and applied
- [x] FastAPI with `GET /api/v1/health`
- [x] React, TypeScript, Vite and Tailwind CSS
- [x] Frontend shows the backend and database status, through the Vite proxy
- [x] Initial tests
- [x] `README.md` created; `CLAUDE.md` and this file updated

### Phase 0

- [x] Repository, environment and existing implementation inspected and documented
- [x] OpenFootball coverage checked (read-only, files kept outside the repository)
- [x] `CLAUDE.md`, `docs/PROJECT_SPEC.md` (coverage checklist in Appendix A) and `docs/PROGRESS.md` created

## Pending tasks

- [ ] Owner confirms that the project works from `C:\dev\ai-sports-predictor`. Until then, never delete the old copy in OneDrive

### Requirements the owner added for Phase 2

- Handle both OpenFootball score formats explicitly: `[0, 0]` and `{"ft": [0, 0]}`.
- Add tests proving that 0-0 matches are imported correctly.

## Phase 0 audit findings

State of the repository and computer before Phase 1.

### Repository

- Branch `main`, one commit (`4d58eaa Initial commit`), one remote (`origin`).
- The only tracked file was `LICENSE` (MIT). There is no application code, so nothing to reuse or migrate.
- `.gitignore`, `README.md` and `.env.example` do not exist yet.

### Environment

| Tool | Found | Note |
|---|---|---|
| Python | 3.13.5 (default), 3.12.10 | The project needs 3.12: use `py -3.12` |
| Node.js / npm | 24.15.0 / 11.12.1 | |
| Docker / Compose | 29.6.1 / 5.2.0 | Docker engine was not running |
| PostgreSQL | 17.10 | Windows service running on port 5432 |
| Git / GitHub CLI | 2.55.0 / 2.103.0 | `core.autocrlf` is `true` |

- No project virtual environment exists. Both global Python installs hold many packages from other work.
- Global Python 3.12 has most of the backend stack, but not `respx`.
- `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `GROQ_API_KEY`, `FOOTBALL_DATA_API_KEY` and `DATABASE_URL` are not set.

### OpenFootball data (`openfootball/football.json`, checked 2026-12-24)

- All 14 historical league-seasons exist: 380 matches, 20 teams and a full-time score for every match, with no duplicate pairings.
- **0-0 scores change format.** Up to 2024/25 a goalless draw is `{"ft": [0, 0]}`. From 2025/26 it is a plain list, `[0, 0]`. This affects all 42 goalless draws in 2025/26 (27 Premier League, 15 La Liga).
- **Team names change between seasons.** Many teams have a different name in 2019/20 than later: `Aston Villa` / `Aston Villa FC`, `CD Alavés` / `Deportivo Alavés`, `Atlético Madrid` / `Club Atlético de Madrid`.
- Matches have no provider ID, and kick-off times have no time zone.
- 2026/27 is stale: the last result is from 2026-09-20, and 211 matches dated before 2026-12-24 have no score.

## Decisions

| Date | Decision | Reason |
|---|---|---|
| 2026-12-24 | Technical documents are in English; explanations and reports are in Romanian | Spec §24 |
| 2026-12-24 | Spec section numbers match the source prompt | Makes coverage checkable |
| 2026-12-24 | `README.md` is deferred to Phase 1 | Not in the list of files Phase 0 may create |
| 2026-12-24 | Owner: move the repository to `C:\dev\ai-sports-predictor` | OneDrive syncing can lock files |
| 2026-12-24 | Owner: PostgreSQL in Docker Compose, host port 5433; leave the local PostgreSQL untouched | Port 5432 is already in use |
| 2026-12-24 | Owner: decide promoted-team initialisation in Phase 4 | Strategies can then be compared by backtesting |
| 2026-12-24 | Owner: missing API keys do not block Phase 1 | Providers are integrated in later phases |
| 2026-12-24 | Synchronous SQLAlchemy | Easier to understand and debug; enough for a local application |
| 2026-12-24 | Added `uvicorn`, `psycopg` and `pydantic-settings` to the stack | FastAPI needs a server, SQLAlchemy needs a PostgreSQL driver, settings need validation |
| 2026-12-24 | Install each library in the phase that first uses it | Data and model libraries, `respx` and Recharts are not needed yet |
| 2026-12-24 | A season belongs to one league, and matches refer only to the season | The league and season of a match cannot contradict each other |
| 2026-12-24 | `UtcDateTime` column type rejects datetimes without a time zone | OpenFootball times have no zone, so a mistake would silently shift kick-offs |
| 2026-12-24 | `predictions.data_cutoff_at` stores the limit of the information used | Makes data leakage checkable |
| 2026-12-24 | Vite forwards `/api` to the backend | No CORS configuration needed |
| 2026-12-24 | Tests run on real PostgreSQL, in temporary databases | Constraints and JSONB behave differently in SQLite |
| 2026-12-24 | Owner: add a table for each provider's original match data | Keeps provenance and makes differences between providers visible |

## Known issues and risks

| # | Issue | Proposed handling | Phase |
|---|---|---|---|
| 1 | The repository is inside OneDrive. Syncing `.venv` and `node_modules` can cause locked files and slow installs | **Resolved:** moved to `C:\dev\ai-sports-predictor` | 1 |
| 2 | Local PostgreSQL already uses port 5432 | **Resolved:** Docker database uses host port 5433 | 1 |
| 3 | Skipping list-form scores would remove every 0-0 from 2025/26 and bias the holdout | Accept both formats; test with both | 2 |
| 4 | Team names differ between seasons of the same provider | Explicit, reviewed mapping table | 2 |
| 5 | OpenFootball has no match IDs or team IDs | Build a deterministic external key; use the source name as external team ID | 2 |
| 6 | OpenFootball times have no time zone, but storage must be UTC | Confirm the convention, then convert using each league's time zone | 2 |
| 7 | OpenFootball lags on 2026/27 results | Use football-data.org for the current season; its access limits are not yet verified | 2 |
| 8 | Elo alone gives no goals, exact scores or Over/Under, and needs a rule for draws | Limit Elo to 1X2 and document the draw method | 3 |
| 9 | Promoted-team strategy 1 needs second-tier results, which are outside the initial competitions | See open decision 1 | 4 |
| 10 | Validation holds one season, so only 6 promoted teams, for comparing 5 strategies | Report uncertainty; do not over-read small differences | 4 |
| 11 | 2023/24 is used for tuning, strategy choice and later calibration | Document possible optimism; keep holdout untouched | 4, 6 |
| 12 | A postponed match keeps its original matchweek label | Build training windows by date, never by matchweek number | 4 |
| 13 | `matches` stores the provenance of one provider only, but provider conflicts require keeping the original data of each | Approved by the owner: separate table for provider records | 2 |
| 14 | 290 La Liga 2026/27 matches in OpenFootball have no kick-off time, and `matches.kickoff_at` is mandatory | Take current-season fixtures from football-data.org; never invent a time | 2 |
| 15 | Starlette's test client warns that `httpx` is deprecated in favour of `httpx2` | Keep `httpx`, as the spec requires; review when upgrading FastAPI | 5 |

## Open decisions for the owner

1. Promoted-team initialisation, including whether strategy 1 needs second-tier data. Postponed by the owner to Phase 4.

## Tests and results

### Phase 1, run on 2026-12-24

| Check | Result |
|---|---|
| `pytest` | 24 passed, 1 deprecation warning (issue 15) |
| `alembic upgrade head`, `alembic check` | Applied; models and migration match |
| `npm run build` (type check and build) | Passed |
| Health endpoint, direct and through Vite | `200`, database `ok` |
| Page in a real browser: healthy, loading, database down, database recovered, backend down | Correct in all five states |

The browser check was a manual script and is not part of the repository. The frontend has no automated tests yet.

### Phase 0, run on 2026-12-24

- Spec against source prompt: 103/103 headings, 650/650 bullets, 72/72 numbered items.
