"""Tests for the light, against a fake Holiday."""

import asyncio
from collections.abc import Callable
from itertools import islice

import pytest
from pytest_homeassistant_custom_component.common import (
    mock_restore_cache_with_extra_data,
)
import voluptuous as vol

from custom_components.moorescloud_holiday.const import DOMAIN
from custom_components.moorescloud_holiday.effects import (
    ANIMATIONS,
    STILLS,
    blend,
    scale,
    solid,
)
from custom_components.moorescloud_holiday.teams import TEAMS
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError

LIGHT = "light.holiday"
TEAM = "select.holiday_team_colours"
SPEED = "number.holiday_effect_speed"


async def call(hass: HomeAssistant, action: str, domain: str = "light", **data) -> None:
    """Call an action on the light."""
    await hass.services.async_call(
        domain, action, {"entity_id": LIGHT, **data}, blocking=True
    )


async def wait_for(condition: Callable[[], bool]) -> None:
    """Wait for something that happens in the background."""
    async with asyncio.timeout(3):
        while not condition():  # noqa: ASYNC110
            await asyncio.sleep(0.01)


async def assert_no_more_frames(holiday) -> None:
    """Check that nothing is still being sent over UDP."""
    await asyncio.sleep(0.05)
    count = len(holiday.frames)
    await asyncio.sleep(0.3)
    assert len(holiday.frames) == count


async def test_colour(hass: HomeAssistant, holiday, setup) -> None:
    """Test a colour with a brightness, and turning off."""
    await call(hass, "turn_on", rgb_color=[255, 100, 0], brightness=128)
    assert holiday.lights == ["#441b00"] * 50
    assert hass.states.get(LIGHT).attributes["effect"] == "off"
    await call(hass, "turn_off")
    assert holiday.lights == ["#000000"] * 50
    assert hass.states.get(LIGHT).state == "off"


@pytest.mark.parametrize("effect", list(ANIMATIONS))
async def test_animation(hass: HomeAssistant, holiday, setup, effect: str) -> None:
    """Test streaming an effect, then choosing no effect."""
    await call(hass, "turn_on", effect=effect)
    await wait_for(lambda: len(holiday.frames) >= 2)
    assert {len(frame) for frame in holiday.frames} == {160}
    assert hass.states.get(LIGHT).attributes["effect"] == effect

    await call(hass, "turn_on", effect="off")
    assert holiday.lights == ["#ffffff"] * 50
    assert hass.states.get(LIGHT).attributes["effect"] == "off"
    await assert_no_more_frames(holiday)


@pytest.mark.parametrize("effect", ["Rainbow", "Candle", "Chase", *STILLS])
async def test_colour_ends_effect(hass: HomeAssistant, holiday, setup, effect) -> None:
    """Test that a colour replaces an effect that would not show it."""
    await call(hass, "turn_on", effect=effect)
    assert holiday.rainbow is (effect == "Rainbow")
    await call(hass, "turn_on", rgb_color=[1, 2, 3])
    assert holiday.lights == ["#010203"] * 50
    assert holiday.rainbow is False
    assert hass.states.get(LIGHT).attributes["effect"] == "off"


async def test_colour_keeps_effect(hass: HomeAssistant, holiday, setup) -> None:
    """Test recolouring an effect that uses the colour."""
    await call(hass, "turn_on", effect="Comet")
    await call(hass, "turn_on", rgb_color=[1, 2, 3])
    assert hass.states.get(LIGHT).attributes["effect"] == "Comet"
    await wait_for(lambda: holiday.frames and holiday.frames[-1][10:13] == b"\1\2\3")


def test_effects_scale() -> None:
    """Test that every frame is valid, even at the limits."""
    for animation in ANIMATIONS.values():
        for colour in ((0, 0, 0), (255, 255, 255)):
            for frame in islice(animation.frames(colour), 300):
                assert len(frame) == 50
                assert all(0 <= channel <= 255 for globe in frame for channel in globe)


