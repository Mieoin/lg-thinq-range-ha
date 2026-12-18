"""Config flow: login, range choice, reauth."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.selector import TextSelector, TextSelectorType

from custom_components.thinq_range.api import (
    Login,
    RangeApiError,
    RangeAuthError,
    RangeBlockedError,
    RangeInfo,
    RangeRefusedError,
)
from custom_components.thinq_range.const import DOMAIN

from .conftest import DEVICE_ID

RANGE = RangeInfo(DEVICE_ID, "Oven", "WLSI_633_")
OTHER = RangeInfo("range-0002", "Cabin", "LREL6325")
USER = {"username": "cook@example.com", "password": "pw", "country": "ca ", "language": "en-CA"}


@pytest.fixture
def login() -> Generator[AsyncMock]:
    with patch(
        "custom_components.thinq_range.config_flow.async_login",
        AsyncMock(return_value=Login("refresh-1", "client-1", [RANGE])),
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def no_setup() -> Generator[MagicMock]:
    with patch("custom_components.thinq_range.async_setup_entry", AsyncMock(return_value=True)) as mock:
        yield mock


async def _start(hass: HomeAssistant) -> dict:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


def _assert_password_hidden(result: Any) -> None:
    """The form's password field is a password box (hidden while typed), not a plain text field."""
    fields = {str(k): v for k, v in result["data_schema"].schema.items()}
    assert isinstance(fields["password"], TextSelector)
    assert fields["password"].config["type"] == TextSelectorType.PASSWORD


async def test_one_range(hass: HomeAssistant, login: AsyncMock) -> None:
    hass.config.country = "CA"
    hass.config.language = "en"
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    defaults = {str(k): k.default() for k in result["data_schema"].schema if callable(getattr(k, "default", None))}
    assert defaults == {"country": "CA", "language": "en-CA"}
    _assert_password_hidden(result)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    login.assert_awaited_once_with("cook@example.com", "pw", "CA", "en-CA")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Range (Oven)"
    assert result["result"].unique_id == DEVICE_ID
    assert result["data"] == {
        "username": "cook@example.com",
        "country": "CA",
        "language": "en-CA",
        "device_id": DEVICE_ID,
        "model": "WLSI_633_",
        "refresh_token": "refresh-1",
        "client_id": "client-1",
    }
    assert "password" not in result["data"]


async def test_defaults_without_country(hass: HomeAssistant, login: AsyncMock) -> None:
    hass.config.country = None
    hass.config.language = "fr-CA"
    result = await _start(hass)
    defaults = {str(k): k.default() for k in result["data_schema"].schema if callable(getattr(k, "default", None))}
    assert defaults == {"country": "US", "language": "fr-US"}


async def test_several_ranges(hass: HomeAssistant, login: AsyncMock) -> None:
    login.return_value = Login("refresh-1", "client-1", [OTHER, RANGE])
    result = await hass.config_entries.flow.async_configure((await _start(hass))["flow_id"], USER)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "range"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"range": DEVICE_ID})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["device_id"] == DEVICE_ID


async def test_no_range(hass: HomeAssistant, login: AsyncMock) -> None:
    login.return_value = Login("refresh-1", "client-1", [])
    result = await hass.config_entries.flow.async_configure((await _start(hass))["flow_id"], USER)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_range"


@pytest.mark.parametrize(
    ("raised", "error"),
    [
        (RangeAuthError("bad"), "invalid_auth"),
        (RangeBlockedError("blocked"), "blocked"),
        (RangeRefusedError("use the official API"), "refused"),
        (RangeApiError("down"), "cannot_connect"),
    ],
)
async def test_login_errors(
    hass: HomeAssistant, login: AsyncMock, caplog: pytest.LogCaptureFixture, raised: Exception, error: str
) -> None:
    login.side_effect = raised
    result = await hass.config_entries.flow.async_configure((await _start(hass))["flow_id"], USER)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    assert ("LG rejected the login: bad" in caplog.text) is (error == "invalid_auth")
    assert ("LG login failed: down" in caplog.text) is (error == "cannot_connect")
    login.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_already_configured(hass: HomeAssistant, login: AsyncMock, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_configure((await _start(hass))["flow_id"], USER)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(hass: HomeAssistant, login: AsyncMock, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    _assert_password_hidden(result)

    login.side_effect = RangeAuthError("bad")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "cook@example.com", "password": "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    login.side_effect = None
    login.return_value = Login("refresh-new", "client-new", [RANGE])
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "cook@example.com", "password": "pw"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    login.assert_awaited_with("cook@example.com", "pw", "CA", "en-CA")
    assert config_entry.data["refresh_token"] == "refresh-new"
    assert config_entry.data["client_id"] == "client-new"


async def test_reauth_wrong_account(hass: HomeAssistant, login: AsyncMock, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    login.return_value = Login("refresh-new", "client-new", [OTHER])
    result = await config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "someone@example.com", "password": "pw"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    assert config_entry.data["refresh_token"] == "refresh-1"
