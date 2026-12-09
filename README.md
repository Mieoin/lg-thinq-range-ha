# LG ThinQ Range

Home Assistant custom integration that shows an LG range's **control lock** and **burner status**.
Home Assistant's built-in LG ThinQ integration uses LG's official API (ThinQ Connect), which has neither.
This integration reads them from the API the LG ThinQ app uses.

It's **read-only**. LG refuses commands from anything but its own app ("Please consider using the official API"),
so locking the range still happens in the ThinQ app or on the range itself.

## Entities

A device "Range" with:

| Entity | What |
|---|---|
| `binary_sensor.range_control_lock` | Lock, **on = unlocked** (Home Assistant's lock convention) |
| `binary_sensor.range_cooktop` | On while any burner is on or paused |
| `sensor.range_<position>_burner` | Each burner: off, on, paused, locked (left/right front/rear, center) |
| `sensor.range_oven` | idle, preheating, cooking, done, cooling, cleaning, cleaning done |
| `binary_sensor.range_remote_lock_allowed` | Diagnostic: the range allows locking from the app |
| `sensor.range_last_status_change` | Diagnostic: when the range's status last changed at LG |

## Action: oven kitchen timer

`thinq_range.set_oven_timer` with `duration` (for example `"00:10:00"`; up to 11 h 59 min; `0` cancels)
sets the oven's kitchen timer, which beeps when it runs out and doesn't start or stop cooking.

LG's official API (ThinQ Connect) takes this timer, but Home Assistant's LG ThinQ integration has no entity for it
because LG publishes it as write-only. The action sends it over that integration's connection, so the LG ThinQ
integration must be set up and loaded; nothing extra is stored here. It uses that integration's internals
(`entry.runtime_data.coordinators`), so a Home Assistant update could break it: it then fails with an error saying
so. The oven may need Remote Start enabled on its panel for LG to accept commands.

## Polling

LG blocks accounts for 24 hours when it suspects automated use (resultCode 9012). The integration reads gently:

- every 5 minutes while the controls are unlocked, every 15 minutes while they're locked
- each read gets a fresh access token first (LG refused reads on a 15-minute-old session)
- after LG refuses a request (resultCode 9006): 30 minutes, doubling on each refusal in a row up to 4 hours;
  the entities keep the last status for up to 2 hours meanwhile
- 24 hours after a block, with a repair issue in Settings

It only uses LG's device list (the app's dashboard call). LG has refused the per-device status request from scripts.

## Setup

Copy `custom_components/thinq_range` into Home Assistant's `custom_components` folder, restart, then add
"LG ThinQ Range" under Settings > Devices & services. Log in with the LG account (email and password). Only LG's
refresh token is kept. Accounts that sign in with Google, Apple or Facebook aren't supported yet.

Tested with an LG LSIL633x induction range (ThinQ model code `WLSI_633_`). Other LG ranges may use other field names.

## Credits and license

`custom_components/thinq_range/lgapi` is LG's API client from
[ha-smartthinq-sensors](https://github.com/ollo69/ha-smartthinq-sensors) (Apache-2.0), with the login fix from its PR #1042.
This project is Apache-2.0 too.

## Development

```
uv venv .venv --python 3.14 && uv pip install --python .venv/bin/python -r requirements-dev.txt
git config core.hooksPath .githooks      # lint + tests with a 100% coverage gate before each push
.venv/bin/python -m pytest tests/ --cov=custom_components/thinq_range
```
