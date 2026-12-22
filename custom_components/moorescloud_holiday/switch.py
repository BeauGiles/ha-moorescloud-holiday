"""Switch platform for the MooresCloud Holiday integration."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HolidayConfigEntry, HolidayCoordinator
from .entity import HolidayEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HolidayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switch."""
    async_add_entities([HolidayDevModeSwitch(entry.runtime_data)])


class HolidayDevModeSwitch(HolidayEntity, SwitchEntity):
    """Controls developer mode, which allows SSH logins."""

    _attr_translation_key = "devmode"
    _attr_entity_category = EntityCategory.CONFIG
    # Developer mode opens SSH with a well-known password, so make this opt-in
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: HolidayCoordinator) -> None:
        """Initialise the switch."""
        super().__init__(coordinator, "devmode")

    @property
    def is_on(self) -> bool:
        """Return whether developer mode is on."""
        return self.coordinator.data.devmode

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on developer mode."""
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off developer mode."""
        await self._async_set(False)

    async def _async_set(self, enabled: bool) -> None:
        await self._async_send(self.coordinator.api.set_devmode(enabled))
        self.coordinator.async_set_updated_data(
            replace(self.coordinator.data, devmode=enabled)
        )
