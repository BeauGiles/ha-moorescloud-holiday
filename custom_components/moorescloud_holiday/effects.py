"""Light effects for the MooresCloud Holiday.

Animated effects are endless generators of frames, which the light sends over UDP.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from colorsys import hsv_to_rgb
from dataclasses import dataclass
from itertools import count, cycle, islice
import random

from .holiday_api import NUM_GLOBES, RGB, Frame

EFFECT_RAINBOW = "Rainbow"

BLACK: RGB = (0, 0, 0)
FLAKE: RGB = (47, 47, 47)

# The least light to give, so that a dimmed colour doesn't lose its smaller channels
MIN_LIGHT = 0.02


@dataclass(frozen=True, slots=True)
class Animation:
    """An animated effect."""

    fps: int
    # Given the light's colour. The frames are scaled to its brightness afterwards.
    frames: Callable[[RGB], Iterator[Frame]]
    # Whether it shows the light's colour, rather than its own colours
    uses_colour: bool = False


def _clamp(value: float) -> int:
    return max(0, min(255, round(value)))


def scale(frame: Frame, brightness: int) -> Frame:
    """Scale a frame to a brightness from 0 to 255, as perceived by the eye.

    The globes give light in proportion to the value they are sent, but half the light
    looks much brighter than half. Squaring the brightness makes its steps look even.
    """
    if brightness >= 255:
        return frame
    factor = MIN_LIGHT + (1 - MIN_LIGHT) * (brightness / 255) ** 2
    return [
        (round(red * factor), round(green * factor), round(blue * factor))
        for red, green, blue in frame
    ]


def solid(colour: RGB) -> Frame:
    """Return a frame with every globe the same colour."""
    return [colour] * NUM_GLOBES


def blend(begin: Frame, end: Frame, amount: float) -> Frame:
    """Return the frame part way between two others, from 0 to 1."""
    return [_fade(first, last, amount) for first, last in zip(begin, end, strict=True)]


def _fade(begin: RGB, end: RGB, amount: float) -> RGB:
    """Fade the brightness evenly to the eye, while mixing the colours.

    Doing both at once per channel would make a fade between two bright colours dip
    in the middle.
    """
    first, last = max(begin), max(end)
    level = (first**0.5 * (1 - amount) + last**0.5 * amount) ** 2
    # Black has no colour, so fade to and from it in the other colour
    first_colour = [value / first for value in begin] if first else None
    last_colour = [value / last for value in end] if last else None
    if first_colour is None and last_colour is None:
        return BLACK
    red, green, blue = (
        _clamp(level * (one * (1 - amount) + other * amount))
        for one, other in zip(
            first_colour or last_colour, last_colour or first_colour, strict=True
        )
    )
    return red, green, blue


def _mix(begin: RGB, end: RGB, amount: float) -> RGB:
    red, green, blue = (
        _clamp(first + (last - first) * amount)
        for first, last in zip(begin, end, strict=True)
    )
    return red, green, blue


def _gradient(begin: RGB, end: RGB) -> Frame:
    return [_mix(begin, end, globe / (NUM_GLOBES - 1)) for globe in range(NUM_GLOBES)]


def _rotate(frame: Frame) -> Iterator[Frame]:
    while True:
        yield frame
        frame = [*frame[1:], frame[0]]


def _candle(_: RGB) -> Iterator[Frame]:
    """Warm flicker."""
    base: Frame = []
    while True:
        if not base or random.random() < 0.1:
            base = [
                (random.randint(210, 230), random.randint(70, 110), 0)
                for _ in range(NUM_GLOBES)
            ]
        yield [
            (
                _clamp(red + random.randint(-15, 15)),
                _clamp(green + random.randint(-20, 10)),
                0,
            )
            for red, green, _ in base
        ]


def _snowfall(colour: RGB) -> Iterator[Frame]:
    """Pale flakes travel along a twinkling background."""
    globes = solid(colour)
    flakes: list[int] = []
    next_flake = random.randint(2, 80)
    while True:
        next_flake -= 1
        if next_flake <= 0:
            flakes.append(0)
            next_flake = random.randint(2, 80)

        globes = [_shift(globe, random.uniform(-19, 19)) for globe in globes]
        frame = list(globes)
        for position in flakes:
            frame[position] = FLAKE
        flakes = [position + 1 for position in flakes if position + 1 < NUM_GLOBES]
        yield frame


def _shift(colour: RGB, amount: float) -> RGB:
    red, green, blue = colour
    return _clamp(red + amount), _clamp(green + amount), _clamp(blue + amount)


def _shimmer(colour: RGB) -> Iterator[Frame]:
    """Each globe's brightness drifts gently."""
    levels = [0.0] * NUM_GLOBES
    while True:
        levels = [
            max(-127.5, min(127.5, level + random.uniform(-19, 19))) for level in levels
        ]
        yield [_shift(colour, level) for level in levels]


