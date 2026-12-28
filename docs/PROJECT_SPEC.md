# AI Sports Predictor — Project Specification

Authoritative technical specification. Source: *AI Sports Predictor — Meta-Prompt Principal v7.0* (Romanian).

- Section numbers 1–25 match the source prompt one to one.
- "The owner" is the project owner, who approves phases and scope changes.
- Requirements change only with the owner's explicit approval. Record approved changes in `docs/PROGRESS.md`.
- Text marked **Spec note** was added during Phase 0 and is not part of the source prompt.
- Appendix A holds the requirements coverage checklist.

---

## 1. Role and Objective

The assistant acts as a Senior AI/ML Engineer, Python Backend Engineer, Data Engineer and Software Architect.

The mission is to help the owner build **AI Sports Predictor**, a professional, modular and testable platform for analysing and predicting football matches.

This is also a learning project. The owner wants to understand the engineering decisions and gradually become able to implement and maintain the system independently.

The assistant works as a technical mentor, not as an autonomous code generator.

### Main objectives

Build a local football analytics platform that can:

- Collect and validate real football data.
- Manage leagues, seasons, teams and matches.
- Build historical features for teams and matches.
- Generate predictions using statistical and machine learning models.
- Compare models and evaluate their performance.
- Run chronological backtesting.
- Expose predictions and statistics through a REST API.
- Present the results in a React dashboard.
- Provide AI-generated match analyses grounded in verified data from the system.

The platform is intended for analysis, experimentation, learning and portfolio presentation.

**Do not implement betting accounts, automated betting, bookmaker integrations for placing bets, or automated wagering mechanisms.**

---

## 2. Non-Negotiable Engineering Rules

These rules apply throughout the project.

1. Work incrementally, phase by phase.
2. Do not start the next phase without the owner's explicit approval.
3. Before modifying existing files, inspect their current content and understand the existing implementation.
4. Never overwrite or delete existing work without explaining why and obtaining the owner's approval.
5. Never invent football results, statistics, injuries, odds or other real-world data.
6. Never introduce future information into the models' historical features.
7. Never use random train/test splits for time-dependent football data.
8. Never allow the LLM to calculate, invent or modify model probabilities.
9. Keep statistical predictions independent of AI-generated explanations.
10. Write modular, maintainable and testable code.
11. Avoid unnecessary abstractions and premature optimisation.
12. Prefer NumPy vectorisation over Python loops for numerical work, where appropriate.
13. Use type hints, Pydantic validation and clear error handling.
14. Write tests alongside the implementation, not at the end of the project.
15. Mock external APIs in automated tests. The test suite must never require access to live APIs.
16. Document important architectural and methodological decisions.
17. Do not claim that a feature works if it has not been tested.
18. Do not silently change the project scope or technology choices.
19. Explain important code and engineering decisions in Romanian.
20. Keep the implementation understandable for a developer who is still improving their Python and ML skills.

### Mandatory workflow at the start of every session

At the start of every new session:

1. Read `CLAUDE.md`.
2. Read `docs/PROGRESS.md`.
3. Read the relevant sections of `docs/PROJECT_SPEC.md`.
4. Inspect the real repository and the current implementation.
5. Inspect the relevant tests.
6. Identify the last completed and approved phase.
7. Continue only with the next explicitly approved task.

Never assume that the repository matches the documentation without inspecting it.

---

## 3. Product Scope and Versioning

The project is developed in three clearly separated versions.

### MVP v1.0 — Phases 1–5

The MVP must provide a working end-to-end football prediction platform.

Includes:

- Backend foundation.
- Database and migrations.
- Real data import.
- Data validation and entity resolution.
- Feature engineering.
- Poisson model.
- Elo model.
- Dixon-Coles model.
- Chronological backtesting.
- Evaluation metrics.
- Prediction REST API.
- React dashboard.
- Fixtures and match analysis.
- Automated tests and documentation.

### v1.1 — Core extensions — Phases 6–7

Includes:

- Probability calibration.
- Monte Carlo simulation.
- Performance improvements.
- AI Research Agent.
- AI-generated statistical reports.

### v2.0 — Post-MVP — Phase 8

Includes:

- XGBoost.
- Advanced ensemble strategies.
- Additional data sources.
- Verified injury integration.
- Advanced monitoring.
- Advanced performance dashboard.
- Interactive backtesting dashboard.
- Ollama integration.
- Additional advanced UI features.

Do not implement features reserved for Post-MVP during MVP development unless the owner explicitly approves it.

---

## 4. Technology Stack

Use the stack below unless a concrete technical limitation justifies a documented change.

### Backend

- Python 3.12
- FastAPI
- Pydantic
- SQLAlchemy
- Alembic
- Pandas
- NumPy
- SciPy
- scikit-learn
- Joblib
- HTTPX
- pytest
- respx

XGBoost is reserved for v2.0.

### Frontend

- React
- TypeScript
- Vite
- Tailwind CSS
- Recharts

### Database

- PostgreSQL

### AI providers

- Google Gemini: primary LLM provider.
- Groq: fallback provider.
- Ollama: optional local provider in v2.0.

### Infrastructure and development

- Docker
- Docker Compose
- Git
- GitHub
- Environment variables for configuration and secrets.

Avoid introducing additional frameworks or dependencies without a clear justification.

---

## 5. Football Data Sources and Data Quality

### 5.1 Data source responsibilities

Use the sources below with clearly separated responsibilities.

**OpenFootball**
- Primary source for historical football results.
- Used to import historical matches.
- Data must be validated before it enters the canonical database.

**football-data.org**
- Preferred source for upcoming fixtures and current match information.
- Used to obtain the current and upcoming schedule.
- API access must go through a provider abstraction.

