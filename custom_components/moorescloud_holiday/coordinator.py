"""Data update coordinator for the MooresCloud Holiday integration."""

from __future__ import annotations

from dataclasses import dataclass, replace
import logging
from time import monotonic

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DEVMODE_INTERVAL, DOMAIN, UPDATE_INTERVAL
from .holiday_api import HolidayAPI, HolidayAPIError, HolidayInfo
from .player import HolidayPlayer

_LOGGER = logging.getLogger(__name__)

type HolidayConfigEntry = ConfigEntry[HolidayCoordinator]


@dataclass(frozen=True, slots=True)
class HolidayData:
    """What the Holiday reports about itself."""

    info: HolidayInfo
    devmode: bool


class HolidayCoordinator(DataUpdateCoordinator[HolidayData]):
    """Track whether the Holiday is reachable, and its developer mode.

    The state of the globes is not polled, because the Holiday does not report
    colours set over UDP.
    """

    config_entry: HolidayConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: HolidayConfigEntry, api: HolidayAPI
    ) -> None:
        """Initialise the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=UPDATE_INTERVAL,
            # Usually nothing changed, so don't write every state again
            always_update=False,
        )
        self.api = api
        self.player = HolidayPlayer(
            api,
            lambda target: entry.async_create_background_task(
                hass, target, f"{entry.title} animation"
            ),
            self.async_request_refresh,
        )
        self._devmode_due = 0.0

    def expire_devmode(self) -> None:
        """Read developer mode again at the next update."""
        self._devmode_due = 0.0

    async def _async_update_data(self) -> HolidayData:
        try:
            info = await self.api.get_info()
            # Developer mode turns off when the Holiday reboots, so don't rely on the
            # last value after it was offline
            if self.last_update_success and monotonic() < self._devmode_due:
                return replace(self.data, info=info)
            devmode = await self.api.get_devmode()
        except HolidayAPIError as exc:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(exc)},
            ) from exc
        self._devmode_due = monotonic() + DEVMODE_INTERVAL.total_seconds()
        return HolidayData(info, devmode)
