"""Constants for the MooresCloud Holiday integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "moorescloud_holiday"

DEFAULT_PORT = 80
UPDATE_INTERVAL = timedelta(minutes=1)
# Reading developer mode runs a script on the Holiday, which takes about a second
DEVMODE_INTERVAL = timedelta(minutes=10)

# The login every Holiday is shipped with
SSH_USERNAME = "holiday"
DEFAULT_SSH_PASSWORD = "holiday"

SERVICE_SET_PATTERN = "set_pattern"
ATTR_LIGHTS = "lights"