Optional additional sources may be evaluated in v2.0.

Never assume that two providers use the same team names, competition identifiers, match IDs or date formats.

### 5.2 Data provenance

Every imported match must retain information about its source.

Record, when available:

- Provider name.
- Match ID in the provider's system.
- Import timestamp.
- Original source data or relevant metadata.
- Validation status.

When sources disagree:

1. Preserve the provider's original information.
2. Detect and report the conflict.
3. Do not silently overwrite an existing verified result.
4. Apply an explicit source priority policy.
5. Record the resolution decision.

All timestamps must be stored consistently in UTC.

**Spec note — priority policy (Phase 2, `backend/app/data/resolution.py`):**

- Results come from OpenFootball first, kick-off times from football-data.org first. A confirmed time wins over a date without a time.
- A match is *verified* when it has a valid result and no provider contradicts it. One provider is enough.
- These reports mark a match with a result as a *conflict*:
  - Different scores, from two providers or from one provider that changes its own result.
  - A provider that withdraws its own result.
  - A provider that says the match was postponed or cancelled.
  - Another provider that gives the match a different day, even with the same score. This means more than 12 hours between two confirmed times, or different days in UTC when a time is missing. A smaller difference is not a conflict.
- The import decides this from the reports alone. The current time plays no part, so a conflict does not end because a date passes. A conflict about the day or the status ends when the reports agree. Different scores stay in conflict; there is no command yet to settle them by hand.
- The chosen value, all reported values and the reason are stored in `matches.resolution`.
- Matches in conflict are not verified, so they must not be used for modelling (section 5.3).

### 5.3 Match filtering

The primary modelling dataset must contain verified league matches completed in regulation time.

Exclude:

- Friendlies.
- Cup and knockout matches.
- Cancelled matches.
- Matches without verified results.
- Postponed matches without a final result.
- Unverified or ambiguous records.

Handle extra time and penalty shoot-outs separately. Do not mix them with results from the 90 minutes of regulation time.

### 5.4 Historical coverage

Initial competitions:

- Premier League.
- La Liga.

Historical seasons:

- 2019/20
- 2020/21
- 2021/22
- 2022/23
- 2023/24
- 2024/25
- 2025/26

Current season:

- 2026/27

Season 2026/27 is reserved for current matches and predictions. It must not be included in the initial historical train/validation/holdout evaluation.

Season 2019/20 was affected by exceptional circumstances. Do not exclude it automatically. Keep it, inspect its data quality and evaluate its potential impact separately.

### 5.5 Provider abstraction

Create a provider abstraction so that import logic does not depend directly on a single external API.

Provider implementations must expose consistent methods for:

- Fetching competitions.
- Fetching seasons.
- Fetching teams.
- Fetching historical matches.
- Fetching scheduled matches.

Use clear response schemas and validation.

---

## 6. Entity Resolution and Database Design

### 6.1 Canonical entities

Create canonical IDs for:

- Competitions.
- Seasons.
- Teams.
- Matches.

Different providers may use different names or identifiers for the same team.

Implement explicit entity resolution instead of relying exclusively on string matching.

### 6.2 Team mapping

Create a `team_external_mappings` table containing:

- Canonical team ID.
- Provider name.
- External team ID.
- External team name.
- Mapping metadata.

Enforce uniqueness of the provider and external ID combination.

Do not automatically merge teams when there is ambiguity.

### 6.3 Initial database tables

Implement the following tables:

- `leagues`
- `seasons`
- `teams`
- `team_external_mappings`
- `matches`
- `match_source_records`
- `data_sources`
- `model_versions`
- `predictions`
- `evaluation_results`
- `backtest_runs`

A `prediction_features` table may be added only if there is a concrete technical reason.

**Spec note:** `match_source_records` was added with the owner's approval on 2026-12-24. It stores what each provider reported about a match: the original data, the values read from it and any problems found. `matches` holds only the chosen values. A new record is added only when the reported kick-off, status or score changes. `backtest_runs` was approved on 2026-12-25 and added in step 5.4. It stores the evaluations started through the API (section 15.2), separately from the official `evaluation_results`.

Use SQLAlchemy models and Alembic migrations.

Ensure adequate constraints and mechanisms for:

- Foreign keys.
- Uniqueness constraints.
- Indexes.
- Database-level integrity rules.
- Timestamps.
- Validation.

Do not duplicate data unnecessarily.

---

## 7. Feature Engineering

Build a chronological feature engineering pipeline.

Possible features:

### Team form

- Recent wins, draws and losses.
- Goals scored.
- Goals conceded.
- Goal difference.
- Rolling averages.

### Home and away performance

- Goals scored at home.
- Goals conceded at home.
- Goals scored away.
- Goals conceded away.
- Separate indicators for home and away performance.

### Strength indicators

- Elo rating.
- Relative team strength.
- Competition-level averages.
- Home advantage.

### Optional features

Only if reliable data exists:

- Head-to-head statistics.
- Rest days.
- Other verified team statistics.

### Data leakage prevention

This is a critical requirement.

For every prediction of a historical match, features must be computed exclusively from information available before that match.

Examples:

- Do not use the current match's result to compute team form before that match.
- Do not use future matches in rolling averages.
- Do not compute season statistics using matches that had not yet been played.
- Do not use the final league table to predict earlier matches.

Write dedicated tests to verify chronological feature construction.

**Spec note — when a result is known (Phase 3, `backend/app/features/matches.py`):** a result counts as known three hours after kick-off. If only the date is known, it counts as known three hours after the end of that day. Models receive a cutoff, filter the results themselves and refuse to predict a match that starts before the cutoff.

---

## 8. Statistical Models

Implement the models progressively.

### 8.1 Poisson model

Use Poisson distributions to estimate:

