from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from chayan_semantic.api.auth import create_authorizer
from chayan_semantic.config import ConfigurationError, Settings


def request(authorization: str | None) -> SimpleNamespace:
    return SimpleNamespace(headers={} if authorization is None else {"authorization": authorization})


@pytest.mark.parametrize("header", ["Bearer first", "Bearer second", "bearer first"])
def test_every_configured_key_is_accepted(header: str, settings: Settings) -> None:
    create_authorizer(settings)(request(header))


@pytest.mark.parametrize(
    "header",
    [
        *(None, "", "first", "Bearer", "Bearer ", "Bearer firs", "Bearer firstt", "Bearer FIRST"),
        *("Basic first", "Bearer first, second", "Bearer  first", "Bearer क"),
    ],
)
def test_anything_else_is_refused(header: str | None, settings: Settings) -> None:
    with pytest.raises(HTTPException) as refusal:
        create_authorizer(settings)(request(header))
    assert refusal.value.status_code == 401
    assert refusal.value.headers == {"WWW-Authenticate": "Bearer"}
    assert "first" not in refusal.value.detail


def test_anonymous_access_needs_an_explicit_setting() -> None:
    create_authorizer(Settings(_env_file=None, api_keys="", allow_anonymous=True))(request(None))
    with pytest.raises(ConfigurationError):
        create_authorizer(Settings(_env_file=None, api_keys=" , ", allow_anonymous=False))
