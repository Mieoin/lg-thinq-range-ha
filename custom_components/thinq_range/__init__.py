"""LG ThinQ Range: control lock and burner status of an LG range (read-only).

Home Assistant's LG ThinQ integration uses LG's official API, which has neither. This
reads them from the ThinQ app's API instead. It never sends commands: LG refuses those
from anything but its app.
"""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import RangeConfigEntry, RangeCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: RangeConfigEntry) -> bool:
    """Log in with the saved token and start polling."""
    coordinator = RangeCoordinator(hass, entry)
    entry.async_on_unload(coordinator.api.async_close)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RangeConfigEntry) -> bool:
    """Stop polling and close the LG session."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
