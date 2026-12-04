"""Shared fixtures. Snapshots copy the shape of LG's ovenState with made-up values."""

from __future__ import annotations

from collections.abc import Generator
from copy import deepcopy
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.thinq_range.api import RangeState, parse_snapshot
from custom_components.thinq_range.const import (
    CONF_CLIENT_ID,
    CONF_COUNTRY,
    CONF_DEVICE_ID,
    CONF_LANGUAGE,
    CONF_MODEL,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)

pytest_plugins = "pytest_homeassistant_custom_component"

DEVICE_ID = "range-0001"
TIMESTAMP_MS = 1767225600000  # 2026-01-01 00:00:00 UTC

OVEN_STATE: dict[str, Any] = {
    "commonControlLock": "ENABLE",
    "controlLockEnable": "ENABLE",
    "cooktop1CooktopState": "LOCK",
    "cooktop2CooktopState": "LOCK",
    "cooktop3CooktopState": "LOCK",
    "cooktop4CooktopState": "LOCK",
    "cooktop5CooktopState": "LOCK",
    "upperState": "INITIAL",
    "lowerState": "INITIAL",
    "burnerState": "OFF",
}


def snapshot(**oven: str) -> dict[str, Any]:
    """A device snapshot from LG's device list, with ovenState values overridden."""
    return {"online": True, "timestamp": float(TIMESTAMP_MS), "ovenState": {**deepcopy(OVEN_STATE), **oven}}


def state(**oven: str) -> RangeState:
    """A decoded range state, with ovenState values overridden."""
    return parse_snapshot(snapshot(**oven))


ENTRY_DATA: dict[str, Any] = {
    "username": "cook@example.com",
    CONF_COUNTRY: "CA",
    CONF_LANGUAGE: "en-CA",
    CONF_DEVICE_ID: DEVICE_ID,
    CONF_MODEL: "WLSI_633_",
    CONF_REFRESH_TOKEN: "refresh-1",
    CONF_CLIENT_ID: "client-1",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: Any) -> None:
    """Load custom_components/ in every test."""


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """The range's config entry."""
    return MockConfigEntry(domain=DOMAIN, title="Range (Oven)", unique_id=DEVICE_ID, data=dict(ENTRY_DATA))


@pytest.fixture
def mock_api() -> Generator[MagicMock]:
    """The coordinator's RangeApi, reporting a locked, idle range."""
    with patch("custom_components.thinq_range.coordinator.RangeApi", autospec=True) as cls:
        api = cls.return_value
        api.async_get_state = AsyncMock(return_value=state())
        api.async_close = AsyncMock()
        api.refresh_token = "refresh-1"
        yield api


class FakeDevice:
    """Just enough of the LG client's DeviceInfo."""

    def __init__(self, device_id: str, name: str = "Oven", model: str = "WLSI_633_", kind: str = "RANGE"):
        self.device_id = device_id
        self.name = name
        self.model_name = model
        self.type = SimpleNamespace(name=kind)
        self.snapshot: dict[str, Any] | None = snapshot()


class FakeClient:
    """Just enough of the LG client's ClientAsync."""

    def __init__(self, devices: list[FakeDevice] | None = None):
        self.devices = devices if devices is not None else [FakeDevice(DEVICE_ID)]
        self.oauth_info = {"refresh_token": "refresh-2", "access_token": "access", "user_number": "1"}
        self.client_id = "client-2"
        self.close = AsyncMock()
        self.refresh_auth = AsyncMock()
        self.refresh_devices = AsyncMock()
        self.refresh = AsyncMock()

    def get_device(self, device_id: str) -> FakeDevice | None:
        return next((d for d in self.devices if d.device_id == device_id), None)
