"""Base entities for the MooresCloud Holiday integration."""

from __future__ import annotations

from collections.abc import Awaitable

from homeassistant.const import CONF_HOST, CONF_MAC, CONF_NAME, CONF_PORT
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEFAULT_PORT, DOMAIN
from .coordinator import HolidayCoordinator
from .holiday_api import HolidayAPIError


class HolidayEntity(CoordinatorEntity[HolidayCoordinator]):
    """An entity that belongs to a Holiday."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HolidayCoordinator, key: str | None = None) -> None:
        """Initialise the entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}"
        if key is not None:
            self._attr_unique_id += f"_{key}"

        host = entry.data[CONF_HOST]
        port = entry.data.get(CONF_PORT, DEFAULT_PORT)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            # Entries from before the first release have a name chosen during setup
            name=entry.data.get(CONF_NAME) or entry.title,
            manufacturer="MooresCloud",
            model="Holiday",
            sw_version=coordinator.data.info.version,
            configuration_url=f"http://{host}:{port}/",
        )
        # Only known once Home Assistant has seen the Holiday's DHCP request
        if mac := entry.data.get(CONF_MAC):
            self._attr_device_info["connections"] = {(CONNECTION_NETWORK_MAC, mac)}

    async def _async_send(self, request: Awaitable[None]) -> None:
        """Send a request, and tell the user if it fails."""
        try:
            await request
        except HolidayAPIError as exc:
            # Find out promptly whether the Holiday has gone offline
            await self.coordinator.async_request_refresh()
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(exc)},
            ) from exc


class HolidayPlayerEntity(HolidayEntity):
    """An entity that shows or changes what is on the globes."""

    def __init__(self, coordinator: HolidayCoordinator, key: str | None = None) -> None:
        """Initialise the entity."""
        super().__init__(coordinator, key)
        self.player = coordinator.player

    async def async_added_to_hass(self) -> None:
        """Follow the player's state."""
        await super().async_added_to_hass()
        self.async_on_remove(self.player.add_listener(self.async_write_ha_state))
