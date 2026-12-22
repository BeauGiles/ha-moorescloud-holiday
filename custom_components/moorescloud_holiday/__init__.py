"""MooresCloud Holiday integration for Home Assistant."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import DEFAULT_PORT, DOMAIN
from .coordinator import HolidayConfigEntry, HolidayCoordinator
from .holiday_api import HolidayAPI
from .services import async_setup_services

PLATFORMS = [
    Platform.BUTTON,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the integration's actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HolidayConfigEntry) -> bool:
    """Set up a Holiday from a config entry."""
    api = HolidayAPI(
        async_get_clientsession(hass),
        entry.data[CONF_HOST],
        entry.data.get(CONF_PORT, DEFAULT_PORT),
    )
    coordinator = HolidayCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    _migrate_unique_id(hass, entry, coordinator.data.info.unique_id)

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HolidayConfigEntry) -> bool:
    """Unload a config entry."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.player.async_stop()
    return unloaded


def _migrate_unique_id(
    hass: HomeAssistant, entry: HolidayConfigEntry, unique_id: str
) -> None:
    """Replace the "host:port" unique ID that versions before the first release used.

    This needs the Holiday to be online, so it can't be done in async_migrate_entry.
    """
    if entry.unique_id and ":" not in entry.unique_id:
        return
    if hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, unique_id) is None:
        hass.config_entries.async_update_entry(entry, unique_id=unique_id)