def _blinky(_: RGB) -> Iterator[Frame]:
    """Random dim colours on every globe, each without one of the primaries."""
    while True:
        frame: Frame = []
        for _ in range(NUM_GLOBES):
            channels = [random.randint(0, 63) for _ in range(3)]
            channels[random.randrange(3)] = 0
            frame.append((channels[0], channels[1], channels[2]))
        yield frame


def _chase(_: RGB) -> Iterator[Frame]:
    """Red, green, blue and white move along the string."""
    white = (200, 200, 200)
    colours = [(200, 0, 0), (0, 200, 0), (0, 0, 200), white, white]
    return _rotate(list(islice(cycle(colours), NUM_GLOBES)))


def _comet(colour: RGB) -> Iterator[Frame]:
    """A fading gap travels along the colour."""
    tail = [_mix(BLACK, colour, 0.4), _mix(BLACK, colour, 0.15)]
    return _rotate([*solid(colour)[: -len(tail)], *tail])


def _twinkle(colour: RGB) -> Iterator[Frame]:
    """Globes light up at random, then fade back to a dim glow."""
    glow = 0.12
    levels = [glow] * NUM_GLOBES
    while True:
        levels = [
            1.0 if random.random() < 0.012 else glow + (level - glow) * 0.93
            for level in levels
        ]
        yield [_mix(BLACK, colour, level) for level in levels]


def _fire(_: RGB) -> Iterator[Frame]:
    """Flames flare up along the string and die down again."""
    heat = [0.3] * NUM_GLOBES
    while True:
        heat = [
            # Spread to the neighbouring globes while cooling
            (heat[globe - 1] + 2 * heat[globe] + heat[(globe + 1) % NUM_GLOBES])
            / 4
            * random.uniform(0.88, 0.99)
            for globe in range(NUM_GLOBES)
        ]
        for _ in range(3):
            globe = random.randrange(NUM_GLOBES)
            heat[globe] = min(1.0, heat[globe] + random.uniform(0.3, 0.7))
        # Dim red, through orange, to yellow
        yield [
            (_clamp(40 + 430 * level), _clamp(260 * level**1.6), _clamp(25 * level**4))
            for level in heat
        ]


def _colour_wave(_: RGB) -> Iterator[Frame]:
    """A soft rainbow glides along the string, taking 15 seconds."""
    steps = 300
    colours = [hsv_to_rgb(step / steps, 1, 1) for step in range(steps)]
    wheel = [(_clamp(r * 255), _clamp(g * 255), _clamp(b * 255)) for r, g, b in colours]
    for offset in count():
        yield [
            wheel[(globe * steps // NUM_GLOBES + offset) % steps]
            for globe in range(NUM_GLOBES)
        ]


def _christmas(_: RGB) -> Iterator[Frame]:
    """Red, green and warm white globes slowly change places."""
    colours = [(255, 0, 0), (0, 200, 0), (255, 160, 60)]
    frames = [
        list(islice(cycle(colours), start, start + NUM_GLOBES))
        for start in range(len(colours))
    ]
    hold, fade = 40, 20
    for index in count():
        frame = frames[index % len(frames)]
        following = frames[(index + 1) % len(frames)]
        yield from [frame] * hold
        for step in range(1, fade):
            yield blend(frame, following, step / fade)


ANIMATIONS = {
    "Candle": Animation(10, _candle),
    "Snowfall": Animation(20, _snowfall, uses_colour=True),
    "Shimmer": Animation(20, _shimmer, uses_colour=True),
    "Blinky": Animation(5, _blinky),
    "Chase": Animation(10, _chase),
    "Comet": Animation(20, _comet, uses_colour=True),
    "Twinkle": Animation(20, _twinkle, uses_colour=True),
    "Fire": Animation(15, _fire),
    "Colour Wave": Animation(20, _colour_wave),
    "Christmas": Animation(20, _christmas),
}

STILLS = {
    "Gradient Warm": _gradient((200, 60, 0), (255, 220, 80)),
    "Gradient Cool": _gradient((0, 0, 200), (0, 200, 255)),
}

EFFECTS = [EFFECT_RAINBOW, *ANIMATIONS, *STILLS]