def test_dimming() -> None:
    """Test that dimming is gradual, never goes dark and keeps the colour."""
    levels = [scale([(255, 100, 0)], brightness)[0] for brightness in range(1, 256)]
    assert levels == sorted(levels)
    assert levels[-1] == (255, 100, 0)
    assert all(red > green > blue == 0 for red, green, blue in levels)


def test_fade_colours() -> None:
    """Test that fades end where they should, and don't dip between colours."""
    red, green, black = solid((255, 0, 0)), solid((0, 255, 0)), solid((0, 0, 0))
    for begin, end in ((red, green), (black, red), (red, black), (black, black)):
        assert blend(begin, end, 0) == begin
        assert blend(begin, end, 1) == end
    assert blend(red, green, 0.5)[0] == (127, 127, 0)
    assert blend(red, black, 0.5)[0] == (64, 0, 0)


@pytest.mark.parametrize("effect", list(ANIMATIONS))
async def test_dimmed_animation(hass: HomeAssistant, holiday, setup, effect) -> None:
    """Test that no effect is brighter than the light's brightness allows."""
    await call(hass, "turn_on", effect=effect, brightness=51)
    await wait_for(lambda: len(holiday.frames) >= 4)
    assert max(max(frame[10:]) for frame in holiday.frames) <= 15


async def test_pattern(hass: HomeAssistant, holiday, setup) -> None:
    """Test a pattern, and that changing the brightness keeps it."""
    await call(hass, "turn_on", brightness=10)
    await call(hass, "set_pattern", DOMAIN, lights=["#ff0000", "00FF00"])
    assert holiday.lights == ["#ff0000", "#00ff00"] + ["#000000"] * 48
    assert hass.states.get(LIGHT).attributes["brightness"] == 255
    await call(hass, "turn_on", brightness=51)
    assert holiday.lights[:3] == ["#0f0000", "#000f00", "#000000"]
    await call(hass, "turn_off")
    await call(hass, "turn_on")
    assert holiday.lights[:3] == ["#0f0000", "#000f00", "#000000"]


@pytest.mark.parametrize("lights", [[], ["red"], ["#ff00"], [1], ["#ffffff"] * 51])
async def test_invalid_pattern(hass: HomeAssistant, holiday, setup, lights) -> None:
    """Test rejecting bad colours."""
    with pytest.raises(vol.Invalid):
        await call(hass, "set_pattern", DOMAIN, lights=lights)
    assert holiday.lights == []


async def test_transition(hass: HomeAssistant, holiday, setup) -> None:
    """Test fading over UDP, then confirming over HTTP."""
    await call(hass, "turn_on", rgb_color=[0, 0, 0])
    await call(hass, "turn_on", rgb_color=[200, 0, 0], transition=0.4)
    assert hass.states.get(LIGHT).attributes["rgb_color"] == (200, 0, 0)
    await wait_for(lambda: holiday.lights == ["#c80000"] * 50)
    reds = [frame[10] for frame in holiday.frames]
    assert len(reds) == 7
    assert reds == sorted(reds)
    assert 0 < reds[0] < reds[-1] < 200


async def test_interrupted_transition(hass: HomeAssistant, holiday, setup) -> None:
    """Test that a new command replaces a transition."""
    await call(hass, "turn_on", rgb_color=[0, 0, 0])
    await call(hass, "turn_on", rgb_color=[200, 0, 0], transition=60)
    await wait_for(lambda: len(holiday.frames) >= 2)
    await call(hass, "turn_off")
    assert holiday.lights == ["#000000"] * 50
    await assert_no_more_frames(holiday)


