# Project Progress

Last updated: 2027-01-02

## Current phase

**Phase 5 — REST API and frontend MVP**

Status: **in progress**, on the branch `phase-5-api-frontend`

Next approved task: the steps of `docs/PHASE_5_PLAN.md`, in order. A step starts only when the previous one meets its acceptance criteria. Phase 6 has not been approved.

| Step | Status |
|---|---|
| 5.0 — Synchronise | Finished |
| 5.1 — API foundation | Finished |
| 5.2 — Matches and quality | Finished |
| 5.3 — Predictions and models | Finished |
| 5.4 — Backtesting API | Finished |
| 5.5 — Frontend foundation | Finished |
| 5.6 — Fixtures and Match Analysis | Finished |
| 5.7 — Predictions and Dashboard | Not started |
| 5.8 — End to end and closing | Not started |

| Substep of 5.5 | Status |
|---|---|
| 5.5.1 — API contract and generated types | Finished |
| 5.5.2 — Test tools | Finished |
| 5.5.3 — API client and request state | Finished |
| 5.5.4 — Shared states and dates | Finished |
| 5.5.5 — Routes and layout | Finished |
| 5.5.6 — Freshness banner | Finished |
| 5.5.7 — Final checks | Finished |

| Substep of 5.6 | Status |
|---|---|
| 5.6.1 — Predictions of matches that have started (issues 39 and 40) | Finished |
| 5.6.2 — Fixtures page | Finished |
| 5.6.3 — Match Analysis: match and team form | Finished |
| 5.6.4 — Match Analysis: the three models and their verdicts | Finished |
| 5.6.5 — Match Analysis: exact scores | Finished |
| 5.6.6 — Final checks | Finished |

**Open criterion from Phase 2:** the football-data.org integration is tested only with simulated answers. The owner approved Phase 2 on the condition that this stays open until it works with the real API.

**Current predictions are not up to date.** Season 2026/27 is incomplete: on 2026-12-27, 221 matches that should have been played have no result, and the latest known result is from 2026-09-20. The application marks such predictions with a warning and low confidence.

| Phase | Version | Status |
|---|---|---|
| 0 — Repository audit and specification | — | Approved 2026-12-24 |
| 1 — Foundation and database | v1.0 | Approved 2026-12-24 |
| 2 — Data import and entity resolution | v1.0 | Approved 2026-12-24, with one open criterion |
| 3 — Feature engineering and baseline models | v1.0 | Approved 2026-12-24 |
| 4 — Dixon-Coles and backtesting | v1.0 | Approved 2026-12-25 |
| 5 — REST API and frontend MVP | v1.0 | In progress |
| 6 — Calibration and Monte Carlo | v1.1 | Not started |
| 7 — AI Research Agent | v1.1 | Not started |
| 8 — Advanced models and Post-MVP | v2.0 | Not started |

## Completed tasks

### Phase 5

- [x] 5.0: Phase 4 is in `main` through pull request #2; local `main` updated, branch created, documents corrected
- [x] 5.1: common error format, pagination, data freshness, `/leagues`, `/seasons` and `/teams`. The owner merged steps 5.0 and 5.1 into `main` through pull request #3
- [x] 5.2: `/fixtures`, `/matches/{id}`, `/teams/{id}/form` and `/data-quality`. The owner merged it into `main` through pull request #4
- [x] 5.3: `generate` command, conflict warnings, all goal lines, saved verdicts, `/predictions`, `/predictions/{id}`, `/models` and `/models/performance`. Tried first on a copy, then saved in the real database after a verified backup. The owner merged it into `main` through pull request #5
- [x] 5.3, correction after the review: the import finds results whose date another provider contradicts, and the answer no longer depends on the current time (issue 38). The owner merged it into `main` through pull request #6
- [x] 5.4: migration `0003`, one evaluation at a time in a separate process, `POST /backtesting/runs`, `GET /backtesting/runs` and `GET /backtesting/runs/{run_id}`. Tried first on copies, then applied to the real database after a verified backup. The code is in `main` through pull request #8
- [x] 5.5.1: API contract exported to `frontend/openapi.json`, TypeScript types generated from it, and checks that find every difference. Commit `7b97f1d`
- [x] 5.5.2: Vitest, Testing Library and jsdom, and the first tests of the frontend, for the "System status" card. Commit `fe131aa`
- [x] 5.5.3: `apiGet` and `useApi`, with types from the contract, a check of every answer and separate kinds of errors (issue 52). Commit `ce10b35`
- [x] 5.5.4: time limit of 15 seconds, "Try again", shared loading, error and empty states, and dates in local time. Commit `f914ab9`
- [x] 5.5.5: page addresses, menu, layout for phone and desktop, system status in the footer, "Page not found". The four pages have no content until steps 5.6 and 5.7. Commit `ea9fd18`
- [x] 5.5.6: warning on every page when the data of a league is not up to date, with the day of the latest result and the reasons given by the API. Commit `9c2bd1b`
- [x] 5.5.7: final checks of the whole step 5.5. All acceptance criteria are met, and no code had to change
- [x] 5.6.1: after the kick-off, the API shows the last prediction of each model whatever its version, and the confidence that was saved with it (issues 39 and 40). Commit `cd833fb`
- [x] 5.6.2: Fixtures page, with the upcoming matches, filters for the league and the season kept in the address, pages of 20 matches and a link to each match. Commit `1d064bd`. Then one error message instead of three on this page when the backend is stopped. Commit `b75bdb5`
- [x] 5.6.3: Match Analysis with the match, its state and score, the reports of the providers with their conflicts, and the form of both teams
- [x] 5.6.4: Match Analysis with the predictions of the three models: expected goals, 1X2, four goal lines, both teams to score, their state and warnings, and the verdict of each market
- [x] 5.6.5: exact scores of Dixon-Coles and Poisson on the same page, with their verdict and how 0-0 and 1-1 were predicted on past seasons
- [x] 5.6.6: final checks of the whole step 5.6. All acceptance criteria are met, and no code had to change
- [x] Before step 5.7: the list of predictions also gives the warnings saved with each prediction (issue 41)

### Phase 4

- [x] Phase 3 merged into `main` through pull request #1; content identical to the tested branch
- [x] Dixon-Coles model, with rho learned together with the team strengths
- [x] Time decay and a learned strength for teams new to the league
- [x] Five Elo strategies for promoted teams
- [x] Reference model
- [x] Expanding-window backtesting, trained again before every match day
- [x] Log Loss, Brier Score, calibration diagnostics, accuracy, precision, recall and F1
- [x] Tuning on 2021/22 to 2023/24; settings committed and pushed before the holdout evaluation
- [x] Holdout evaluation of 2024/25 and 2025/26
- [x] 132 evaluation results saved in the database, for 7 model versions
- [x] Method, results and limitations in `docs/EVALUATION.md`

### Phase 3

- [x] Phase 2 published; Phases 1 and 2 merged into `main` by fast-forward, tested and verified on GitHub
- [x] One entry point for past results, with a three-hour delay after kick-off
- [x] Team form, home and away statistics, rolling averages, league averages, cold-start flags
- [x] Season tables at any moment, with consistency checks
- [x] Elo ratings and Elo 1X2 model
- [x] Score matrix with dynamic size, tail mass diagnostics and normalisation, in the order of spec §9.3
- [x] Poisson model with 1X2, Over/Under, both teams to score and exact scores
- [x] Command line for checks, tables and upcoming predictions; predictions can be saved

### Phase 2

- [x] `match_source_records` table, migration `0002`
- [x] Provider abstraction; OpenFootball and football-data.org providers
- [x] Reviewed team catalog: 61 teams, 81 OpenFootball names
- [x] Import with validation, duplicate detection, conflict handling and provenance
- [x] Both OpenFootball score formats, with tests for 0-0 matches
- [x] Data quality report and command line
- [x] Real data imported: 6,080 matches, of which 5,320 in completed seasons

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

