"""Command line for predictions. Run from backend: python -m app.predictions --help"""

import argparse
import sys
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.catalog import LEAGUES
from app.db.engine import get_engine
from app.features.matches import load_results
from app.features.season_table import find_table_problems, season_table
from app.models import Match, Team
from app.predictions.base import InsufficientDataError, MatchPrediction
from app.predictions.service import create_models, predict_upcoming, save_predictions

LEAGUE_CODES = [league.code for league in LEAGUES]


def team_names(session: Session) -> dict[int, str]:
    return {team_id: name for team_id, name in session.execute(select(Team.id, Team.name))}


def print_upcoming(session: Session, league_code: str, limit: int, save: bool) -> None:
    now = datetime.now(UTC)
    names = team_names(session)
    for model in create_models():
        predictions = predict_upcoming(session, model, league_code, now, limit)
        print(f"\n{model.name} {model.version}")
        for prediction in predictions:
            match = session.get_one(Match, prediction.match_id)
            title = f"{names[match.home_team_id]} - {names[match.away_team_id]}"
            time = f"{match.kickoff_at:%H:%M} UTC" if match.kickoff_confirmed else "time open"
            print(f"{match.kickoff_at:%Y-%m-%d} {time}  {title:<44}{describe(prediction)}")
        for warning in sorted({text for item in predictions for text in item.warnings}):
            print(f"  Warning: {warning}")
        if save:
            print(f"  Saved: {save_predictions(session, model, predictions, now)}")


def generate(session: Session, league_codes: list[str], now: datetime) -> None:
    """Predict all upcoming matches with every model, and save what is based on new data."""
    models = create_models()
    # First calculate everything, so that a problem is found before anything is saved.
    predictions = {
        (model.name, league_code): predict_upcoming(session, model, league_code, now)
        for model in models
        for league_code in league_codes
    }
    for model in models:
        for league_code in league_codes:
            found = predictions[model.name, league_code]
            saved = save_predictions(session, model, found, now)
            print(
                f"{model.name} {model.version}, {league_code}: {len(found)} upcoming matches, "
                f"{saved} predictions saved, {len(found) - saved} already saved with the same data"
            )
    reduced = sum(item.confidence == "reduced" for items in predictions.values() for item in items)
    total = sum(map(len, predictions.values()))
    print(f"Predictions with low confidence: {reduced} of {total}")


def describe(prediction: MatchPrediction) -> str:
    outcome = prediction.outcome
    text = f"1 {outcome.home:.1%}  X {outcome.draw:.1%}  2 {outcome.away:.1%}"
    if prediction.markets is not None:
        score = prediction.markets.exact_scores[0]
        over = next(item.over for item in prediction.markets.over_under if item.line == 2.5)
        text += (
            f"  goals {prediction.home_expected_goals:.2f}-{prediction.away_expected_goals:.2f}"
            f"  over 2.5 {over:.1%}"
            f"  both score {prediction.markets.both_teams_to_score.yes:.1%}"
            f"  top score {score.home}-{score.away} ({score.probability:.1%})"
        )
    return text + ("  (low confidence)" if prediction.confidence == "reduced" else "")


def print_table(session: Session, league_code: str, season: int) -> None:
    names = team_names(session)
    table = season_table(load_results(session, league_code), season, datetime.now(UTC))
    table.insert(0, "team", [names[team_id] for team_id in table.index])
    print(table.to_string(index=False))


def check_seasons(session: Session) -> bool:
    """Check the statistics of every season. Return False if a check failed."""
    success = True
    for league_code in LEAGUE_CODES:
        results = load_results(session, league_code)
        for season, matches in results.groupby("season"):
            table = season_table(results, season, datetime.now(UTC))
            complete = len(matches) == len(table) * (len(table) - 1)
            problems = find_table_problems(table, complete)
            success = success and not problems
            state = "complete" if complete else "in progress"
            print(
                f"{league_code} {season}: {len(matches)} results, {state}, "
                f"{table['goals_for'].sum()} goals: {'; '.join(problems) or 'OK'}"
            )
    return success


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.predictions", description="Football statistics and predictions"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    upcoming = commands.add_parser("upcoming", help="predict the next matches of a league")
    upcoming.add_argument("league", choices=LEAGUE_CODES)
    upcoming.add_argument("--limit", type=int, default=10, help="number of matches (default: 10)")
    upcoming.add_argument("--save", action="store_true", help="save them in the database")
    commands.add_parser(
        "generate", help="predict and save all upcoming matches; run it after every import"
    )
    table = commands.add_parser("table", help="show the league table of a season")
    table.add_argument("league", choices=LEAGUE_CODES)
    table.add_argument("season", type=int, help="start year, for example 2023 for 2023/24")
    commands.add_parser("check", help="check the statistics of all seasons")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    try:
        return run_command(arguments)
    finally:
        get_engine().dispose()


def run_command(arguments: argparse.Namespace) -> int:
    with Session(get_engine()) as session, session.begin():
        if arguments.command == "check":
            return 0 if check_seasons(session) else 1
        if arguments.command == "table":
            print_table(session, arguments.league, arguments.season)
            return 0
        try:
            if arguments.command == "generate":
                generate(session, LEAGUE_CODES, datetime.now(UTC))
            else:
                print_upcoming(session, arguments.league, arguments.limit, arguments.save)
        except InsufficientDataError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    # Windows consoles may use an encoding that cannot print names such as "Alavés".
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