@pytest.mark.parametrize("failure", ["offline", "reject"])
async def test_failure(hass: HomeAssistant, holiday, setup, failure: str) -> None:
    """Test that a failed command is reported, and does not change the state."""
    await call(hass, "turn_on", effect="Chase")
    setattr(holiday, failure, True)
    with pytest.raises(HomeAssistantError):
        await call(hass, "turn_on", rgb_color=[1, 2, 3])
    await hass.async_block_till_done()
    state = hass.states.get(LIGHT)
    if failure == "offline":
        assert state.state == "unavailable"
    else:
        assert state.attributes["effect"] == "Chase"
    count = len(holiday.frames)
    await wait_for(lambda: len(holiday.frames) > count)


async def test_restore(hass: HomeAssistant, holiday, setup) -> None:
    """Test that a reload keeps the state, and stops and restarts animations."""
    await call(hass, "turn_on", effect="Shimmer", brightness=99, rgb_color=[9, 8, 7])
    await hass.config_entries.async_unload(setup.entry_id)
    await assert_no_more_frames(holiday)

    holiday.frames.clear()
    await hass.config_entries.async_setup(setup.entry_id)
    await hass.async_block_till_done()
    attributes = hass.states.get(LIGHT).attributes
    assert attributes["effect"] == "Shimmer"
    assert attributes["brightness"] == 99
    assert attributes["rgb_color"] == (9, 8, 7)
    await wait_for(lambda: len(holiday.frames) >= 2)

    # The rainbow runs on the Holiday, so it has to be stopped after a restart too
    await call(hass, "turn_on", effect="Rainbow")
    await hass.config_entries.async_reload(setup.entry_id)
    assert holiday.rainbow is True
    await call(hass, "turn_off")
    assert holiday.rainbow is False


async def test_restore_pattern(hass: HomeAssistant, holiday, setup) -> None:
    """Test that a pattern survives a reload."""
    await call(hass, "set_pattern", DOMAIN, lights=["#ff0000"])
    await hass.config_entries.async_reload(setup.entry_id)
    await call(hass, "turn_on", brightness=51)
    assert holiday.lights[:2] == ["#0f0000", "#000000"]


async def choose_team(hass: HomeAssistant, option: str) -> None:
    """Choose a team."""
    await hass.services.async_call(
        "select", "select_option", {"entity_id": TEAM, "option": option}, blocking=True
    )


async def test_team(hass: HomeAssistant, holiday, setup) -> None:
    """Test team colours, and what ends them."""
    assert hass.states.get(TEAM).state == "none"
    await call(hass, "turn_on", effect="Chase", rgb_color=[1, 2, 3])
    await choose_team(hass, "NRL: Parramatta Eels")
    assert holiday.lights[:5] == ["#ffcc00"] * 2 + ["#0000bb"] * 2 + ["#ffcc00"]
    assert hass.states.get(TEAM).state == "NRL: Parramatta Eels"
    assert hass.states.get(LIGHT).attributes["effect"] == "off"
    await assert_no_more_frames(holiday)

    # Dimming and turning off keep the team
    await call(hass, "turn_on", brightness=51)
    assert holiday.lights[0] == "#0f0c00"
    await call(hass, "turn_off")
    await hass.config_entries.async_reload(setup.entry_id)
    await call(hass, "turn_on")
    assert holiday.lights[0] == "#0f0c00"

    await call(hass, "turn_on", brightness=255)
    await choose_team(hass, "none")
    assert holiday.lights == ["#010203"] * 50

    for change in ({"rgb_color": [9, 9, 9]}, {"effect": "Fire"}):
        await choose_team(hass, "AFL: Carlton")
        await call(hass, "turn_on", **change)
        assert hass.states.get(TEAM).state == "none"


def test_team_data() -> None:
    """Test that every team fills the string."""
    assert len(TEAMS) == 18 + 17
    assert {len(frame) for frame in TEAMS.values()} == {50}