- [ ] Phase 5, steps 5.7 and 5.8
- [ ] Optional backlog: save failed imports (issue 35), and issues 42, 43 and 44
- [ ] **Open from Phase 2:** owner adds a football-data.org key to `.env`; then add its team IDs to `teams.json` and run the first real import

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

| 2026-12-24 | Only additions to the `matches` table: `kickoff_confirmed`, `resolution` | The approved schema stays valid |
| 2026-12-24 | A new provider record is stored only when kick-off, status or score changes | Keeps history without needless duplication |
| 2026-12-24 | Priority: OpenFootball for results, football-data.org for kick-off times | Follows the responsibilities in spec §5.1 |
| 2026-12-24 | Any disagreement about a result marks the match as a conflict | Unclear results must not reach the models |
| 2026-12-24 | A match with only a date is stored at 00:00 UTC with `kickoff_confirmed = false` | Fixtures stay visible without inventing a time |
| 2026-12-24 | Awarded matches count as cancelled | Their score was decided, not played |
| 2026-12-24 | The team catalog is a file in Git, not only rows in the database | Changes can be reviewed |
| 2026-12-24 | Commits use the GitHub `noreply` address | The repository is public |
| 2026-12-24 | Owner: every phase ends with tests, documentation, commit, push, check on GitHub and report | The goal is a solid product |
| 2026-12-24 | Owner: keep `external_id`, `source_payload` and `imported_at` in `matches` for now | Check dependencies and stability first; review after Phase 3 |
| 2026-12-24 | Owner: football-data.org is approved; missing key must not block Phase 3 | Historical data is enough for the models |
| 2026-12-24 | A result is known three hours after kick-off, not at kick-off | Overlapping matches must not see each other's results |
| 2026-12-24 | Poisson model with attack and defence strengths, fitted by penalised maximum likelihood | Takes the strength of opponents into account; Dixon-Coles extends the same formula |
| 2026-12-24 | The penalty pulls teams with few matches towards the league average | One simple mechanism for cold starts |
| 2026-12-24 | Elo draw probability from a formula with one parameter learned from past results | Keeps the Elo expected score exact and is easy to explain |
| 2026-12-24 | All model settings are untuned starting values | Tuning belongs to Phase 4, on 2023/24 only |
| 2026-12-24 | No rest days: cup and European matches are missing, so they would be wrong | Spec §7 allows them only with reliable data |
| 2026-12-24 | No head-to-head statistics yet | Optional in spec §7; needed by the AI agent in Phase 7 |
| 2026-12-24 | Owner: keep `external_id`, `source_payload` and `imported_at` until football-data.org works with the real API | Dependencies can then be checked |
| 2026-12-24 | Owner: promoted teams must not be assumed to be average | Confirmed by the data: it is the worst Elo strategy |
| 2026-12-24 | The rules for choosing settings were written before the first tuning run | Prevents choosing whatever looks best afterwards |
| 2026-12-24 | One set of settings for both leagues | Separate settings gave no better predictions |
| 2026-12-24 | Elo starts promoted teams at the average of the weakest 25% of the previous season | Better on validation in all measures. Departs from the strict rule; explained in `EVALUATION.md` |
| 2026-12-24 | Goal models learn the strength of new teams from earlier ones | Clearly better on validation |
| 2026-12-24 | Tuned models are version 1.1.0; the starting values stay available as 1.0.0 | Both can be compared at any time |
| 2026-12-24 | Season 2019/20 stays in the training data | Without it, the predictions for 2021/22 are clearly worse |
| 2026-12-24 | Predictions made while results are missing get low confidence | They must not look up to date |
| 2026-12-24 | No scikit-learn: the metrics are a few lines of NumPy, tested against calculations by hand | No new dependency |
| 2026-12-25 | Owner: Phase 4 is approved; pull request #2 stays merged | Its implementation changes only for a justified technical reason |
| 2026-12-25 | Owner: the plan of Phase 5 is approved, steps 5.0 to 5.8 | `PHASE_5_PLAN.md` |
| 2026-12-25 | Owner: Dixon-Coles 1.1.0 is the main model; Poisson and Elo stay available for comparison | It covers all markets. It is not clearly better than Poisson |
| 2026-12-25 | Owner: `react-router`, Vitest, Testing Library, jsdom, Playwright and `openapi-typescript` may be added | Each one is installed only in the step that needs it |
| 2026-12-25 | Owner: new table `backtest_runs` with the state and results of each run | A run must survive a restart |
| 2026-12-25 | Owner: outdated predictions are shown with a visible label | They must never be confused with current ones |
| 2026-12-25 | Owner: evaluate Over/Under 0.5, 1.5 and 3.5 too | The interface shows them, so their quality must be known |
| 2026-12-25 | Owner: the original prompt is not published | The repository is public. `PROJECT_SPEC.md` holds all its requirements |
| 2026-12-25 | Owner: no commit or push before the changes and check results are presented | The owner reviews every step |
| 2026-12-25 | Owner: the football-data.org key is added at the end of development; `.env` is not opened or changed | The application must work without the key |
| 2026-12-25 | Freshness is calculated at each request, for each league | Data becomes outdated just because time passes |
| 2026-12-25 | A result counts as missing 24 hours after kick-off, or one day later if only the date is known. The warnings of the predictions stay stricter and count from kick-off | Providers need time to publish a result |
| 2026-12-25 | Without planned matches, the last import must be at most 7 days old | Otherwise a new season that was never imported would look complete |
| 2026-12-25 | `/leagues` and `/seasons` are plain lists; only `/teams` has pages | They are short, and a hidden second page could be missed |
| 2026-12-25 | Unknown query parameters are refused | A misspelled filter would otherwise return unfiltered data |
| 2026-12-25 | PostgreSQL itself refuses changes during GET requests | The rule does not depend on careful programming |
| 2026-12-25 | Database errors are logged with their type, SQLSTATE and endpoint, and unexpected ones also with the place in the code. The message is never logged. Settings errors do not show values | The cause can be found, but the full messages can contain connection details and secrets |
| 2026-12-25 | A scheduled match whose kick-off has passed has the state `awaiting_result` in the API | It must not look like a future match |
| 2026-12-25 | A match of today without a confirmed time is not listed as upcoming | It may have started. The predictions follow the same rule |
| 2026-12-25 | The form in the API uses the same past results, windows and cold-start rule as the features of the models | People must not see other numbers than the models |
| 2026-12-25 | The form also says how many results of the team are missing | An old form must not look up to date |
| 2026-12-25 | A score in conflict is shown together with the conflict and all reported values, but not used in the form | Conflicts are never hidden, and never counted as verified |
| 2026-12-25 | `/data-quality` uses the report of the command line. The API may load `app.data`, but not the providers or the importer. The calculations still may not load `app.data` at all | One source for the numbers, and no network code in the API |
| 2026-12-25 | Owner: the states of a provider are `not_configured`, `never_imported` and `imported` | They say only what is known. The earlier `ready` suggested that a refused key works |
| 2026-12-25 | An API key made only of spaces counts as missing | It can never work |
| 2026-12-25 | Endpoints without parameters refuse unknown ones too, except `/health`, which stays unchanged | The same rule everywhere |
| 2026-12-27 | Every prediction is saved with a fingerprint of the results it used | The probabilities change a little every day without new data, so they cannot show whether the data changed |
| 2026-12-27 | `generate` saves a prediction only when the fingerprint or the kinds of warnings differ from the newest saved one | No duplicates, but a saved confidence is never wrong. Earlier predictions stay as history |
| 2026-12-27 | The state of a prediction is calculated for each request: `current`, `outdated`, `superseded` or `closed`, with all reasons | A prediction becomes old without being changed |
| 2026-12-27 | For predictions, a result is missing from the kick-off on. The freshness of a league allows 24 hours | A prediction must never look more current than it is |
| 2026-12-27 | Evaluation results are only added. A different result for a saved row stops the command | The official results must not change silently |
| 2026-12-27 | Verdicts are saved only over all matches of a split | One league and season has too few matches |
| 2026-12-28 | Owner: a result is also in conflict when another provider gives the match another day, even with the same score. The import decides it, not the current time | The first correction compared the date with the current time, so the warning disappeared when the new date passed |
| 2026-12-28 | "Another day" means more than 12 hours between two confirmed times, or different days in UTC when a time is missing | Different hours or a wrong time zone change less, a match moved to another day usually more |
| 2026-12-28 | A conflict counts immediately, without the 24 hours that a late result gets | Waiting does not settle a conflict |
| 2026-12-28 | Conclusions about the models come only from the holdout. The validation season chose the settings, so its verdicts are not proof | The clear Over/Under verdicts of the validation season are not confirmed by the holdout |
| 2026-12-28 | Owner: step 5.3 is finished. Issues 39 to 44 stay open, with the priorities below | The final audit found all acceptance criteria met. These issues do not block them |
| 2026-12-28 | Owner: migration `0003` of step 5.4 also adds a unique constraint to `evaluation_results` | Only the code prevents duplicates today; the database would accept them. There are none |
| 2026-12-28 | Owner: a backtest can use the three models in use, always with the reference. Earlier versions cannot be requested | Their results are already in `/models/performance`, and they would almost double the calculation |
| 2026-12-28 | Owner: steps 5.4.1 to 5.4.6 in one cycle; the migration of the real database only after a separate approval | The code can be reviewed before any real data is touched |
| 2026-12-28 | Owner: step 5.4 is finished. The real database is at migration `0003` | All acceptance criteria are met, on copies and on the real database |
| 2026-12-28 | The process of a backtest is found alive by an advisory lock of PostgreSQL, not by its process ID | The lock disappears with the process. The system uses process IDs again |
| 2026-12-28 | The process notices the end of the API through `multiprocessing`, not through its standard input | On Windows, a process that waits for its standard input stops forever while it loads NumPy |
| 2026-12-28 | A backtest has its own fingerprint of the data, with team names instead of IDs | The one saved with predictions changes when the database is built again |
| 2026-12-27 | Owner: a conflict has no endpoint of its own; failed imports get no table for now | The warnings and `/data-quality` show the conflicts. Saving failed imports is optional |
| 2026-12-28 | Owner: the plan of step 5.5 is approved, in the substeps 5.5.1 to 5.5.7. Each one is checked and reported before the next one starts | Small steps that can be verified |
| 2026-12-28 | Owner: `openapi-typescript` gets its own folder with TypeScript 5; the frontend stays on TypeScript 7.1.2 | Version 7.13.0 does not start with TypeScript 7 |
| 2026-12-28 | Owner: `@testing-library/dom` may be added, only for development | Testing Library does not work without it. It is installed in step 5.5.2 |
| 2026-12-28 | `openapi.json` and the generated types are committed. `pytest` compares the first with the API, and `npm run build` the second with the first | A change in the API cannot reach the frontend unseen, and is visible in the review |
| 2026-12-28 | The frontend checks the form of every answer with the rules in `openapi.json`, through a small module of its own | TypeScript cannot see what really arrives. No new dependency and no rules written twice; the page grows by about 7 KB, compressed |
| 2026-12-28 | An empty `502` or `504` means that the backend is not reachable | Vite sends it when the API is stopped. The backend never does |
| 2026-12-28 | The client only reads. `POST` is added when a page needs it | No page of Phase 5 sends data |
| 2026-12-28 | Owner: a request of the interface ends after 15 seconds, and a failed one can be repeated with "Try again" | No request may wait forever. The backend itself gives up on a stopped database after 3 seconds, so its clearer error arrives first |
| 2026-12-28 | "Try again" appears after every kind of failure, also after `404` and `422` | One rule for all pages. Repeating a read request changes nothing |
| 2026-12-28 | A day without a confirmed hour is shown in UTC, all other moments in local time | In America, 00:00 UTC is still the day before |
| 2026-12-29 | Owner: `createBrowserRouter` instead of `BrowserRouter` | A page that stops with an error keeps the menu, and "Back" returns to the same place. It costs 18 KB more, compressed |
| 2026-12-29 | The router only chooses the page; data is read through `useApi` | One way to read data, with one set of rules for errors |
| 2026-12-29 | The focus moves to the new heading only when the path changes, not when a filter in the address changes | A filter must not take the keyboard away from its own control |
| 2026-12-29 | An impossible match ID is refused before any request. A test compares the limits with the contract | The API would only answer with an error |
| 2026-12-29 | Owner: the freshness of the data is read once, when the application opens | No request and no "Checking" at each navigation. When everything is up to date the banner says nothing, because the page may stay open longer than that is true |
| 2026-12-29 | The banner says "overdue", not "after 24 hours" | The limit is a setting of the backend, and the API does not send it |
| 2026-12-29 | The latest result is shown with its day only, in UTC | The API does not say whether the hour of that match was confirmed |
| 2026-12-29 | Owner: step 5.6 has the substeps 5.6.1 to 5.6.6. Each one is checked and reported before the next one starts | Small steps that can be verified |
| 2026-12-29 | Owner: an upcoming match shows only predictions of the versions in use. Any other match shows the last prediction of each model before the kick-off, also of an earlier version or a retired model | What was predicted before a match does not change when the models do |
| 2026-12-29 | Owner: a new field, `confidence_when_generated`, only in `/predictions/{match_id}`. The meaning of `confidence` does not change | A closed prediction with normal confidence could look reliable, although newer results had already replaced it |
| 2026-12-29 | A prediction counts as made before the match only if it was generated before the kick-off. Its data cutoff alone is not enough | Otherwise a prediction made later with old data could look like an earlier one |
| 2026-12-29 | The layout reads the leagues once, and gives them to the banner and to the pages | The filter needs the same answer as the banner. No second request, and "Try again" repairs both |
| 2026-12-29 | The filters and the page number live only in the address. A filter change is a new step for "Back" and returns to page 1 | Reload, "Back", "Forward" and a shared address cannot disagree with what the page shows |
| 2026-12-29 | An unknown league in the address stays visible in the filter, with the error of the API. A season or a page that cannot exist is not applied | The filters always say what is applied |
| 2026-12-29 | While the matches are loading, the page keeps the height of a full list | Otherwise "Back" from a match returned near the top of the list |
| 2026-12-29 | One problem, one message: when the list of matches fails, the filters say nothing, and "Try again" of the list also reads the seasons again | Three messages about one stopped backend looked like three problems |
| 2026-12-29 | Owner: a match without a result is "Awaiting result — no result has been reported yet". The page never says "Live", and does not say that the match has started | The API has no state for a match in progress |
| 2026-12-29 | Owner: the form is the current one for upcoming and postponed matches, and the one before the kick-off for finished, cancelled and awaiting matches. The page says which one it shows | No later result may appear in the form of a past match. But the history is counted for one year before the chosen moment: before its last scheduled match, each of the 40 teams would look new, while today only 6 do |
| 2026-12-29 | A difference is a conflict only when the backend says so. The page shows every reported value, the value it uses and the rule, and calls no provider the right one | The import decides what is in conflict, and only from the reports |
| 2026-12-29 | Two forms that fail give one message, and one "Try again" repairs both. An unknown match has a link to the Fixtures instead of "Try again" | One problem, one message. Reading an unknown match again would not help |
| 2026-12-30 | A verdict is shown only for the exact name and version of the model, and only from the holdout. Without a saved result, the page says that there is no verdict | The verdict of a new version must not make an old prediction look proven, or the other way round |
| 2026-12-30 | After the kick-off, the page shows only the confidence from when the prediction was made. Before it, both are shown when they differ | The present confidence of a closed prediction is always reduced, so it says nothing |
| 2026-12-30 | Models with the same time, data, state and confidence are described together | They are generated together, so the same facts would appear three times |
| 2026-12-30 | The probabilities are simple bars with the numbers written below, without Recharts | A bar of two or three parts needs no library. Recharts is considered again for the exact scores, in step 5.6.5 |
| 2026-12-30 | The exact scores are a coloured HTML table, also without Recharts | Recharts has no heatmap and would add about ten dependencies. In a table every number is written, so colour is never the only sign, and a screen reader can read it |
| 2026-12-30 | The page lists the ten most likely scores of each model, then all scores from 0-0 to 5-5. The rest is one number, "Other scores". It is the only number added up on the page, and only from probabilities of the API | The API gives at least 121 scores, and most of them have almost no chance. A larger table does not fit a phone |
| 2026-12-30 | The colours have fixed limits, the same for every model and match | With limits that depend on the match, the same colour would mean different chances |
| 2026-12-30 | The sentence about 0-0 and 1-1 is made from the saved holdout numbers of the exact model version. It shows both numbers, and does not say if chance could explain the difference | A fixed text would become wrong with the next model. The API has no interval for these numbers |
| 2027-01-02 | Owner: two limits of Match Analysis are accepted for now: at 320 pixels, "Back" to the end of the page can be a few pixels off, and the page is about 7,900 pixels long. A link to the predictions is not added now | Step 5.6.6 only checks. An exact position for every match would need the data to be kept between pages |
| 2027-01-02 | Owner: `warnings` is also in the list of predictions, with the saved texts. `state_reasons` does not change | The data was already saved and read, only not sent. A cold start among the reasons of the state would say that a `current` prediction is out of date |