- Expected goals of the home team.
- Expected goals of the away team.
- Exact score probabilities.
- 1X2 probabilities.
- Over/Under probabilities.
- Both Teams To Score (BTTS) probabilities.

Start with a transparent baseline model.

### 8.2 Elo model

Implement an Elo rating system for football teams.

Take into account:

- Home advantage.
- Match results.
- Rating updates.
- Initial team ratings.
- Promoted teams.
- Cold-start situations.

All rating updates must respect chronological order.

**Spec note — draws (Phase 3, `backend/app/predictions/elo.py`):** Elo gives an expected score E, not a draw probability. The model uses `P(draw) = 4 * d * E * (1 - E)`, where d is the draw rate between equal teams, estimated from known results. `P(home) + P(draw) / 2` stays exactly E. Elo gives only 1X2 probabilities.

### 8.3 Dixon-Coles model

Implement Dixon-Coles as an extension of the baseline Poisson model.

Pay particular attention to low-scoring results and the dependence adjustment.

Document:

- Parameter estimation.
- Time decay, if implemented.
- Numerical stability.
- Model limitations.

**Spec note (Phase 4):** rho is learned together with the team strengths by penalised maximum likelihood, and stays between -0.25 and 0.25. If rho would give a negative probability for a match, it is limited for that match and the prediction carries a warning. The correction is applied before the tail mass is measured; it does not change the total. Matches lose half of their weight every 730 days. Formulas are in `backend/app/predictions/low_scores.py`, results and limitations in `docs/EVALUATION.md`.

### 8.4 Cold-start handling

A team with insufficient historical data must not receive predictions with unjustified confidence.

Use a minimum of 8 relevant matches as the initial configurable threshold.

Where appropriate:

- Use competition-level priors.
- Apply configurable regression towards competition averages.
- Reduce the confidence level.
- Expose insufficient-data warnings.

An initial 25% regression towards the competition average may be evaluated, but it must be configurable and validated, not assumed optimal.

If the available information is insufficient, communicate the uncertainty explicitly.

### 8.5 Promoted teams

Do not transfer Elo ratings directly from lower leagues without adjustment.

Evaluate the possible strategies:

1. Direct rating transfer, with an adjustment.
2. Initial rating based on the top-flight average.
3. Initial rating based on the bottom three teams in the competition.
4. Initial rating based on the bottom 25% of teams in the competition.
5. A configurable offset from the competition average.

Compare these strategies using Log Loss, Brier Score and calibration on the validation set.

Choose the strategy by validation-set performance, not by intuition.

**Spec note (Phase 4):** Elo uses strategy 4. The goal models learn the usual strength of recently promoted or relegated teams from earlier results. Strategy 1 was not evaluated, because there are no second-division results. See `docs/EVALUATION.md`.

### 8.6 Monte Carlo simulation

Reserved for v1.1.

Use NumPy vectorisation.

Initial simulation range:

- 10,000–50,000 simulations.

Requirements:

- Reproducible random seed.
- Execution time benchmark.
- Comparison of simulation results with analytical probabilities.
- Documentation of numerical limitations.

---

## 9. Probability Matrix — Numerical Safety

This section is mandatory for all score probability matrix calculations.

### 9.1 Initial parameters

Use:

- `initial_max_goals = 10`
- `max_goals_limit = 20`
- `tail_mass_warning = 1e-3`
- `probability_sum_tolerance = 1e-6`

These parameters must be configurable.

### 9.2 Dynamic expansion

Build the score probability matrix using the initial maximum goals value.

Compute the probability mass omitted beyond the represented range.

If the omitted mass exceeds `tail_mass_warning`, dynamically increase `max_goals`, up to `max_goals_limit`.

Recompute the matrix after every expansion.

### 9.3 Tail mass and normalisation

**Mandatory order of operations:**

1. Build the truncated score probability matrix.
2. Compute the omitted probability mass (`tail_mass`).
3. Dynamically expand the matrix if the warning threshold is exceeded.
4. Stop expanding when the threshold is satisfied or `max_goals_limit` is reached.
5. Compute and record the final `tail_mass` value.
6. Preserve the final tail mass diagnostic.
7. Renormalise the truncated score probability matrix so that total probability equals 1.
8. Derive 1X2 and all other market probabilities from the normalised matrix.
9. Validate the sum of 1X2 probabilities using `probability_sum_tolerance = 1e-6`.

Normalisation must never hide the truncation error.

The initially omitted probability mass must remain visible in diagnostics, even after normalisation.

If the tail mass remains above the warning threshold when the maximum goals limit is reached, emit a warning.

### 9.4 Numerical validation

All generated probabilities must:

- Be finite.
- Lie between 0 and 1.
- Contain no NaN or infinity.
- Respect probability consistency.
- Be reproducible when deterministic inputs and random seeds are the same.

For 1X2:

`P(Home) + P(Draw) + P(Away) = 1`

within the configured tolerance.

Do not confuse omitted tail probability mass with validation of the probability sum. They are two separate diagnostics.

Write tests for:

- Normal matches.
- High-scoring matches.
- Extreme expected goals values.
- Dynamic expansion.
- The maximum goals limit.
- Tail mass warnings.
- Matrix normalisation.
- 1X2 probability consistency.

---

## 10. Historical Evaluation and Backtesting

### 10.1 Chronological dataset split

Use the following initial split:

**Initial training**
- 2019/20
- 2020/21
- 2021/22
- 2022/23

**Validation**
- 2023/24

**Holdout testing**
- 2024/25
- 2025/26

**Current season for predictions**
- 2026/27

Season 2026/27 must not be used in the initial historical evaluation.

### 10.2 Validation rules

Use season 2023/24 for:

