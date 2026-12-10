# LG ThinQ Range for Home Assistant

A custom integration that shows an LG range's **control lock** and **burner status** in Home Assistant, and can set
the **oven's kitchen timer**.

**Why it exists:** mainly for the control lock. LG's official API (ThinQ Connect, which Home Assistant's built-in LG
ThinQ integration uses) doesn't expose the lock, and the LG ThinQ app can't automate it: *Lock Controls* is a switch you
tap yourself. This integration reads the lock from the API behind the app, so Home Assistant can, for example,
[remind you when the range was left unlocked](#example-reminder-when-the-range-is-left-unlocked).

**It can't lock or unlock the range.** LG refuses the app's lock command when it doesn't come from the app, so locking
still happens in the app or on the range.

Not affiliated with or endorsed by LG.

> [!WARNING]
> LG doesn't want other software on the app's API and asks developers to use the official one. It blocks accounts for
> 24 hours when it suspects automated use, and a user of another integration
> [reported](https://github.com/ollo69/ha-smartthinq-sensors/issues/960) that the LG ThinQ app stopped working then
> too. This integration reads slowly to avoid that (see [Polling](#polling)) and wasn't blocked in its first week on
> the author's account, but there's no guarantee. LG can also change or close this API at any time.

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

The status can be up to 15 minutes old, or about 45 when LG refuses a read. Don't rely on it for safety.

### Example: reminder when the range is left unlocked

```yaml
alias: Range left unlocked
triggers:
  - trigger: template
    value_template: >-
      {{ is_state('binary_sensor.range_control_lock', 'on')
         and is_state('binary_sensor.range_cooktop', 'off')
         and states('sensor.range_oven') not in ['preheating', 'cooking', 'cleaning'] }}
    for:
      minutes: 10
actions:
  - action: notify.notify # or one phone: notify.mobile_app_<name>
    data:
      title: Range unlocked
      message: Nothing is on, but the range's controls aren't locked.
```

## Action: oven kitchen timer

`thinq_range.set_oven_timer` with `duration` (for example `"00:10:00"`; up to 11 h 59 min) sets the oven's kitchen
timer, which beeps when it runs out and doesn't start or stop cooking. `0` clears it, and silences one that's beeping.

- It needs Home Assistant's built-in **LG ThinQ** integration, set up and loaded, with one oven. The timer goes through
  that integration's connection to LG's official API, so nothing extra is stored here.
- The oven must be on, or have Remote Start on. Otherwise LG answers 2301 COMMAND_NOT_SUPPORTED_IN_REMOTE_OFF.
- The official API doesn't report the timer back, so Home Assistant can't show what was set, here or on the oven.
- It uses internals of the LG ThinQ integration, which has no entity for the timer. If a Home Assistant update changes
  them, the action fails with an error that says so.

## Installation

**Marketplace** (built into Home Assistant 2026.11 and later; HACS on older versions): **Settings → Marketplace**, add
this repository by its link (type *Integration*), install *LG ThinQ Range*, and restart Home Assistant.

**By hand:** copy `custom_components/thinq_range` into your Home Assistant `config/custom_components/` folder and
restart.

Then **Settings → Devices & services → Add integration → LG ThinQ Range**, and log in with the email and password of
the LG account your range is on. If the account has several ranges, choose one; add the others the same way.

Requires Home Assistant 2026.10 or newer.

## Polling

- The status is read every 5 minutes while the controls are unlocked and every 15 minutes while they're locked. Each
  read gets a new access token and LG's device list, the request behind the app's home screen.
- LG refuses some reads ("Please consider using the official API", resultCode 9006): about a third of them in the first
  week on the author's account. The entities then keep the last status for up to 2 hours. The next read is 30 minutes
  later, doubling on each refusal in a row up to 4 hours.
- After a block (resultCode 9012) it pauses for 24 hours and shows a repair issue in Settings.
- If LG refuses the first read after a restart, the entities are unavailable until a later read works, 30 minutes
  later at the earliest.

Please don't speed it up with `homeassistant.update_entity`: more reads make a block more likely.

## Privacy

- The password is used once, to log in, and isn't stored. Home Assistant keeps the email, LG's refresh token and the
  range's ID in the config entry.
- Diagnostics contain the range's states and settings, without the email, token and IDs.
- Debug logs contain LG's answers, which list every appliance on the account with its IDs. Attach the diagnostics file
  to issues instead.

## Limitations

- Tested with one range, an LG LSIL633x induction range (ThinQ model code `WLSI_633_`). Other models may report other
  fields, and then entities are unknown or unavailable. Please open an issue with the diagnostics file: it contains the
  fields LG sends for your range.
- With a double oven, only the upper oven is shown.
- LG accounts that sign in with Google, Apple or Facebook aren't supported yet.

## Credits and license

Apache-2.0, see [LICENSE](LICENSE). `custom_components/thinq_range/lgapi` is the LG client from
[ha-smartthinq-sensors](https://github.com/ollo69/ha-smartthinq-sensors) by ollo69 and contributors (Apache-2.0), with
the login fix from its [PR #1042](https://github.com/ollo69/ha-smartthinq-sensors/pull/1042) by olivernybroe and two
small changes listed in `lgapi/__init__.py`.

The icon (`assets/icon.svg`, rendered to `custom_components/thinq_range/brand/`) is original artwork, not LG's logo.

## Development

```bash
uv venv .venv --python 3.14
uv pip install --python .venv/bin/python -r requirements-dev.txt
git config core.hooksPath .githooks          # pre-push: lint + tests at 100% coverage
.venv/bin/ruff check custom_components tests
.venv/bin/mypy custom_components/thinq_range
.venv/bin/pytest tests/ --cov=custom_components/thinq_range
```

The tests run against stand-in LG servers with made-up values; nothing in this repository comes from a real account.

`set_oven_timer` builds its own command because thinqconnect's `OvenSubDevice.set_timer` (1.0.14, still in 1.0.15)
leaves out the oven location, and LG answers 2207 INVALID_COMMAND_ERROR without it.
