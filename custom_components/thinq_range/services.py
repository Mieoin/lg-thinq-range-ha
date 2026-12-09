"""Action: set the oven's kitchen timer through Home Assistant's LG ThinQ integration.

LG refuses commands on the app API that the rest of this integration reads. Its official API
(ThinQ Connect, used by HA's ``lg_thinq``) does take the oven's kitchen timer, the one that
beeps when it runs out without starting or stopping anything. HA's integration has no entity for
it because the property is write-only, so this action sends it over ``lg_thinq``'s own
connection: no second login, nothing stored here.

It relies on ``lg_thinq`` internals (``entry.runtime_data.coordinators``, each coordinator's
``api.device``) and on thinqconnect's oven sub-device (``location_name``, ``_do_attribute_command``).
thinqconnect's own ``OvenSubDevice.set_timer`` (1.0.14, still in 1.0.15) leaves out the oven
location, which LG rejects with 2207 INVALID_COMMAND_ERROR; every other oven command in that
library sends it, so this builds the same payload with it. If a Home Assistant update changes
those internals, the action fails with a clear error instead of guessing.
"""

from __future__ import annotations

from datetime import timedelta
import logging
import math
from typing import Any

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

LG_THINQ: str = "lg_thinq"
OVEN: str = "DEVICE_OVEN"
SERVICE_SET_OVEN_TIMER: str = "set_oven_timer"
ATTR_DURATION: str = "duration"
#: The range's kitchen timer goes up to 11 h 59 min (LG takes hours and minutes only)
MAX_TIMER: timedelta = timedelta(hours=11, minutes=59)

SET_OVEN_TIMER_SCHEMA = vol.Schema(
    {vol.Required(ATTR_DURATION): vol.All(cv.time_period, vol.Range(min=timedelta(0), max=MAX_TIMER))}
)


def _find_oven(hass: HomeAssistant) -> Any:
    """The one oven that HA's LG ThinQ integration knows, as thinqconnect's device object."""
    entries = hass.config_entries.async_loaded_entries(LG_THINQ)
    if not entries:
        raise HomeAssistantError("The LG ThinQ integration isn't loaded, so the oven can't be reached")
    try:
        ovens = [
            coordinator.api.device
            for entry in entries
            for coordinator in entry.runtime_data.coordinators.values()
            if coordinator.api.device.device_type == OVEN
        ]
    except AttributeError as err:
        raise HomeAssistantError(f"The LG ThinQ integration changed and this action needs updating: {err}") from err
    if len(ovens) != 1:
        raise HomeAssistantError(f"Expected one oven in LG ThinQ, found {len(ovens)}")
    return ovens[0]


async def _async_set_oven_timer(call: ServiceCall) -> None:
    """Set the kitchen timer; 0 cancels it. Seconds round up to the next minute."""
    duration: timedelta = call.data[ATTR_DURATION]
    minutes_total = math.ceil(duration.total_seconds() / 60)
    hours, minutes = divmod(minutes_total, 60)
    oven = _find_oven(call.hass)
    try:
        location = next(iter(oven.profiles.locations))
        sub = oven.get_sub_device(location)
        await sub._do_attribute_command(
            {"location": {"locationName": sub.location_name}, "timer": {"timerHour": hours, "timerMinute": minutes}}
        )
    except Exception as err:
        raise HomeAssistantError(f"LG didn't take the oven timer: {err}") from err
    _LOGGER.debug("Oven kitchen timer set to %d h %02d min (%s)", hours, minutes, location)


def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions (once, not per config entry)."""
    hass.services.async_register(DOMAIN, SERVICE_SET_OVEN_TIMER, _async_set_oven_timer, schema=SET_OVEN_TIMER_SCHEMA)
