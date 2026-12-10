"""The read-only LG client wrapper."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import ANY, AsyncMock, MagicMock, patch

import pytest

from custom_components.thinq_range.api import (
    RangeApi,
    RangeApiError,
    RangeAuthError,
    RangeBlockedError,
    RangeRefusedError,
    async_login,
    parse_snapshot,
)
from custom_components.thinq_range.lgapi import core_exceptions as lgexc

from .conftest import DEVICE_ID, TIMESTAMP_MS, FakeClient, FakeDevice, snapshot

CLIENT = "custom_components.thinq_range.api.ClientAsync"


def test_parse_locked_idle() -> None:
    s = parse_snapshot(snapshot())
    assert s.online is True
    assert s.locked is True
    assert s.remote_lock_allowed is True
    assert s.burners == dict.fromkeys(("left_front", "left_rear", "center", "right_front", "right_rear"), "locked")
    assert s.cooktop_in_use is False
    assert s.oven == "idle"
    assert s.updated == datetime.fromtimestamp(TIMESTAMP_MS / 1000, UTC)


def test_parse_unlocked_cooking() -> None:
    s = parse_snapshot(
        snapshot(
            commonControlLock="DISABLE",
            controlLockEnable="DISABLE",
            cooktop1CooktopState="COOKING_IN_PROGRESS",
            cooktop3CooktopState="PAUSED",
            cooktop4CooktopState="INIT",
            upperState="PREHEATING",
        )
    )
    assert s.locked is False
    assert s.remote_lock_allowed is False
    assert s.burners["left_front"] == "on"
    assert s.burners["center"] == "paused"
    assert s.burners["right_front"] == "off"
    assert s.cooktop_in_use is True
    assert s.oven == "preheating"


def test_parse_paused_counts_as_in_use() -> None:
    assert parse_snapshot(snapshot(cooktop5CooktopState="PAUSED")).cooktop_in_use is True


def test_parse_unknown_values(caplog: pytest.LogCaptureFixture) -> None:
    s = parse_snapshot(snapshot(commonControlLock="WHAT", cooktop2CooktopState="SIZZLE", upperState="BROIL"))
    assert s.locked is None
    assert s.burners["left_rear"] is None
    assert s.oven is None
    assert "Unknown burner state from LG: SIZZLE" in caplog.text
    assert "Unknown oven state from LG: BROIL" in caplog.text


def test_unknown_state_is_logged_once(caplog: pytest.LogCaptureFixture) -> None:
    for _ in range(3):
        parse_snapshot(snapshot(cooktop1CooktopState="SIMMER", cooktop2CooktopState="SIMMER"))
    assert caplog.text.count("SIMMER") == 1


def test_parse_missing_values() -> None:
    snap = snapshot()
    del snap["ovenState"]["upperState"]
    del snap["timestamp"]
    s = parse_snapshot(snap)
    assert s.oven is None
    assert s.updated is None
    assert s.online is True


@pytest.mark.parametrize("snap", [None, {}, {"online": True}, {"online": True, "ovenState": {}}])
def test_parse_no_status(snap: dict | None) -> None:
    s = parse_snapshot(snap)
    assert s.online is False
    assert s.locked is None


def test_parse_offline() -> None:
    snap = snapshot()
    snap["online"] = False
    assert parse_snapshot(snap).online is False


async def test_login_lists_ranges() -> None:
    client = FakeClient([FakeDevice(DEVICE_ID), FakeDevice("fridge-1", "Fridge", "F1", "REFRIGERATOR")])
    with patch(f"{CLIENT}.from_user_login", AsyncMock(return_value=client)) as login:
        result = await async_login("cook@example.com", "pw", "CA", "en-CA")
    login.assert_awaited_once_with("cook@example.com", "pw", country="CA", language="en-CA")
    assert result.refresh_token == "refresh-2"
    assert result.client_id == "client-2"
    assert [(r.device_id, r.name, r.model) for r in result.ranges] == [(DEVICE_ID, "Oven", "WLSI_633_")]
    client.close.assert_awaited_once()


async def test_login_no_devices() -> None:
    client = FakeClient([])
    client.devices = None
    with patch(f"{CLIENT}.from_user_login", AsyncMock(return_value=client)):
        assert (await async_login("u", "p", "CA", "en-CA")).ranges == []


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (lgexc.AuthenticationError("User login failed"), RangeAuthError),
        (lgexc.InvalidCredentialError("bad"), RangeAuthError),
        (lgexc.TokenError(), RangeAuthError),
        (lgexc.UseOfficialAPIError("Please consider using the official API"), RangeRefusedError),
        (lgexc.UseOfficialAPIError("Your account has been temporarily blocked for 24 hours"), RangeBlockedError),
        (lgexc.FailedRequestError("boom"), RangeApiError),
        (TimeoutError(), RangeApiError),
    ],
)
async def test_login_errors(raised: Exception, expected: type[Exception]) -> None:
    with (
        patch(f"{CLIENT}.from_user_login", AsyncMock(side_effect=raised)),
        pytest.raises(expected) as err,
    ):
        await async_login("u", "p", "CA", "en-CA")
    assert type(err.value) is expected


def _api(on_client_id: MagicMock | None = None) -> RangeApi:
    return RangeApi("refresh-1", "client-1", "CA", "en-CA", on_client_id or MagicMock())


async def test_api_reads_with_a_fresh_token_each_time() -> None:
    client = FakeClient()
    on_client_id = MagicMock()
    api = _api(on_client_id)
    assert api.refresh_token == "refresh-1"
    with patch(f"{CLIENT}.from_token", AsyncMock(return_value=client)) as from_token:
        s = await api.async_get_state(DEVICE_ID)  # login: token + device list
        client.refresh.assert_not_awaited()
        client.refresh_devices.assert_not_awaited()
        await api.async_get_state(DEVICE_ID)  # later reads: new token, then the device list
    from_token.assert_awaited_once_with(
        "refresh-1", country="CA", language="en-CA", client_id="client-1", update_clientid_callback=ANY
    )
    from_token.await_args.kwargs["update_clientid_callback"]("client-3")
    on_client_id.assert_called_once_with("client-3")
    assert s.locked is True
    client.refresh.assert_awaited_once()
    client.refresh_devices.assert_awaited_once()
    client.refresh_auth.assert_not_awaited()
    assert api.refresh_token == "refresh-2"
    await api.async_close()
    client.close.assert_awaited_once()
    assert api.refresh_token == "refresh-1"
    await api.async_close()  # closing twice is harmless


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (lgexc.UseOfficialAPIError("Please consider using the official API"), RangeRefusedError),
        (lgexc.TokenError(), RangeAuthError),
        (OSError("network"), RangeApiError),
    ],
)
async def test_api_read_errors(raised: Exception, expected: type[Exception]) -> None:
    client = FakeClient()
    client.refresh_devices.side_effect = raised
    api = _api()
    with patch(f"{CLIENT}.from_token", AsyncMock(return_value=client)):
        await api.async_connect()
        with pytest.raises(expected):
            await api.async_get_state(DEVICE_ID)


async def test_api_token_refresh_fails() -> None:
    client = FakeClient()
    client.refresh.side_effect = lgexc.TokenError()
    api = _api()
    with patch(f"{CLIENT}.from_token", AsyncMock(return_value=client)):
        await api.async_connect()
        with pytest.raises(RangeAuthError):
            await api.async_get_state(DEVICE_ID)
    client.refresh_devices.assert_not_awaited()


async def test_api_connect_error() -> None:
    with (
        patch(f"{CLIENT}.from_token", AsyncMock(side_effect=lgexc.TokenError())),
        pytest.raises(RangeAuthError),
    ):
        await _api().async_connect()


async def test_api_range_gone() -> None:
    with (
        patch(f"{CLIENT}.from_token", AsyncMock(return_value=FakeClient([]))),
        pytest.raises(RangeApiError, match="no longer on the LG account"),
    ):
        await _api().async_get_state(DEVICE_ID)
