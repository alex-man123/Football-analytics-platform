# Phase 5 Plan — REST API and Frontend MVP

**Status: approved by the owner on 2026-12-25.** The state of each step is in `PROGRESS.md`.

Requirements: `PROJECT_SPEC.md` sections 13, 15, 16, 17.5, 18 and the Phase 5 roadmap. When this plan and the specification disagree, the specification wins.

## Starting point

Measured on 2026-12-25:

| Fact | Value |
|---|---|
| Existing endpoint | `GET /api/v1/health` |
| Existing page | System status |
| Upcoming matches | 220 Premier League, 210 La Liga; the La Liga ones have no confirmed time |
| Played matches without a result | 110 Premier League, 101 La Liga |
| Latest known result | 2026-09-20 in both leagues |
| Saved predictions | 0 |
| Time to predict all 430 matches with 3 models | under 1 second |
| Size of one full Dixon-Coles prediction | about 8 KB |

## 1. Architecture

```text
React pages ── typed client ── /api/v1 ──> api/ (routes) ──> services/ ──> PostgreSQL
                                                                │
                                                                ├──> features/ (form)
                                                                ├──> predictions/ (models)
                                                                └──> evaluation/ (backtests)
```

- `api/`: one router per subject. It reads parameters, calls a service and returns a schema. No SQL and no calculations.
- `services/`: queries and rules, such as freshness. It is the only new layer, and spec section 20 already names it.
- `schemas/`: Pydantic contracts of the API, separate from the database tables.
- `features/`, `predictions/` and `evaluation/` keep their current role. The frozen settings do not change.
- Endpoints stay synchronous, like the database code. FastAPI runs them in threads.

## 2. Endpoints

All are under `/api/v1`. The first eleven come from the specification.

| Endpoint | Returns |
|---|---|
| `GET /health` | Exists. Unchanged |
| `GET /leagues` | Leagues |
| `GET /seasons?league=` | Seasons, with the current one marked |
| `GET /teams?league=&season=&search=` | Teams, paginated |
| `GET /fixtures?league=&season=&from=&to=` | Matches not yet started, paginated, with a flag for an unknown kick-off time |
| `GET /matches/{match_id}` | Match details, result if known, sources and conflicts |
| `GET /predictions/{match_id}` | Latest prediction of every model for one match |
| `GET /teams/{team_id}/form?before=` | Form and home/away averages, using only results known at that moment |
| `GET /models` | Models, versions and settings, with the main one marked |
| `GET /models/performance?split=&league=&season=&market=` | Saved metrics, and the verdict against the reference |
| `GET /data-quality` | Quality per season, freshness, and state of each provider |
| `GET /predictions?league=&model=` | List for the Predictions page: 1X2, expected goals and the most likely score, paginated |
| `POST /backtesting/runs` | Starts an evaluation; answers `202` with its ID |
| `GET /backtesting/runs` | Earlier runs, paginated |
| `GET /backtesting/runs/{run_id}` | State and metrics of a run |

Rules:

- **Pagination:** `limit` (default 20, at most 100) and `offset`. The answer has `items`, `total`, `limit` and `offset`.
- **Read-only GET:** no GET request writes to the database or trains a model.
- **No AI endpoint.** `POST /ai/analyze` belongs to Phase 7.
- **No import endpoint.** Imports stay on the command line. Managing data sources from the interface belongs to v2.0.

## 3. Interface

| Page | Route | Content |
|---|---|---|
| Dashboard | `/` | Freshness, next matches, selected predictions, basic model information |
| Fixtures | `/fixtures` | Upcoming matches, competition and season filters, link to each match |
| Match Analysis | `/matches/:id` | Match, form of both teams, expected goals, 1X2, Over/Under, BTTS, exact scores, warnings, comparison of the three models |
| Predictions | `/predictions` | List, competition filter, model selection, details |

Shared components: `Layout`, `FreshnessBanner`, `LoadingState`, `ErrorState`, `EmptyState`, `LeagueFilter`, `SeasonFilter`, `ModelSelect`, `Pagination`, `ProbabilityBar`, `ScoreHeatmap`, `FormStrip`, `WarningList`, `ReliabilityNote`.

- Recharts draws the charts. Colour is never the only sign of a difference.
- Filters and page numbers are kept in the address, so a view can be reloaded or shared.
- Dates appear in local time. An unknown time appears as "Time to be confirmed", never as 00:00.
- The current system status moves to the footer. It is not removed.
- Every number and every verdict comes from the backend.

## 4. Database

**Migration `0003`** (step 5.4, applied to the real database on 2026-12-28) makes two changes. First, it adds one table, `backtest_runs`: status, request, results, error type, and the creation, start and end times. It is needed because a run lasts longer than a request, and its state must survive a restart.

