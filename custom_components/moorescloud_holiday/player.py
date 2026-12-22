"""Shows colours, patterns and effects on a MooresCloud Holiday.

The light, team colours and effect speed entities all share one player.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import asdict, dataclass, replace
import logging
from time import monotonic
from typing import Any, Self, override

from homeassistant.components.light import EFFECT_OFF
from homeassistant.core import callback
from homeassistant.helpers.restore_state import ExtraStoredData

from .effects import (
    ANIMATIONS,
    BLACK,
    EFFECT_RAINBOW,
    EFFECTS,
    STILLS,
    blend,
    scale,
    solid,
)
from .holiday_api import RGB, Frame, HolidayAPI, HolidayAPIError
from .teams import TEAMS

_LOGGER = logging.getLogger(__name__)

FADE_FPS = 20
STREAM_RETRY_SECONDS = 30
# Stopping the rainbow takes the Holiday a second, so don't do it for every step of a
# brightness slider
RAINBOW_STOP_INTERVAL = 60


@dataclass(frozen=True, slots=True)
class LightState(ExtraStoredData):
    """What the Holiday was last told to show."""

    is_on: bool = False
    brightness: int = 255
    colour: RGB = (255, 255, 255)
    effect: str = EFFECT_OFF
    # A pattern or team replaces the single colour. At most one of them is set,
    # and only when there is no effect.
    pattern: Frame | None = None
    team: str | None = None
    # The speed of animated effects, in percent
    speed: int = 100

    @override
    def as_dict(self) -> dict[str, Any]:
        """Return the state for storage."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Load a stored state. JSON turns the colours into lists."""
        pattern = data["pattern"]
        return cls(
            is_on=data["is_on"],
            brightness=data["brightness"],
            colour=tuple(data["colour"]),
            effect=data["effect"] if data["effect"] in EFFECTS else EFFECT_OFF,
            pattern=pattern and [tuple(colour) for colour in pattern],
            team=data["team"] if data["team"] in TEAMS else None,
            speed=data["speed"],
        )

    @property
    def still(self) -> Frame | None:
        """Return the frame to show, or None if it is animated."""
        if not self.is_on:
            return solid(BLACK)
        if self.effect == EFFECT_RAINBOW or self.effect in ANIMATIONS:
            return None
        if self.effect in STILLS:
            frame = STILLS[self.effect]
        elif self.team is not None:
            frame = TEAMS[self.team]
        else:
            frame = self.pattern or solid(self.colour)
        return scale(frame, self.brightness)


