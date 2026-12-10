"""Polls the range's status, gently (LG blocks accounts that look automated)."""

from __future__ import annotations

from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import RangeApi, RangeApiError, RangeAuthError, RangeBlockedError, RangeRefusedError, RangeState
from .const import (
    BACKOFF_BLOCKED,
    BACKOFF_REFUSED,
    BACKOFF_REFUSED_MAX,
    CONF_CLIENT_ID,
    CONF_COUNTRY,
    CONF_DEVICE_ID,
    CONF_LANGUAGE,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    ISSUE_BLOCKED,
    POLL_LOCKED,
    POLL_UNLOCKED,
    STALE_AFTER,
)

_LOGGER = logging.getLogger(__name__)

type RangeConfigEntry = ConfigEntry[RangeCoordinator]


class RangeCoordinator(DataUpdateCoordinator[RangeState]):
    """Reads the range every 5 min while unlocked, 15 min while locked.

    LG refuses about a third of the reads (9006). Then the last status is kept for up to 2 h
    and the next try waits 30 min, doubling on each refusal in a row up to 4 h. That's routine,
    so it's logged as info; HA logs an error once the entities become unavailable.
    """

    config_entry: RangeConfigEntry

    def __init__(self, hass: HomeAssistant, entry: RangeConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=POLL_LOCKED)
        self.device_id: str = entry.data[CONF_DEVICE_ID]
        self.refusals = 0  # in a row
        self.reads_total = 0
        self.refused_total = 0
        self.last_read: datetime | None = None
        self.api = RangeApi(
            entry.data[CONF_REFRESH_TOKEN],
            entry.data.get(CONF_CLIENT_ID),
            entry.data[CONF_COUNTRY],
            entry.data[CONF_LANGUAGE],
            self._save_client_id,
        )

    @callback
    def _save_client_id(self, client_id: str) -> None:
        """Keep LG's client ID across restarts, as the app does."""
        self._update_entry(CONF_CLIENT_ID, client_id)

    @callback
    def _update_entry(self, key: str, value: str) -> None:
        if self.config_entry.data.get(key) != value:
            self.hass.config_entries.async_update_entry(self.config_entry, data={**self.config_entry.data, key: value})

    def _keep_last(self, what: str) -> RangeState:
        """The last status while it's recent enough, else UpdateFailed (entities unavailable)."""
        if self.data is not None and self.last_read is not None and dt_util.utcnow() - self.last_read < STALE_AFTER:
            _LOGGER.info(
                "%s; keeping the status read at %s, next try in %s", what, self.last_read, self.update_interval
            )
            return self.data
        raise UpdateFailed(f"{what}; next try in {self.update_interval}")

    async def _async_update_data(self) -> RangeState:
        self.reads_total += 1
        try:
            state = await self.api.async_get_state(self.device_id)
        except RangeAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except RangeBlockedError as err:
            self.update_interval = BACKOFF_BLOCKED
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_BLOCKED,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_BLOCKED,
            )
            raise UpdateFailed(f"LG blocked the account, next try in 24 h: {err}") from err
        except RangeRefusedError as err:
            self.refusals += 1
            self.refused_total += 1
            self.update_interval = min(BACKOFF_REFUSED * 2 ** (self.refusals - 1), BACKOFF_REFUSED_MAX)
            return self._keep_last(f"LG refused the read ({err})")
        except RangeApiError as err:
            return self._keep_last(f"Reading the range failed ({err})")

        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_BLOCKED)
        self.refusals = 0
        self.last_read = dt_util.utcnow()
        self.update_interval = POLL_UNLOCKED if state.locked is False else POLL_LOCKED
        self._update_entry(CONF_REFRESH_TOKEN, self.api.refresh_token)
        return state
