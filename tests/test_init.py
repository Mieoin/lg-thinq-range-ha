"""Setup, entities, polling and back-off."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir

from custom_components.thinq_range.api import RangeApiError, RangeAuthError, RangeBlockedError, RangeRefusedError
from custom_components.thinq_range.const import CONF_CLIENT_ID, CONF_REFRESH_TOKEN, DOMAIN, ISSUE_BLOCKED
from custom_components.thinq_range.diagnostics import async_get_config_entry_diagnostics

from .conftest import DEVICE_ID, state


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_entities_locked_idle(hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock) -> None:
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED

    lock = hass.states.get("binary_sensor.range_control_lock")
    assert lock.state == STATE_OFF  # device_class lock: off = locked
    assert lock.attributes["device_class"] == "lock"
    assert hass.states.get("binary_sensor.range_cooktop").state == STATE_OFF
    assert hass.states.get("binary_sensor.range_remote_lock_allowed").state == STATE_ON
    for burner in ("left_front", "left_rear", "center", "right_front", "right_rear"):
        assert hass.states.get(f"sensor.range_{burner}_burner").state == "locked"
    assert hass.states.get("sensor.range_oven").state == "idle"
    assert hass.states.get("sensor.range_last_status_change").state == "2026-01-01T00:00:00+00:00"

    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, DEVICE_ID), config_entry.entry_id)
    assert (device.name, device.manufacturer, device.model) == ("Range", "LG", "WLSI_633_")
    reg = er.async_get(hass).async_get("binary_sensor.range_remote_lock_allowed")
    assert reg.entity_category == "diagnostic"
    assert reg.unique_id == f"{DEVICE_ID}_remote_lock_allowed"
    assert config_entry.runtime_data.update_interval == timedelta(minutes=15)

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    mock_api.async_close.assert_awaited_once()


async def test_unlocked_cooking_polls_faster(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock
) -> None:
    await _setup(hass, config_entry)
    mock_api.async_get_state.return_value = state(
        commonControlLock="DISABLE", cooktop4CooktopState="COOKING_IN_PROGRESS", upperState="COOKING_IN_PROGRESS"
    )
    await _refresh(hass, config_entry)
    assert hass.states.get("binary_sensor.range_control_lock").state == STATE_ON
    assert hass.states.get("binary_sensor.range_cooktop").state == STATE_ON
    assert hass.states.get("sensor.range_right_front_burner").state == "on"
    assert hass.states.get("sensor.range_oven").state == "cooking"
    assert config_entry.runtime_data.update_interval == timedelta(minutes=5)


async def test_unknown_lock_state(hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock) -> None:
    mock_api.async_get_state.return_value = state(commonControlLock="WHAT")
    await _setup(hass, config_entry)
    assert hass.states.get("binary_sensor.range_control_lock").state == "unknown"
    assert config_entry.runtime_data.update_interval == timedelta(minutes=15)


async def test_offline(hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock) -> None:
    await _setup(hass, config_entry)
    mock_api.async_get_state.return_value = state().__class__(online=False, locked=None, remote_lock_allowed=None)
    await _refresh(hass, config_entry)
    assert hass.states.get("binary_sensor.range_control_lock").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.range_oven").state == STATE_UNAVAILABLE


async def test_refused_backs_off(hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock) -> None:
    await _setup(hass, config_entry)
    mock_api.async_get_state.side_effect = RangeRefusedError("use the official API")
    await _refresh(hass, config_entry)
    assert hass.states.get("binary_sensor.range_control_lock").state == STATE_UNAVAILABLE
    assert config_entry.runtime_data.update_interval == timedelta(minutes=30)


async def test_blocked_raises_an_issue(hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock) -> None:
    await _setup(hass, config_entry)
    issues = ir.async_get(hass)
    mock_api.async_get_state.side_effect = RangeBlockedError("blocked for 24 hours")
    await _refresh(hass, config_entry)
    assert config_entry.runtime_data.update_interval == timedelta(hours=24)
    assert issues.async_get_issue(DOMAIN, ISSUE_BLOCKED) is not None

    mock_api.async_get_state.side_effect = None
    await _refresh(hass, config_entry)
    assert issues.async_get_issue(DOMAIN, ISSUE_BLOCKED) is None
    assert config_entry.runtime_data.update_interval == timedelta(minutes=15)


async def test_other_errors(hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock) -> None:
    await _setup(hass, config_entry)
    mock_api.async_get_state.side_effect = RangeApiError("timeout")
    await _refresh(hass, config_entry)
    assert hass.states.get("sensor.range_oven").state == STATE_UNAVAILABLE
    assert config_entry.runtime_data.update_interval == timedelta(minutes=15)


async def test_first_read_fails(hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock) -> None:
    mock_api.async_get_state.side_effect = RangeApiError("timeout")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    mock_api.async_close.assert_awaited_once()


async def test_rejected_token_starts_reauth(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock
) -> None:
    mock_api.async_get_state.side_effect = RangeAuthError("token")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH]


async def test_tokens_are_saved(hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock) -> None:
    await _setup(hass, config_entry)
    assert config_entry.data[CONF_REFRESH_TOKEN] == "refresh-1"

    mock_api.refresh_token = "refresh-9"
    await _refresh(hass, config_entry)
    assert config_entry.data[CONF_REFRESH_TOKEN] == "refresh-9"

    coordinator = config_entry.runtime_data
    coordinator._save_client_id("client-9")
    assert config_entry.data[CONF_CLIENT_ID] == "client-9"
    coordinator._save_client_id("client-9")  # unchanged: no update
    assert config_entry.data[CONF_CLIENT_ID] == "client-9"


async def test_diagnostics(hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: MagicMock) -> None:
    await _setup(hass, config_entry)
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diag["entry"]["refresh_token"] == "**REDACTED**"
    assert diag["entry"]["username"] == "**REDACTED**"
    assert diag["entry"]["device_id"] == "**REDACTED**"
    assert diag["entry"]["client_id"] == "**REDACTED**"
    assert diag["entry"]["country"] == "CA"
    assert diag["last_update_success"] is True
    assert diag["update_interval"] == "0:15:00"
    assert diag["state"]["locked"] is True

    config_entry.runtime_data.data = None
    assert (await async_get_config_entry_diagnostics(hass, config_entry))["state"] is None
