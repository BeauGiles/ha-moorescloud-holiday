"""Actions for the MooresCloud Holiday integration."""

from __future__ import annotations

import re

import voluptuous as vol

from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_platform_entity_service

from .const import ATTR_LIGHTS, DOMAIN, SERVICE_SET_PATTERN
from .holiday_api import NUM_GLOBES, RGB

_HEX_COLOUR = re.compile(r"#?([0-9a-fA-F]{6})")


def _hex_colour(value: object) -> RGB:
    """Convert a colour such as #ff0000 to RGB."""
    if not isinstance(value, str) or not (match := _HEX_COLOUR.fullmatch(value)):
        raise vol.Invalid(f"expected a hex colour such as #ff0000, got {value!r}")
    red, green, blue = bytes.fromhex(match[1])
    return red, green, blue


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions."""
    async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_SET_PATTERN,
        entity_domain=LIGHT_DOMAIN,
        schema={
            vol.Required(ATTR_LIGHTS): vol.All(
                cv.ensure_list, vol.Length(min=1, max=NUM_GLOBES), [_hex_colour]
            )
        },
        func="async_set_pattern",
    )
