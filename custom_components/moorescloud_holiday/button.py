"""Button platform for the MooresCloud Holiday integration (reboot)."""
from __future__ import annotations

import logging

import asyncssh

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DOMAIN

_LOGGER = logging.getLogger(__name__)

SSH_USERNAME = "holiday"
SSH_PASSWORD = "holiday"
SSH_PORT = 22
REBOOT_COMMAND = "sudo reboot"
# Newer asyncssh versions refuse this old host key type unless it is allowed here
SSH_HOST_KEY_ALGS = "+ssh-rsa"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    host = entry.data[CONF_HOST]
    name = entry.data.get(CONF_NAME, "Holiday")
    async_add_entities([HolidayRebootButton(host=host, device_name=name, entry_id=entry.entry_id)])


class HolidayRebootButton(ButtonEntity):
    """A button that reboots the Holiday via SSH."""

    _attr_has_entity_name = True
    _attr_name = "Reboot"
    _attr_icon = "mdi:restart"

    def __init__(self, host: str, device_name: str, entry_id: str) -> None:
        self._host = host
        self._attr_unique_id = f"{DOMAIN}_{entry_id}_reboot"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=device_name,
            manufacturer="MooresCloud",
            model="Holiday",
            configuration_url=f"http://{host}/",
        )

    async def async_press(self) -> None:
        """SSH into the Holiday and run sudo reboot."""
        _LOGGER.info("Rebooting Holiday at %s", self._host)
        connected = False
        try:
            async with asyncssh.connect(
                self._host,
                port=SSH_PORT,
                username=SSH_USERNAME,
                password=SSH_PASSWORD,
                known_hosts=None,       # Holiday has no known_hosts entry
                server_host_key_algs=SSH_HOST_KEY_ALGS,
                connect_timeout=10,
            ) as conn:
                connected = True
                await conn.run(REBOOT_COMMAND, check=False)
        except Exception as exc:  # noqa: BLE001
            if connected and isinstance(exc, asyncssh.DisconnectError):
                # The Holiday drops the connection as it reboots, which is expected.
                # A refused login is also a DisconnectError, but happens before connecting.
                _LOGGER.debug("Holiday disconnected during reboot (expected)")
                return
            _LOGGER.error("Failed to reboot Holiday at %s: %s", self._host, exc)
