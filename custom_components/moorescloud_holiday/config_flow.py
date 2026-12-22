"""Config flow for the MooresCloud Holiday integration."""

from __future__ import annotations

from ipaddress import ip_address
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PASSWORD, CONF_PORT
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import DEFAULT_PORT, DOMAIN
from .holiday_api import HolidayAPI, HolidayAPIError, HolidayInfo

_LOGGER = logging.getLogger(__name__)

DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): cv.port,
    }
)
RECONFIGURE_SCHEMA = DATA_SCHEMA.extend(
    {
        vol.Optional(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        )
    }
)


def _is_ip_address(host: str) -> bool:
    try:
        ip_address(host)
    except ValueError:
        return False
    return True


class HolidayConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow for a Holiday."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise the flow."""
        self._host = ""
        self._port = DEFAULT_PORT
        self._mac: str | None = None
        self._title = ""

    async def _async_get_info(self, host: str, port: int) -> HolidayInfo:
        """Check that this is a Holiday, and return its details."""
        session = async_get_clientsession(self.hass)
        return await HolidayAPI(session, host, port).get_info()

    async def _async_try_get_info(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> HolidayInfo | None:
        try:
            return await self._async_get_info(
                user_input[CONF_HOST], user_input[CONF_PORT]
            )
        except HolidayAPIError as exc:
            _LOGGER.debug("Could not connect: %s", exc)
            errors["base"] = "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error connecting to the Holiday")
            errors["base"] = "unknown"
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up a Holiday from an address the user enters."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = {**user_input, CONF_HOST: user_input[CONF_HOST].strip()}
            self._async_abort_entries_match(user_input)
            if info := await self._async_try_get_info(user_input, errors):
                await self.async_set_unique_id(info.unique_id, raise_on_progress=False)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=info.name, data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(DATA_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle a Holiday that announced itself on the network."""
        self._host = discovery_info.host
        self._port = discovery_info.port or DEFAULT_PORT
        self._async_abort_entries_match({CONF_HOST: self._host, CONF_PORT: self._port})
        return await self._async_step_discovered()

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Handle a Holiday that was given an IP address.

        This is the only way to learn its MAC address, so also do this for a Holiday
        that is already set up.
        """
        self._host = discovery_info.ip
        self._mac = format_mac(discovery_info.macaddress)
        for entry in self._async_current_entries(include_ignore=False):
            if entry.data.get(CONF_MAC) == self._mac:
                self._port = entry.data.get(CONF_PORT, DEFAULT_PORT)
                if entry.data[CONF_HOST] == self._host:
                    return self.async_abort(reason="already_configured")
        return await self._async_step_discovered()

    async def _async_step_discovered(self) -> ConfigFlowResult:
        """Update the entry of a discovered Holiday, or offer to add it."""
        try:
            info = await self._async_get_info(self._host, self._port)
        except HolidayAPIError as exc:
            _LOGGER.debug("Ignoring discovered device: %s", exc)
            return self.async_abort(reason="cannot_connect")

        await self.async_set_unique_id(info.unique_id)
        if entry := self._find_entry(info):
            self._update_entry(entry, info)
            return self.async_abort(reason="already_configured")
        # The user may have chosen to ignore it
        self._abort_if_unique_id_configured()

        self._title = info.name
        self.context["title_placeholders"] = {"name": info.name}
        return await self.async_step_discovery_confirm()

    def _find_entry(self, info: HolidayInfo) -> ConfigEntry | None:
        """Find the entry of a discovered Holiday, by the most reliable match."""
        entries = self._async_current_entries(include_ignore=False)
        for entry in entries:
            if self._mac and entry.data.get(CONF_MAC) == self._mac:
                return entry
        for entry in entries:
            if entry.unique_id == info.unique_id:
                return entry
        # An entry from before the first release that hasn't been given its new unique ID yet
        for entry in entries:
            host = entry.data[CONF_HOST].lower().rstrip(".").removesuffix(".local")
            if ":" in (entry.unique_id or "") and host in (self._host, info.unique_id):
                return entry
        return None

    def _update_entry(self, entry: ConfigEntry, info: HolidayInfo) -> None:
        """Update what discovery found out about a Holiday."""
        data = dict(entry.data)
        if self._mac:
            data[CONF_MAC] = self._mac
        # Follow a changed IP address, but keep a hostname the user entered
        if _is_ip_address(data[CONF_HOST]):
            data |= {CONF_HOST: self._host, CONF_PORT: self._port}

        # The hostname is changed if someone renames the Holiday
        owner = self.hass.config_entries.async_entry_for_domain_unique_id(
            DOMAIN, info.unique_id
        )
        unique_id = info.unique_id if owner is None else entry.unique_id
        if self.hass.config_entries.async_update_entry(
            entry, data=data, unique_id=unique_id
        ):
            self.hass.config_entries.async_schedule_reload(entry.entry_id)

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask the user to confirm adding the discovered Holiday."""
        if user_input is not None:
            data = {CONF_HOST: self._host, CONF_PORT: self._port}
            if self._mac:
                data[CONF_MAC] = self._mac
            return self.async_create_entry(title=self._title, data=data)

        self._set_confirm_only()
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={"name": self._title, "host": self._host},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address or SSH password of a Holiday."""
        entry: ConfigEntry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = {**user_input, CONF_HOST: user_input[CONF_HOST].strip()}
            self._async_abort_entries_match(
                {key: user_input[key] for key in (CONF_HOST, CONF_PORT)}
            )
            if info := await self._async_try_get_info(user_input, errors):
                other = self.hass.config_entries.async_entry_for_domain_unique_id(
                    DOMAIN, info.unique_id
                )
                if other is not None and other.entry_id != entry.entry_id:
                    return self.async_abort(reason="already_configured")
                data = {**entry.data, **user_input}
                if not user_input.get(CONF_PASSWORD):
                    data.pop(CONF_PASSWORD, None)
                if entry.unique_id != info.unique_id:
                    # This may be another Holiday. Discovery will find its address.
                    data.pop(CONF_MAC, None)
                return self.async_update_reload_and_abort(
                    entry, unique_id=info.unique_id, data=data
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                RECONFIGURE_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )
