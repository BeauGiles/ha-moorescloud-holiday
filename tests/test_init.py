"""Tests for setup, the client, the switch, the button and diagnostics."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import asyncssh
import pytest
import yaml

from custom_components.moorescloud_holiday import diagnostics
from custom_components.moorescloud_holiday.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.template import Template

from .conftest import HOSTNAME

ROOT = Path(__file__).parent.parent
SWITCH = "switch.holiday_developer_mode"
BUTTON = "button.holiday_restart"
TEAM = "select.holiday_team_colours"
SPEED = "number.holiday_effect_speed"


async def test_setup(hass: HomeAssistant, setup) -> None:
    """Test that the old unique ID is replaced, and entities keep theirs."""
    assert setup.unique_id == HOSTNAME
    registry = er.async_get(hass)
    entries = er.async_entries_for_config_entry(registry, setup.entry_id)
    assert {entity.unique_id for entity in entries} == {
        f"{DOMAIN}_{setup.entry_id}{suffix}"
        for suffix in ("", "_devmode", "_effect_speed", "_reboot", "_team")
    }
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), setup.entry_id)
    assert device.name == "Holiday"
    assert device.sw_version == "1.0b4"


async def test_defaults(hass: HomeAssistant, entry) -> None:
    """Test that SSH controls are opt-in."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("light.holiday")
    assert not hass.states.get(SWITCH)
    assert not hass.states.get(BUTTON)


async def test_polling(hass: HomeAssistant, holiday, setup) -> None:
    """Test that the slow devmode request is not part of every poll."""
    holiday.requests.clear()
    await setup.runtime_data.async_refresh()
    assert holiday.requests == ["GET /iotas"]


async def test_not_ready(hass: HomeAssistant, holiday, entry) -> None:
    """Test retrying when the Holiday is offline."""
    holiday.offline = True
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unavailable(hass: HomeAssistant, holiday, setup) -> None:
    """Test that entities follow the connection."""
    for offline in (True, False):
        holiday.offline = offline
        await setup.runtime_data.async_refresh()
        await hass.async_block_till_done()
        for entity_id in ("light.holiday", TEAM, SPEED, SWITCH, BUTTON):
            assert (hass.states.get(entity_id).state == "unavailable") is offline


async def test_devmode(hass: HomeAssistant, holiday, setup) -> None:
    """Test the switch, for which the firmware replies with an empty body."""
    for action, state in (("turn_on", "on"), ("turn_off", "off")):
        await hass.services.async_call(
            "switch", action, {"entity_id": SWITCH}, blocking=True
        )
        assert holiday.devmode is (state == "on")
        assert hass.states.get(SWITCH).state == state


@pytest.mark.parametrize(
    ("connect_error", "run_error", "exit_status", "fails"),
    [
        (None, None, 0, False),
        (None, asyncssh.ConnectionLost("gone"), None, False),
        (None, None, 1, True),
        (asyncssh.PermissionDenied("no"), None, None, True),
        (OSError("refused"), None, None, True),
    ],
)
async def test_reboot(
    hass: HomeAssistant, holiday, setup, connect_error, run_error, exit_status, fails
) -> None:
    """Test the button."""
    holiday.devmode = True
    connection = MagicMock()
    connection.run = AsyncMock(
        side_effect=run_error,
        return_value=MagicMock(exit_status=exit_status, stderr="sudo failed"),
    )
    context = MagicMock()
    context.__aenter__ = AsyncMock(side_effect=connect_error, return_value=connection)
    context.__aexit__ = AsyncMock(return_value=False)
    with patch(
        "custom_components.moorescloud_holiday.button.asyncssh.connect",
        return_value=context,
    ):
        call = hass.services.async_call(
            "button", "press", {"entity_id": BUTTON}, blocking=True
        )
        if fails:
            with pytest.raises(HomeAssistantError):
                await call
        else:
            await call


async def test_reboot_without_devmode(hass: HomeAssistant, holiday, setup) -> None:
    """Test explaining why the button can't work."""
    with pytest.raises(ServiceValidationError, match="Developer Mode"):
        await hass.services.async_call(
            "button", "press", {"entity_id": BUTTON}, blocking=True
        )


async def test_devmode_after_offline(hass: HomeAssistant, holiday, setup) -> None:
    """Test that developer mode is read again once the Holiday is back."""
    coordinator = setup.runtime_data
    holiday.devmode = True
    await coordinator.async_refresh()
    assert coordinator.data.devmode is False
    holiday.offline = True
    await coordinator.async_refresh()
    holiday.offline = False
    await coordinator.async_refresh()
    assert coordinator.data.devmode is True


async def test_diagnostics(hass: HomeAssistant, setup) -> None:
    """Test that diagnostics don't include the address."""
    result = await diagnostics.async_get_config_entry_diagnostics(hass, setup)
    assert result["version"] == "1.0b4"
    assert "127.0.0.1" not in json.dumps(result)
    assert HOSTNAME not in json.dumps(result)


def test_translations_match() -> None:
    """Test that the English translation is up to date."""
    path = ROOT / "custom_components" / DOMAIN
    assert (path / "strings.json").read_text() == (
        path / "translations/en.json"
    ).read_text()


async def test_examples(hass: HomeAssistant) -> None:
    """Test that every example loads, and the flag has 50 colours."""
    examples = yaml.safe_load((ROOT / "examples/automations.yaml").read_text())
    assert len(examples["automation"]) == 4
    [step] = examples["script"]["holiday_aussie_flag"]["sequence"]
    lights = Template(step["data"]["lights"], hass).async_render()
    assert len(lights) == 50
    assert lights[:4] == ["#00008b", "#ff0000", "#ffffff", "#00008b"]
