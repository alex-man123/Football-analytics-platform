import pytest
from pydantic import ValidationError

from app.core.config import Settings

PASSWORD = "p@ss/w:rd%"


def make_settings() -> Settings:
    return Settings(
        _env_file=None,
        postgres_host="db.example",
        postgres_port=5433,
        postgres_db="football",
        postgres_user="user",
        postgres_password=PASSWORD,
    )


def test_database_url_keeps_special_characters_in_password() -> None:
    url = make_settings().database_url

    assert url.password == PASSWORD
    assert (url.host, url.port, url.database) == ("db.example", 5433, "football")


def test_password_is_hidden_when_printed() -> None:
    settings = make_settings()

    assert PASSWORD not in repr(settings)
    assert PASSWORD not in str(settings.database_url)


def test_empty_api_key_counts_as_missing() -> None:
    settings = Settings(
        _env_file=None,
        postgres_db="football",
        postgres_user="user",
        postgres_password=PASSWORD,
        football_data_api_key="",
    )

    assert settings.football_data_api_key is None


@pytest.mark.parametrize("key", [" ", "   ", "\t", " \n "])
def test_blank_api_key_counts_as_missing(key: str) -> None:
    settings = Settings(
        _env_file=None,
        postgres_db="football",
        postgres_user="user",
        postgres_password=PASSWORD,
        football_data_api_key=key,
    )

    assert settings.football_data_api_key is None


def test_settings_error_does_not_show_other_values(monkeypatch: pytest.MonkeyPatch) -> None:
    """The name of the missing setting is enough. The error may end up in a log."""
    monkeypatch.delenv("POSTGRES_DB", raising=False)
    with pytest.raises(ValidationError) as error:
        Settings(
            _env_file=None,
            postgres_user="user",
            postgres_password=PASSWORD,
            football_data_api_key="invented-key",
        )

    assert "postgres_db" in str(error.value)
    assert PASSWORD not in str(error.value)
    assert "invented-key" not in str(error.value)