## Known issues and risks

| # | Issue | Proposed handling | Phase |
|---|---|---|---|
| 1 | The repository is inside OneDrive. Syncing `.venv` and `node_modules` can cause locked files and slow installs | **Resolved:** moved to `C:\dev\ai-sports-predictor` | 1 |
| 2 | Local PostgreSQL already uses port 5432 | **Resolved:** Docker database uses host port 5433 | 1 |
| 3 | Skipping list-form scores would remove every 0-0 from 2025/26 and bias the holdout | **Resolved:** both formats are read; the number of 0-0 matches equals the source in every season | 2 |
| 4 | Team names differ between seasons of the same provider | **Resolved:** `teams.json` and `team_external_mappings` | 2 |
| 5 | OpenFootball has no match IDs or team IDs | **Resolved:** key built from competition, season and team names | 2 |
| 6 | OpenFootball times have no time zone, but storage must be UTC | **Resolved:** times are local; confirmed against an independent source | 2 |
| 7 | OpenFootball lags on 2026/27 results | **Open:** 221 played matches have no result yet, checked on 2026-12-27. football-data.org refuses match data without a key (HTTP 403) | 2 |
| 8 | Elo alone gives no goals, exact scores or Over/Under, and needs a rule for draws | **Resolved:** Elo gives only 1X2; the draw method is in spec §8.2 | 3 |
| 9 | Promoted-team strategy 1 needs second-tier results, which are outside the initial competitions | Not evaluated; the other four strategies were | 4 |
| 10 | Validation holds one season, so only 6 promoted teams, for comparing 5 strategies | **Accepted:** intervals are reported, and two more seasons were added for comparison | 4 |
| 11 | 2023/24 is used for tuning, strategy choice and later calibration | Document possible optimism; keep holdout untouched | 4, 6 |
| 12 | A postponed match keeps its original matchweek label | **Resolved:** backtesting groups matches by date | 4 |
| 13 | `matches` stores the provenance of one provider only, but provider conflicts require keeping the original data of each | **Resolved:** `match_source_records` | 2 |
| 14 | 290 La Liga 2026/27 matches in OpenFootball have no kick-off time, and `matches.kickoff_at` is mandatory | Stored as not confirmed; football-data.org will supply the times | 2 |
| 15 | Starlette's test client warns that `httpx` is deprecated in favour of `httpx2` | Keep `httpx`, as the spec requires; review when upgrading FastAPI | 5 |
| 16 | The football-data.org provider was written from the documentation and never used with real answers | Check it as soon as a key exists | 2 |
| 17 | It is not known whether the free football-data.org plan includes past seasons | Only the current season is imported by default | 2 |
| 18 | A conflict can be seen, but not settled by hand. A conflict about the day or the status ends when the reports agree. Different scores stay in conflict even if a provider corrects its score | Add a command when the first real conflict appears | 2 |
| 19 | 10 historical kick-off times differ by 5 to 30 minutes from an independent source | Accepted: the dates and the order of match days are not affected | 3 |
| 20 | Promoted teams start as average teams in both models, which is probably too optimistic | **Resolved:** both kinds of models now start them below the average | 4 |
| 21 | In 2023/24, the Poisson model expected 2.9 goals per Premier League match, but 3.3 were scored | **Resolved:** a feature of that season. On the holdout, 2.76 goals were expected and 2.75 scored | 4 |
| 22 | A newly promoted team and a well-known team can both get average strength; only the warning shows the difference | Keep the warning visible in the API and the web page | 5 |
| 23 | Predictions for 2026/27 use results only up to 2026-09-20, because newer ones are missing | Every prediction carries a warning; solved by the football-data.org import | 2 |
| 24 | The holdout has been seen, so it can no longer judge new models without bias | Test new models on new results, such as the complete 2026/27 season | 6, 8 |
| 25 | "Both teams to score" is predicted no better than by the reference | **Done in step 5.6.4:** the verdict is under the market, on the page of the match | 5 |
| 26 | 0-0 is predicted too often and 1-1 too rarely | Study other score models later, not on the holdout. On the holdout, the difference comes mainly from La Liga: 0-0 was predicted at 8.5% and seen in 4.7%, 1-1 at 11.4% and 15.1%. Since step 5.6.5, the page of the match says it, with the numbers of both leagues together | 8 |
| 27 | Tuned Elo is too confident for favourites | Calibration fitting | 6 |
| 28 | Tuning gained only 0.002 to 0.003 on the holdout, which is not a clear improvement | Do not claim that tuning improved the models | 4 |
| 29 | Only the 2.5 goal line was evaluated, although four lines are predicted | **Resolved in step 5.3:** all four lines are evaluated. None is clearly better than the reference on the holdout | 5 |
| 30 | The intervals of the model comparison are printed, but not saved | **Resolved in step 5.3** | 5 |
| 31 | `model_versions.training_info` is empty, although spec §10.6 asks for training information. The method and first training season are saved with each evaluation | **Resolved in step 5.3:** filled by `compare --save` | 5 |
| 32 | On the day of a match without a confirmed time, the match is in neither the fixtures nor the missing results. It appears only on its own page, as `awaiting_result`, and in `overdue` | Accepted: only for matches without a time. Solved by the times from football-data.org | 5 |
| 33 | Postponed and cancelled matches are not in `/fixtures` and are not counted separately in `/data-quality`. There are none today, because OpenFootball does not mark them | Review with the first real football-data.org import | 5 |
| 34 | Predictions ignore results in conflict, but do not say so. `count_missing_results` counts only scheduled matches, so with conflicts alone a prediction keeps normal confidence, although the freshness of the league is `outdated`. Found in the review of step 5.2; there are no conflicts in the database today | **Resolved in step 5.3:** `conflicting_results` warning and low confidence, also for predictions saved before the conflict | 5 |
| 35 | Failed imports are not saved, so the API cannot say that the last import failed. It shows only the date of the last success | Optional backlog. The owner decided on 2026-12-27 not to add a table now | 5 |
| 36 | Every change in the results adds up to 1,260 predictions, about 3.7 MB | Accepted: the history is needed, and one import per round adds little | 5 |
| 37 | Many comparisons are made, so a few verdicts can be clear by chance | Explained in `docs/EVALUATION.md`. **Done in step 5.6.4:** each verdict can show the size of the difference, its interval, the number of matches and the period | 5 |
| 38 | A reported result was ignored without a warning when another report moved the match to a future day. Conflicts were counted only after the kick-off. If the other provider only gave a new date, there was no conflict at all | **Resolved in step 5.3**, in two corrections. The first one depended on the current time: the warning disappeared when the new date had passed, and never appeared for a new date in the past. Now `resolution.py` saves such a match as a conflict, with the reason. There are no such matches in the database, which has reports from OpenFootball only | 5 |
| 39 | The API shows only predictions of the model versions in use. After a new version, matches already played would show no predictions, with the wrong reason `not_generated_before_kickoff`, although they are saved | **Resolved in step 5.6.1:** once a match is no longer upcoming, the last prediction of each model before the kick-off is shown, whatever its version | 5 |
| 40 | A prediction saved with normal confidence is shown as `reduced` after the match has started. The confidence before the match is not visible | **Resolved in step 5.6.1:** the new field `confidence_when_generated` shows the saved value. `confidence` still describes the present | 5 |
| 41 | The list of predictions does not say why a `current` prediction has low confidence. The reason, a team with few recent matches, is only in the answer for one match | **Resolved before step 5.7:** the list gives the saved `warnings`, like the answer for one match. Some warnings do not lower the confidence, so a page must not call them its reasons | 5 |
| 42 | Without new results, a prediction stays `current` and `generate` does not renew it, although old matches lose weight. The same calculation differs by up to 1.7 percentage points after 30 days and 3.7 after 90. Elo does not change | Backlog. It matters mostly during the summer break | 5 |
| 43 | When matches without a result are postponed, a prediction becomes `current`, but its saved text still says "not up to date" until the next `generate` | Backlog | 5 |
| 44 | On the day of a match without a confirmed time, the predictions of the league become `outdated` at 00:00 UTC, before the match can have started. All 210 future La Liga matches have only a date | Backlog. Solved by the times from football-data.org | 5 |
| 45 | The rule about days is strict. If one provider keeps the old date of a match that was moved, a correct result is in conflict and is not used until that provider corrects the date. How often this happens is not known | Count the conflicts at the first real football-data.org import, on a copy, before using it for predictions | 5 |
| 46 | A report that the import refuses, for example with a date outside the season, takes no part in the comparison. The result stays verified; the refused report is listed under `issues` in `/data-quality` | Accepted: a refused report is not trusted, and it is not hidden | 5 |
| 47 | If another provider gives a later hour, up to 12 hours, the result is not used until 3 hours after that hour. No warning says so | Accepted: it ends by itself in less than a day | 5 |
| 48 | With `uvicorn --reload`, saving a Python file restarts the API and interrupts a running backtest | Accepted: it happens only during development, and the run is marked as `interrupted` | 5 |
| 49 | A run whose calculation has ended can still be shown as `running`, when the database did not work at the moment when the end had to be saved. This happens in two cases: the API is killed and the database does not work at its next start, or PostgreSQL is stopped exactly when the calculation ends. In the second case the results are lost, although the API is still running | Accepted: GET requests must not write. The next `POST` or the next start of the API marks the run as `interrupted`, and a new run gives the same numbers. Both the official results and later runs are safe. Tried with a real PostgreSQL server that was stopped during a run | 5 |
| 50 | If PostgreSQL restarts during a run, the lock is lost. A second run could start while the first one is still calculating | Accepted: the API stops the first process when it starts the second, and a run marked as `failed` cannot be changed | 5 |
| 51 | The code of step 5.4 needs migration `0003`. Before it, the three new endpoints answer `500` and the start of the API logs a warning. All other endpoints work | **Resolved in step 5.4.7** for the real database. It still applies to any other database until `alembic upgrade head` | 5 |
| 52 | The "System status" card trusts the form of the answer. If something other than this API answers with valid JSON, `{}` appears as "Running" and "Unavailable", and `null` empties the page. After a `500`, the text says that the backend is not reachable, although it answered. Found in step 5.5.2; the backend never sends the first two | **Resolved in step 5.5.3:** only an answer with the form of the contract is accepted, and an error of the backend has its own text | 5 |

