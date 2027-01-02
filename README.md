# AI Sports Predictor

A local platform for analysing and predicting football matches, starting with the Premier League and La Liga. It is built for learning, experimentation and portfolio use. It does not place bets or connect to bookmakers.

> **Status:** Phase 5 of 8 (REST API and web interface) is in progress. Predictions and historical evaluation work from the command line. The web page shows the saved predictions of upcoming matches. After the kick-off, it shows the last ones made before it, if there are any, so most past matches have none. Current predictions are **not up to date**, because recent 2026/27 results are missing.

## Features

Available now:

- FastAPI backend with a health endpoint that also checks the database
- API for leagues, seasons, teams, upcoming matches, match details, team form, data quality, predictions, models and their past performance. It also says whether the data of each league is up to date
- PostgreSQL schema for leagues, seasons, teams, matches, predictions and evaluation results
- Import of Premier League and La Liga matches since 2019/20, from OpenFootball
- Import of current fixtures and results from football-data.org (needs a free API key; not yet tried with real data)
- A record of what each provider reported, with conflicts detected and explained
- Data quality report
- Team form, home and away averages, Elo ratings and season tables, using only results known before each match
- Poisson and Dixon-Coles models: 1X2, Over/Under, both teams to score and exact scores
- Elo model: 1X2
- Backtesting on past seasons, with Log Loss, Brier Score and calibration
- React application with a menu, page addresses and the status of the API and the database. The pages Dashboard and Predictions exist, but have no content yet
- Fixtures page: upcoming matches, with filters for the league and the season and a link to each match. The filters stay in the address, so a view can be reloaded or shared
- Match Analysis page: the match with its state and score, what each provider reported, conflicts between the reports, and the form of both teams
- Predictions on the same page: expected goals, 1X2, Over/Under, both teams to score and exact scores from the three models, with the state of the predictions, their warnings, and how each market did on past seasons. Elo gives only 1X2
- A warning on every page when the data of a league is not up to date

