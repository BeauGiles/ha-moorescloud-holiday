"""Tests for the config flow."""

from ipaddress import ip_address
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.moorescloud_holiday.const import DOMAIN
from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PASSWORD, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.setup import async_setup_component

from .conftest import HOSTNAME, FakeHoliday


def discovery(port: int) -> ZeroconfServiceInfo:
    """Return an mDNS announcement."""
    return ZeroconfServiceInfo(
        ip_address=ip_address("127.0.0.1"),
        ip_addresses=[ip_address("127.0.0.1")],
        hostname=f"{HOSTNAME}.local.",
        name=f"{HOSTNAME}._iotas._tcp.local.",
        port=port,
        type="_iotas._tcp.local.",
        properties={},
    )


async def test_user(hass: HomeAssistant, holiday: FakeHoliday) -> None:
    """Test adding a Holiday, after first getting the address wrong."""
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert flow["type"] is FlowResultType.FORM

    holiday.offline = True
    data = {CONF_HOST: " 127.0.0.1 ", CONF_PORT: holiday.port}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], data)
    assert flow["errors"] == {"base": "cannot_connect"}

    holiday.offline = False
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], data)
    assert flow["type"] is FlowResultType.CREATE_ENTRY
    assert flow["title"] == HOSTNAME
    assert flow["data"] == {CONF_HOST: "127.0.0.1", CONF_PORT: holiday.port}
    assert flow["result"].unique_id == HOSTNAME


async def test_user_duplicate(hass: HomeAssistant, holiday, entry) -> None:
    """Test that the same address can't be added twice."""
    flow = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data={CONF_HOST: "127.0.0.1", CONF_PORT: holiday.port},
    )
    assert flow["reason"] == "already_configured"


async def test_discovery(hass: HomeAssistant, holiday: FakeHoliday) -> None:
    """Test adding a discovered Holiday."""
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=discovery(holiday.port)
    )
    assert flow["step_id"] == "discovery_confirm"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert flow["type"] is FlowResultType.CREATE_ENTRY
    assert flow["result"].unique_id == HOSTNAME


async def test_discovery_not_a_holiday(hass: HomeAssistant, holiday) -> None:
    """Test ignoring another device that runs IoTAS."""
    holiday.local_device = "moorescloud.light"
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=discovery(holiday.port)
    )
    assert flow["reason"] == "cannot_connect"


async def test_discovery_updates_address(hass: HomeAssistant, holiday) -> None:
    """Test following a new IP address, but keeping a hostname."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=HOSTNAME, data={CONF_HOST: "10.0.0.9", CONF_PORT: 80}
    )
    entry.add_to_hass(hass)
    for host, expected in (("10.0.0.9", "127.0.0.1"), ("my-holiday", "my-holiday")):
        hass.config_entries.async_update_entry(
            entry, data={CONF_HOST: host, CONF_PORT: 80}
        )
        flow = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_ZEROCONF}, data=discovery(holiday.port)
        )
        assert flow["reason"] == "already_configured"
        assert entry.data[CONF_HOST] == expected


async def test_discovery_of_old_entry(hass: HomeAssistant, holiday) -> None:
    """Test that an entry from before the first release that is still offline isn't duplicated."""
    MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"{HOSTNAME}.local:80",
        data={CONF_HOST: f"{HOSTNAME}.local", CONF_PORT: 80},
    ).add_to_hass(hass)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=discovery(holiday.port)
    )
    assert flow["reason"] == "already_configured"


async def test_reconfigure(hass: HomeAssistant, holiday) -> None:
    """Test changing the address."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="10.0.0.9:80",
        data={CONF_HOST: "10.0.0.9", CONF_PORT: 80, "name": "Porch"},
    )
    entry.add_to_hass(hass)
    flow = await entry.start_reconfigure_flow(hass)
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_HOST: "127.0.0.1", CONF_PORT: holiday.port}
    )
    assert flow["reason"] == "reconfigure_successful"
    assert entry.unique_id == HOSTNAME
    assert entry.data == {
        CONF_HOST: "127.0.0.1",
        CONF_PORT: holiday.port,
        "name": "Porch",
    }
    await hass.async_block_till_done()


async def test_form_over_http(hass: HomeAssistant, hass_client, holiday) -> None:
    """Test that the frontend can show the form."""
    assert await async_setup_component(hass, "config", {})
    client = await hass_client()
    response = await client.post(
        "/api/config/config_entries/flow", json={"handler": DOMAIN}
    )
    assert response.status == 200
    schema = (await response.json())["data_schema"]
    assert [field["name"] for field in schema] == [CONF_HOST, CONF_PORT]
    assert [field["type"] for field in schema] == ["string", "integer"]


MAC = "aa:bb:cc:ab:1c:2d"


async def dhcp(hass: HomeAssistant):
    """Start a flow for a DHCP request."""
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(
            ip="127.0.0.1", hostname=HOSTNAME, macaddress=MAC.replace(":", "")
        ),
    )


@pytest.fixture
def default_port(holiday: FakeHoliday):
    """Let the fake Holiday stand in for one on port 80."""
    with patch(
        "custom_components.moorescloud_holiday.config_flow.DEFAULT_PORT", holiday.port
    ):
        yield


async def test_dhcp_new(hass: HomeAssistant, holiday, default_port) -> None:
    """Test adding a Holiday found by DHCP."""
    flow = await dhcp(hass)
    assert flow["step_id"] == "discovery_confirm"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert flow["data"][CONF_MAC] == MAC
    await hass.async_block_till_done()
    [device] = dr.async_entries_for_config_entry(
        dr.async_get(hass), flow["result"].entry_id
    )
    assert device.connections == {(dr.CONNECTION_NETWORK_MAC, MAC)}


async def test_dhcp_adds_mac(hass: HomeAssistant, holiday, entry, default_port) -> None:
    """Test learning the MAC address of an entry from before the first release."""
    assert (await dhcp(hass))["reason"] == "already_configured"
    assert entry.data[CONF_MAC] == MAC
    assert entry.data["name"] == "Holiday"
    assert entry.unique_id == HOSTNAME
    await hass.async_block_till_done()

    # Nothing changed, so the Holiday doesn't need to be asked again
    holiday.requests.clear()
    assert (await dhcp(hass))["reason"] == "already_configured"
    assert holiday.requests == []


async def test_dhcp_renamed(hass: HomeAssistant, holiday) -> None:
    """Test recognising a Holiday with a new name and IP address."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=HOSTNAME,
        data={CONF_HOST: "10.0.0.9", CONF_PORT: holiday.port, CONF_MAC: MAC},
    )
    entry.add_to_hass(hass)
    holiday.hostname = "Porch"
    assert (await dhcp(hass))["reason"] == "already_configured"
    assert entry.unique_id == "porch"
    assert entry.data[CONF_HOST] == "127.0.0.1"
    await hass.async_block_till_done()


async def test_ssh_password(hass: HomeAssistant, holiday, setup) -> None:
    """Test setting and clearing the SSH password, which keeps the MAC address."""
    hass.config_entries.async_update_entry(setup, data={**setup.data, CONF_MAC: MAC})
    address = {CONF_HOST: "127.0.0.1", CONF_PORT: holiday.port}
    for password in ({CONF_PASSWORD: "secret"}, {}):
        flow = await setup.start_reconfigure_flow(hass)
        flow = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {**address, **password}
        )
        assert flow["reason"] == "reconfigure_successful"
        await hass.async_block_till_done()
        assert setup.data == {**address, **password, "name": "Holiday", CONF_MAC: MAC}
