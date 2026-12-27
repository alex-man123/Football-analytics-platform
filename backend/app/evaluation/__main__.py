"""Command line for evaluation. Run from backend: python -m app.evaluation --help"""

import argparse
import sys

import numpy as np
import pandas as pd

from sqlalchemy.orm import Session

from app.data.catalog import LEAGUES
from app.db.engine import get_engine
from app.evaluation.backtest import evaluate, market_losses, result_losses
from app.evaluation.comparison import (
    label,
    models_to_compare,
    run_backtests,
    save_comparisons,
    save_evaluation,
)
from app.evaluation.metrics import compare_losses, log_losses, mean_interval
from app.evaluation.splits import (
    EARLIER_SEASONS,
    SPLIT_SEASONS,
    VALIDATION_SEASONS,
    development_results,
    results_for,
)
from app.evaluation.tuning import (
    ELO_GRID,
    GOAL_GRID,
    PROMOTED_STRATEGIES,
    Losses,
    choose,
    combinations,
    create_candidate,
    gain_per_league,
    measure,
    starting_values,
)
from app.features.matches import load_results
from app.models import DatasetSplit
from app.predictions.markets import GOAL_LINES
from app.predictions.tuned import TUNED_ELO, TUNED_GOALS

LEAGUE_CODES = [league.code for league in LEAGUES]


def print_tuning(session: Session, name: str) -> None:
    """Find the best settings of a model. The holdout seasons are removed first."""
    results = {code: development_results(load_results(session, code)) for code in LEAGUE_CODES}
    start = starting_values(name)
    print(f"\n{name}: 1X2 Log Loss, lower is better")
    losses = measure(name, combinations(ELO_GRID if name == "elo" else GOAL_GRID, start), results)
    best = print_choice(losses)
    if name == "elo":
        candidates = [losses.candidates[best] | strategy for strategy in PROMOTED_STRATEGIES]
        print("\nelo: rating of promoted teams, with the settings chosen above")
        print_choice(measure(name, candidates, results), top=len(candidates))


def print_choice(losses: Losses, top: int = 5) -> int:
    earlier, validation = losses.mean(EARLIER_SEASONS), losses.mean(VALIDATION_SEASONS)
    best = choose(earlier, validation)
    order = sorted(range(len(validation)), key=lambda number: validation[number])[:top]
    print(f"{len(losses.candidates)} candidates")
    print("earlier  validation  settings")
    for number in dict.fromkeys([0, best, *order]):
        mark = "start" if number == 0 else ""
        mark += " CHOSEN" if number == best else ""
        print(
            f"{earlier[number]:.4f}   {validation[number]:.4f}     {losses.candidates[number]} {mark}"
        )
    gain, low, high = gain_per_league(losses)
    print(
        f"Gain of separate settings per league: {gain:+.4f} [{low:+.4f}, {high:+.4f}] -> "
        f"{'separate' if low > 0 else 'shared'} settings"
    )
    return best


def print_promoted(session: Session) -> None:
    """Compare the strategies for promoted teams, without the holdout seasons."""
    results = {code: development_results(load_results(session, code)) for code in LEAGUE_CODES}
    elo = {key: getattr(TUNED_ELO.ratings, key) for key in ELO_GRID}
    goals = {key: getattr(TUNED_GOALS, key) for key in GOAL_GRID}
    models = {
        " ".join(["elo", *map(str, strategy.values())]): create_candidate("elo", elo | strategy)
        for strategy in PROMOTED_STRATEGIES
    }
    for name in ("poisson", "dixon-coles"):
        for strength in ("average", "learned"):
            models[f"{name} {strength}"] = create_candidate(
                name, goals | {"newcomer_strength": strength}
            )
    predictions = run_backtests(models, results, (*EARLIER_SEASONS, *VALIDATION_SEASONS))
    for title, seasons in (
        ("Earlier seasons", EARLIER_SEASONS),
        ("Validation season", VALIDATION_SEASONS),
        ("All of them", (*EARLIER_SEASONS, *VALIDATION_SEASONS)),
    ):
        part = {
            name: rows[rows["season"].isin(seasons) & rows["promoted"]]
            for name, rows in predictions.items()
        }
        print(f"\n{title}: matches with a promoted team")
        print_table(part)
        for name, rows in part.items():
            first = next(other for other in part if other.split()[0] == name.split()[0])
            if name != first:
                print_difference(name, first, result_losses(rows) - result_losses(part[first]))


