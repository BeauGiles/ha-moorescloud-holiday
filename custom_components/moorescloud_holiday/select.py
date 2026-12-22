"""Select platform for the MooresCloud Holiday integration."""

from __future__ import annotations

from homeassistant.components.light import EFFECT_OFF
from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HolidayConfigEntry, HolidayCoordinator
from .entity import HolidayPlayerEntity
from .teams import TEAMS

PARALLEL_UPDATES = 1

OPTION_NONE = "none"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HolidayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the team colours."""
    async_add_entities([HolidayTeamSelect(entry.runtime_data)])


class HolidayTeamSelect(HolidayPlayerEntity, SelectEntity):
    """Shows the colours of an AFL or NRL team."""

    _attr_translation_key = "team"
    _attr_options = [OPTION_NONE, *TEAMS]

    def __init__(self, coordinator: HolidayCoordinator) -> None:
        """Initialise the team colours."""
        super().__init__(coordinator, "team")

    @property
    def current_option(self) -> str:
        """Return the team whose colours the light shows when it is on."""
        return self.player.state.team or OPTION_NONE

    async def async_select_option(self, option: str) -> None:
        """Turn on a team's colours, or go back to the light's own colour."""
        if option != OPTION_NONE:
            await self._async_send(
                self.player.async_update(
                    is_on=True, effect=EFFECT_OFF, pattern=None, team=option
                )
            )
        elif self.player.state.team is not None:
            await self._async_send(self.player.async_update(team=None))