## Open decisions for the owner

1. Remove `external_id`, `source_payload` and `imported_at` from `matches`? They are not used, because `match_source_records` holds this information. The owner decided to keep them until football-data.org is verified with the real API. No model or evaluation code uses them.

## Tests and results

### Issue 41, warnings in the list of predictions, run on 2027-01-02

The tests and the comparison used a separate container, the comparison with a copy of the real data.

| Check | Result |
|---|---|
| The new test on the code before the change | Failed as expected: a team without history gave `current`, no reason and `reduced` confidence. Two existing tests were extended and failed too |
| `pytest` | 834 passed: the 833 earlier ones and 1 new; 1 deprecation warning (issue 15) |
| 1,206 items of the list, before and after the change, at the same moment | Identical, except for the new field. 342 of them, for 114 matches, now say that a team has little history |
| 68 answers for one match, before and after the change | Identical |
| Contract | Exported again, with new types |
| `npm test`, `npm run build` | 365 passed, in the time zones of Bucharest, Los Angeles and Tokyo; passed. Only the generated types changed |
| `alembic check` | Passed; no migration needed |
| Real database | Identical before and after |

A frontend with the new contract refuses the list of a backend from before this change, because the new field is missing. Both are always updated together. No page shows the list before step 5.7.

### Step 5.6.6, final checks of step 5.6, run on 2027-01-02

