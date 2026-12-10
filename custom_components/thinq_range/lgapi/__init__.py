"""LG ThinQ app API (v2) client, vendored from ha-smartthinq-sensors (Apache-2.0).

Source: https://github.com/ollo69/ha-smartthinq-sensors, custom_components/smartthinq_sensors/wideq
at commit 4b6228b. Only the modules this integration needs are copied, and the original package
__init__ (device classes) is replaced by this docstring. See LICENSE in this folder.

Changes, all in core_async.py and marked "LOCAL PATCH":

- password login: the EMP signature comes from LG's spx/signature since LG removed spx/searchKey
  (upstream PR #1042 by olivernybroe, commit dd57340)
- an outage or rate limit of LG's token server (HTTP 5xx, 429) is no longer a TokenError
- debug logging leaves out the encrypted password, the login session and the LG profile
"""
