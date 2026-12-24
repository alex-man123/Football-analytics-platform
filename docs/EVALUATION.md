# Model Evaluation

How the prediction models were tuned and measured in Phase 4. The settings in this document were committed before the holdout seasons were evaluated.

## Method

| Item | Choice |
|---|---|
| Data | Verified league results from OpenFootball, Premier League and La Liga |
| Training | 2019/20 to 2022/23 |
| Validation | 2023/24, used to choose settings |
| Holdout | 2024/25 and 2025/26, used only once, after the settings were frozen |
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

Not evaluated yet when this version of the document was committed.