Second, it adds a **unique constraint to `evaluation_results`**, approved by the owner on 2026-12-28. Before it, only the code prevented duplicates; the database would have accepted them. There were none.

- One row for each model version, league, season, split and market.
- The results over all matches have no league and season. PostgreSQL normally treats empty values as different, so the constraint must use `NULLS NOT DISTINCT`. Without it, exactly these rows would not be protected.
- The saved results did not change. If a database had duplicates, the migration would stop and delete nothing.

No other schema change. `external_id`, `source_payload` and `imported_at` stay in `matches`.

Predictions are **saved, then read**:

1. `python -m app.predictions generate` predicts all upcoming matches with the three models and saves them. It is run after each import.
2. The API returns the newest saved prediction of each model.

Alternative: calculate at each request. It is fast enough, but nobody could later check what was predicted before a match. Saved predictions keep their generation time and data cutoff, as spec section 13 asks. The same data and model must not create duplicates.

## 5. Models

- **Main model:** Dixon-Coles 1.1.0, with frozen settings. It is chosen because it covers all markets, not because it is better than Poisson.
- Poisson 1.1.0 and Elo 1.1.0 appear next to it in Match Analysis, and can be selected in Predictions. Elo shows only 1X2.
- The interface shows what the holdout evaluation found:

| Market | Verdict | Text for the user |
|---|---|---|
| 1X2 | Clearly better than the reference; no clear difference between models | "Better than the base rate. Dixon-Coles, Poisson and Elo perform about the same." |
| Exact score | Clearly better than the reference | "Better than the base rate. 0-0 is overestimated and 1-1 underestimated." |
| Over/Under 0.5, 1.5, 2.5, 3.5 | Not clear. The lines 0.5, 1.5 and 3.5 were evaluated in step 5.3 | "No clear advantage over the base rate." |
| BTTS | Not clear | "No clear advantage over the base rate." |

The verdicts come from saved data: step 5.3 saved the intervals and verdicts for all matches of a split together. They only measure the frozen models, and must not lead to new settings.

**The interface uses only the holdout verdicts** (`split=holdout`, the default of `/models/performance`). The settings were chosen on the validation season, so its verdicts are not proof that the models work on other matches. If validation results are ever shown, they are labelled as such.

## 6. Mathematical predictions and LLM explanations

Phase 5 contains no LLM. It prepares the border:

- Probabilities come only from `predictions/`. The API schemas have no field for generated text.
- The existing test that forbids LLM and network libraries in the calculations is extended to `api/` and `services/`.
- The warnings and verdicts are fixed texts chosen by rules, not generated.
- In Phase 7, the agent will read the same services through read-only tools, and its text will have its own endpoint and its own area on the page.

## 7. Incomplete and outdated data

One service, `services/freshness.py`, decides for the whole application. For each league it returns:

- `status`: `current` or `outdated`
- `latest_result_at`: kick-off of the newest known result
- `last_import_at`: last import, per provider
- `missing_results`: matches that should have a result that can be used, but do not

A league is `outdated` when a match has no result 24 hours after its kick-off. The limit is configurable.

A result in conflict also counts in `missing_results`, and makes the league `outdated` immediately, without the 24 hours. The date of the match does not matter, not even a future one. The import decides what is in conflict, from the reports alone, so the state does not change just because time passes. It ends when an import brings reports that agree. The predictions of the league get the reason `conflicting_results` and low confidence. `/data-quality` and the page of the match explain the conflict.

- The state is calculated when the page is read, not when the prediction was made. A prediction can become outdated without anyone changing it.
- Outdated predictions are shown under the heading "Not current", with the date of the latest result, a warning and low confidence. The Dashboard does not present them as current predictions.
- A prediction made before newer results arrived is marked `superseded` until predictions are generated again.
- Matches already started but without a result are not listed as upcoming. They are counted in Data quality.

**Activating football-data.org later:** the owner sets `FOOTBALL_DATA_API_KEY`, reviews the team identifiers in `teams.json`, then runs the import. No code change. Until then, `/data-quality` shows the provider as `not_configured`. It never shows the key, or any part of it.

## 8. Errors

Every error has the same form:

```json
{"error": {"code": "match_not_found", "message": "Match 42 does not exist.", "details": []}}
```

| Situation | Status |
|---|---|
| Unknown match, team or run | `404` |
| Match without a saved prediction | `200` with an empty list and a reason |
| Invalid parameter | `422` |
| A backtest is already running | `409` |
| Database unavailable | `503` |
| Unexpected error | `500`, without internal details |

- Logs keep the error type, never connection details, keys or `.env` values.
- football-data.org errors (no key, refused key, rate limit, timeout, server error) affect only the import. The API and the pages keep working with the saved data.
- In the interface, an error in one section does not empty the whole page, and offers "Try again".
- A request of the interface ends after 15 seconds, with its own message.

### Backtesting