def print_comparison(session: Session, split: DatasetSplit, save: bool) -> None:
    """Evaluate the frozen models on one split."""
    results = {
        code: results_for(load_results(session, code), split) for code in LEAGUE_CODES
    }
    models = {label(model): model for model in models_to_compare()}
    predictions = run_backtests(models, results, SPLIT_SEASONS[split])
    first = next(iter(predictions.values()))

    print(f"{split} seasons {SPLIT_SEASONS[split]}: {len(first)} matches")
    groups = {"All matches": pd.Series(True, index=first.index)}
    for (league, season), rows in first.groupby(["league", "season"]):
        groups[f"{league} {season}"] = first.index.isin(rows.index)
    month = first["kickoff_at"].dt.month
    groups |= {
        "August to October": month.between(8, 10),
        "November to January": month.isin([11, 12, 1]),
        "February to the end": month.between(2, 7),
        "With a promoted team": first["promoted"],
        "Low confidence (a team with fewer than 8 recent matches)": first["reduced_confidence"],
    }
    for title, chosen in groups.items():
        print(f"\n{title}, 1X2 ({int(np.sum(chosen))} matches)")
        print_table({name: rows[chosen] for name, rows in predictions.items()})

    goal_models = {name: rows for name, rows in predictions.items() if "over_2_5" in rows}
    for market in (*(f"over_under_{line}" for line in GOAL_LINES), "both_teams_to_score"):
        print(f"\nAll matches, {market}")
        print_table(goal_models, market)
    print("\nAll matches, exact score: Log Loss, how often the top score was right, goals")
    for name, rows in goal_models.items():
        metrics = evaluate(rows)["exact_score"]
        scores = "  ".join(
            f"{score} {shares['predicted']:.1%}/{shares['observed']:.1%}"
            for score, shares in metrics["low_scores"].items()
        )
        print(
            f"  {name:<20} {metrics['log_loss']:.4f}  {metrics['accuracy']:.1%}  goals "
            f"{metrics['expected_goals_per_match']:.2f}/{metrics['goals_per_match']:.2f}  {scores}"
        )

    print("\nDifferences in 1X2 Log Loss, all matches. Negative: the first model is better")
    names = list(models)
    current, starting, reference = names[:3], names[3:6], names[6]
    pairs = [(name, reference) for name in current]
    pairs += [(current[0], current[1]), (current[0], current[2]), (current[1], current[2])]
    pairs += [(name, old) for name in current for old in starting if old.startswith(name[:-5])]
    for name, other in pairs:
        difference = result_losses(predictions[name]) - result_losses(predictions[other])
        print_difference(name, other, difference)
    print("The same for exact scores")
    for name, other in [(current[0], current[1]), (current[0], reference)]:
        losses = [
            log_losses(predictions[key]["score_probability"].to_numpy()) for key in (name, other)
        ]
        print_difference(name, other, losses[0] - losses[1])
    print("The same against the reference, for every market of the main model")
    for market, losses in market_losses(predictions[current[0]]).items():
        found = compare_losses(losses, market_losses(predictions[reference])[market])
        print(
            f"  {market:<20} {found['difference']:+.4f} [{found['low']:+.4f}, "
            f"{found['high']:+.4f}] {found['verdict']}"
        )

    for name in current:
        print(f"\nCalibration of {name}, 1X2: predicted, observed, count")
        for row in evaluate(predictions[name])["1x2"]["calibration"]:
            print(
                f"  {row['from']:.0%}-{row['to']:.0%}: {row['predicted']:.1%}  "
                f"{row['observed']:.1%}  {row['count']}"
            )
    if save:
        rows = sum(
            save_evaluation(session, model, predictions[name], split)
            for name, model in models.items()
        )
        rows += save_comparisons(session, models, predictions, split)
        print(f"\nSaved: {rows} new evaluation results. Earlier ones are never changed")


def print_table(predictions: dict[str, pd.DataFrame], market: str = "1x2") -> None:
    print("  model                  log loss  brier   calib.  accuracy  f1")
    for name, rows in predictions.items():
        if rows.empty:
            continue
        metrics = evaluate(rows)[market]
        print(
            f"  {name:<22} {metrics['log_loss']:.4f}    {metrics['brier_score']:.4f}  "
            f"{metrics['calibration_error']:.4f}  {metrics['accuracy']:.1%}     "
            f"{np.mean(metrics['f1']):.3f}"
        )


def print_difference(name: str, other: str, difference: np.ndarray) -> None:
    mean, low, high = mean_interval(difference)
    verdict = "clear" if low > 0 or high < 0 else "not clear"
    print(f"  {name} - {other}: {mean:+.4f} [{low:+.4f}, {high:+.4f}] {verdict}")


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.evaluation", description="Historical evaluation of the models"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    tune = commands.add_parser("tune", help="search for better settings, without the holdout")
    tune.add_argument("model", choices=["poisson", "dixon-coles", "elo"])
    commands.add_parser("promoted", help="compare strategies for promoted teams")
    compare = commands.add_parser("compare", help="evaluate the frozen models")
    compare.add_argument("split", type=DatasetSplit, choices=list(DatasetSplit))
    compare.add_argument("--save", action="store_true", help="add the metrics not saved yet")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    try:
        with Session(get_engine()) as session, session.begin():
            if arguments.command == "tune":
                print_tuning(session, arguments.model)
            elif arguments.command == "promoted":
                print_promoted(session)
            else:
                print_comparison(session, arguments.split, arguments.save)
        return 0
    finally:
        get_engine().dispose()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
