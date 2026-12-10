"""Diagnostics: the range state, decoded and as LG sent it, without tokens, IDs or the account name."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_USERNAME
from homeassistant.core import HomeAssistant

from .const import CONF_CLIENT_ID, CONF_DEVICE_ID, CONF_REFRESH_TOKEN
from .coordinator import RangeConfigEntry

TO_REDACT = {CONF_USERNAME, CONF_REFRESH_TOKEN, CONF_CLIENT_ID, CONF_DEVICE_ID}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: RangeConfigEntry) -> dict[str, Any]:
    """Entry data (redacted), the last state and the polling interval."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "last_update_success": coordinator.last_update_success,
        "update_interval": str(coordinator.update_interval),
        "last_read": coordinator.last_read.isoformat() if coordinator.last_read else None,
        "refusals_in_a_row": coordinator.refusals,
        "reads_since_start": coordinator.reads_total,
        "refused_since_start": coordinator.refused_total,
        "state": asdict(coordinator.data) if coordinator.data else None,
    }
