# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.3] - 2026-12-17

### Fixed

- The LG password field in the setup and re-authentication forms is a password box now, hidden while it's typed (it
  was a plain text field that showed the password on screen).

## [0.2.2] - 2026-12-10

First public release.

### Fixed

- When LG refused the first read after a restart, the next try sent the client ID LG had just refused, and the
  entities stayed unavailable for about 90 minutes. It now uses the new client ID.
- An outage or rate limit of LG's login server (HTTP 5xx, 429) no longer counts as a rejected login, which stopped
  the polling until you logged in again.
- The setup only says that LG rejected the login when it did. Other failures (LG down, LG changed its login, LG
  refused the device list) have their own messages.
- `xmltodict` has a minimum version instead of an exact one, so it can't conflict with Home Assistant's own.

### Changed

- Refused reads are logged as info instead of a warning each time, and an unknown state from LG only once.
- Diagnostics include the fields LG sends for the range, to add support for other models, and how many reads LG
  refused.
- Debug logs no longer contain the encrypted password, the login session and the LG profile.

### Added

- Brand icon, Marketplace category, and checks on GitHub (tests, hassfest, HACS).

## [0.2.1] - 2026-12-08

### Fixed

- `set_oven_timer` sends the oven location with the timer. thinqconnect's `OvenSubDevice.set_timer` (1.0.14 and
  1.0.15) leaves it out, and LG rejected the first real call with 2207 INVALID_COMMAND_ERROR.

## [0.2.0] - 2026-12-08

### Added

- Action `thinq_range.set_oven_timer` (duration, up to 11 h 59 min; 0 cancels): sets the oven's kitchen timer, which
  beeps when it runs out and doesn't start or stop cooking. LG's official API (ThinQ Connect) accepts it, but Home
  Assistant's LG ThinQ integration has no entity for it (write-only property), so the action sends it over that
  integration's connection (`lg_thinq` must be loaded). Seconds round up to the next minute.

## [0.1.1] - 2026-12-04

### Changed

- Every read starts with a fresh access token. LG refused the device list (9006) on a 15-minute-old session, while
  reads right after a token refresh worked.
- Through refusals and errors the entities keep the last status for up to 2 h instead of going unavailable at once.
  After a refusal the next try waits 30 min, doubling on each refusal in a row up to 4 h.
- Setup no longer raises ConfigEntryNotReady: Home Assistant's quick setup retries would be a burst of LG logins. The
  entities start unavailable and the coordinator retries on its schedule; a rejected token still starts reauth.
- State icons for the burners and cooktop; the timestamp sensor is now "Last status change".

## [0.1.0] - 2026-12-04

### Added

- Control lock, cooktop, five burners, oven, remote-lock-allowed and LG-updated entities.
- Polls LG's device list every 5 min while unlocked and 15 min while locked; backs off 30 min on 9006, 24 h on 9012.
- Config flow with LG email and password (only the refresh token is kept), range choice, reauth.