Everything ran on commit `7034ecb`. The backend tests and the browser used a separate container, with a copy of the real data for the browser. Invented reports, added only to that copy, gave it conflicts, a postponed match and a cancelled match.

| Check | Result |
|---|---|
| `pytest` | 833 passed; 1 deprecation warning (issue 15). In a first run only 417 passed, because the empty databases that the tests start from were missing on the test server. They were created there, and the whole suite ran again |
| `alembic check` | Passed; no migration needed |
| `npm test` | 365 passed, in the time zones of Bucharest, Los Angeles and Tokyo |
| New installation of the frontend from a clone of GitHub, then new types, `npm test` and `npm run build` | Passed. The new types are identical to the saved ones, and `npm audit` reports 0 vulnerabilities |
| Deliberate mistakes put into copies of the code, from steps 5.5.5 to 5.6.5 | 314 of 314 found by the tests. Five old ones were first adapted, because the code they change had been moved or rewritten |
| Real browser at 320, 360, 768 and 1280 pixels, 19 addresses each: all match states, conflicts, unknown hour, no predictions, no matches, and addresses that do not exist | No horizontal scrolling, nothing outside the window or cut off, no message in the console |
| Numbers on these pages compared with the API: matches in the list, 1X2, expected goals, goal lines, both teams to score, exact scores and warnings | 531 values at each width, no difference |
| Scores and form of both teams compared with the API, for 11 matches at 1280 pixels | 835 values, no difference. The form of a past match has no later result |
| Filters, next page, reload, then three steps back and three forward | The same address, filters and matches each time |
| From Fixtures to a match, to a match in its form, and back, at the same four widths | Exactly the earlier position at every step, for a match other than the one of step 5.6.5 |
| The keyboard alone, from the menu to a match and its details | Every stop has a visible focus. Enter opens the match and moves the focus to its heading |
| Blocked in turn, then "Try again": matches, seasons, one match, both forms, predictions, verdicts | One clear message each time. What does not depend on the blocked request stays visible. "Try again" repairs everything |
| API stopped and started again; database of the copy stopped | One clear message, and no number that looks like a prediction. "Try again" repairs the page when the API is back |
| README compared with the project | The 15 endpoints with their parameters, the links and the `npm` commands are correct. One sentence said that every match has predictions; corrected |
| Real database | Identical before and after |

Known limits, which do not block the next step:

