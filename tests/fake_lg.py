"""LG's servers as the vendored client sees them: canned answers with made-up values."""

from __future__ import annotations

import json
from typing import Any, Self
from urllib.parse import unquote, urlparse

from .conftest import DEVICE_ID, snapshot

EMAIL = "cook@example.com"
PASSWORD_HASH = "encrypted-password"
SESSION_ID = "login-session-id"


class Response:
    """Just enough of aiohttp's ClientResponse, as a context manager."""

    def __init__(self, body: Any, status: int = 200) -> None:
        self.body = body
        self.status = status

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def json(self) -> Any:
        if isinstance(self.body, Exception):
            raise self.body
        return self.body

    async def text(self, errors: str = "strict") -> str:
        return self.body if isinstance(self.body, str) else json.dumps(self.body)


class FakeLG:
    """Stands in for the client's aiohttp session; ``answers`` overrides one by the end of its path."""

    def __init__(self) -> None:
        self.answers: dict[str, Response] = {}
        self.requests: list[tuple[str, dict[str, Any]]] = []

    def _answer(self, url: str, headers: dict[str, Any] | None = None, **kwargs: Any) -> Response:
        path = unquote(urlparse(url).path)
        self.requests.append((path, headers or {}))
        answers = {
            "/gateway-uri": Response(
                {
                    "resultCode": "0000",
                    "result": {
                        "empUri": "https://emp.example",
                        "empTermsUri": "https://terms.example",
                        "empSpxUri": "https://login.example/spx",
                        "thinq1Uri": "https://one.example/api",
                        "thinq2Uri": "https://two.example/v1",
                        "uris": {"empOauthBaseUri": "https://oauth.example"},
                    },
                }
            ),
            "/spx/preLogin": Response({"signature": "sig", "tStamp": "1", "encrypted_pw": PASSWORD_HASH}),
            f"/account/session/{EMAIL}": Response(
                {"account": {"userIDType": "LGE", "country": "CA", "userID": EMAIL, "loginSessionID": SESSION_ID}}
            ),
            "/spx/signature": Response("c2lnbmF0dXJl"),
            "/token/empsession": Response(
                {"status": 1, "refresh_token": "refresh-lg", "access_token": "access-1", "expires_in": "3600"}
            ),
            "/users/profile": Response({"status": 1, "account": {"userNo": "CA0001"}}),
            "/oauth2/token": Response({"access_token": "access-2", "expires_in": "3600"}),
            "/application/dashboard": Response(
                {
                    "resultCode": "0000",
                    "result": {
                        "item": [
                            {
                                "deviceId": DEVICE_ID,
                                "alias": "Oven",
                                "modelName": "WLSI_633_",
                                "deviceType": 301,
                                "snapshot": snapshot(),
                            }
                        ]
                    },
                }
            ),
            **self.answers,
        }
        return next(answer for end, answer in answers.items() if path.endswith(end))

    def get(self, url: str, **kwargs: Any) -> Response:
        return self._answer(url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> Response:
        return self._answer(url, **kwargs)

    async def close(self) -> None:
        return None