- One run at a time, in a separate process. Runs that were interrupted by a restart become `failed`.
- A request chooses the models, leagues and split. Only registered models can be used, with their frozen settings. The API accepts no settings, so the holdout cannot be used for tuning.
- Season 2026/27 is refused.
- Results are saved in `backtest_runs`. They never replace the official rows in `evaluation_results`.
- A request can name the three models in use. The reference is always calculated too, because the verdicts need it. Approved by the owner on 2026-12-28.

### How a run stays safe

Written before the code of step 5.4, at the request of the owner.

**1. Isolation of the process.** The calculation runs in a new process of Python (`multiprocessing`, method `spawn`), without processes of its own.

- It shares no memory and no connection with the API. It receives the ID of the run and the address of the database through a private pipe, never on the command line. So it always works on the same database as the API.
- A run moves only forward: `pending` → `running` → `completed` or `failed`. Every change is one `UPDATE` that names the state it expects. When a run is already `failed`, the `UPDATE` of a late process finds no row, and its results are thrown away.
- Each run has one process and is never tried again, so the ID and the state are enough to recognise a late process.
- The database refuses impossible states, such as a `failed` run with results, and a second active run.

**2. Connections and orphan processes.**

- The process has its own small set of connections and closes it at the end. One connection stays open for the whole run and holds an advisory lock of PostgreSQL. The results are read in one short transaction. No transaction is open during the calculation.
- PostgreSQL releases the lock when the process ends in any way. So "the lock is free" means that nothing is being calculated. A process ID would not be a proof, because the system uses the numbers again.
- The API stops the process when it stops itself, or after 10 minutes. If the API is killed, the process notices that its parent is gone and stops by itself.
- An interrupted run becomes `failed` at once if the API is running and the database answers, otherwise at the next start of the API or the next `POST` (issue 49 of `PROGRESS.md`).

**3. `UNIQUE NULLS NOT DISTINCT`** exists since PostgreSQL 15. The project uses the image `postgres:17`; the real server is 17.12. An older server would refuse the migration with a syntax error, and change nothing. SQLAlchemy 2.1 and Alembic 1.20 know the option, and `alembic check` reports when it is missing.

**4. Fingerprint of the data.** The fingerprint saved with predictions contains internal IDs, so it is only comparable inside one database. A run uses another one, per league: season, kick-off, moment when the result was known, names of the teams and goals, in a fixed order. The same results give the same fingerprint in any database, whatever the order of the import. All results are read in one transaction, so an import at the same time cannot mix old and new ones.

The same fingerprint and model version give the same numbers, apart from the last digits, which can depend on the computer and the library versions.

**5. No leakage between the splits.**

| Split | Seasons measured | Latest results that the models can learn from |
|---|---|---|
| `validation` | 2023/24 | Those known before each match day of 2023/24. Later seasons are not even loaded into the models |
| `holdout` | 2024/25, 2025/26 | Those known before each match day. 2023/24 is history by then, as the specification asks in section 10.3. 2026/27 is never used |

- A model reaches past results only through `known_matches`, with the first kick-off of the day as the limit.
- The settings are frozen in the code. A request has no field for settings or seasons, so a run cannot be used to tune on the holdout.

**6. `evaluation_results` never changes.** The calculation reads through a connection on which PostgreSQL itself refuses every change. The only table that a run writes is `backtest_runs`. The code that saves official results is not called.

## 9. Tests

| Level | Tool | What |
|---|---|---|
| Services | pytest | Freshness limits, pagination, selection of the newest prediction, form without future results |
| API | pytest, FastAPI test client, PostgreSQL | Success, invalid input, missing records, database down, pagination, response schemas, backtesting |
| External API | pytest, respx | No key, refused key, rate limit, timeout, server error, invalid answer. Only mocked answers |
| Contract | pytest, TypeScript | The TypeScript types match the OpenAPI schema |
| Frontend | Vitest, Testing Library | Loading, error, empty and outdated states; filters; no number invented when a field is missing |
| End to end | Playwright | Dashboard → Fixtures → Match Analysis → Predictions, then the same with the API stopped |

End-to-end tests use a separate database with invented teams, clearly named as such. A manual check uses the real data. All existing tests stay.

## 10. Steps and acceptance criteria

Each step ends with tests, documentation and a report. The commit and the push follow after the owner has seen it. The order lets every step be used and checked before the next one.

**5.0 — Synchronise.** Update local `main`, create the branch `phase-5-api-frontend`, correct the phase status in the documents.
- Accepted when: the branch starts from the current `main`, and all existing tests pass.

**5.1 — API foundation.** Session handling, errors, pagination, freshness, `/leagues`, `/seasons`, `/teams`.
- Accepted when: all errors have the same form; a stopped database gives `503`; freshness reports 2026-09-20 and the real number of missing results.

