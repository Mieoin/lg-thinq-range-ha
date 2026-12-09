"""LG ThinQ Range: control lock and burner status of an LG range, plus the oven's kitchen timer.

Home Assistant's LG ThinQ integration uses LG's official API, which has neither the lock nor
the burners. This reads them from the ThinQ app's API instead and never sends commands there:
LG refuses those from anything but its app. The one command, the oven's kitchen timer
(``thinq_range.set_oven_timer``), goes through HA's LG ThinQ integration and LG's official API.
"""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import RangeConfigEntry, RangeCoordinator
from .services import async_setup_services

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RangeConfigEntry) -> bool:
    """Log in with the saved token and start polling."""
    coordinator = RangeCoordinator(hass, entry)
    entry.async_on_unload(coordinator.api.async_close)
    entry.runtime_data = coordinator
    # Not async_config_entry_first_refresh: when LG refuses or is down, HA would retry the
    # setup within seconds, a burst of logins that LG may treat as automated use. Instead
    # the entities start unavailable and the coordinator tries again on its own schedule.
    # A rejected token still starts a reauth flow.
    await coordinator.async_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RangeConfigEntry) -> bool:
    """Stop polling and close the LG session."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