class HolidayPlayer:
    """Keeps track of the light's state, and sends it to the Holiday."""

    def __init__(
        self,
        api: HolidayAPI,
        create_task: Callable[[Coroutine[Any, Any, None]], asyncio.Task[None]],
        on_failure: Callable[[], Coroutine[Any, Any, None]],
    ) -> None:
        """Initialise the player."""
        self.state = LightState()
        self._api = api
        self._create_task = create_task
        self._on_failure = on_failure
        self._listeners: set[Callable[[], None]] = set()
        self._lock = asyncio.Lock()
        # The colours now on the globes, or None if they are not known
        self._frame: Frame | None = None
        # When to stop a rainbow that something else may have started
        self._rainbow_stop_due = 0.0
        # Sends frames for an animation or a transition
        self._task: asyncio.Task[None] | None = None

    @callback
    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call a function whenever the state changes."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def _set_state(self, state: LightState) -> None:
        self.state = state
        for listener in list(self._listeners):
            listener()

    @callback
    def restore(self, state: LightState) -> None:
        """Restore the state after a restart, and carry on with any animation."""
        self._frame = state.still
        self._set_state(state)
        self.resume()

    @callback
    def set_speed(self, speed: int) -> None:
        """Change the speed. An animation picks it up from its next frame."""
        self._set_state(replace(self.state, speed=speed))

    async def async_update(
        self, transition: float | None = None, **changes: Any
    ) -> None:
        """Change what is shown. If the Holiday refuses, the state is kept."""
        async with self._lock:
            state = replace(self.state, **changes)
            if (
                self._shows_rainbow(state)
                and self._shows_rainbow(self.state)
                and state.brightness != self.state.brightness
            ):
                # The rainbow has no brightness, so don't restart it for that
                self._set_state(state)
                return
            await self.async_stop()
            try:
                await self._async_apply(state, transition)
            except BaseException:
                self.resume()
                raise
            # The speed can have been changed in the meantime
            self._set_state(replace(state, speed=self.state.speed))
            self.resume()

    @staticmethod
    def _shows_rainbow(state: LightState) -> bool:
        return state.is_on and state.effect == EFFECT_RAINBOW

    async def async_resend(self) -> None:
        """Show the current state again, as the Holiday forgets it when it restarts.

        If the light is off, leave alone whatever the Holiday's own button started.
        """
        if self.state.is_on:
            await self.async_update()

    async def _async_apply(self, state: LightState, transition: float | None) -> None:
        rainbow_is_on = self._shows_rainbow(self.state)
        if self._shows_rainbow(state):
            # The Holiday only keeps track of the last rainbow it started. A second
            # one would leave the first running, with no way to stop it over HTTP.
            await self._async_stop_rainbow()
            await self._api.set_rainbow(True)
            self._rainbow_stop_due = 0.0
            return

        frame = state.still
        if rainbow_is_on or monotonic() >= self._rainbow_stop_due:
            # The web page can start the rainbow too, and it would fight over the
            # globes. It usually isn't running, so don't keep the user waiting.
            if frame is not None and not transition and not rainbow_is_on:
                await self._api.set_lights(frame)
            begin = self._frame
            await self._async_stop_rainbow()
            if not rainbow_is_on:
                self._frame = begin

        if frame is None:
            return
        if transition and self._frame is not None:
            self._task = self._create_task(
                self._async_fade(self._frame, frame, transition)
            )
            return
        await self._api.set_lights(frame)
        self._frame = frame

    async def _async_stop_rainbow(self) -> None:
        """Stop the rainbow, which leaves unknown colours on the globes."""
        await self._api.set_rainbow(False)
        self._rainbow_stop_due = monotonic() + RAINBOW_STOP_INTERVAL
        self._frame = None

    async def async_stop(self) -> None:
        """Stop sending frames, and wait until no more can be sent."""
        if (task := self._task) is not None:
            self._task = None
            task.cancel()
            await asyncio.wait([task])

    @callback
    def resume(self) -> None:
        """Start the animation of the current state, if it has one."""
        if not self.state.is_on or self.state.effect not in ANIMATIONS:
            return
        if self._task is not None:
            self._task.cancel()
        self._task = self._create_task(self._async_animate(self.state))

    async def _async_animate(self, state: LightState) -> None:
        """Send an animation until cancelled."""
        animation = ANIMATIONS[state.effect]
        while True:
            try:
                stream = await self._api.open_stream()
            except HolidayAPIError as exc:
                _LOGGER.debug("%s", exc)
                await asyncio.sleep(STREAM_RETRY_SECONDS)
                continue
            try:
                for colours in animation.frames(state.colour):
                    frame = scale(colours, state.brightness)
                    stream.send(frame)
                    self._frame = frame
                    await asyncio.sleep(100 / (animation.fps * self.state.speed))
            finally:
                stream.close()

    async def _async_fade(self, begin: Frame, end: Frame, duration: float) -> None:
        """Fade between two frames, then confirm the last one over HTTP."""
        try:
            stream = await self._api.open_stream()
        except HolidayAPIError as exc:
            _LOGGER.debug("Skipping transition: %s", exc)
        else:
            try:
                steps = max(1, round(duration * FADE_FPS))
                for step in range(1, steps):
                    self._frame = blend(begin, end, step / steps)
                    stream.send(self._frame)
                    await asyncio.sleep(1 / FADE_FPS)
            finally:
                stream.close()
        try:
            await self._api.set_lights(end)
        except HolidayAPIError as exc:
            _LOGGER.warning("The transition did not finish: %s", exc)
            await self._on_failure()
        else:
            self._frame = end