Planned features are listed in the [roadmap](#roadmap).

## Architecture

```text
Browser ──> Vite + React (5173) ── /api ──> FastAPI (8000) ──> PostgreSQL in Docker (5433)
```

- `backend/app/` — API, configuration, database models
- `backend/app/services/` — database queries and rules behind the API
- `backend/app/data/` — data providers, team catalog, import and quality report
- `backend/app/features/` — statistics calculated from past results
- `backend/app/predictions/` — score matrix, market probabilities and prediction models
- `backend/app/evaluation/` — backtesting, metrics and choice of settings
- `backend/migrations/` — Alembic migrations
- `backend/tests/` — automated tests
- `frontend/src/` — React application
- `docs/` — full specification, project progress and model evaluation

## Prerequisites

- Python 3.12
- Node.js 24.15 or a newer 24 version (24.15.0 is used in development)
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
| `FOOTBALL_DATA_API_KEY` | Key for football-data.org | empty; needed only for that provider |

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
npm run types:install
```

The last command installs the generator of the API types. It has its own folder, `frontend/tools/api-types`, because it needs TypeScript 5, while the application uses TypeScript 7.

### 5. Import football data

```powershell
cd ..\backend
.venv\Scripts\python -m app.data import openfootball
.venv\Scripts\python -m app.data report
```

This takes about 20 seconds and needs an internet connection. See [Football data](#football-data) for details.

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

Open <http://127.0.0.1:5173>. At the bottom of every page, **System status** should show **API: Running** and **Database: Connected**.

To stop the database and keep its data, run `docker compose stop`.

## Running the tests

The database container must be running. Tests create their own temporary databases, so your data is not touched.

```powershell
cd backend
.venv\Scripts\python -m pytest
```

Frontend tests, then the type check and production build. The tests simulate the answers of the API, so nothing needs to be running:

```powershell
cd frontend
npm test
npm run build
```

### After a change in the API

The TypeScript types are generated from the backend, never written by hand:

```powershell
cd backend
.venv\Scripts\python -m app.api.contract
cd ..\frontend
npm run types:generate
npm run build
```

The first command writes `frontend/openapi.json`, the second `frontend/src/api/schema.d.ts`. Commit both. If one is forgotten, `pytest` or `npm run build` fails. The database is not needed.

## Football data

Run these from `backend`:

| Command | What it does |
|---|---|
| `.venv\Scripts\python -m app.data import openfootball` | Imports all seasons since 2019/20 |
| `.venv\Scripts\python -m app.data import openfootball --season 2026` | Imports only 2026/27 |
| `.venv\Scripts\python -m app.data import football-data` | Imports the current season; needs the API key |
| `.venv\Scripts\python -m app.data report` | Shows what is complete, missing or contradictory |
| `.venv\Scripts\python -m app.data unknown-teams football-data` | Lists teams that are not in the catalog |

You can repeat an import at any time. Unchanged matches are not duplicated.

**How a match is saved.** `match_source_records` keeps what each provider reported, with the original data. `matches` holds the values the application uses, chosen by these rules:

- Results: OpenFootball first, then football-data.org.
- Kick-off times: football-data.org first, then OpenFootball. A confirmed time always wins over a date without a time.
- A result is in conflict when the providers report different scores, when one of them withdraws it or says that the match was not played, or when they give the match different days. This also happens when a match with a result gets a new date in the future, and it does not end when that date passes.
- A result in conflict is never replaced silently and is not used by the models. The report and the page of the match show every reported value and the reason (`problem`).
- Small differences in the kick-off time, up to 12 hours, are recorded but are not a conflict. When a provider gives only a date, the days in UTC are compared.
- A conflict about the day or the status ends when an import brings reports that agree.

**Teams.** Providers use different names for the same club. `backend/app/data/teams.json` lists which names and IDs belong to which team. The import never guesses: a match with an unknown team is kept apart and shown in the report until you add the team to the file.

**Setting up football-data.org:**

1. [Register for a free key](https://www.football-data.org/client/register) and set `FOOTBALL_DATA_API_KEY` in `.env`.
2. Run `unknown-teams football-data`. For each team it prints an entry and, if one exists, the team with the same name.
3. Check each entry and add it to that team in `teams.json`, under `"mappings"`, as `"football-data": [{"id": "...", "name": "..."}]`.
4. Run `import football-data`, then `report`.

## Statistics and predictions

Run these from `backend`, after importing data:

| Command | What it does |
|---|---|
| `.venv\Scripts\python -m app.predictions check` | Checks that the statistics of every season add up |
| `.venv\Scripts\python -m app.predictions table premier-league 2023` | Shows the 2023/24 table |
| `.venv\Scripts\python -m app.predictions upcoming premier-league` | Predicts the next 10 matches |
| `.venv\Scripts\python -m app.predictions upcoming la-liga --limit 5 --save` | Predicts 5 matches and saves the predictions |
| `.venv\Scripts\python -m app.predictions generate` | Predicts all upcoming matches with the three models and saves them for the API. Run it after every import |

**How it works:**

- A result counts as known three hours after kick-off. Statistics and models see only known results.
- **Poisson** estimates an attack and a defence strength for each team, then the probability of every score. All its markets come from that one score matrix.
- **Dixon-Coles** adds a correction to the Poisson model for 0-0, 1-0, 0-1 and 1-1.
- **Elo** keeps one rating for each team and gives only 1X2 probabilities, because it does not estimate goals.
- *Low confidence* means that a team has fewer than 8 league matches in the last 365 days, or that results of matches already played are missing or in conflict.
- `generate` saves a prediction only if the known results or the kinds of warnings have changed since the last one. Earlier predictions are kept. If anything fails, nothing is saved.
- No probability comes from an AI language model.

## How good are the predictions?

The models were tested on 1,520 matches from 2024/25 and 2025/26 that were not used to choose their settings. Each match was predicted with only the results known before it.

| Model | 1X2 Log Loss | 1X2 Brier Score |
|---|---|---|
| Reference: the same probabilities for every match | 1.072 | 0.648 |
| Elo | 0.994 | 0.593 |
| Poisson | 0.992 | 0.592 |
| Dixon-Coles | 0.992 | 0.592 |

Lower is better. All three models are clearly better than the reference, and there is no clear difference between them. For Over/Under and "both teams to score", the data does not show that they are better than the reference.

To repeat the test, run `.venv\Scripts\python -m app.evaluation compare holdout` from `backend`. With `--save`, the results also appear in the API; do the same with `validation`. Saved results are never changed. The method, all results and the limitations are in [docs/EVALUATION.md](docs/EVALUATION.md).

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
| `GET /api/v1/leagues` | Leagues, and whether their data is up to date |
| `GET /api/v1/seasons?league=` | Seasons, from the newest, with the current one marked |
| `GET /api/v1/teams?league=&season=&search=&limit=&offset=` | Teams in alphabetical order, in pages. `season` is the starting year: `2026` for 2026/27 |
| `GET /api/v1/teams/{team_id}/form?before=` | Last 5 matches of a team, in total, at home and away, using only results known at that moment. Default: now |
| `GET /api/v1/fixtures?league=&season=&from=&to=&limit=&offset=` | Matches that have not started, from the nearest, in pages. `from` and `to` are days in UTC, both included |
| `GET /api/v1/matches/{match_id}` | One match: state, score, what each provider reported and any differences |
| `GET /api/v1/data-quality` | Freshness of each league, state of each provider and quality of each season |
| `GET /api/v1/predictions?league=&model=&limit=&offset=` | Upcoming matches that have a saved prediction, in pages. `model` is `dixon-coles` (default), `poisson` or `elo` |
| `GET /api/v1/predictions/{match_id}` | All markets of one match from each model, with the data they are based on |
| `GET /api/v1/models` | Saved model versions, with their role, settings and training information |
| `GET /api/v1/models/performance?split=&league=&season=&market=` | Results on past seasons. `split` is `holdout` (default) or `validation`. Without league and season: over all matches, with verdicts |
| `POST /api/v1/backtesting/runs` | Starts an evaluation on past seasons. Answers `202` at once, with the address of the run in the `Location` header |
| `GET /api/v1/backtesting/runs?limit=&offset=` | Earlier runs, from the newest, in pages, without results |
| `GET /api/v1/backtesting/runs/{run_id}` | One run: its state and, when it is completed, its results |

A page has at most 100 items (20 by default) and also gives the total number.

The data of a league is `outdated` when a result is still missing 24 hours after kick-off, when reports about a result contradict each other, when no result is known, or when no match is planned and nothing was imported in the last 7 days.

When `kickoff_confirmed` is `false`, only the date of the match is known and the time 00:00 is a placeholder. A match that has started but has no result yet is `awaiting_result`, never upcoming.

The API never calculates a prediction. It shows the saved one and, for each request, decides its state:

| Prediction state | Meaning |
|---|---|
| `current` | Based on everything that is known now |
| `outdated` | Results are missing or in conflict, so nothing better can be made yet |
| `superseded` | Results were added or corrected since. Run `generate` again |
| `closed` | The match has started, or was postponed or cancelled. The last prediction of each model before the kick-off is shown, also from an earlier version of the model |

`state_reasons` gives every reason for the state. Only a `current` prediction can have normal confidence. Here a result is missing from the kick-off on, without the 24 hours that a league gets.

`confidence` describes the present, so it is always `reduced` for a `closed` prediction. `confidence_when_generated`, in `/predictions/{match_id}`, is the confidence saved with the prediction and never changes.

`state_reasons` only explains the state, so it is empty for a `current` prediction, also when its confidence is `reduced`. `warnings`, in both answers, says why: for example, that a team has played few recent matches. The warnings are saved with the prediction and describe the moment when it was made. Without any, the list is empty. A few warnings are only about the calculation and do not lower the confidence.

A verdict in `/models/performance` is `better`, `worse` or `not_clear`. It is `not_clear` when the 95% interval of the difference contains zero. Judge the models only by the `holdout`: the `validation` season was used to choose their settings, so its verdicts can be too optimistic.

A backtest repeats the evaluation of the models in use, with their frozen settings:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/backtesting/runs -Method Post -ContentType application/json -Body '{"split": "holdout", "models": ["elo"], "leagues": ["la-liga"]}'
```

- `split` is `holdout` or `validation`. Without `models` and `leagues`, all of them are used. The reference model is always added.
- A complete run takes less than a minute, in a separate process. Only one can run at a time; another request gets `409`.
- `status` is `pending`, `running`, `completed` or `failed`. A run stops with the API and is then `failed`, with the error type `interrupted`.
- The results never replace the official ones in `/models/performance`. The same data and model versions give the same numbers, so a repeated run is not a new proof.
- `fingerprint` changes when any result used has changed. That explains why two runs can differ.

The API never contacts a data provider. Without a football-data.org key it works with the saved data. `/data-quality` shows only what is known about each provider, never whether it answers now or accepts the key:

| Provider status | Meaning |
|---|---|
| `not_configured` | It needs an API key, and there is none |
| `never_imported` | No import has succeeded yet. Whether one can succeed is not known |
| `imported` | At least one import has succeeded; `last_import_at` is the date of the last one. Failed imports are shown only by the import command |

All errors have the same shape, except the answer of `/health`:

```json
{"error": {"code": "league_not_found", "message": "There is no league with the code serie-a", "details": []}}
```

| Status | Meaning |
|---|---|
| `404` | The address, league, season, team or match does not exist |
| `422` | A parameter is invalid or misspelled; `details` names each one |
| `500` | Unexpected error |
| `503` | The database is unavailable |

## Data sources

- [OpenFootball](https://github.com/openfootball/football.json) for historical results. No key needed.
- [football-data.org](https://www.football-data.org/) for fixtures and current matches. The free plan allows 10 requests a minute, and its scores are delayed.

## Known limitations

- Predictions for 2026/27 rest on incomplete results and are marked as not up to date
- 0-0 is predicted too often and 1-1 too rarely
- There are no second-division results, so new teams start from what similar teams achieved before
- Tables ignore point deductions and special rules for teams with equal points
- OpenFootball publishes current-season results late, and has no kick-off times for future La Liga matches
- football-data.org support is tested only with simulated answers, and its teams are not in the catalog yet
- A conflict between providers can be seen in the report, but there is no command to settle it by hand. Different scores stay in conflict even if a provider corrects its score later
- If a provider keeps the old date of a match that was moved, a correct result is not used until that provider corrects the date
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
