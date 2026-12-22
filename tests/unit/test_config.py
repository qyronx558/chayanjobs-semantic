import pytest

from chayan_semantic.config import Settings, get_settings


@pytest.mark.parametrize(
    ("value", "keys"), [("", []), (" , ,", []), ("one", ["one"]), (" one , two ,", ["one", "two"])]
)
def test_keys_are_separated_by_commas(value: str, keys: list[str]) -> None:
    assert Settings(_env_file=None, api_keys=value).accepted_keys() == keys


def test_access_is_closed_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ALLOW_ANONYMOUS", raising=False)
    assert Settings(_env_file=None).allow_anonymous is False


def test_secrets_are_not_printed() -> None:
    settings = Settings(
        _env_file=None,
        api_keys="hidden1",
        index_github_token="hidden2",
        source_database_url="postgresql://u:hidden3@host/db",
    )
    assert "hidden" not in repr(settings)


def test_the_environment_is_read_once(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MAX_FEED_JOBS", "5")
    get_settings.cache_clear()
    try:
        assert get_settings().max_feed_jobs == 5
        assert get_settings() is get_settings()
    finally:
        get_settings.cache_clear()
