# Model Evaluation

How the prediction models were tuned and measured in Phase 4, with more goal lines measured in step 5.3. The settings in this document were committed before the holdout seasons were evaluated.

## Method

| Item | Choice |
|---|---|
| Data | Verified league results from OpenFootball, Premier League and La Liga |
| Training | 2019/20 to 2022/23 |
| Validation | 2023/24, used to choose settings |
| Holdout | 2024/25 and 2025/26, measured only after the settings were frozen, and never used to choose them. It was measured more than once: see [below](#how-often-the-holdout-was-used) |
| Not used | 2026/27, because it is incomplete and reserved for predictions |
| Retraining | Before every match day, with all results known at the first kick-off of the day |

The training data grows as time passes. When 2024/25 starts, the models may learn from the 2023/24 results, but their settings do not change.

### Models

- **Reference:** the same probabilities for every match, from how often each score happened before. It knows nothing about the teams.
- **Elo:** one rating for each team. It gives only 1X2.
- **Poisson:** an attack and a defence strength for each team.
- **Dixon-Coles:** Poisson with a correction for 0-0, 1-0, 0-1 and 1-1. The size of the correction, rho, is learned together with the strengths.

Version 1.0.0 of each model has the starting values. Version 1.1.0 has the tuned ones.

### Measures

- **Log Loss** and **Brier Score:** lower is better. For 1X2, the Brier Score is the sum over the three results (0 to 2). For markets with two sides it is a single squared error (0 to 1).
- **Calibration error (ECE):** the average distance between predicted and real frequency, in ten groups. Chance alone keeps it above 0.
- **Accuracy, precision, recall and F1:** secondary. They only look at the most likely result.
- **Intervals:** 95% bootstrap intervals of the difference between two models on the same matches. If an interval contains 0, the difference is called *not clear*.

## How the settings were chosen

The rules are written in `backend/app/evaluation/tuning.py`. In short: new settings must have a lower 1X2 Log Loss than the starting values in the earlier seasons (2021/22 and 2022/23) and in the validation season. Among these, the best on the validation season wins.

| Setting | Start | Tuned |
|---|---|---|
| Goal models: training window | 730 days | 1,095 days |
| Goal models: a match counts half as much after | never | 730 days |
| Goal models: pull towards the average | 10 | 5 |
| Goal models: strength of teams new to the league | league average | learned from earlier teams of this kind |
| Elo: K factor, home advantage | 20, 60 | 20, 60 |
| Elo: regression between seasons | 25% | 0% |
| Elo: rating of promoted teams | own old rating, or the average | average of the weakest 25% of the previous season |

Poisson and Dixon-Coles were tuned separately, with 96 combinations each. The same values won. Elo had 60 combinations, then 7 strategies for promoted teams.

**One set of settings for both leagues.** Settings chosen per league on the earlier seasons were then tested on 2023/24. They were not better for any model. The difference in Log Loss against shared settings was +0.005 for Poisson, +0.004 for Dixon-Coles and +0.008 for Elo, where positive means worse. Each league still has its own strengths, ratings, home advantage and rho. Only the settings are shared.

### Promoted teams

Matches with a promoted team in 2021/22, 2022/23 and 2023/24: 648 matches, 18 promotions. The difference is in 1X2 Log Loss, compared with the starting strategy.

| Elo strategy | Validation: Log Loss | Validation: Brier | Validation: ECE | Difference over the three seasons |
|---|---|---|---|---|
| Own old rating, or the average (start) | 0.882 | 0.519 | 0.044 | |
| League average | 0.898 | 0.528 | 0.045 | +0.012 [+0.001, +0.023], clear |
| Weakest three teams | 0.867 | 0.509 | 0.037 | -0.002 [-0.014, +0.009] |
| **Weakest 25% of teams** | 0.872 | 0.512 | 0.033 | -0.002 [-0.012, +0.007] |
| Average minus 50 | 0.883 | 0.518 | 0.043 | +0.001 [-0.007, +0.010] |
| Average minus 100 | 0.872 | 0.512 | 0.033 | -0.003 [-0.012, +0.007] |
| Average minus 150 | 0.865 | 0.508 | 0.045 | -0.001 [-0.014, +0.013] |

What this shows:

- To treat a promoted team as an average team is the worst strategy. This is the only clear difference.
- The strategies that start below the average cannot be told apart with 18 promotions.

**Departure from the rules.** The strict rule would keep the starting strategy, because the weakest 25% was 0.0002 worse over all matches of the earlier seasons. Spec section 8.5 asks for the validation season to decide. The weakest 25% is better there on all three measures, was as good as the starting strategy before, and needs no number chosen by hand. "Average minus 150" was slightly better in 2023/24, but the second worst in the earlier seasons.

**Goal models.** The "learned" strategy estimates how strong recently promoted or relegated teams usually are, and starts a new team there. On matches with a promoted team in 2023/24 it lowers the Log Loss by 0.007 [0.001, 0.012]. In the earlier seasons it makes no clear difference.

**Not evaluated:** direct transfer of ratings from the second division, because the project has no second-division results.

### Season 2019/20

The season was interrupted and finished without spectators. Without it, the predictions for 2021/22 are clearly worse, and later seasons change little. So it stays in the training data.

## Results on the validation season

760 matches of 2023/24. These numbers are slightly optimistic for version 1.1.0, because this season was used to choose its settings.

| Model | Log Loss | Brier | ECE | Accuracy |
|---|---|---|---|---|
| Reference | 1.0649 | 0.6440 | 0.005 | 45.0% |
| Elo 1.0.0 | 0.9556 | 0.5665 | 0.022 | 55.4% |
| Elo 1.1.0 | 0.9406 | 0.5573 | 0.018 | 55.7% |
| Poisson 1.0.0 | 0.9510 | 0.5634 | 0.023 | 54.5% |
| Poisson 1.1.0 | 0.9427 | 0.5580 | 0.019 | 55.9% |
| Dixon-Coles 1.0.0 | 0.9511 | 0.5635 | 0.020 | 54.6% |
| Dixon-Coles 1.1.0 | 0.9422 | 0.5578 | 0.019 | 55.8% |

## Results on the holdout seasons

1,520 matches of 2024/25 and 2025/26, evaluated on 2026-12-24. The settings were already public in commit `0bbb055`. Nothing was changed after these results were seen. A second run gave identical numbers.

### How often the holdout was used

| Date | What was measured | Why |
|---|---|---|
| 2026-12-24 | 1X2, Over/Under 2.5, both teams to score and exact scores | First evaluation of the frozen models |
| 2026-12-27 | Over/Under 0.5, 1.5 and 3.5 for the first time. The intervals and verdicts over all matches were saved for every market | The interface will show all four lines. The owner asked for this on 2026-12-25 |
| 2026-12-27 and 2026-12-28 | The same results, calculated again | To check the code and the saved numbers |

Every measurement used the same 1,520 matches, and the settings and training method of `0bbb055`. No setting was changed because of a result.

**These are not independent validations.** Repeating a calculation on the same matches shows that it is reproducible, not that the models work on other matches. The three lines added later were measured on matches whose other results were already known, and the four lines depend on each other. So they do not confirm the first evaluation.

Evaluations started later through the API are listed by `GET /api/v1/backtesting/runs`, with their split and date. The same applies to them.

### 1X2

| Model | Log Loss | Brier | ECE | Accuracy |
|---|---|---|---|---|
| Reference | 1.0716 | 0.6479 | 0.003 | 44.2% |
| Elo 1.0.0 | 0.9964 | 0.5942 | 0.010 | 52.5% |
| Elo 1.1.0 | 0.9937 | 0.5930 | 0.021 | 51.8% |
| Poisson 1.0.0 | 0.9944 | 0.5928 | 0.019 | 51.8% |
| Poisson 1.1.0 | 0.9923 | 0.5919 | 0.021 | 51.1% |
| Dixon-Coles 1.0.0 | 0.9940 | 0.5926 | 0.021 | 51.6% |
| Dixon-Coles 1.1.0 | 0.9921 | 0.5917 | 0.020 | 51.1% |

The low calibration error of the reference is not a strength. It gives every match nearly the same probabilities, so it is right on average and useless for a single match.

Log Loss by league and season:

| Model | La Liga 2024/25 | La Liga 2025/26 | Premier League 2024/25 | Premier League 2025/26 |
|---|---|---|---|---|
| Reference | 1.0717 | 1.0502 | 1.0799 | 1.0845 |
| Elo 1.1.0 | 0.9694 | 0.9798 | 0.9910 | 1.0346 |
| Poisson 1.1.0 | 0.9724 | 0.9783 | 0.9891 | 1.0295 |
| Dixon-Coles 1.1.0 | 0.9724 | 0.9789 | 0.9891 | 1.0281 |

Differences in Log Loss. Negative means that the first model is better.

| Comparison | Difference | Verdict |
|---|---|---|
| Dixon-Coles - reference | -0.079 [-0.098, -0.061] | clear |
| Poisson - reference | -0.079 [-0.097, -0.060] | clear |
| Elo - reference | -0.078 [-0.100, -0.055] | clear |
| Dixon-Coles - Poisson | -0.0002 [-0.0010, +0.0005] | not clear |
| Dixon-Coles - Elo | -0.002 [-0.010, +0.007] | not clear |
| Poisson - Elo | -0.001 [-0.010, +0.007] | not clear |
| Dixon-Coles 1.1.0 - 1.0.0 | -0.002 [-0.006, +0.002] | not clear |
| Poisson 1.1.0 - 1.0.0 | -0.002 [-0.006, +0.002] | not clear |
| Elo 1.1.0 - 1.0.0 | -0.003 [-0.010, +0.004] | not clear |

### Goals

Log Loss, lower is better.

| Model | Over/Under 2.5 | Both teams to score | Exact score |
|---|---|---|---|
| Reference | 0.6911 | 0.6891 | 2.9598 |
| Poisson 1.1.0 | 0.6834 | 0.6900 | 2.8565 |
| Dixon-Coles 1.1.0 | 0.6835 | 0.6898 | 2.8566 |

Dixon-Coles against the reference: exact score -0.103 [-0.130, -0.077], clear; Over/Under 2.5 -0.008 [-0.018, +0.003], not clear; both teams to score +0.001 [-0.007, +0.009], not clear.

#### Over/Under lines

Measured on 2026-12-27 with the same frozen models. Nothing was changed because of these results. Log Loss of Poisson is the same up to 0.0001 on the holdout.

| Line | Reference | Dixon-Coles 1.1.0 | Difference | Verdict |
|---|---|---|---|---|
| 0.5 | 0.2084 | 0.2052 | -0.003 [-0.008, +0.002] | not clear |
| 1.5 | 0.5308 | 0.5232 | -0.008 [-0.016, +0.001] | not clear |
| 2.5 | 0.6911 | 0.6835 | -0.008 [-0.018, +0.003] | not clear |
| 3.5 | 0.5909 | 0.5871 | -0.004 [-0.015, +0.007] | not clear |

On the validation season, lines 2.5 (-0.017 [-0.031, -0.002]) and 3.5 (-0.018 [-0.034, -0.002]) were clearly better than the reference. These two results also stop being clear when the number of comparisons is taken into account (Holm correction). The holdout does not confirm them, so the verdict is *not clear* for all four lines.

Dixon-Coles expected 2.76 goals per match, and 2.75 were scored. Share of the low scores:

| Score | Poisson | Dixon-Coles | Observed |
|---|---|---|---|
| 0-0 | 7.0% | 7.2% | 5.2% |
| 1-0 | 9.8% | 9.6% | 9.7% |
| 0-1 | 8.1% | 8.0% | 7.4% |
| 1-1 | 10.9% | 11.1% | 13.6% |

### Calibration of Dixon-Coles 1.1.0, 1X2

| Group | Predicted | Observed | Predictions |
|---|---|---|---|
| 0-10% | 7.6% | 6.3% | 111 |
| 10-20% | 16.2% | 14.4% | 616 |
| 20-30% | 25.1% | 26.7% | 1,770 |
| 30-40% | 34.4% | 32.3% | 772 |
| 40-50% | 44.6% | 45.5% | 554 |
| 50-60% | 54.6% | 50.3% | 370 |
| 60-70% | 64.4% | 64.6% | 229 |
| 70-80% | 74.9% | 83.5% | 109 |
| 80-90% | 83.9% | 86.2% | 29 |

### Promoted teams and cold starts

On the 432 matches with a promoted team, the Log Loss of Elo fell from 0.931 to 0.915: -0.017 [-0.034, +0.001]. This is almost clear, and agrees with the validation season. It includes the effect of all tuned settings, not only of the promoted-team strategy. For the goal models the change is small and not clear.

In the 87 matches where a team had fewer than 8 recent matches, Dixon-Coles had a Log Loss of 0.920, and the reference 1.070. So these predictions are useful, but 87 matches are too few for a precise measure.

## What the results mean

### Conclusions from the holdout

Only these say something about matches that the models had not seen.

1. All three models know something real about the teams. They beat the reference clearly on 1X2, and their Log Loss is lower in each league and season of the holdout. The two goal models also beat it clearly on exact scores.
2. The three models cannot be told apart on 1X2. The data does not name a winner.
3. The Dixon-Coles correction makes no clear difference: 0.0002 against Poisson on 1X2.
4. Tuning made no clear difference either: the Log Loss is 0.002 to 0.003 lower.
5. For "both teams to score", no model is better than the reference. Do not present this market as informative.
6. For Over/Under, the models are slightly better than the reference on every line, but chance could explain it. Show these markets together with their verdict.

### Observations from the validation season

This season was used to choose the settings. Its results explain the choices, but they are not evidence of performance on unseen matches.

- Tuning lowered the Log Loss by 0.008 to 0.015, several times more than on the holdout. This is the usual optimism of choosing on one season, and the reason for keeping a holdout.
- Rho stayed between -0.05 and +0.05 in 2023/24, so the Dixon-Coles correction was small there.
- The Over/Under lines 2.5 and 3.5 looked clearly better than the reference. The holdout does not confirm it.

## Limitations

- The holdout has now been seen. A model designed after reading these results can no longer be tested on it without bias. A fair test of new models needs new results, for example 2026/27 when it is complete.
- Settings were chosen on one validation season, and 18 promotions are too few to compare strategies for promoted teams.
- 0-0 is predicted too often and 1-1 too rarely, and both differences are clear. The correction uses a single number for both, so it cannot fix them at the same time.
- Tuned Elo is too confident: results that got 60-70% happened in 59.7% of the cases, and those with 70-80% in 69.9%. Goal models are too careful in the 70-80% group. Fitting the calibration belongs to Phase 6.
- The tuned models never had a draw as the most likely result, so recall for draws is 0. The probability itself is reasonable: 24% on average, and 25.5% of the matches were draws. Use the probabilities, not the favourite.
- Only league results are used: no injuries, line-ups, transfers, cups or odds. Nothing here says anything about betting.
- Many comparisons are made, so a few can look clear by chance. One example: on the validation season Dixon-Coles is "worse" than Poisson for Over/Under 1.5, by 0.0007. The difference is too small to matter, and the holdout does not repeat it.
- The intervals treat matches as independent. Intervals calculated by match day instead give the same conclusions against the reference.
- The football-data.org integration has not been tested with the real API, and 2026/27 is incomplete. Neither affects this evaluation, but both affect current predictions.

## Run it again

From `backend`, with the data imported:

| Command | What it does | Time |
|---|---|---|
| `.venv\Scripts\python -m app.evaluation compare holdout` | All tables of the holdout | about 10 seconds |
| `.venv\Scripts\python -m app.evaluation compare validation` | The same for 2023/24 | about 10 seconds |
| `.venv\Scripts\python -m app.evaluation promoted` | Strategies for promoted teams | about 20 seconds |
| `.venv\Scripts\python -m app.evaluation tune elo` | Search for settings, also `poisson` and `dixon-coles` | one to two minutes |

Add `--save` to a comparison to store its metrics in `evaluation_results`. There is one row per league, season and market, and one over all matches of the split with the intervals and verdicts. The verdicts are `better`, `worse` and `not_clear`. Saving again adds only what is missing. If a saved result differs from the new one, the command stops with an error and saves nothing.