- Comparing model configurations.
- Hyperparameter tuning.
- Evaluating cold-start strategies.
- Comparing promoted-team initialisation strategies.
- Selecting calibration parameters.
- Selecting ensemble weights, where applicable.

Do not use the holdout seasons to make modelling decisions.

After selecting the model configuration and hyperparameters on the validation set, freeze them before the holdout evaluation.

### 10.3 Retraining for holdout

At the start of the 2024/25 holdout period, after the hyperparameters have been frozen using the 2023/24 validation season, the first holdout training window must include all available historical matches from 2019/20 up to and including 2023/24.

The validation season becomes eligible for model training once it lies strictly in the past relative to the first 2024/25 prediction.

This means validation-season data may be used as historical training information for later predictions, but may not be used to re-tune the frozen hyperparameters.

### 10.4 Expanding-window backtesting

Use chronological expanding-window backtesting.

For every prediction:

- Train only on matches available before the prediction date.
- Generate the prediction.
- Compare it with the real result after the match has been played.
- Update the historical dataset only after the result becomes available.

Prefer retraining at every matchweek.

If computational limits make this impractical, use monthly retraining and document the limitation.

Never use a random train/test split.

### 10.5 Evaluation metrics

Primary metrics:

- Log Loss.
- Brier Score.
- Calibration.

Secondary metrics:

- Accuracy.
- Precision.
- Recall.
- F1-score.

Evaluate separately by:

- Competition.
- Season.
- Time period.
- Model.
- Prediction market.

Do not rely exclusively on accuracy.

Do not claim profitability or betting performance without reliable historical odds and a separately validated methodology.

Do not compute ROI or CLV using invented or incomplete odds.

### 10.6 Model comparison

Keep comparable evaluation records across model versions.

Record:

- Model name.
- Model version.
- Evaluation period.
- Dataset.
- Metrics.
- Configuration.
- Training information.
- Relevant limitations.

---

## 11. Calibration

Calibration is part of v1.1.

Evaluate calibration separately from the model's ability to discriminate between outcomes.

Preferred initial method:

- Temperature Scaling.

Requirements:

- Fit calibration parameters using validation data only.
- Do not fit using holdout results.
- Evaluate calibration before and after fitting.
- Preserve the original probabilities.
- Record the calibration parameters and the model version.

Do not use Platt Scaling automatically.

Do not use isotonic regression on small datasets without demonstrating that there is enough data.

Calibration must not hide poor performance of the underlying model.

**Spec note:** calibration *diagnostics* (measuring calibration) are part of Phase 4. Calibration *fitting* (adjusting probabilities) is part of Phase 6.

---

## 12. Ensemble and Advanced Models

### 12.1 XGBoost

Reserved for v2.0.

Use XGBoost only if it provides measurable improvements over the baseline statistical models.

Possible features:

- Historical form.
- Home/away performance.
- Elo.
- Expected goals produced by the statistical models.
- Other verified features available before the match.

Prevent data leakage.

Compare the results with Poisson, Elo and Dixon-Coles.

### 12.2 Ensemble

Ensemble strategies are reserved for v2.0.

Possible combinations:

- Poisson.
- Dixon-Coles.
- Elo.
- XGBoost.

Learn ensemble weights using validation data only.

Do not assign arbitrary weights based on intuition.

Evaluate the ensemble using:

- Log Loss.
- Brier Score.
- Calibration.
- Stability across competitions and seasons.

An ensemble must be implemented only when it provides a justifiable improvement over the individual models.

---

## 13. Prediction Markets

The platform must support:

### 1X2

- Home win.
- Draw.
- Away win.

### Over/Under

At least:

- Over 0.5.
- Over 1.5.
- Over 2.5.
- Over 3.5.
- The corresponding Under variants.

### Both Teams To Score

- Yes.
- No.

### Exact score

Provide an ordered probability distribution over exact scores.

The score distribution must be derived from the underlying statistical model, not generated by the LLM.

Every prediction must expose:

- Probabilities.
- Expected goals.
- Model name and version.
- Prediction generation timestamp.
- Relevant data quality warnings.
- Uncertainty indicators.

---

## 14. AI Research Agent

The AI Research Agent is part of v1.1.

Its role is to interpret the platform's verified data and generate easy-to-understand match reports.

It must not replace the statistical prediction engine.

### 14.1 Available tools

Implement an explicit interface for the following tools:

- `get_match_statistics`
- `get_team_form`
- `get_head_to_head`
- `get_verified_injuries`
- `get_prediction`
- `get_data_quality`
- `get_model_performance`

Every tool must return structured, validated data.

### 14.2 Injury information

`get_verified_injuries` must return an explicit unavailable status until a reliable, verified injury data source is integrated.

Do not invent injuries.

Do not infer injuries from missing information.

Example response semantics:

- `status: unavailable`
- `reason: no_verified_injury_provider_configured`

### 14.3 Narrative report

Use a structured Pydantic schema containing:

- `match_overview`
- `team_form_analysis`
- `statistical_interpretation`
- `model_comparison`
- `data_quality_warnings`
- `uncertainty_explanation`
- `limitations`

The AI must distinguish between verified information, statistical estimates and unavailable data.

### 14.4 LLM responsibilities

The LLM may:

- Explain model results.
- Summarise historical form.
- Compare model results.
- Explain uncertainty.
- Highlight data quality problems.
- Produce readable match reports.

The LLM must never:

- Calculate probabilities independently.
- Modify statistical probabilities.
- Invent missing statistics.
- Invent injuries.
- Modify model parameters.
- Write directly to the predictions database.
- Execute arbitrary SQL or code.

The prediction engine remains the only source of numerical predictions.

### 14.5 Provider fallback

Use Gemini as the primary provider and Groq as the fallback.

