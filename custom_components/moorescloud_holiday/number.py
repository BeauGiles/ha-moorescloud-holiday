"""Number platform for the MooresCloud Holiday integration."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HolidayConfigEntry, HolidayCoordinator
from .entity import HolidayPlayerEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HolidayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the effect speed."""
    async_add_entities([HolidayEffectSpeed(entry.runtime_data)])


class HolidayEffectSpeed(HolidayPlayerEntity, NumberEntity):
    """Controls how fast animated effects move."""

    _attr_translation_key = "effect_speed"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.SLIDER
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_native_min_value = 25
    _attr_native_max_value = 200
    _attr_native_step = 5

    def __init__(self, coordinator: HolidayCoordinator) -> None:
        """Initialise the effect speed."""
        super().__init__(coordinator, "effect_speed")

    @property
    def native_value(self) -> int:
        """Return the speed."""
        return self.player.state.speed

    async def async_set_native_value(self, value: float) -> None:
        """Change the speed."""
        self.player.set_speed(round(value))
