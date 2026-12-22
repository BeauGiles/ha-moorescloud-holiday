"""Fixtures, including a fake Holiday that behaves like the published firmware."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import PropertyMock, patch

from aiohttp import web
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.moorescloud_holiday.const import DOMAIN
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant

BASE = "/iotas/0.1/device/moorescloud.holiday/localhost/"
HOSTNAME = "holiday-ab1c2d"


class FakeHoliday(asyncio.DatagramProtocol):
    """An HTTP and UDP server on localhost."""

    def __init__(self) -> None:
        """Initialise the server."""
        self.port = 0
        self.udp_port = 0
        self.hostname = HOSTNAME
        self.local_device = "moorescloud.holiday"
        self.lights: list[str] = []
        # Only the last rainbow that was started can be stopped
        self.rainbow = False
        self.lost_rainbows = 0
        self.devmode = False
        self.frames: list[bytes] = []
        self.requests: list[str] = []
        self.offline = False
        self.reject = False

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        """Store a frame."""
        self.frames.append(data)

    async def handle(self, request: web.Request) -> web.Response:
        """Answer like bottle does, with JSON labelled as HTML."""
        endpoint = request.path.removeprefix(BASE)
        self.requests.append(f"{request.method} {endpoint}")
        if self.offline:
            return web.Response(status=500)
        body = await request.json() if request.method == "PUT" else {}
        match request.method, endpoint:
            case "GET", "devmode":
                reply = {"devmode": self.devmode}
            case "PUT", "devmode":
                self.devmode = body["devmode"]
                return web.Response()  # The firmware sends an empty body here
            case "GET", "/iotas":
                # As returned by a real Holiday
                reply = {
                    "apis": [],
                    "ip": "127.0.0.1",
                    "local_device": self.local_device,
                    "version": "1.0b4",
                    "host_name": self.hostname,
                    "local_name": "localhost",
                }
            case "PUT", "rainbow":
                self.lost_rainbows += self.rainbow and body["isStart"]
                self.rainbow = body["isStart"]
                reply = {"success": True}
            case "PUT", "setlights":
                if not self.reject:
                    self.lights = body["lights"]
                reply = {"value": not self.reject}
            case _:
                return web.Response(status=404)
        return web.Response(text=json.dumps(reply), content_type="text/html")


@pytest.fixture(autouse=True)
async def _finish_background_work(hass: HomeAssistant):
    """Let a scheduled reload finish before Home Assistant is stopped."""
    yield
    await hass.async_block_till_done()


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration."""


@pytest.fixture
async def holiday(socket_enabled: None):
    """Run a fake Holiday."""
    fake = FakeHoliday()
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", fake.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    fake.port = site._server.sockets[0].getsockname()[1]
    transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
        lambda: fake, local_addr=("127.0.0.1", 0)
    )
    fake.udp_port = transport.get_extra_info("sockname")[1]
    with patch(
        "custom_components.moorescloud_holiday.holiday_api.UDP_PORT", fake.udp_port
    ):
        yield fake
    transport.close()
    await runner.cleanup()


@pytest.fixture
def entry(hass: HomeAssistant, holiday: FakeHoliday) -> MockConfigEntry:
    """Return an entry for the fake Holiday, as made before the first release."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Holiday",
        unique_id=f"127.0.0.1:{holiday.port}",
        data={CONF_HOST: "127.0.0.1", CONF_PORT: holiday.port, "name": "Holiday"},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> MockConfigEntry:
    """Set up the entry, with every entity enabled."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        new_callable=PropertyMock(return_value=True),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    yield entry
    if entry.state.recoverable:
        await hass.config_entries.async_unload(entry.entry_id)
