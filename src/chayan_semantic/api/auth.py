import hmac
from collections.abc import Callable

from fastapi import HTTPException, Request

from chayan_semantic.config import ConfigurationError, Settings


def create_authorizer(settings: Settings) -> Callable[[Request], None]:
    keys = [key.encode() for key in settings.accepted_keys()]
    if not keys and not settings.allow_anonymous:
        raise ConfigurationError("Set API_KEYS, or ALLOW_ANONYMOUS=true on your own machine")

    def authorize(request: Request) -> None:
        if settings.allow_anonymous:
            return
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not any(hmac.compare_digest(token.encode(), key) for key in keys):
            raise HTTPException(401, "Missing or wrong API key", headers={"WWW-Authenticate": "Bearer"})

    return authorize