async def test_speed(hass: HomeAssistant, holiday, setup) -> None:
    """Test that the speed changes a running animation, and is restored."""

    async def frames_in_a_second() -> int:
        holiday.frames.clear()
        await asyncio.sleep(1)
        return len(holiday.frames)

    await call(hass, "turn_on", effect="Comet")
    counts = {}
    for speed in (50, 200):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": SPEED, "value": speed}, blocking=True
        )
        await asyncio.sleep(0.15)
        counts[speed] = await frames_in_a_second()
    # 20 frames per second is the normal speed
    assert 7 <= counts[50] <= 11
    assert 25 <= counts[200] <= 41

    await hass.config_entries.async_reload(setup.entry_id)
    assert float(hass.states.get(SPEED).state) == 200


async def test_rainbow_started_elsewhere(hass: HomeAssistant, holiday, setup) -> None:
    """Test that a rainbow from the web page is stopped, but not on every change."""
    for change in ({"rgb_color": [1, 2, 3]}, {"effect": "Fire"}, {"transition": 0.2}):
        setup.runtime_data.player._rainbow_stop_due = 0.0
        holiday.rainbow = True
        await call(hass, "turn_on", **change)
        assert holiday.rainbow is False

    await call(hass, "turn_on", rgb_color=[1, 2, 3])
    holiday.requests.clear()
    await call(hass, "turn_on", brightness=100)
    assert holiday.requests == ["PUT setlights"]


async def test_rainbow_twice(hass: HomeAssistant, holiday, setup) -> None:
    """Test that no rainbow is left running that can't be stopped."""
    holiday.rainbow = True
    for _ in range(2):
        await call(hass, "turn_on", effect="Rainbow")
    assert holiday.rainbow is True
    await call(hass, "turn_off")
    assert holiday.rainbow is False
    assert holiday.lights == ["#000000"] * 50
    assert holiday.lost_rainbows == 0


async def reconnect(holiday, setup) -> None:
    """Restart the Holiday, which leaves its globes dark."""
    holiday.offline = True
    await setup.runtime_data.async_refresh()
    holiday.offline = False
    holiday.lights = []
    holiday.rainbow = False
    holiday.requests.clear()
    await setup.runtime_data.async_refresh()


async def test_resend(hass: HomeAssistant, holiday, setup) -> None:
    """Test showing the same again after the Holiday lost power."""
    await call(hass, "turn_on", rgb_color=[1, 2, 3])
    await reconnect(holiday, setup)
    await wait_for(lambda: holiday.lights == ["#010203"] * 50)

    await call(hass, "turn_on", effect="Rainbow")
    await reconnect(holiday, setup)
    await wait_for(lambda: holiday.rainbow)

    # Whatever the Holiday's button started is left alone
    await call(hass, "turn_off")
    await reconnect(holiday, setup)
    await asyncio.sleep(0.1)
    assert holiday.requests == ["GET /iotas", "GET devmode"]


async def test_resend_fails(hass: HomeAssistant, holiday, setup) -> None:
    """Test that a Holiday which isn't ready yet is not an error."""
    await call(hass, "turn_on", rgb_color=[1, 2, 3])
    holiday.reject = True
    await reconnect(holiday, setup)
    await wait_for(lambda: "PUT setlights" in holiday.requests)
    assert hass.states.get(LIGHT).state == "on"


async def test_rainbow_brightness(hass: HomeAssistant, holiday, setup) -> None:
    """Test that the brightness doesn't restart the rainbow, but is remembered."""
    await call(hass, "turn_on", effect="Rainbow")
    holiday.requests.clear()
    await call(hass, "turn_on", brightness=51)
    assert holiday.requests == []
    assert hass.states.get(LIGHT).attributes["brightness"] == 51
    await call(hass, "turn_on", rgb_color=[255, 0, 0])
    assert holiday.lights == ["#0f0000"] * 50


async def test_invalid_stored_state(hass: HomeAssistant, holiday, entry) -> None:
    """Test ignoring a stored state that can't be read."""
    mock_restore_cache_with_extra_data(hass, [(State(LIGHT, "on"), {"is_on": True})])
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(LIGHT).state == "off"
    await hass.config_entries.async_unload(entry.entry_id)
