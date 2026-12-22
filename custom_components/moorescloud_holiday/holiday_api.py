"""Client for the MooresCloud Holiday.

Two interfaces are used:

* The IoTAS REST API (HTTP) for anything that should be confirmed by the device.
* The Secret API (UDP) for animation frames. It is fast, but never acknowledged.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
import logging
import socket
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

NUM_GLOBES = 50
UDP_PORT = 9988
TIMEOUT = aiohttp.ClientTimeout(total=10)

DEVICE_PATH = "/iotas/0.1/device/moorescloud.holiday/localhost/"

# The Secret API ignores the header, but rejects packets that are not 160 bytes
_UDP_HEADER = bytes(10)

type RGB = tuple[int, int, int]
type Frame = list[RGB]


class HolidayAPIError(Exception):
    """The Holiday could not be reached, or did not accept a request."""


@dataclass(frozen=True, slots=True)
class HolidayInfo:
    """Details of a Holiday."""

    # The hostname, which the web interface shows as the device name
    name: str
    version: str | None

    @property
    def unique_id(self) -> str:
        """Return an ID for the Holiday.

        The API has no serial number or MAC address. The hostname is "holiday-" and
        part of the MAC address, unless it was changed in the web interface.
        """
        return self.name.lower()


class HolidayStream(asyncio.DatagramProtocol):
    """An open UDP connection to the Secret API."""

    def __init__(self) -> None:
        """Initialise the stream."""
        self._transport: asyncio.DatagramTransport | None = None
        self._error_logged = False

    def connection_made(self, transport: asyncio.DatagramTransport) -> None:
        """Store the transport."""
        self._transport = transport

    def error_received(self, exc: Exception) -> None:
        """Log the first delivery error. The coordinator tracks availability."""
        if not self._error_logged:
            self._error_logged = True
            _LOGGER.debug("Error sending UDP frame: %s", exc)

    def send(self, frame: Sequence[RGB]) -> None:
        """Send one frame of 50 colours."""
        if len(frame) != NUM_GLOBES:
            raise ValueError(f"Expected {NUM_GLOBES} colours, got {len(frame)}")
        if self._transport is not None and not self._transport.is_closing():
            self._transport.sendto(
                _UDP_HEADER + bytes(channel for colour in frame for channel in colour)
            )

    def close(self) -> None:
        """Close the connection."""
        if self._transport is not None:
            self._transport.close()


class HolidayAPI:
    """Async client for one Holiday."""

    def __init__(self, session: aiohttp.ClientSession, host: str, port: int) -> None:
        """Initialise the client."""
        self._session = session
        self._host = host
        self._base = f"http://{host}:{port}"

    async def _request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        url = self._base + path
        try:
            async with self._session.request(
                method, url, json=payload, timeout=TIMEOUT
            ) as resp:
                if resp.status != 200:
                    raise HolidayAPIError(f"HTTP {resp.status} from {url}")
                # The firmware does not send a JSON content type
                data = await resp.json(content_type=None)
        except TimeoutError as exc:
            raise HolidayAPIError(f"Timeout from {url}") from exc
        except aiohttp.ClientError as exc:
            raise HolidayAPIError(f"Connection error to {url}: {exc}") from exc
        except ValueError as exc:
            raise HolidayAPIError(f"Invalid response from {url}") from exc

        # Some requests, such as setting devmode, succeed with an empty body
        if data is None:
            return {}
        if not isinstance(data, dict):
            raise HolidayAPIError(f"Unexpected response from {url}")
        return data

    async def _put(self, endpoint: str, payload: dict[str, Any]) -> None:
        data = await self._request("PUT", DEVICE_PATH + endpoint, payload)
        if data.get("value") is False or data.get("success") is False:
            raise HolidayAPIError(f"The Holiday rejected the {endpoint} request")

    async def get_info(self) -> HolidayInfo:
        """Return the Holiday's details, after checking that it is one."""
        data = await self._request("GET", "/iotas")
        name = data.get("host_name")
        if data.get("local_device") != "moorescloud.holiday" or not name:
            raise HolidayAPIError(f"{self._host} is not a Holiday")
        return HolidayInfo(name=str(name), version=data.get("version"))

    async def set_lights(self, frame: Sequence[RGB]) -> None:
        """Set the colour of each globe."""
        if len(frame) != NUM_GLOBES:
            raise ValueError(f"Expected {NUM_GLOBES} colours, got {len(frame)}")
        await self._put(
            "setlights", {"lights": [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in frame]}
        )

    async def set_rainbow(self, running: bool) -> None:
        """Start or stop the rainbow app that runs on the Holiday."""
        await self._put("rainbow", {"isStart": running})

    async def get_devmode(self) -> bool:
        """Return whether developer mode (SSH) is enabled."""
        data = await self._request("GET", DEVICE_PATH + "devmode")
        return bool(data.get("devmode"))

    async def set_devmode(self, enabled: bool) -> None:
        """Enable or disable developer mode (SSH)."""
        await self._put("devmode", {"devmode": enabled})

    async def open_stream(self) -> HolidayStream:
        """Open a UDP connection for sending animation frames."""
        try:
            _, stream = await asyncio.get_running_loop().create_datagram_endpoint(
                HolidayStream,
                remote_addr=(self._host, UDP_PORT),
                family=socket.AF_INET,
            )
        except OSError as exc:
            raise HolidayAPIError(
                f"Could not open a UDP connection to {self._host}: {exc}"
            ) from exc
        return stream