- At 320 pixels, "Back" to the end of the page was 15 pixels lower for one match in step 5.6.5, and exact for the match of this step. The reserved height is an estimate. Accepted by the owner.
- On a phone the page is long, and the predictions come after the form of both teams. Accepted by the owner.
- The state `current` was seen only with simulated answers, because every real prediction is out of date.

### Step 5.6.5, Match Analysis: exact scores, run on 2026-12-30

The browser used the real API with a copy of the real data, in a separate container, with the same invented reports as in step 5.6.4.

| Check | Result |
|---|---|
| `npm test` | 365 passed, in the time zones of Bucharest, Los Angeles and Tokyo. 19 are new. One earlier test is gone: it expected the exact scores to be missing |
| Deliberate mistakes put into copies of the code | 122 of 122 found by the tests: 46 new ones and the 76 of step 5.6.4. In the first round one was not found, because two verdicts had the same text, so the test was made stricter |
| Real browser at 320, 360, 768 and 1280 pixels, 8 matches: predictions that are outdated, replaced by newer results, closed, of a postponed and a cancelled match, and matches without predictions | No horizontal scrolling, nothing outside the window or cut off, no message in the console |
| "Back" from the form and from the end of the page, at the same four widths | Exactly the earlier position, except at 320 pixels from the end of the page: 15 pixels lower. In step 5.6.4 it was 187 |
| Verdicts blocked, predictions blocked, then "Try again"; page opened with the database stopped | One message each time. Without the verdicts, the exact scores stay visible and say that their verdict could not be read. "Try again" repairs everything |
| `npm run build`, `tests/test_api_contract.py` | Passed. The backend did not change, so its other tests were not run again |
| Real database | Identical before and after |

Known limits, which do not block the next step:

- On a phone the page is long: about 7,900 pixels at a width of 320. To be looked at in step 5.6.6.
- The contract does not describe the saved numbers for 0-0 and 1-1. If their form changes in the backend, the sentence disappears without an error.

### Step 5.6.4, Match Analysis: the three models and their verdicts, run on 2026-12-30

The browser used the real API with a copy of the real data, in a separate container. Invented reports, added only to that container, gave it conflicts, a postponed match and a cancelled match. The state `current` was tested only with simulated answers, because every real prediction is out of date.

| Check | Result |
|---|---|
| `npm test` | 347 passed, in the time zones of Bucharest, Los Angeles and Tokyo. 43 are new. No earlier test was changed or removed |
| Deliberate mistakes put into copies of the code | 76 of 76 found by the tests. In the first round four were not found, so the tests were made stricter |
| Real browser at 320, 360, 768 and 1280 pixels, 8 matches: predictions that are outdated, replaced by newer results, closed, of a postponed and a cancelled match, and matches without predictions | No horizontal scrolling, nothing outside the window or cut off, no message in the console |
| "Back" from the form and from the end of the page, at the same four widths | Exactly the earlier position, except at 320 pixels from the end of the page: 187 pixels lower |
| Verdicts blocked, predictions blocked, then "Try again"; page opened with the database stopped | One message each time. Without the verdicts, the probabilities stay visible and every market says that its verdict could not be read. "Try again" repairs everything |
| `npm run build`, `tests/test_api_contract.py` | Passed. The backend did not change, so its other tests were not run again |

Known limits, which do not block the next step:

- At 320 pixels, "Back" to the end of a long page is not exact. To be looked at again in step 5.6.6, together with the exact scores, which make the page longer.
- Models can disagree on one match, although no clear difference was found between them over all matches. For Ipswich Town v Hull City, Dixon-Coles gives the home win 22.1% and Elo 42.4%. Both teams have few recent matches, and the page warns about it.

### Step 5.6.3, Match Analysis: match and team form, run on 2026-12-29

The browser used the real API with a copy of the real data, in a separate container. The real data has no conflicts, no postponed and no cancelled matches. For these states, invented reports of a second provider were added only to that container, and the real rules of the import settled them.

| Check | Result |
|---|---|
| `npm test` | 304 passed, in the time zones of Bucharest, Los Angeles and Tokyo. 49 are new. Two earlier cases are gone: they expected this page to be empty. New tests check what it reads instead |
| Deliberate mistakes put into copies of the code | 77 of 77 found by the tests. In the first round one was not found: the invented numbers of two columns were the same |
| Real browser at 320, 360, 768 and 1280 pixels, 12 matches: all five states, three kinds of differences, unknown hour, no history, a match that does not exist | No horizontal scrolling, nothing outside the window or cut off, no message in the console |
| "Back" from a match opened from the form, at the same four widths | Exactly the earlier position. The first version returned to the top or near it |
| One form blocked, both blocked, then "Try again"; page opened with the database stopped | One message each time, and the rest of the page stays visible when only the form fails. "Try again" repairs everything |
| `npm run build`, `tests/test_api_contract.py` | Passed. The backend did not change, so its other tests were not run again |

Known limits, which do not block the next step:

- The page does not refresh by itself. A match that starts while the page is open keeps its earlier state until the page is loaded again.
- When a disputed match has got a later date, nobody can say which results were known before it was played. Its form uses the date shown on the page.
- The explanations of the differences are the texts of the API, and the providers appear with their codes.

### Step 5.6.2, Fixtures page, run on 2026-12-29

The browser used the real API with a copy of the real data, in a separate container.

| Check | Result |
|---|---|
| `npm test` | 254 passed, in three time zones. 46 are new. One earlier case is gone: it expected this page to be empty |
| Deliberate mistakes put into copies of the code, old and new | 106 of 106 found by the tests |
| Real browser at 320, 360, 768 and 1280 pixels: all matches, one league, a season without matches, a page that does not exist | No horizontal scrolling, nothing outside the window |
| Filters, next page, reload, then three steps back and three forward | The same address, filters and matches each time: 420 matches in total, 210 in La Liga |
| "Back" from a match at the end of the list, on a phone and on a desktop | Exactly the earlier position. The first version returned near the top |
| Page opened with the database stopped | One message for the matches and the filters, whose "Try again" also reads the seasons again. The warning about old data and the system status keep their own. The filter still shows the league from the address. The first version, in commit `1d064bd`, showed one message for each part; corrected in commit `b75bdb5` |
| After that correction | `npm test`: 257 passed, in three time zones. 9 of 9 new deliberate mistakes found |
| `npm run build`, `tests/test_api_contract.py` | Passed. The backend did not change, so its other tests were not run again |

### Step 5.6.1, predictions of matches that have started, run on 2026-12-29

The tests ran in a separate container. The comparison used a copy of the real data.

| Check | Result |
|---|---|
| `pytest` | 833 passed: the 814 earlier ones and 19 new; 1 deprecation warning (issue 15) |
| The same tests on the code before the change | 15 of the new ones fail. The other four protect rules that were already right |
| Deliberate mistakes put into copies of the code | 20 of 20 found by the tests |
| 263 answers of the earlier and the new API compared | Identical, except for the new field. The lists of predictions did not change at all |
| Contract | Exported again, with new types. The earlier contract accepts all 263 new answers |
| `npm test`, `npm run build` | 209 passed; passed. The frontend code did not change, except for the generated types |
| `alembic check` | Passed; no migration needed |

A frontend with the new contract refuses the match predictions of a backend from before this step, because the new field is missing. Both are always updated together.

### Step 5.5.7, final checks of step 5.5, run on 2026-12-29

Everything ran on commit `9c2bd1b`. The backend tests and the browser used a separate container, with a copy of the real data for the browser.

