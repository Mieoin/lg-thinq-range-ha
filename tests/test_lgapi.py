"""The vendored LG client behind the wrapper, against stand-in LG servers."""

from __future__ import annotations

from collections.abc import Generator
import logging
from unittest.mock import MagicMock, patch

from aiohttp import ContentTypeError, RequestInfo
from multidict import CIMultiDict, CIMultiDictProxy
import pytest
from yarl import URL

from custom_components.thinq_range.api import (
    RangeApi,
    RangeApiError,
    RangeAuthError,
    RangeBlockedError,
    RangeRefusedError,
    async_login,
)

from .conftest import DEVICE_ID
from .fake_lg import EMAIL, PASSWORD_HASH, SESSION_ID, FakeLG, Response

REFUSED = {"resultCode": "9006", "result": "Please consider using the official API."}
BLOCKED = {
    "resultCode": "9012",
    "result": "Your account has been temporarily blocked for 24 hours because repeated requests suggest "
    "automated script usage.",
}


@pytest.fixture
def lg() -> Generator[FakeLG]:
    servers = FakeLG()
    with patch("custom_components.thinq_range.lgapi.core_async.lg_client_session", return_value=servers):
        yield servers


def _api(on_client_id: MagicMock | None = None) -> RangeApi:
    return RangeApi("refresh-1", "client-1", "CA", "en-CA", on_client_id or MagicMock())


async def test_login_and_read(lg: FakeLG, caplog: pytest.LogCaptureFixture) -> None:
    """A whole login and read; debug logs (people attach them to issues) don't hold the login."""
    caplog.set_level(logging.DEBUG)
    login = await async_login(EMAIL, "pw", "CA", "en-CA")
    assert login.refresh_token == "refresh-lg"
    assert [(r.device_id, r.name, r.model) for r in login.ranges] == [(DEVICE_ID, "Oven", "WLSI_633_")]
    assert "thinq2_get after" in caplog.text  # the client's debug logging is on
    for secret in (PASSWORD_HASH, SESSION_ID, "refresh-lg", "access-1"):
        assert secret not in caplog.text

    assert (await _api().async_get_state(DEVICE_ID)).locked is True


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_token_server_trouble_is_not_a_rejected_login(lg: FakeLG, status: int) -> None:
    lg.answers["/oauth2/token"] = Response("<html>", status)
    with pytest.raises(RangeApiError, match=str(status)) as err:
        await _api().async_get_state(DEVICE_ID)
    assert type(err.value) is RangeApiError


async def test_rejected_token(lg: FakeLG) -> None:
    lg.answers["/oauth2/token"] = Response(
        {"error": {"code": "LG.OAUTH.EC.4001", "message": "not exist refresh token"}}, 406
    )
    with pytest.raises(RangeAuthError):
        await _api().async_get_state(DEVICE_ID)


async def test_no_user_number_is_not_a_rejected_login(lg: FakeLG) -> None:
    """LG had just accepted the token."""
    lg.answers["/users/profile"] = Response({"status": 0})
    with pytest.raises(RangeApiError) as err:
        await _api().async_get_state(DEVICE_ID)
    assert type(err.value) is RangeApiError


async def test_rejected_password(lg: FakeLG) -> None:
    lg.answers[f"/account/session/{EMAIL}"] = Response({"error": {"code": "MS.001.03", "message": "wrong password"}})
    with pytest.raises(RangeAuthError, match=r"MS\.001\.03"):
        await async_login(EMAIL, "pw", "CA", "en-CA")


async def test_broken_login_page_is_not_a_rejected_password(lg: FakeLG) -> None:
    """LG changes its login now and then. The error names the cause, not the URL with the email in it."""
    url = URL(f"https://terms.example/emp/v2.0/account/session/{EMAIL}")
    headers = CIMultiDictProxy(CIMultiDict())
    lg.answers[f"/account/session/{EMAIL}"] = Response(
        ContentTypeError(RequestInfo(url, "POST", headers, url), (), status=404, message="unexpected mimetype")
    )
    with pytest.raises(RangeApiError, match=r"404.*unexpected mimetype") as err:
        await async_login(EMAIL, "pw", "CA", "en-CA")
    assert type(err.value) is RangeApiError
    assert "cook" not in str(err.value)


@pytest.mark.parametrize(("answer", "expected"), [(REFUSED, RangeRefusedError), (BLOCKED, RangeBlockedError)])
async def test_refused_device_list(lg: FakeLG, answer: dict[str, str], expected: type[Exception]) -> None:
    lg.answers["/application/dashboard"] = Response(answer)
    with pytest.raises(expected) as err:
        await async_login(EMAIL, "pw", "CA", "en-CA")
    assert type(err.value) is expected


async def test_next_connect_uses_the_new_client_id(lg: FakeLG) -> None:
    """After a refusal LG's client makes a new client ID. The next try must not send the refused one again."""

    def sent() -> str:
        return next(h["x-client-id"] for path, h in reversed(lg.requests) if path.endswith("/application/dashboard"))

    on_client_id = MagicMock()
    api = _api(on_client_id)
    lg.answers["/application/dashboard"] = Response(REFUSED)
    with pytest.raises(RangeRefusedError):
        await api.async_get_state(DEVICE_ID)
    assert sent() == "client-1"
    on_client_id.assert_called_once()
    new_id = on_client_id.call_args.args[0]

    del lg.answers["/application/dashboard"]
    await api.async_get_state(DEVICE_ID)
    assert sent() == new_id != "client-1"
