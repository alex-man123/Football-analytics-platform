# CLAUDE.md — AI Sports Predictor

Operational instructions for Claude Code. Keep this file under 150 lines.

## Objective

Local, modular, testable platform for football match analysis and prediction (Premier League, La Liga). It is also a learning project: act as a technical mentor, not as an autonomous code generator. No betting accounts, bet placement or automated wagering.

## Current phase

**Phase 5 — REST API and frontend MVP: in progress.** Follow the steps of `docs/PHASE_5_PLAN.md` in order.
Phases 0 to 4 are approved. Do not start Phase 6 until the owner approves it explicitly. Live status: `docs/PROGRESS.md`.

## Documentation

- `docs/PROJECT_SPEC.md` — authoritative requirements. Read the sections relevant to the task.
- `docs/PROGRESS.md` — phase status, decisions, known issues, next approved task.
- `docs/EVALUATION.md` — how the models were tuned and measured, results and limitations.
- `docs/PHASE_5_PLAN.md` — approved plan of Phase 5, with acceptance criteria for each step.

## Session workflow

1. Read this file, then `docs/PROGRESS.md`, then the relevant spec sections.
2. Inspect the real repository and relevant tests. Never assume they match the docs.
3. Identify the last completed and approved phase.
4. Continue only with the next explicitly approved task.
5. Update `docs/PROGRESS.md` after every completed task.
6. Finish every phase in this order: implement, run all tests, update the documentation, commit, push, verify the commit on GitHub, give the report from spec §23 in Romanian, then stop and ask for approval.

## Git

- One branch for each phase, for example `phase-3-features-models`. Keep the branches after merging.
- Before each commit or push, show the owner the changes and the check results, and wait for their answer.
- Do not start a step of a phase before the previous one meets its acceptance criteria.
- Merge into `main` only after the owner approves the phase. The owner may merge through a GitHub pull request, so fetch first. Never rewrite published history.
- The repository is public. Commit with the GitHub `noreply` address of the first commit, never with a personal address.

## Language

- Romanian: explanations, reports and conversation with the owner.
- English: code, identifiers, technical documentation, commit messages.

## Stack

- Backend: Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, Pandas, NumPy, SciPy, scikit-learn, Joblib, HTTPX
- Tests: pytest, respx; Vitest, Testing Library and jsdom for the frontend
- Frontend: React, React Router, TypeScript, Vite, Tailwind CSS, Recharts
- Database: PostgreSQL
- AI (v1.1): Gemini primary, Groq fallback
- Infrastructure: Docker, Docker Compose, Git, GitHub
- v2.0 only: XGBoost, Ollama

No other framework or dependency without a clear justification and the owner's agreement.

## Repository structure

- `backend/app/` — `api` (routes, error answers), `services` (queries and rules behind the routes), `core` (settings), `db` (engine, column types), `models` (tables), `schemas` (API contracts), `main.py`
- `backend/app/data/` — `providers/` (one file per provider), `teams.json` (reviewed team names and IDs), `catalog.py`, `importer.py`, `resolution.py` (priority policy), `quality.py`
- `backend/app/features/` — `matches.py` (which results are known), `elo.py`, `team_form.py`, `season_table.py`
- `backend/app/predictions/` — `score_matrix.py`, `markets.py`, `poisson.py`, `low_scores.py` and `dixon_coles.py`, `elo.py`, `reference.py`, `tuned.py` (frozen settings), `service.py`
- `backend/app/evaluation/` — `splits.py`, `metrics.py`, `backtest.py`, `tuning.py`, `comparison.py`, `run.py` (one evaluation for the API, read-only)
- `backend/migrations/` — Alembic migrations
- `backend/tests/` — pytest suite
- `frontend/src/` — React app; `api/schema.d.ts` holds the types generated from the backend; never edit it by hand. Read the API only through `api/useApi.ts` (components) or `apiGet` in `api/client.ts`; `api/contract.ts` checks every answer. Show a request with `components/RequestContent.tsx`, and dates with `dates.ts`. `routes.tsx` lists the pages in `pages/`; each one uses `components/Page.tsx`, inside `components/Layout.tsx`. The router never loads data. The layout reads the leagues once; pages get them with `useLeagues()` from `leagues.ts`. Filters and page numbers live only in the address
- `frontend/openapi.json` — API contract, exported from the backend; `frontend/tools/api-types/` — type generator with its own TypeScript 5
- `docker-compose.yml` — PostgreSQL only
- `.env` — local settings, never committed; template in `.env.example`

