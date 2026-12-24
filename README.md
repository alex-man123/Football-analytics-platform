# AI Sports Predictor

A local platform for analysing and predicting football matches, starting with the Premier League and La Liga. It is built for learning, experimentation and portfolio use. It does not place bets or connect to bookmakers.

> **Status:** Phase 1 of 8 (foundation and database). There is no football data and there are no predictions yet.

## Features

Available now:

- FastAPI backend with a health endpoint that also checks the database
- PostgreSQL schema for leagues, seasons, teams, matches, predictions and evaluation results
- React page showing the status of the API and the database

Planned features are listed in the [roadmap](#roadmap).

## Architecture

```text
Browser ──> Vite + React (5173) ── /api ──> FastAPI (8000) ──> PostgreSQL in Docker (5433)
```

- `backend/app/` — API, configuration, database models
- `backend/migrations/` — Alembic migrations
- `backend/tests/` — automated tests
- `frontend/src/` — React application
- `docs/` — full specification and project progress

## Prerequisites

- Python 3.12
- Node.js 24 (the version used in development)
- Docker Desktop, running

## Installation

The commands below are for Windows PowerShell, starting in the repository root.

### 1. Configure the environment

```powershell
Copy-Item .env.example .env
```

Open `.env` and set your own `POSTGRES_PASSWORD`. Git ignores this file.

| Variable | Meaning | Default |
|---|---|---|
| `POSTGRES_HOST` | Database host | `127.0.0.1` |
| `POSTGRES_PORT` | Database port on your computer | `5433` |
| `POSTGRES_DB` | Database name | `football` |
| `POSTGRES_USER` | Database user | `football` |
| `POSTGRES_PASSWORD` | Database password | none, you must set it |

PostgreSQL reads the name, user and password only when it first creates its data volume. Changing them in `.env` later does not change an existing database.

### 2. Start the database

```powershell
docker compose up -d --wait
```

### 3. Install the backend and create the tables

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\alembic upgrade head
```

### 4. Install the frontend

```powershell
cd ..\frontend
npm ci
```

## Running the application

Use two terminals, both starting in the repository root.

Backend:

```powershell
cd backend
.venv\Scripts\python -m uvicorn app.main:app --reload
```

Frontend:

```powershell
cd frontend
npm run dev
```

Open <http://127.0.0.1:5173>. The page should show **API: Running** and **Database: Connected**.

To stop the database and keep its data, run `docker compose stop`.

## Running the tests

The database container must be running. Tests create their own temporary databases, so your data is not touched.

```powershell
cd backend
.venv\Scripts\python -m pytest
```

Frontend type check and production build:

```powershell
cd frontend
npm run build
```

## Changing the database schema

After editing a model in `backend/app/models/`, run these from `backend`:

```powershell
.venv\Scripts\alembic revision --autogenerate -m "describe the change"
.venv\Scripts\alembic upgrade head
```

Always read the generated migration before applying it.

## API documentation

With the backend running, interactive documentation is at <http://127.0.0.1:8000/docs>.

| Endpoint | Description |
|---|---|
| `GET /api/v1/health` | `200` when the API and database work, `503` when the database is unavailable |

## Data sources

None is connected yet. Phase 2 will add:

- [OpenFootball](https://github.com/openfootball/football.json) for historical results
- [football-data.org](https://www.football-data.org/) for fixtures and current matches

## Known limitations

- No match data, models or predictions yet
- For local development only: there is no authentication or production deployment setup

## Roadmap

| Version | Phases | Content |
|---|---|---|
| v1.0 (MVP) | 1–5 | Data import, features, Poisson, Elo and Dixon-Coles models, backtesting, REST API, dashboard |
| v1.1 | 6–7 | Calibration, Monte Carlo simulation, AI match reports |
| v2.0 | 8 | XGBoost, ensembles, more data sources, advanced dashboards |

Details are in [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md) and [docs/PROGRESS.md](docs/PROGRESS.md).

## License

[MIT](LICENSE)
