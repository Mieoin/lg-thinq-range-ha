# Changelog

## 0.1.0 (2026-12-04)

- First version: control lock, cooktop, five burners, oven, remote-lock-allowed and LG-updated entities.
- Polls LG's device list every 5 min while unlocked and 15 min while locked; backs off 30 min on 9006, 24 h on 9012.
- Config flow with LG email and password (only the refresh token is kept), range choice, reauth.
