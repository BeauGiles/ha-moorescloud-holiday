"""Light platform for the MooresCloud Holiday integration."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    ATTR_TRANSITION,
    EFFECT_OFF,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .coordinator import HolidayConfigEntry
from .effects import ANIMATIONS, BLACK, EFFECTS, solid
from .entity import HolidayPlayerEntity
from .holiday_api import NUM_GLOBES, RGB, HolidayAPIError
from .player import LightState

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HolidayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the light."""
    async_add_entities([HolidayLight(entry.runtime_data)])


class HolidayLight(HolidayPlayerEntity, LightEntity, RestoreEntity):
    """The Holiday's string of globes."""

    _attr_name = None
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_supported_features = LightEntityFeature.EFFECT | LightEntityFeature.TRANSITION
    _attr_effect_list = [EFFECT_OFF, *EFFECTS]
    _was_available = True

    @property
    def is_on(self) -> bool:
        """Return whether the light is on."""
        return self.player.state.is_on

    @property
    def brightness(self) -> int:
        """Return the brightness."""
        return self.player.state.brightness

    @property
    def rgb_color(self) -> RGB:
        """Return the colour."""
        return self.player.state.colour

    @property
    def effect(self) -> str:
        """Return the effect."""
        return self.player.state.effect

    @property
    def extra_restore_state_data(self) -> LightState:
        """Return the state to restore after a restart, for every player entity."""
        return self.player.state

    async def async_added_to_hass(self) -> None:
        """Restore the state."""
        await super().async_added_to_hass()
        if (stored := await self.async_get_last_extra_data()) is None:
            return
        try:
            state = LightState.from_dict(stored.as_dict())
        except (KeyError, TypeError, ValueError):
            _LOGGER.debug("Ignoring invalid stored state")
            return
        self.player.restore(state)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Show the same again once the Holiday is back, as it may have restarted."""
        if self.available and not self._was_available:
            self.coordinator.config_entry.async_create_background_task(
                self.hass, self._async_resend(), "Holiday resend"
            )
        self._was_available = self.available
        super()._handle_coordinator_update()

    async def _async_resend(self) -> None:
        try:
            await self.player.async_resend()
        except HolidayAPIError as exc:
            _LOGGER.debug("Could not show the same again: %s", exc)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on the light, or change what it shows."""
        changes: dict[str, Any] = {"is_on": True}
        if ATTR_BRIGHTNESS in kwargs:
            changes["brightness"] = kwargs[ATTR_BRIGHTNESS]
        if ATTR_RGB_COLOR in kwargs:
            changes |= {"colour": kwargs[ATTR_RGB_COLOR], "pattern": None, "team": None}
            # Choosing a colour ends an effect that would not show it
            animation = ANIMATIONS.get(self.player.state.effect)
            if animation is None or not animation.uses_colour:
                changes["effect"] = EFFECT_OFF
        if ATTR_EFFECT in kwargs:
            changes["effect"] = kwargs[ATTR_EFFECT]
            if kwargs[ATTR_EFFECT] != EFFECT_OFF:
                changes |= {"pattern": None, "team": None}
        await self._async_send(
            self.player.async_update(kwargs.get(ATTR_TRANSITION), **changes)
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off the light."""
        await self._async_send(
            self.player.async_update(
                kwargs.get(ATTR_TRANSITION), is_on=False, effect=EFFECT_OFF
            )
        )

    async def async_set_pattern(self, lights: list[RGB]) -> None:
        """Set each globe to its own colour, exactly as given."""
        await self._async_send(
            self.player.async_update(
                is_on=True,
                brightness=255,
                effect=EFFECT_OFF,
                pattern=[*lights, *solid(BLACK)][:NUM_GLOBES],
                team=None,
            )
        )
