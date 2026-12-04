"""Constants for the LG ThinQ Range integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "thinq_range"

CONF_REFRESH_TOKEN: Final = "refresh_token"
CONF_CLIENT_ID: Final = "client_id"
CONF_DEVICE_ID: Final = "device_id"
CONF_COUNTRY: Final = "country"
CONF_LANGUAGE: Final = "language"
CONF_MODEL: Final = "model"

# LG blocks accounts for 24 h when it suspects automated scripts (resultCode 9012),
# so the range is read gently: more often only while its controls are unlocked.
POLL_UNLOCKED: Final = timedelta(minutes=5)
POLL_LOCKED: Final = timedelta(minutes=15)
BACKOFF_REFUSED: Final = timedelta(minutes=30)  # doubles on each refusal in a row
BACKOFF_REFUSED_MAX: Final = timedelta(hours=4)
BACKOFF_BLOCKED: Final = timedelta(hours=24)
#: Through refusals and errors the entities keep the last status this long
STALE_AFTER: Final = timedelta(hours=2)

ISSUE_BLOCKED: Final = "account_blocked"

#: ovenState key -> burner name (from the range's model JSON, Monitoring.protocol)
BURNERS: Final = {
    "cooktop1CooktopState": "left_front",
    "cooktop2CooktopState": "left_rear",
    "cooktop3CooktopState": "center",
    "cooktop4CooktopState": "right_front",
    "cooktop5CooktopState": "right_rear",
}

#: LG burner state -> sensor state
BURNER_STATES: Final = {
    "INIT": "off",
    "COOKING_IN_PROGRESS": "on",
    "PAUSED": "paused",
    "LOCK": "locked",
}
BURNER_IN_USE: Final = frozenset({"on", "paused"})

#: LG oven state -> sensor state
OVEN_STATES: Final = {
    "INITIAL": "idle",
    "PREHEATING": "preheating",
    "COOKING_IN_PROGRESS": "cooking",
    "DONE": "done",
    "COOLING": "cooling",
    "CLEANING": "cleaning",
    "CLEANING_DONE": "cleaning_done",
}
