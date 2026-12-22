"""Button platform for the MooresCloud Holiday integration."""

from __future__ import annotations

import logging

import asyncssh

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import CONF_HOST, CONF_PASSWORD, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEFAULT_SSH_PASSWORD, DOMAIN, SSH_USERNAME
from .coordinator import HolidayConfigEntry, HolidayCoordinator
from .entity import HolidayEntity

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1

REBOOT_COMMAND = "sudo reboot"
# Newer asyncssh versions refuse this old host key type unless it is allowed here
SSH_HOST_KEY_ALGS = "+ssh-rsa"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HolidayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the button."""
    async_add_entities([HolidayRebootButton(entry.runtime_data)])


class HolidayRebootButton(HolidayEntity, ButtonEntity):
    """Reboots the Holiday over SSH, which needs developer mode."""

    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG
    # Useless without the developer mode switch, which is also opt-in
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: HolidayCoordinator) -> None:
        """Initialise the button."""
        super().__init__(coordinator, "reboot")

    async def async_press(self) -> None:
        """Reboot the Holiday."""
        # Read it now, as it may have been changed on the Holiday's web page
        self.coordinator.expire_devmode()
        await self.coordinator.async_refresh()
        if self.available and not self.coordinator.data.devmode:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="devmode_off"
            )

        entry = self.coordinator.config_entry
        # The Holiday turns off developer mode when it reboots
        self.coordinator.expire_devmode()
        connected = False
        try:
            async with asyncssh.connect(
                entry.data[CONF_HOST],
                username=SSH_USERNAME,
                password=entry.data.get(CONF_PASSWORD, DEFAULT_SSH_PASSWORD),
                known_hosts=None,
                server_host_key_algs=SSH_HOST_KEY_ALGS,
                connect_timeout=10,
            ) as connection:
                connected = True
                result = await connection.run(REBOOT_COMMAND, check=False)
        except (OSError, asyncssh.Error) as exc:
            # The Holiday drops the connection as it reboots, which is expected.
            # A refused login is also a DisconnectError, but happens earlier.
            if connected and isinstance(exc, asyncssh.DisconnectError):
                _LOGGER.debug("The Holiday disconnected as it rebooted")
                return
            raise _reboot_failed(str(exc)) from exc

        if result.exit_status is not None and result.exit_status > 0:
            raise _reboot_failed(str(result.stderr).strip())


def _reboot_failed(error: str) -> HomeAssistantError:
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="reboot_failed",
        translation_placeholders={"error": error},
    )
