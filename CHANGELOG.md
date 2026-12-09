# Changelog

## 0.2.1 (2026-12-08)

- `set_oven_timer` now sends the oven location with the timer. thinqconnect's `OvenSubDevice.set_timer` (1.0.14 and 1.0.15) leaves it out and LG rejected the first real call with 2207 INVALID_COMMAND_ERROR; the library's other oven commands all include it.

## 0.2.0 (2026-12-08)

- New action `thinq_range.set_oven_timer` (duration, up to 11 h 59 min; 0 cancels): sets the oven's kitchen timer, which beeps when it runs out and doesn't start or stop cooking. LG's official API (ThinQ Connect) accepts it but HA's LG ThinQ integration has no entity for it (write-only property), so the action sends it over that integration's own connection (`lg_thinq` must be loaded). Seconds round up to the next minute.
- `after_dependencies: lg_thinq`.

## 0.1.1 (2026-12-04)

- Every read starts with a fresh access token. LG refused the device list (9006) on a 15-minute-old session while reads right after a token refresh worked.
- Through refusals and errors the entities keep the last status for up to 2 h instead of going unavailable at once. After a refusal the next try waits 30 min, doubling on each refusal in a row up to 4 h.
- Setup no longer raises ConfigEntryNotReady: HA's quick setup retries would be a burst of LG logins. The entities start unavailable and the coordinator retries on its schedule; a rejected token still starts reauth.
- State icons for the burners and cooktop; the timestamp sensor is now "Last status change".

## 0.1.0 (2026-12-04)

- First version: control lock, cooktop, five burners, oven, remote-lock-allowed and LG-updated entities.
- Polls LG's device list every 5 min while unlocked and 15 min while locked; backs off 30 min on 9006, 24 h on 9012.
- Config flow with LG email and password (only the refresh token is kept), range choice, reauth.
