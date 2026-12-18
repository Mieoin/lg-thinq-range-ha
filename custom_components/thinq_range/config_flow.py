"""Config flow: log in with the LG account once and keep only LG's refresh token."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import probatio as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import (
    Login,
    RangeApiError,
    RangeAuthError,
    RangeBlockedError,
    RangeInfo,
    RangeRefusedError,
    async_login,
)
from .const import (
    CONF_CLIENT_ID,
    CONF_COUNTRY,
    CONF_DEVICE_ID,
    CONF_LANGUAGE,
    CONF_MODEL,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

CONF_RANGE = "range"
#: The LG password is typed into a password box (hidden as it's typed), never a plain text field.
PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class RangeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up an LG range from an LG account."""

    VERSION = 1

    def __init__(self) -> None:
        self._input: dict[str, Any] = {}
        self._login: Login | None = None

    async def _try_login(self, user_input: dict[str, Any]) -> tuple[Login | None, dict[str, str]]:
        try:
            login = await async_login(
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
                self._input[CONF_COUNTRY],
                self._input[CONF_LANGUAGE],
            )
        except RangeAuthError as err:
            _LOGGER.warning("LG rejected the login: %s", err)
            return None, {"base": "invalid_auth"}
        except RangeBlockedError:
            return None, {"base": "blocked"}
        except RangeRefusedError:
            return None, {"base": "refused"}
        except RangeApiError as err:
            _LOGGER.error("LG login failed: %s", err)  # no traceback: it would show the email
            return None, {"base": "cannot_connect"}
        return login, {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the LG account."""
        errors: dict[str, str] = {}
        country = (self.hass.config.country or "US").upper()
        language = f"{(self.hass.config.language or 'en').split('-')[0]}-{country}"
        if user_input is not None:
            self._input = {
                CONF_USERNAME: user_input[CONF_USERNAME],
                CONF_COUNTRY: user_input[CONF_COUNTRY].strip().upper(),
                CONF_LANGUAGE: user_input[CONF_LANGUAGE].strip(),
            }
            login, errors = await self._try_login(user_input)
            if login is not None:
                if not login.ranges:
                    return self.async_abort(reason="no_range")
                self._login = login
                if len(login.ranges) == 1:
                    return await self._async_create(login.ranges[0])
                return await self.async_step_range()

        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME, default=self._input.get(CONF_USERNAME, vol.UNDEFINED)): str,
                vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
                vol.Required(CONF_COUNTRY, default=self._input.get(CONF_COUNTRY, country)): str,
                vol.Required(CONF_LANGUAGE, default=self._input.get(CONF_LANGUAGE, language)): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_range(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Pick a range when the account has several."""
        assert self._login is not None
        ranges = {r.device_id: r for r in self._login.ranges}
        if user_input is not None:
            return await self._async_create(ranges[user_input[CONF_RANGE]])
        names = {r.device_id: f"{r.name} ({r.model})" for r in self._login.ranges}
        return self.async_show_form(step_id="range", data_schema=vol.Schema({vol.Required(CONF_RANGE): vol.In(names)}))

    async def _async_create(self, rng: RangeInfo) -> ConfigFlowResult:
        assert self._login is not None
        await self.async_set_unique_id(rng.device_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=f"Range ({rng.name})",
            data={
                **self._input,
                CONF_DEVICE_ID: rng.device_id,
                CONF_MODEL: rng.model,
                CONF_REFRESH_TOKEN: self._login.refresh_token,
                CONF_CLIENT_ID: self._login.client_id,
            },
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """LG rejected the saved token: log in again."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the password again."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            self._input = {
                CONF_USERNAME: user_input[CONF_USERNAME],
                CONF_COUNTRY: entry.data[CONF_COUNTRY],
                CONF_LANGUAGE: entry.data[CONF_LANGUAGE],
            }
            login, errors = await self._try_login(user_input)
            if login is not None:
                if entry.data[CONF_DEVICE_ID] not in {r.device_id for r in login.ranges}:
                    return self.async_abort(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_USERNAME: user_input[CONF_USERNAME],
                        CONF_REFRESH_TOKEN: login.refresh_token,
                        CONF_CLIENT_ID: login.client_id,
                    },
                )
        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME, default=entry.data.get(CONF_USERNAME, vol.UNDEFINED)): str,
                vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
            }
        )
        return self.async_show_form(step_id="reauth_confirm", data_schema=schema, errors=errors)
