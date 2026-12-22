"""Team colours for the MooresCloud Holiday.

Except for the Dolphins, who joined later, these are from the AFL and NRL apps on the
Holiday's web page (https://github.com/moorescloud/holideck).
Copyright (c) 2013 MooresCloud Pty Ltd, released under the MIT License.
"""

from __future__ import annotations

from itertools import cycle, islice

from .holiday_api import NUM_GLOBES, Frame


def _repeat(colours: str, globes_each: int = 2) -> Frame:
    """Repeat hex colours along the string."""
    block: Frame = []
    for colour in colours.split():
        red, green, blue = bytes.fromhex(colour)
        block.extend([(red, green, blue)] * globes_each)
    return list(islice(cycle(block), NUM_GLOBES))


TEAMS: dict[str, Frame] = {
    "AFL: Adelaide Crows": _repeat("ff0000 ffd700 00007f"),
    "AFL: Brisbane Lions": _repeat("1f0001 0000ff ffa403"),
    "AFL: Carlton": _repeat("000080 ffffff"),
    "AFL: Collingwood": _repeat("ffffff 000000"),
    "AFL: Essendon": _repeat("ff0000 000000"),
    "AFL: Fremantle": _repeat("ff00ff ffffff"),
    "AFL: Geelong": _repeat("00003f ffffff"),
    "AFL: Gold Coast Suns": _repeat("ff0000 ffa403 0000ff"),
    "AFL: GWS Giants": _repeat("ffa500 020202 ffffff"),
    "AFL: Hawthorn": _repeat("ffa403 572600"),
    "AFL: Melbourne": _repeat("00001f ff0000"),
    "AFL: North Melbourne": _repeat("00001f ffffff"),
    "AFL: Port Adelaide": _repeat("001f1f 000000 ffffff 101010", 1),
    "AFL: Richmond": _repeat("ffd700 000000"),
    "AFL: St Kilda": _repeat("ff0000 ffffff 000000"),
    "AFL: Sydney Swans": _repeat("ff0000 ffffff"),
    "AFL: West Coast Eagles": _repeat("00003f 00003f ffffff ffa403 ffa403", 1),
    "AFL: Western Bulldogs": _repeat("ff0000 ffffff 0000ff"),
    "NRL: Brisbane Broncos": _repeat("ffcc00 aa0000 ffffff"),
    "NRL: Canberra Raiders": _repeat("ffffff 46cc13"),
    "NRL: Canterbury Bulldogs": _repeat("0000ee ffffff"),
    "NRL: Cronulla Sharks": _repeat("ffffff 1099ff 000000"),
    "NRL: Dolphins": _repeat("ee0000 ffffff ffa403"),
    "NRL: Gold Coast Titans": _repeat("ffcc13 136699 ffffff"),
    "NRL: Manly Sea Eagles": _repeat("880000 ffffff"),
    "NRL: Melbourne Storm": _repeat("100026 ffffff 000014"),
    "NRL: New Zealand Warriors": _repeat("101010 000000"),
    "NRL: Newcastle Knights": _repeat("dd0000 0000bb"),
    "NRL: North Queensland Cowboys": _repeat("ffff00 000077 ffffff"),
    "NRL: Parramatta Eels": _repeat("ffcc00 0000bb"),
    "NRL: Penrith Panthers": _repeat("067588 000000"),
    "NRL: South Sydney Rabbitohs": _repeat("ee0000 008800"),
    "NRL: St George Illawarra Dragons": _repeat("ee0000 ffffff"),
    "NRL: Sydney Roosters": _repeat("ee0000 ffffff 000088"),
    "NRL: Wests Tigers": _repeat("ffffff f75811 000000"),
}
