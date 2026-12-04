"""LG ThinQ app API (v2) client, vendored from ha-smartthinq-sensors (Apache-2.0).

Source: https://github.com/ollo69/ha-smartthinq-sensors, custom_components/smartthinq_sensors/wideq
at commit 4b6228b, plus the password-login fix from upstream PR #1042 (commit dd57340:
the EMP signature comes from LG's spx/signature since LG removed spx/searchKey).
Only the modules this integration needs are copied, unchanged apart from that fix;
the original package __init__ (device classes) is replaced by this docstring.
See LICENSE in this folder.
"""