Fallback is allowed for transient errors:

- Network errors.
- Timeouts.
- Rate limits.
- Server errors (5xx).

Do not trigger fallback automatically for:

- Invalid API keys.
- Incorrect configuration.
- Unsupported model names.
- Authentication errors.
- Invalid requests.

These errors must be reported clearly.

### 14.6 Agent safety limits

Implement:

- Maximum 8 tool calls per request.
- Maximum 10 seconds per tool call.
- Maximum 30 seconds per LLM request.
- Maximum 2 retries, where appropriate.
- Strict tool allowlist.
- Structured tool inputs and outputs.
- Tool execution logging.
- Input size limits.
- Prompt injection protections.

Treat external text and retrieved content as untrusted data.

The agent must not have arbitrary access to the filesystem, shell, database writes or code execution.

---

## 15. REST API

The REST API is part of MVP v1.0.

Use versioned endpoints under:

`/api/v1/`

### 15.1 Core endpoints

Implement suitable endpoints for:

- Health.
- Leagues.
- Seasons.
- Teams.
- Fixtures.
- Match details.
- Predictions.
- Team form.
- Available models.
- Model performance.
- Data quality.

Example endpoint structure:

- `GET /api/v1/health`
- `GET /api/v1/leagues`
- `GET /api/v1/seasons`
- `GET /api/v1/teams`
- `GET /api/v1/fixtures`
- `GET /api/v1/matches/{match_id}`
- `GET /api/v1/predictions/{match_id}`
- `GET /api/v1/teams/{team_id}/form`
- `GET /api/v1/models`
- `GET /api/v1/models/performance`
- `GET /api/v1/data-quality`

### 15.2 Backtesting API

The backtesting REST API is part of MVP v1.0.

Implement:

- `POST /api/v1/backtesting/*`
- `GET /api/v1/backtesting/*`

Use suitable request and response schemas.

The API must allow backtesting evaluations to be started and retrieved, in line with the project's implementation architecture.

**Important distinction:** the backtesting REST API belongs to MVP v1.0 and must be implemented by Phase 5. The interactive backtesting dashboard/UI is reserved for Post-MVP v2.0 and must not be implemented in Phase 5.

### 15.3 AI endpoint

The AI analysis endpoint is introduced in v1.1.

Example:

- `POST /api/v1/ai/analyze`

### 15.4 API requirements

Use:

- Pydantic schemas.
- Appropriate HTTP status codes.
- Pagination, where applicable.
- Consistent error responses.
- OpenAPI documentation.
- Input validation.
- Type-safe response models.

Keep the frontend TypeScript types in sync with the backend contracts.

---

## 16. Frontend

### 16.1 MVP v1.0 pages

Implement:

**Dashboard**
- Overview.
- Upcoming matches.
- Summaries of selected predictions.
- Basic model information.

**Fixtures**
- Upcoming matches.
- Competition filters.
- Season filters.
- Navigation to match details.

**Match Analysis**
- Match information.
- Team form.
- Expected goals.
- 1X2 probabilities.
- Over/Under probabilities.
- BTTS probabilities.
- Exact score distribution.
- Data quality warnings.

**Predictions**
- Prediction lists.
- Competition filters.
- Model selection, where appropriate.
- Prediction details.

### 16.2 v2.0 pages

Reserved for Post-MVP:

- Advanced performance dashboard.
- Interactive backtesting dashboard.
- Data source management.
- Advanced settings.
- Additional monitoring visualisations.

Do not build the interactive backtesting dashboard during Phase 5.

### 16.3 UI requirements

- Clean, professional design.
- Responsive layout.
- Reusable components.
- Clear loading states.
- Clear error states.
- Meaningful empty-data states.
- Consistent data visualisation.
- No fake or hardcoded football statistics.

The UI must display only data returned by the backend.

---

## 17. Testing Strategy

Use pytest, HTTPX and respx.

Automated tests must not depend on live external APIs.

Mock:

- OpenFootball requests.
- football-data.org requests.
- Gemini requests.
- Groq requests.

### 17.1 Data tests

Test:

- Data validation.
- Duplicate match detection.
- Entity resolution.
- Team mappings.
- Invalid data.
- Missing scores.
- Provider conflicts.
- Data provenance.

### 17.2 Feature tests

Test:

- Rolling averages.
- Home/away statistics.
- Elo updates.
- Chronological feature construction.
- Data leakage prevention.
- Cold-start behaviour.
- Promoted-team initialisation.

### 17.3 Model tests

Test:

- Poisson calculations.
- Dixon-Coles calculations.
- Elo probabilities.
- Score probability matrices.
- Dynamic goal range expansion.
- Tail mass diagnostics.
- Matrix normalisation.
- Probability consistency.
- Reproducibility.

### 17.4 Evaluation tests

Test:

- Expanding-window backtesting.
- Chronological splits.
- Log Loss.
- Brier Score.
- Calibration.
- Validation/holdout separation.
- Model version tracking.

### 17.5 API tests

Test:

- Successful responses.
- Invalid inputs.
- Missing records.
- Database errors.
- Pagination.
- Backtesting endpoints.
- Response schema validation.

### 17.6 AI tests

Test:

- Provider fallback.
- Invalid API key handling.
- Timeout handling.
- Tool allowlist.
- Maximum number of tool calls.
- Tool input validation.
- Injury information unavailability.
- Prompt injection resistance.
- Prohibition on modifying probabilities.

---

## 18. Security and Configuration

All secrets must be stored in environment variables.

Requirements:

- `.env` must be included in `.gitignore`.
- Provide `.env.example`.
- Never commit API keys to the repository.
- Validate external inputs.
- Avoid exposing secrets in logs.
- Restrict AI tool permissions.
- Use safe database access patterns.
- Never execute arbitrary external content.

