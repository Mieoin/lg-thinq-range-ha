"""thinq_range.set_oven_timer, sent through a stand-in for HA's LG ThinQ integration."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component

from custom_components.thinq_range.const import DOMAIN
from custom_components.thinq_range.services import LG_THINQ, SERVICE_SET_OVEN_TIMER


def lg_device(device_type: str = "DEVICE_OVEN") -> SimpleNamespace:
    """thinqconnect's device object as lg_thinq's coordinator holds it (coordinator.api.device)."""
    sub = SimpleNamespace(location_name="UPPER", _do_attribute_command=AsyncMock(return_value=None))
    return SimpleNamespace(
        device_type=device_type,
        profiles=SimpleNamespace(locations=["upper"]),
        get_sub_device=MagicMock(return_value=sub),
        sub=sub,
    )


def lg_entry(hass: HomeAssistant, *devices: Any, state: ConfigEntryState = ConfigEntryState.LOADED) -> MockConfigEntry:
    """An lg_thinq config entry whose runtime_data has one coordinator per device."""
    entry = MockConfigEntry(domain=LG_THINQ, title="LG ThinQ")
    ENTRIES.append(entry)
    entry.add_to_hass(hass)
    entry.mock_state(hass, state)
    entry.runtime_data = SimpleNamespace(
        coordinators={f"dev-{i}": SimpleNamespace(api=SimpleNamespace(device=d)) for i, d in enumerate(devices)}
    )
    return entry


ENTRIES: list[MockConfigEntry] = []


@pytest.fixture
async def setup(hass: HomeAssistant) -> AsyncGenerator[None]:
    assert await async_setup_component(hass, DOMAIN, {})
    yield
    # Stand-ins only: keep teardown from unloading the real lg_thinq (thinqconnect isn't installed here)
    for entry in ENTRIES:
        entry.mock_state(hass, ConfigEntryState.NOT_LOADED)
    ENTRIES.clear()


async def _call(hass: HomeAssistant, duration: Any) -> None:
    await hass.services.async_call(DOMAIN, SERVICE_SET_OVEN_TIMER, {"duration": duration}, blocking=True)


@pytest.mark.usefixtures("setup")
@pytest.mark.parametrize(
    ("duration", "expected"),
    [
        ({"minutes": 10}, (0, 10)),
        ("01:30:00", (1, 30)),
        ({"seconds": 90}, (0, 2)),  # seconds round up to the next minute
        ({"hours": 11, "minutes": 59}, (11, 59)),
        ({"minutes": 0}, (0, 0)),  # cancels
    ],
)
async def test_sets_timer(hass: HomeAssistant, duration: Any, expected: tuple[int, int]) -> None:
    washer, oven = lg_device("DEVICE_WASHER"), lg_device()
    lg_entry(hass, washer, oven)
    await _call(hass, duration)
    oven.get_sub_device.assert_called_once_with("upper")
    hours, minutes = expected
    # the location must be in the payload: without it LG answers 2207 INVALID_COMMAND_ERROR
    oven.sub._do_attribute_command.assert_awaited_once_with(
        {"location": {"locationName": "UPPER"}, "timer": {"timerHour": hours, "timerMinute": minutes}}
    )
    washer.sub._do_attribute_command.assert_not_awaited()


@pytest.mark.usefixtures("setup")
@pytest.mark.parametrize("duration", [{"hours": 12}, {"hours": 11, "minutes": 59, "seconds": 1}, "-00:01:00"])
async def test_rejects_out_of_range(hass: HomeAssistant, duration: Any) -> None:
    oven = lg_device()
    lg_entry(hass, oven)
    with pytest.raises(vol.Invalid):
        await _call(hass, duration)
    oven.sub._do_attribute_command.assert_not_awaited()


@pytest.mark.usefixtures("setup")
async def test_lg_thinq_not_loaded(hass: HomeAssistant) -> None:
    lg_entry(hass, lg_device(), state=ConfigEntryState.SETUP_RETRY)
    with pytest.raises(HomeAssistantError, match="isn't loaded"):
        await _call(hass, {"minutes": 5})


@pytest.mark.usefixtures("setup")
@pytest.mark.parametrize(("devices", "found"), [(["DEVICE_WASHER"], 0), (["DEVICE_OVEN", "DEVICE_OVEN"], 2)])
async def test_needs_exactly_one_oven(hass: HomeAssistant, devices: list[str], found: int) -> None:
    lg_entry(hass, *(lg_device(t) for t in devices))
    with pytest.raises(HomeAssistantError, match=f"found {found}"):
        await _call(hass, {"minutes": 5})


@pytest.mark.usefixtures("setup")
async def test_lg_thinq_internals_changed(hass: HomeAssistant) -> None:
    entry = lg_entry(hass)
    entry.runtime_data = SimpleNamespace()  # no .coordinators any more
    with pytest.raises(HomeAssistantError, match="changed and this action needs updating"):
        await _call(hass, {"minutes": 5})


@pytest.mark.usefixtures("setup")
async def test_lg_refuses(hass: HomeAssistant) -> None:
    oven = lg_device()
    oven.sub._do_attribute_command.side_effect = RuntimeError("1222: device is not connected")
    lg_entry(hass, oven)
    with pytest.raises(HomeAssistantError, match="LG didn't take the oven timer: 1222"):
        await _call(hass, {"minutes": 5})