| Check | Result |
|---|---|
| `pytest` | 814 passed; 1 deprecation warning (issue 15) |
| `npm test` | 209 passed, in three time zones |
| New installation of the frontend from a clone, then new types, `npm test` and `npm run build` | Passed. The new types are identical to the saved ones, and `npm audit` reports 0 vulnerabilities |
| `alembic check` | Passed; no migration needed |
| Deliberate mistakes put into copies of the routes, the layout and the banner | 61 of 61 found by the tests |
| Real browser at 320, 360, 768 and 1280 pixels, five addresses each | No horizontal scrolling, banner on every page |
| Addresses opened directly and reloaded, back and forward, the keyboard alone | Right page, title and focus. No request during five navigations |
| Banner with the real API | Latest result 2026-09-20 in both leagues, 101 results missing or in conflict in La Liga and 120 in the Premier League |
| Banner with an empty database, and with changed answers: all leagues up to date, one league outdated, no known result | Correct text each time; nothing when all leagues are up to date |
| `500`, an answer in the wrong form, no answer for 15 seconds, database stopped, API stopped | Clear message each time, and the page stays visible. "Try again" sends one request |
| README and `CLAUDE.md` compared with the project | The 15 endpoints with their parameters, the frontend commands, the links and the frontend paths are correct |
| Real database | Identical before and after |

Known limits, which do not block the next step:

- The freshness of the data is read only when the application opens. A page that stays open shows the state from that moment.
- `/leagues` gives one number for missing results and results in conflict, so the banner cannot separate them.
- When the API is stopped, two errors appear: one in the banner and one in "System status".

### Step 5.5.6, freshness banner, run on 2026-12-29

The browser used the real API with a copy of the real data, in a separate container.

| Check | Result |
|---|---|
| `npm test` | 209 passed: the 188 earlier ones and 21 new, in three time zones |
| Deliberate mistakes put into copies of the code, old and new | 61 of 61 found by the tests. The first run missed one, so a test was made stricter |
| Banner compared with the API and with a separate SQL query | Same values: latest result 2026-09-20 in both leagues, 101 results missing in La Liga and 120 in the Premier League |
| Real browser at 360, 768 and 1280 pixels, five addresses each | Banner on every page, no horizontal scrolling, nothing outside the window |
| Requests during five navigations | None |
| Database stopped, then the API stopped and "Try again" | The banner says what could not be checked and why; the menu and the pages work |
| `npm run build`, `tests/test_api_contract.py` | Passed. The backend did not change, so its other tests were not run again |

### Step 5.5.5, routes and layout, run on 2026-12-29

| Check | Result |
|---|---|
| `npm test` | 188 passed: the 133 earlier ones and 55 new |
| Deliberate mistakes put into copies of the code | 34 of 34 found by the tests. The first run missed two, so two tests were made stricter or added |
| Real browser at 360, 768 and 1280 pixels, five addresses each | No horizontal scrolling, nothing outside the window, footer at the bottom |
| Six addresses opened directly, then reloaded | The right page both times |
| Back and forward, and the keyboard alone | Right page and title; "Back" returns to the earlier position; the menu and "Skip to content" work without a mouse |
| Requests during five navigations | None. The status is read once, when the application opens |
| Real API with a separate database, then the database stopped, then the API stopped | Correct status each time, and the page stays visible |
| `npm run build`, `tests/test_api_contract.py` | Passed. The backend did not change, so its other tests were not run again |

### Step 5.5.4, shared states and dates, run on 2026-12-28

| Check | Result |
|---|---|
| `npm test` | 133 passed, 41 more than before, with the computer set to three time zones |
| Deliberate mistakes put into copies of the code, old and new | 61 of 61 found by the tests |
| Real browser, 375 pixels wide, with a server that accepts the request and never answers | After 15 seconds, the message about the time limit and the button |
| The button used from the keyboard | "Checking", then the real state. One new request reached the server, and the keyboard stayed in the section |
| `npm run build`, `tests/test_api_contract.py` | Passed. The backend did not change, so its other tests were not run again |

### Step 5.5.3, API client, run on 2026-12-28

The real answers come from a copy of the data, in a separate container.

| Check | Result |
|---|---|
| `npm test` | 92 passed, 84 more than before |
| Deliberate mistakes put into copies of the code | 34 of 34 found by the tests. The first run missed one, so a test was added |
| 408 real answers, from all 14 addresses that can be read | 404 accepted without any change; the 4 expected errors recognised, with their codes. The copy has no saved backtest, so a completed run was not among them |
| Card in a real browser: all running, database stopped, API stopped | Correct text each time |
| Card in a real browser, with another program on port 8000 that answers `{}`, `null` or `500` (issue 52) | Never "Running", never an empty page |
| `npm run build`, `tests/test_api_contract.py` | Passed. The backend did not change, so its other tests were not run again |

### Step 5.5.2, test tools, run on 2026-12-28

| Check | Result |
|---|---|
| `npm test` | 8 passed. The card is tested when the system works, when the database or the API does not, and when the state is not known |
| Deliberate mistakes put into copies of the code | 11 of 11 found by the tests. The first run missed one, so a test for the answer `500` was added |
| New installation in a copy, then `npm test` and `npm run build` | Passed |
| Built JavaScript and CSS | Same names and sizes as before: the test tools do not reach the browser |
| `tests/test_api_contract.py` | 10 passed. The backend did not change, so the other tests were not run again |

### Step 5.5.1, API contract, run on 2026-12-28

The tests ran in a separate container, and the deliberate changes in a copy of the project.

| Check | Result |
|---|---|
| `pytest` | 814 passed, of which 10 new; 1 deprecation warning (issue 15) |
| Three incompatible changes in the answer of `/leagues`: renamed field, other value, field that can be empty | `pytest` found all three. With only the contract exported again, `npm run types:check` found them. With new types, TypeScript 7 refused code that used the old ones |
| Changes reverted | Both files identical to the project |
| New installation in a copy, then `npm run build` | Passed |
| `alembic check` | Passed; no migration needed |
| Built JavaScript and CSS | Same names and sizes as before: the types do not reach the browser |

### Step 5.4.7, the real database, run on 2026-12-28

| Check | Result |
|---|---|
| New backup, `football-before-step-5.4.7-20261228T124110Z.dump`, restored in a separate container | All 11 tables, sequences, indexes and columns identical. Two differences without effect, accepted by the owner: the order on disk of 6 rows, and the text of 5 `CHECK` constraints, which PostgreSQL rewrites when it reads them |
| Real database just before the migration | Unchanged since the backup; no other connection |
| `alembic upgrade 0003`, then `alembic check` | Applied; no other migration needed |
| The 10 earlier tables after the migration | Identical, and not one row was written again. The export differs only by the new table, the new constraint and the migration number |
| `evaluation_results` | The same 296 rows, before the migration, after it and after the run |
| The three new endpoints on a real server | Expected answers: `200`, `202`, `404` and `422`. The `409` was tried only on copies, so that the real database gets a single run |
| One run on `validation`, both leagues, 26 s | `completed`. All 66 results equal the official ones, with their intervals and verdicts. It is run 1 in `backtest_runs` |
| PostgreSQL restarted during runs, on a separate server | A process that lost its lock could not change its run, already `failed`, nor the new one |

### Step 5.4, run on 2026-12-28

Everything ran in a separate container, with invented data or with a copy of the real data. The real database was only read; migration `0003` was applied to it later, in step 5.4.7.

| Check | Result |
|---|---|
| `pytest` | 804 passed, of which 98 new; 1 deprecation warning (issue 15) |
| Deliberate mistakes put into copies of the code | 38 of 38 found by the tests |
| Migration on the copy: apply, revert, apply again | The 296 evaluation results stay identical. After reverting, a dump of the whole database equals the original one |
| Run through a real server on the copy, both leagues | Validation 18 s, holdout 25 s. All 176 results, with their intervals and verdicts, equal the official ones |
| `evaluation_results` and `model_versions` after the runs | Not one row was written, not even with the same values |
| Six requests at the same moment, ten times | Always one `202` and five `409` |
| Server killed during a run | The process of the run ended too. The run became `failed` at the next start, and a new run worked |
| `uvicorn --reload` during a run, in a real console | Restarted in under one second. The run is `failed`, with `interrupted` |
| `compare --save`, three at the same time, and `generate` on the new schema | Nothing new to save; all rows identical |
| `npm run build`, `alembic check` | Passed; no other migration needed |
| Real database, `.env` and backup | Unchanged |

