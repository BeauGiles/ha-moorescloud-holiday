"""Tests for how the API client reports problems."""

from unittest.mock import patch

import aiohttp
import pytest

from custom_components.moorescloud_holiday.holiday_api import (
    HolidayAPI,
    HolidayAPIError,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession


class Reply:
    """A response, or a failure to get one."""

    def __init__(self, data: object) -> None:
        """Store what the body holds."""
        self.status = 200
        self._data = data

    async def __aenter__(self):
        """Return the response."""
        return self

    async def __aexit__(self, *_: object) -> None:
        """Do nothing."""

    async def json(self, content_type: str | None) -> object:
        """Return or raise the body."""
        if isinstance(self._data, Exception):
            raise self._data
        return self._data


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (TimeoutError(), "Timeout"),
        (aiohttp.ClientError("reset"), "Connection error"),
        (ValueError(), "Invalid response"),
        ([], "Unexpected response"),
        ({"local_device": "moorescloud.holiday"}, "not a Holiday"),
    ],
)
async def test_problems(hass: HomeAssistant, data: object, message: str) -> None:
    """Test that every problem becomes the same kind of error."""
    session = async_get_clientsession(hass)
    api = HolidayAPI(session, "127.0.0.1", 80)
    with (
        patch.object(session, "request", return_value=Reply(data)),
        pytest.raises(HolidayAPIError, match=message),
    ):
        await api.get_info()


async def test_udp_unavailable(hass: HomeAssistant) -> None:
    """Test a hostname that can't be found."""
    api = HolidayAPI(async_get_clientsession(hass), "holiday", 80)
    with (
        patch.object(hass.loop, "create_datagram_endpoint", side_effect=OSError),
        pytest.raises(HolidayAPIError, match="UDP"),
    ):
        await api.open_stream()
