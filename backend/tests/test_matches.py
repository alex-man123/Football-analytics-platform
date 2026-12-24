from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.features.matches import (
    RESULT_DELAY,
    known_matches,
    load_fixtures,
    load_results,
    make_matches,
)
from app.models import DataSource, League, Match, MatchStatus, Season, Team, ValidationStatus

KICKOFF = datetime(2024, 1, 10, 20, 0, tzinfo=UTC)


def row(match_id: int = 1, **changes: object) -> dict[str, object]:
    return {
        "match_id": match_id,
        "season": 2023,
        "kickoff_at": KICKOFF,
        "home_team_id": 1,
        "away_team_id": 2,
        "home_goals": 0,
        "away_goals": 0,
    } | changes


def test_result_is_known_only_after_the_match() -> None:
    matches = make_matches([row()])

    assert len(known_matches(matches, KICKOFF)) == 0
    assert len(known_matches(matches, KICKOFF + timedelta(hours=1))) == 0
    assert len(known_matches(matches, KICKOFF + RESULT_DELAY)) == 1


def test_match_without_time_is_known_only_the_next_day() -> None:
    midnight = datetime(2024, 1, 10, tzinfo=UTC)
    matches = make_matches([row(kickoff_at=midnight, kickoff_confirmed=False)])

    assert len(known_matches(matches, midnight + timedelta(hours=23))) == 0
    assert len(known_matches(matches, midnight + timedelta(days=1, hours=3))) == 1


def test_goalless_draw_is_a_known_result_but_a_missing_score_is_not() -> None:
    matches = make_matches([row(1), row(2, home_goals=None, away_goals=None)])

    known = known_matches(matches, KICKOFF + timedelta(days=30))

    assert known["match_id"].tolist() == [1]
    assert known[["home_goals", "away_goals"]].to_numpy().tolist() == [[0, 0]]


def test_matches_are_put_in_chronological_order() -> None:
    matches = make_matches([row(1, kickoff_at=KICKOFF + timedelta(days=1)), row(2)])

    assert matches["match_id"].tolist() == [2, 1]


def test_cutoff_needs_a_time_zone() -> None:
    with pytest.raises(ValueError, match="time zone"):
        known_matches(make_matches([row()]), datetime(2024, 1, 1))


def test_only_verified_results_are_loaded(session: Session) -> None:
    source = DataSource(code="test-source", name="Test")
    leagues = [League(code=code, name=code, country="Testland") for code in ("one", "two")]
    teams = [Team(name=f"Team {number}", country="Testland") for number in range(4)]
    session.add_all([source, *leagues, *teams])
    session.flush()
    seasons = [
        Season(
            league_id=league.id,
            label="2023/24",
            start_date=date(2023, 8, 1),
            end_date=date(2024, 5, 31),
        )
        for league in leagues
    ]
    session.add_all(seasons)
    session.flush()

    def add(season: Season, home: int, away: int, validation: ValidationStatus | None) -> Match:
        played = validation is not None
        match = Match(
            season_id=season.id,
            home_team_id=teams[home].id,
            away_team_id=teams[away].id,
            kickoff_at=KICKOFF,
            status=MatchStatus.FINISHED if played else MatchStatus.SCHEDULED,
            home_goals=0 if played else None,
            away_goals=0 if played else None,
            validation_status=validation or ValidationStatus.PENDING,
            data_source_id=source.id,
        )
        session.add(match)
        return match

    verified = add(seasons[0], 0, 1, ValidationStatus.VERIFIED)
    add(seasons[0], 1, 0, ValidationStatus.CONFLICT)
    add(seasons[0], 0, 2, ValidationStatus.PENDING)
    add(seasons[1], 2, 3, ValidationStatus.VERIFIED)
    fixture = add(seasons[0], 2, 1, None)
    session.flush()

    results = load_results(session, "one")
    fixtures = load_fixtures(session, "one", after=KICKOFF - timedelta(days=1))

    assert results["match_id"].tolist() == [verified.id]
    assert results["season"].tolist() == [2023]
    assert (results["home_goals"][0], results["away_goals"][0]) == (0, 0)
    assert fixtures["match_id"].tolist() == [fixture.id]
    assert fixtures["home_goals"].isna().all()
    assert load_fixtures(session, "one", after=KICKOFF).empty