**5.2 — Matches and quality.** `/fixtures`, `/matches/{id}`, `/teams/{id}/form`, `/data-quality`.
- Accepted when: started matches are not listed as upcoming; form never uses a later result; the application works without a football-data.org key and says so.

**5.3 — Predictions and models.** `generate` command, `/predictions`, `/predictions/{id}`, `/models`, `/models/performance`, verdicts, missing goal lines.
- Accepted when: API probabilities equal the saved ones; every prediction has its model, version, generation time, warnings and uncertainty; outdated ones are never marked as current; the known evaluation results stay identical.
- **Finished on 2026-12-28.** All four criteria are met. The full warnings are in `/predictions/{id}`; the list shows the state, its reasons and the confidence. Issues 39 to 44 of `PROGRESS.md` stay open: 39 and 40 before step 5.6, 41 before step 5.7, and 42 to 44 in the backlog.

**5.4 — Backtesting API.** Migration `0003` with the new table and the unique constraint, the three endpoints, the separate process.
- Accepted when: a run gives the same numbers as the command line; custom settings and 2026/27 are refused; the official results do not change; the database refuses a duplicate evaluation result, also for the results over all matches; the migration can be applied and reverted.
- **Finished on 2026-12-28.** All criteria are met, on copies of the data and on the real database:
  - The migration was applied after a new backup, restored and compared in a separate container. The earlier tables did not change, and `evaluation_results` has the same 296 rows.
  - One run on `validation` gave the 66 official results, with their intervals and verdicts.
  - The refusal of duplicates and the way back were tried only on copies.
  - To go back, the earlier code also works with the new schema. `alembic downgrade 0002` removes the constraint and the table, so export `backtest_runs` first.
  - Issues 48 to 50 of `PROGRESS.md` are accepted limits. The details of all checks are there too.

**5.5 — Frontend foundation.** Routes, typed client, layout, shared states, freshness banner, test tools.
- Accepted when: types match the backend; loading, error, empty and outdated states are tested; the layout works on a phone and on a desktop.
- **Finished on 2026-12-29.** All three criteria are met:
  - The types are generated from the API contract. `pytest` and `npm run build` fail when the backend, the contract and the types differ.
  - The states are tested with simulated answers, and were also checked in a real browser with a copy of the real data.
  - The layout was checked at 320, 360, 768 and 1280 pixels, without horizontal scrolling.
  - The four pages have an address and a title, but no content until steps 5.6 and 5.7.
  - The details of all checks and the known limits are in `PROGRESS.md`. Issues 39 and 40 come before step 5.6, and issue 41 before step 5.7.

**5.6 — Fixtures and Match Analysis.**
- Accepted when: filters work and stay in the address; all content of spec section 16.1 is present; the three models are visible; each market shows its verdict.
- **Finished on 2027-01-02.** All four criteria are met:
  - The league, the season and the page number are only in the address. Reload, "Back" and "Forward" show the same matches.
  - The Match Analysis page has all content of spec section 16.1. The numbers on the page were compared with the answers of the API.
  - Dixon-Coles, Poisson and Elo appear together. Elo gives only 1X2, and the page says that it does not estimate goals.
  - Each of the seven markets shows its verdict, from the holdout. The expected goals are not a market, so they have none.
  - Recharts was not needed: the probabilities are simple bars, and the exact scores are a coloured table.
  - The details of all checks and the known limits are in `PROGRESS.md`. Issue 41 comes before step 5.7.

**5.7 — Predictions and Dashboard.**
- Accepted when: all content of spec section 16.1 is present; a model can be selected; nothing outdated looks current.

**5.8 — End to end and closing.** Playwright tests, README, checks on real data, final report.
- Accepted when: all exit criteria of Phase 5 in the specification are met, and the README can be followed from the beginning on a clean copy.

## 11. Not in this phase

- Interactive backtesting page, advanced performance page, data source management: v2.0
- Calibration and Monte Carlo: Phase 6
- LLM, AI analysis endpoint, head-to-head tool: Phase 7
- New model settings
- Betting functions of any kind

## Decisions of the owner

The first four were approved on 2026-12-25, the last two on 2026-12-28.

1. **New dependencies.** Recharts is already approved in the specification. New ones: `react-router` for the pages; for development only, `vitest`, `@testing-library/react`, `jsdom`, `@playwright/test` and `openapi-typescript`. Each one is installed only in the step that needs it.
2. **New table `backtest_runs`**, with the state and results of each run.
3. **Outdated predictions** are shown with a visible label. They must never be confused with current predictions.
4. **Predictions are saved, then read**, for the reasons in section 4.
5. **Unique constraint on `evaluation_results`**, in migration `0003` of step 5.4.
6. **Models of a backtest:** the three models in use and the reference, not the earlier versions.

The owner also asked for this order in every step: check the requirements, implement, test, present the changes and results, and only then commit and push.
