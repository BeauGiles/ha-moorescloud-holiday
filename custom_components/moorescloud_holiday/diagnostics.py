"""Diagnostics for the MooresCloud Holiday integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_NAME, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .coordinator import HolidayConfigEntry

TO_REDACT = {CONF_HOST, CONF_MAC, CONF_NAME, CONF_PASSWORD}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HolidayConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        "entry_data": async_redact_data(dict(entry.data), TO_REDACT),
        "version": data.info.version,
        "developer_mode": data.devmode,
        "light": coordinator.player.state.as_dict(),
        "last_update_success": coordinator.last_update_success,
    }