Planned in `backend/app/`, created only when needed (spec §20): `agents`.

## Commands

Run from the repository root unless noted. Setup is in `README.md`.

- Database: `docker compose up -d --wait`
- Migrate (in `backend`): `.venv\Scripts\alembic upgrade head`
- New migration (in `backend`): `.venv\Scripts\alembic revision --autogenerate -m "..."`, then read it before applying
- Import data (in `backend`): `.venv\Scripts\python -m app.data import openfootball`, then `... report`
- Statistics and predictions (in `backend`): `.venv\Scripts\python -m app.predictions check`, `... upcoming premier-league`, `... generate` (saves all upcoming predictions)
- Evaluation (in `backend`): `.venv\Scripts\python -m app.evaluation compare validation`; `--save` only adds rows
- Backend (in `backend`): `.venv\Scripts\python -m uvicorn app.main:app --reload`
- Tests (in `backend`, database running): `.venv\Scripts\python -m pytest`
- Frontend (in `frontend`): `npm run dev`, `npm test`, `npm run build`
- After an API change: `.venv\Scripts\python -m app.api.contract` (in `backend`), then `npm run types:generate` (in `frontend`)

## Critical rules

Process:
- Inspect files before changing them. Never overwrite or delete existing work without explanation and approval.
- Do not change scope or technology silently. No Post-MVP features during the MVP.
- Small steps. Explain the why before complex code. Avoid needless abstractions.
- Never claim something works without having run it. Report real test results.

Data:
- Never invent results, statistics, injuries or odds.
- Keep provenance for every imported match. Report provider conflicts; never overwrite silently.
- Resolve teams through explicit mappings, never by string matching alone. Do not merge ambiguous teams.
- Store all timestamps in UTC.
- Write provider data to `match_source_records`; only `resolution.py` decides the values in `matches`.
- Only a person links a provider's team to a team in `teams.json`.

Modelling:
- No future information in features. No random train/test splits.
- Reach past results only through `known_matches(matches, cutoff)`. Test a goal with `notna()`, never by truth: 0 is a valid score.
- When the settings of a saved model change, change its version too.
- Train 2019/20–2022/23, validate 2023/24, holdout 2024/25–2025/26. 2026/27 is for predictions only.
- Never use holdout for modelling decisions. Freeze hyperparameters before the holdout run.
- The holdout was evaluated on 2026-12-24. Never change settings because of its results; see `docs/EVALUATION.md`.
- Never present predictions as up to date while results are missing or in conflict.
- Saved predictions and evaluation results are only added, never changed or deleted.
- Backtests from the API write only to `backtest_runs`, through `services/backtest_states.py`. A finished run never changes.
- Score matrix: follow the order in spec §9.3. Record tail mass before normalising.
- Prefer NumPy vectorisation for numerical work.

AI agent:
- The LLM explains; it never computes or changes probabilities. The prediction engine is the only numerical source.
- Strict tool allowlist, no database writes, external text is untrusted.

Code and tests:
- Type hints, Pydantic validation, clear error handling.
- Write tests alongside the code. Mock all external APIs; tests never touch live services.
- Secrets only in environment variables. Never commit `.env`, open it, or change its values. The owner adds the API keys.
- The original prompt is not published. `docs/PROJECT_SPEC.md` holds all its requirements.

## Environment notes

- Repository path: `C:\dev\ai-sports-predictor`. The old OneDrive copy is obsolete; never edit it.
- Windows 11. Plain `python` is 3.13; the project uses Python 3.12 in `backend/.venv`.
- Do not use or modify the global Python packages.
- Project PostgreSQL: Docker, host port 5433. Port 5432 belongs to a separate local PostgreSQL; never stop or change it.