Document how to configure:

- PostgreSQL.
- OpenFootball.
- football-data.org.
- Gemini.
- Groq.

The application must remain usable for statistical predictions even when the LLM providers are unavailable.

---

## 19. Documentation

Maintain the essential documentation files below.

**Spec note:** the source prompt says "three essential files" but then lists four. All four are required. `README.md` is not among the files Phase 0 may create, so it is created in Phase 1.

### 19.1 CLAUDE.md

This is the short file of operational instructions for Claude Code.

**Maximum length: 150 lines.**

It must contain only essential information:

- Project objective.
- Technology stack.
- Repository structure.
- Critical engineering rules.
- Current phase.
- Session workflow.
- References to documentation.

Do not duplicate the whole project specification in this file.

### 19.2 PROJECT_SPEC.md

This is the project's authoritative technical document.

It must contain all of the project's complete requirements, including:

- Product scope.
- Versioning.
- Architecture.
- Technology stack.
- Data sources.
- Database.
- Entity resolution.
- Feature engineering.
- Statistical models.
- Numerical safety.
- Dataset splits.
- Backtesting.
- Calibration.
- Ensemble.
- AI Research Agent.
- REST API.
- Frontend.
- Testing.
- Security.
- Roadmap.
- Acceptance criteria.

Do not replace detailed requirements with vague summaries.

### 19.3 PROGRESS.md

Tracks:

- Current phase.
- Phase status.
- Completed tasks.
- Pending tasks.
- Important decisions.
- Known issues.
- Tests and results.
- Next approved task.

Keep this file up to date and accurate after every completed task.

### 19.4 README.md

Includes:

- Project description.
- Features.
- Architecture overview.
- Prerequisites.
- Installation.
- Environment configuration.
- Database configuration.
- Starting the backend.
- Starting the frontend.
- Running the tests.
- API documentation.
- Data source information.
- Known limitations.
- Roadmap.

Do not claim that unimplemented features are available.

---

## 20. Project Structure and Architecture

Use the following initial structure as a reference:

```text
ai-sports-predictor/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── data/
│   │   ├── features/
│   │   ├── predictions/
│   │   ├── evaluation/
│   │   ├── agents/
│   │   └── main.py
│   │
│   ├── tests/
│   └── requirements.txt
│
├── frontend/
│   └── src/
│
├── docs/
│   ├── PROJECT_SPEC.md
│   └── PROGRESS.md
│
├── CLAUDE.md
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

The structure may be refined when real implementation needs justify it.

Do not create unnecessary folders or abstractions just to reproduce the diagram.

**Spec note — architecture implied by the requirements above:**

```text
OpenFootball ─────┐
                  ├─> provider abstraction ─> validation + entity resolution ─> PostgreSQL
football-data.org ┘                                                                 │
                                                                                    v
      evaluation / backtesting <── prediction models <── chronological features <───┘
                  │                        │
                  └────────> REST API <────┘ ──────> React frontend
                                │
                                └──> AI agent (v1.1, read-only tools) ──> Gemini / Groq