### Step 5.3, correction after the review, run on 2026-12-28

Tested only in a separate container. The real database was only read. The second provider is simulated, because football-data.org has not been used with a real key.

| Check | Result |
|---|---|
| `pytest` | 706 passed; 46 more than before the two corrections |
| `tests/test_disputed_results.py`: 26 tests, from the import to every endpoint that depends on a result | Pass. 16 of them fail on the code before the corrections (`a7453bf`), and 13 on the first correction |
| Deliberate mistakes put into copies of the code | 33 of 33 found by the tests |
| Newest Premier League result on a copy of the real data, given another day by a second provider through the import | In conflict, not used, and all upcoming predictions of the league have the warning and low confidence, for a new date in the future, already past, and 21 days later. La Liga does not get the conflict warning. When the provider agrees again, everything returns to the earlier state |
| The 1,260 saved predictions, calculated again | Identical probabilities, markets, diagnostics and warnings |
| `generate` and `compare --save` on the copy | Nothing new to save |
| `npm run build`, `alembic check` | Passed; no migration needed |

### Step 5.3, run on 2026-12-27

Everything was tried first on a copy, in a separate container. Only the last four rows are about the real database.

| Check | Result |
|---|---|
| `pytest` | 660 passed, of which 68 new; 1 deprecation warning (issue 15) |
| Deliberate mistakes put into copies of the code | 36 of 36 found by the tests, after four tests were made stricter |
| `generate` | 1,260 predictions: 420 matches, 3 models. All have low confidence, because 221 results are missing. A second run saved 0 |
| Predictions from the API on a real server | 1,260 of 1,260 the same as in the database |
| 20 newest results of a league in conflict, no result missing | All 210 predictions of that league `superseded`, then `outdated` after `generate`, always with low confidence. The other league did not change |
| One corrected result | Predictions `superseded`; `generate` added new ones and kept the old ones |
| Error half way through `generate` | Nothing saved |
| Evaluation of both splits | 164 rows added: 90 for the lines 0.5, 1.5 and 3.5, and 74 over all matches. A second run added 0 |
| The 132 evaluation results of Phase 4 | Identical, and equal to the newly calculated ones |
| Other tables | Identical, except `training_info` of the 7 model versions, which was empty |
| Removing the new rows, or restoring the backup | Every table identical to the original |
| `npm run build`, `alembic check` | Passed; no migration needed |
| Backup of the real database | Restored in the copy container: all 11 tables identical |
| Real database after the commands | 1,260 predictions, 296 evaluation results, training information for 7 model versions. The other 8 tables are identical |
| Saved rows against the copy | The 132 earlier results are unchanged. The 164 new results and the 1,260 predictions, recalculated for the same moment, are identical |
| Predictions from the API on the real database | 1,260 of 1,260 the same as in the database |

### Step 5.2, run on 2026-12-25

| Check | Result |
|---|---|
| `pytest` | 592 passed, of which 109 new; 1 deprecation warning (issue 15) |
| Deliberate mistakes put into copies of the code | 30 of 30 found by the tests |
| Upcoming matches in the real database | 430, the same as a separate SQL query. None of the 211 started matches without a result is listed |
| Form of all 61 teams, now and at 5 past moments each | 366 of 366 the same as a separate SQL query; no later result used |
| Quality of all 16 seasons | The same as a separate SQL query |
| Real server without a football-data.org key, with a blank one and with an invented one | Works; reports `not_configured`, `not_configured` and `never_imported`, and never shows the key |
| Import refused (403), failed (500) or timed out, for both providers, on a copy of the database | Nothing saved; the state and the date of the last success do not change |
| All later results replaced by 9-0, on a copy of the database: 11 moments, 61 teams | None of the 671 forms changed |
| Features, predictions, validation results, quality report and answers of step 5.1, before and after this step | Identical |
| Real server without a database | `503` at every endpoint |
| `npm run build`, `alembic check` | Passed; no migration needed |

### Step 5.1, run on 2026-12-25

| Check | Result |
|---|---|
| `pytest` | 483 passed, of which 80 new; 1 deprecation warning (issue 15) |
| Deliberate mistakes put into copies of the code | 20 of 20 found by the tests |
| Real server on the real database | Latest result 2026-09-20; 110 missing results in the Premier League and 101 in La Liga, the same as a separate SQL query |
| Real server without a database | `503` at every endpoint, no connection details in the answers or in the log |
| `npm run build`, `alembic check` | Passed; no migration needed |

### Phase 4, run on 2026-12-24

| Check | Result |
|---|---|
| `pytest` | 403 passed, 1 deprecation warning (issue 15) |
| Deliberate mistakes put into copies of the code | 17 of 17 found by the tests |
| Real 2023/24 data with random future results, every fourth match day | No prediction changed |
| Sum of probabilities, all holdout matches and models | Exact to 1e-15 |
| Versions 1.0.0 on 2023/24 | Same Log Loss as the separate script of Phase 3 |
| Holdout evaluation, run twice | Identical |

1X2 Log Loss, lower is better. The full results are in `docs/EVALUATION.md`.

| Model | Validation, 760 matches | Holdout, 1,520 matches |
|---|---|---|
| Reference | 1.0649 | 1.0716 |
| Elo 1.0.0 / 1.1.0 | 0.9556 / 0.9406 | 0.9964 / 0.9937 |
| Poisson 1.0.0 / 1.1.0 | 0.9510 / 0.9427 | 0.9944 / 0.9923 |
| Dixon-Coles 1.0.0 / 1.1.0 | 0.9511 / 0.9422 | 0.9940 / 0.9921 |

All models are clearly better than the reference. The differences between the three models, and between their two versions, are not clear on the holdout.

### Phase 3, run on 2026-12-24

| Check | Result |
|---|---|
| `pytest` | 260 passed, 1 deprecation warning (issue 15) |
| Deliberate mistakes put into a copy of the code | 9 of 9 found by the tests |
| Statistics of all 16 seasons | Consistent; the 14 completed seasons have all their matches |
| Merge of Phases 1 and 2 into `main` | Tests, build and `alembic check` passed after the merge |

The deliberate mistakes included three kinds of leakage, losing 0-0 matches, swapping home and away, and measuring the tail mass after normalisation.

First comparison on the validation season 2023/24. The models were trained again before each match day and nothing was tuned. The reference always predicts the league's past share of home wins, draws and away wins.

| League | Metric (lower is better) | Poisson | Elo | Reference |
|---|---|---|---|---|
| Premier League | Log Loss | 0.938 | 0.944 | 1.055 |
| Premier League | Brier Score | 0.554 | 0.557 | 0.638 |
| La Liga | Log Loss | 0.964 | 0.967 | 1.075 |
| La Liga | Brier Score | 0.573 | 0.576 | 0.650 |

This was a temporary script to check that the models are sound. The real evaluation is the subject of Phase 4. No model was measured on the holdout seasons.

### Phase 2, run on 2026-12-24

| Check | Result |
|---|---|
| `pytest` | 117 passed, 1 deprecation warning (issue 15) |
| `alembic upgrade head`, `alembic check` | Applied; models and migrations match |
| Real import from OpenFootball | 16 seasons, 6,080 matches, 0 records not accepted |
| Second import of the same data | 6,080 unchanged, nothing added |
| Completeness | 380 of 380 matches and 20 teams in each season |
| Results against football-data.co.uk | 5,439 compared, 0 differences |
| Kick-off dates and times against football-data.co.uk | Dates identical; 10 times differ by 5 to 30 minutes |

football-data.co.uk was used only for this check. It is not a data source of the project. Season 2019/20 is complete, with 380 verified matches in each league, although it ended in July 2020. Its effect on the models will be evaluated in Phase 4.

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
