"""Read-only access to an LG range through the ThinQ app API (v2).

LG refuses control commands from anything but its app ("Please consider using the
official API", resultCode 9006), and has refused the per-device status request too, so
this only reads the device list (the app's dashboard call), which carries each device's
current status snapshot.

LG also refused the device list on a session that was 15 minutes old, while reads right
after a token refresh kept working, so every read starts with a fresh access token.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
import logging
import re
from typing import Any

from .const import BURNER_IN_USE, BURNER_STATES, BURNERS, OVEN_STATES
from .lgapi import core_exceptions as lgexc
from .lgapi.core_async import ClientAsync

_LOGGER = logging.getLogger(__name__)

RANGE_TYPE = "RANGE"

_URL = re.compile(r"https?://\S+")
#: Unknown states already logged: a model with other states would repeat them on every read
_logged_unknown: set[tuple[str, str]] = set()


class RangeApiError(Exception):
    """LG's API failed (network, server, unexpected data)."""


class RangeAuthError(RangeApiError):
    """The login or the saved token was rejected."""


class RangeRefusedError(RangeApiError):
    """LG refused the request (resultCode 9006, "use the official API")."""


class RangeBlockedError(RangeRefusedError):
    """LG blocked the account for 24 h (resultCode 9012, "automated script usage")."""


@dataclass(frozen=True)
class RangeInfo:
    """A range on the LG account."""

    device_id: str
    name: str
    model: str


@dataclass(frozen=True)
class Login:
    """Result of a username/password login."""

    refresh_token: str
    client_id: str | None
    ranges: list[RangeInfo]


@dataclass(frozen=True)
class RangeState:
    """The range's status, decoded from its ovenState snapshot."""

    online: bool
    locked: bool | None
    remote_lock_allowed: bool | None
    burners: dict[str, str | None] = field(default_factory=dict)
    oven: str | None = None
    updated: datetime | None = None
    #: ovenState as LG sent it, for diagnostics (states and settings, no IDs)
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def cooktop_in_use(self) -> bool:
        """True when any burner is on or paused."""
        return any(state in BURNER_IN_USE for state in self.burners.values())


def _enable(value: Any) -> bool | None:
    """LG's ENABLE/DISABLE -> bool (None when missing or unknown)."""
    return {"ENABLE": True, "DISABLE": False}.get(value)


def _mapped(table: dict[str, str], value: Any, what: str) -> str | None:
    if value is None:
        return None
    if (state := table.get(value)) is None and (what, value) not in _logged_unknown:
        _logged_unknown.add((what, value))
        _LOGGER.warning(
            "Unknown %s state from LG: %s. Please open an issue with this integration's diagnostics", what, value
        )
    return state


def parse_snapshot(snapshot: dict[str, Any] | None) -> RangeState:
    """Decode a device snapshot from LG's device list."""
    snapshot = snapshot or {}
    oven_state: dict[str, Any] = snapshot.get("ovenState") or {}
    timestamp = snapshot.get("timestamp")
    return RangeState(
        online=bool(oven_state) and bool(snapshot.get("online", True)),
        locked=_enable(oven_state.get("commonControlLock")),
        remote_lock_allowed=_enable(oven_state.get("controlLockEnable")),
        burners={name: _mapped(BURNER_STATES, oven_state.get(key), "burner") for key, name in BURNERS.items()},
        oven=_mapped(OVEN_STATES, oven_state.get("upperState"), "oven"),
        updated=datetime.fromtimestamp(timestamp / 1000, UTC) if isinstance(timestamp, int | float) else None,
        raw=oven_state,
    )


def _ranges(client: ClientAsync) -> list[RangeInfo]:
    return [
        RangeInfo(device_id=dev.device_id, name=dev.name, model=dev.model_name)
        for dev in client.devices or []
        if dev.type.name == RANGE_TYPE
    ]


def _reason(err: BaseException) -> str:
    """The error in one line, without URLs: LG's login URL contains the account's email."""
    return _URL.sub("(URL)", f"{type(err).__name__}: {err}")


def _translate(err: Exception) -> RangeApiError:
    """Map the LG client's exceptions to this integration's."""
    if isinstance(err, lgexc.UseOfficialAPIError):
        if "blocked" in str(err).lower():
            return RangeBlockedError(str(err))
        return RangeRefusedError(str(err))
    if isinstance(err, lgexc.InvalidCredentialError | lgexc.TokenError):
        return RangeAuthError(str(err))
    return RangeApiError(_reason(err))


async def async_login(username: str, password: str, country: str, language: str) -> Login:
    """Log in with an LG account and list its ranges."""
    try:
        client = await ClientAsync.from_user_login(username, password, country=country, language=language)
    except lgexc.AuthenticationError as err:
        # LG's own "no" has no cause. With one, a login step failed for another reason (LG is
        # down, or changed its login), which says nothing about the password.
        if err.__cause__ is None:
            raise RangeAuthError(str(err)) from err
        raise RangeApiError(f"{err} ({_reason(err.__cause__)})") from err
    except Exception as err:
        raise _translate(err) from err
    try:
        return Login(
            refresh_token=client.oauth_info["refresh_token"],
            client_id=client.client_id,
            ranges=_ranges(client),
        )
    finally:
        await client.close()


class RangeApi:
    """A logged-in session that reads one range's status."""

    def __init__(
        self,
        refresh_token: str,
        client_id: str | None,
        country: str,
        language: str,
        on_client_id: Callable[[str], None],
    ) -> None:
        self._refresh_token = refresh_token
        self._client_id = client_id
        self._country = country
        self._language = language
        self._on_client_id = on_client_id
        self._client: ClientAsync | None = None

    @property
    def refresh_token(self) -> str:
        """The current refresh token (LG may rotate it)."""
        if self._client is not None:
            token: str = self._client.oauth_info["refresh_token"]
            return token
        return self._refresh_token

    def _new_client_id(self, client_id: str) -> None:
        """LG's client made a new client ID (it does after a refusal): the next connect must use it."""
        self._client_id = client_id
        self._on_client_id(client_id)

    async def async_connect(self) -> None:
        """Log in with the saved refresh token."""
        try:
            self._client = await ClientAsync.from_token(
                self._refresh_token,
                country=self._country,
                language=self._language,
                client_id=self._client_id,
                update_clientid_callback=self._new_client_id,
            )
        except Exception as err:
            raise _translate(err) from err

    async def async_get_state(self, device_id: str) -> RangeState:
        """The range's current status: a new access token, then the device list."""
        if self._client is None:
            await self.async_connect()  # gets a token and the device list
        else:
            try:
                await self._client.refresh()  # new access token and session
                await self._client.refresh_devices()  # the device list (no-op within 25 s)
            except Exception as err:
                raise _translate(err) from err
        client = self._client
        assert client is not None
        if (dev := client.get_device(device_id)) is None:
            raise RangeApiError("The range is no longer on the LG account")
        return parse_snapshot(dev.snapshot)

    async def async_close(self) -> None:
        """Close the HTTP session."""
        if self._client is not None:
            await self._client.close()
            self._client = None