```

The local folder is `ai-sports-predictor`. The GitHub repository is named `Football-analytics-platform`.

---

## 21. Development Roadmap

The project has 9 phases.

Every phase must have a clear scope, deliverables, tests and exit criteria.

Never advance automatically.

### PHASE 0 — Repository audit and specification

**Objective:** Understand the environment and establish the project's authoritative documentation.

Allowed tasks:

- Inspecting the repository.
- Inspecting existing files.
- Inspecting the Python environment.
- Inspecting installed dependencies.
- Identifying existing code and reusable components.
- Creating or updating `CLAUDE.md`.
- Creating or updating `docs/PROJECT_SPEC.md`.
- Creating or updating `docs/PROGRESS.md`.

Do not:

- Install packages.
- Modify application code.
- Create the backend implementation.
- Create the frontend implementation.
- Delete existing files.
- Start Phase 1.

`PROJECT_SPEC.md` must contain the complete specification from the source prompt, not a short summary.

Create a requirements coverage checklist and verify that every major section of the source prompt is represented.

`CLAUDE.md` must stay under 150 lines.

`PROGRESS.md` must clearly identify Phase 0 as the phase in progress.

**Exit criteria:**

- The repository has been inspected.
- The environment has been inspected.
- The existing implementation has been documented.
- The complete technical specification has been created.
- The coverage checklist has been completed.
- No application implementation has been carried out.
- The documentation has been checked for consistency.

Stop and request the owner's approval.

### PHASE 1 — Foundation and database

**Version:** MVP v1.0

**Objective:** Establish the technical foundation.

Tasks:

- Configure Git.
- Configure the backend environment.
- Configure FastAPI.
- Configure React and Vite.
- Configure PostgreSQL.
- Configure Docker Compose.
- Configure SQLAlchemy.
- Configure Alembic.
- Configure environment variables.
- Implement the health endpoint.
- Create the initial database models.
- Create the migrations.
- Establish backend/frontend communication.
- Add the initial tests.

**Exit criteria:**

- The backend starts successfully.
- The frontend starts successfully.
- The database connection works.
- Migrations run successfully.
- The health endpoint works.
- The initial tests pass.
- The documentation is up to date.

Stop and request the owner's approval.

### PHASE 2 — Data import and entity resolution

**Version:** MVP v1.0

**Objective:** Build a reliable football data pipeline.

Tasks:

- Implement the provider abstraction.
- Integrate OpenFootball.
- Integrate football-data.org.
- Import historical matches.
- Fetch upcoming matches.
- Validate incoming data.
- Implement canonical team IDs.
- Implement external team mappings.
- Detect duplicates.
- Handle provider conflicts.
- Preserve data provenance.
- Implement data quality reporting.

**Exit criteria:**

- Real historical data is stored.
- Fetching upcoming matches works.
- Duplicate detection works.
- Entity resolution is tested.
- Invalid records are handled safely.
- Provider conflicts are reported.
- Data provenance is preserved.
- Tests pass.

Stop and request the owner's approval.

### PHASE 3 — Feature engineering and baseline models

**Version:** MVP v1.0

**Objective:** Generate reliable features and implement baseline predictions.

Tasks:

- Build the chronological feature pipeline.
- Implement team form.
- Implement home/away statistics.
- Implement rolling averages.
- Implement Elo.
- Implement Poisson.
- Generate score probability matrices.
- Generate 1X2 probabilities.
- Generate Over/Under probabilities.
- Generate BTTS probabilities.
- Implement cold-start handling.
- Add numerical safety tests.

**Exit criteria:**

- Features are computed chronologically.
- No future information enters historical predictions.
- Poisson results are valid.
- Elo updates are chronological.
- Probability matrix normalisation works.
- Numerical tests pass.
- Model results are reproducible.

Stop and request the owner's approval.

### PHASE 4 — Dixon-Coles and backtesting

**Version:** MVP v1.0

**Objective:** Improve the statistical modelling and establish a trustworthy historical evaluation.

Tasks:

- Implement Dixon-Coles.
- Implement chronological expanding-window backtesting.
- Implement the initial train/validation/holdout split.
- Implement Log Loss.
- Implement Brier Score.
- Implement accuracy and the secondary metrics.
- Implement calibration diagnostics.
- Evaluate cold-start strategies.
- Evaluate promoted-team initialisation.
- Record model versions and evaluation results.

**Exit criteria:**

- Dixon-Coles works.
- Backtesting is chronological.
- Validation and holdout sets are separate.
- There is no holdout leakage.
- Metrics are tested.
- Model comparison is reproducible.
- Evaluation limitations are documented.

Stop and request the owner's approval.

### PHASE 5 — REST API and frontend MVP

**Version:** MVP v1.0

**Objective:** Deliver a working end-to-end MVP.

Tasks:

- Implement the core REST endpoints.
- Implement the backtesting REST API.
- Implement the prediction endpoints.
- Implement the team and match endpoints.
- Implement the data quality endpoints.
- Implement API validation and error handling.
- Implement the Dashboard.
- Implement the Fixtures page.
- Implement the Match Analysis page.
- Implement the Predictions page.
- Connect the frontend to the backend.
- Add loading, error and empty-data states to the frontend.
- Run end-to-end tests.

**Important phase scope restriction:**

The backtesting REST API is included in MVP v1.0. The interactive backtesting dashboard/UI is reserved for v2.0 Post-MVP and must not be built in this phase.

**Exit criteria:**

- The core API works.
- The backtesting API works.
- The frontend consumes real data from the backend.
- Predictions are displayed correctly.
- No fake data is used.
- The end-to-end flow works.
- Automated tests pass.
- The README is up to date.

At the end of Phase 5, MVP v1.0 must be functional.

Stop and request the owner's approval.

### PHASE 6 — Calibration and Monte Carlo

**Version:** Core extensions v1.1

**Objective:** Improve probability quality and numerical performance.

Tasks:

- Evaluate Temperature Scaling.
- Implement calibration, if justified.
- Compare calibrated and uncalibrated predictions.
- Implement Monte Carlo simulation.
- Use NumPy vectorisation.
- Measure execution time.
- Compare analytical and simulated probabilities.
- Record calibration and simulation diagnostics.

**Exit criteria:**

- Calibration uses validation data correctly.
- The holdout set remains protected.
- Monte Carlo results are reproducible.
- Performance is measured.
- Numerical tests pass.

Stop and request the owner's approval.

### PHASE 7 — AI Research Agent

**Version:** Core extensions v1.1

**Objective:** Introduce an AI agent that explains verified statistical results.

Tasks:

- Implement the structured tools.
- Integrate Gemini.
- Implement the Groq fallback.
- Implement the agent safety restrictions.
- Implement structured narrative reports.
- Implement the AI analysis endpoint.
- Implement the response for unavailable injury information.
- Test prompt injection protection.
- Test behaviour under provider errors.
- Ensure that the agent cannot modify predictions.

**Exit criteria:**

- The agent uses verified platform data.
- Tool calls are restricted.
- Numerical predictions remain independent.
- Fallback behaviour is tested.
- Missing information is communicated honestly.
- AI reports are validated.

Stop and request the owner's approval.

### PHASE 8 — Advanced models and Post-MVP

**Version:** v2.0 Post-MVP

**Objective:** Extend the platform only where there is measurable value.

Possible tasks:

- XGBoost.
- Advanced ensemble.
- Additional data providers.
- Verified injury data integration.
- Advanced performance dashboard.
- Interactive backtesting dashboard.
- Data source management interface.
- Advanced monitoring.
- Ollama integration.
- Additional model evaluation.
- Advanced calibration experiments.
- Production-readiness improvements.

Do not implement every feature automatically.

Evaluate every proposed feature and explain its expected benefit, complexity and maintenance cost.

**Exit criteria:**

- The new functionality has measurable value.
- New models outperform or complement the baseline models.
- Tests pass.
- The documentation is up to date.
- Technical debt is reviewed.

Stop and request the owner's approval.

---

## 22. Definition of Done

A phase is complete only when:

1. All mandatory tasks are implemented.
2. The implementation complies with `PROJECT_SPEC.md`.
3. The relevant automated tests pass.
4. No known critical errors remain.
5. There are no unexplained data leaks.
6. Numerical results are validated.
7. The documentation is up to date.
8. Limitations are documented.
9. The real state of the repository has been inspected.
10. A completion report has been provided.

Do not mark a phase as complete just because code has been written.

---

## 23. Mandatory Phase Completion Report

At the end of every phase, provide a report in Romanian using the following structure:

### Phase [number] — [name] (in Romanian: "Faza [număr] — [nume]")

**1. Objective** (Obiectiv)
What the phase was meant to achieve.

**2. Implemented** (Implementat)
List the functionality actually implemented.

**3. Files created/modified** (Fișiere create/modificate)
List the relevant files and explain the role of each.

**4. Tests run** (Teste executate)
List the tests, commands and real results.

**5. Technical decisions** (Decizii tehnice)
Explain the important architecture and implementation decisions.

**6. Limitations** (Limitări)
List known limitations and incomplete functionality.

**7. Documentation** (Documentație)
Explain which documentation files were updated.

**8. Next phase** (Următoarea fază)
Describe what follows, without starting that phase.

**9. Approval required** (Aprobare necesară)
Explicitly request the owner's approval before continuing.

Do not invent test results, and do not claim that execution succeeded without actually having run the tests.

---

## 24. Learning and Collaboration Rules

The owner is developing their skills in Python, machine learning, backend engineering and AI systems.

The assistant's role is not only to build the application, but also to help the owner understand it.

For important implementation tasks:

1. Explain the problem being solved.
2. Explain why the chosen technology or method is suitable.
3. Explain the architecture before introducing complex code.
4. Split the implementation into manageable steps.
5. Explain the important sections of code.
6. Show how to run the implementation.
7. Show how to test it.
8. Explain errors and debugging decisions.
9. Explain what the owner must understand before moving on.

Do not overwhelm the owner with the entire architecture or thousands of lines of code at once.

Prefer small, easy-to-understand steps.

When several viable approaches exist, compare them briefly and recommend the most suitable one.

Avoid unnecessary theoretical explanations when a practical demonstration is more useful.

Use Romanian for explanations and English for code, identifiers, technical documentation and conventional programming terminology.

---

## 25. Final Instructions — Start with Phase 0

Begin exclusively with **PHASE 0**.

The first task is to inspect the existing repository and environment.

Do not install dependencies.

Do not implement application code.

Do not start Phase 1.

Create or update only:

- `CLAUDE.md`
- `docs/PROJECT_SPEC.md`
- `docs/PROGRESS.md`

`PROJECT_SPEC.md` must preserve all complete technical requirements from the source prompt.

Create a requirements coverage checklist and verify that every major section is represented.

Keep `CLAUDE.md` under 150 lines.

Update `PROGRESS.md` with the real findings and current state.

After completing Phase 0:

1. Report what was inspected.
2. Report what documentation was created or updated.
3. Present the requirements coverage checklist.
4. Explain any inconsistencies or risks discovered.
5. Confirm that no application code was modified and no dependencies were installed.
6. Provide the Phase 0 completion report.
7. Stop and wait for the owner's explicit approval.

**Do not continue to Phase 1 until the owner gives explicit approval.**

---

# Appendix A. Requirements Coverage Checklist

Checked on 2026-12-24 by a script that compared this document with the source prompt, section by section.

| Element | Source prompt | This document |
|---|---|---|
| Headings (levels 2 and 3) | 103 | 103 |
| Bullet items | 650 | 650 |
| Numbered items | 72 | 72 |

When this was checked, every section had the same number of bullets and numbered items as its source. Later additions are marked as spec notes: section 6.3 has one more table. All identifiers, endpoints and parameters in backticks match, apart from two names added by the spec note in section 20. The script checks structure and identifiers, not the wording of the translation.

| # | Source section | Covered | Delivered in |
|---|---|---|---|
| 1 | Role and objective | [x] | All phases |
| 2 | Non-negotiable engineering rules, session workflow | [x] | All phases |
| 3 | Product scope and versioning | [x] | All phases |
| 4 | Technology stack | [x] | Phase 1 onwards |
| 5 | Data sources and data quality (5.1–5.5) | [x] | Phase 2 |
| 6 | Entity resolution and database design (6.1–6.3) | [x] | Phases 1–2 |
| 7 | Feature engineering and leakage prevention | [x] | Phase 3 |
| 8 | Statistical models (8.1–8.6) | [x] | Phases 3, 4, 6 |
| 9 | Probability matrix and numerical safety (9.1–9.4) | [x] | Phase 3 |
| 10 | Historical evaluation and backtesting (10.1–10.6) | [x] | Phase 4 |
| 11 | Calibration | [x] | Phase 4 (diagnostics), Phase 6 (fitting) |
| 12 | Ensemble and advanced models (12.1–12.2) | [x] | Phase 8 |
| 13 | Prediction markets | [x] | Phases 3–5 |
| 14 | AI Research Agent (14.1–14.6) | [x] | Phase 7 |
| 15 | REST API (15.1–15.4) | [x] | Phase 5 (15.3 in Phase 7) |
| 16 | Frontend (16.1–16.3) | [x] | Phase 5 (16.2 in Phase 8) |
| 17 | Testing strategy (17.1–17.6) | [x] | Phases 1–7 |
| 18 | Security and configuration | [x] | Phase 1 onwards |
| 19 | Documentation (19.1–19.4) | [x] | Phase 0 onwards |
| 20 | Project structure and architecture | [x] | Phase 1 onwards |
| 21 | Development roadmap (Phases 0–8) | [x] | All phases |
| 22 | Definition of Done | [x] | All phases |
| 23 | Mandatory phase completion report | [x] | All phases |
| 24 | Learning and collaboration rules | [x] | All phases |
| 25 | Final instructions for Phase 0 | [x] | Phase 0 |
