"""Config flow, reauth, reconfigure, and options flow for TP-Link Tapo S200D Button (CTP)."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from kasa import Credentials, Discover
from kasa.exceptions import AuthenticationError, KasaException
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_HOST,
    CONF_METADATA_INTERVAL,
    CONF_PAGE_SIZE,
    CONF_PASSWORD,
    CONF_POLL_INTERVAL,
    CONF_USERNAME,
    DEFAULT_METADATA_INTERVAL,
    DEFAULT_PAGE_SIZE,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    MAX_POLL_INTERVAL,
    MIN_POLL_INTERVAL,
    SUPPORTED_MODELS,
)

_LOGGER = logging.getLogger(__name__)


async def _validate_hub_connection(
    host: str, username: str, password: str
) -> dict[str, Any]:
    """Connect to the Tapo Hub and return hub metadata and button count."""
    creds = Credentials(username, password)
    hub = await Discover.discover_single(host, credentials=creds)
    try:
        await hub.update()
        children = getattr(hub, "children", []) or []
        buttons = [
            c
            for c in children
            if any(
                str(getattr(c, "model", "") or "").upper().startswith(prefix)
                for prefix in SUPPORTED_MODELS
            )
        ]
        return {
            "device_id": str(getattr(hub, "device_id", "") or host),
            "alias": str(getattr(hub, "alias", "") or f"Tapo Hub ({host})"),
            "model": str(getattr(hub, "model", "") or "H100"),
            "button_count": len(buttons),
            "total_children": len(children),
        }
    finally:
        try:
            await hub.disconnect()
        except Exception:  # noqa: BLE001
            pass


class TapoS200DConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for TP-Link Tapo S200D Button (CTP)."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]
            poll_interval = float(
                user_input.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
            )

            try:
                info = await _validate_hub_connection(host, username, password)
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except (KasaException, OSError, TimeoutError):
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error validating Tapo Hub at %s", host)
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(info["device_id"])
                self._abort_if_unique_id_configured()

                title = f"{info['alias']} ({host})"
                return self.async_create_entry(
                    title=title,
                    data={
                        CONF_HOST: host,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                    },
                    options={
                        CONF_POLL_INTERVAL: poll_interval,
                        CONF_METADATA_INTERVAL: DEFAULT_METADATA_INTERVAL,
                        CONF_PAGE_SIZE: DEFAULT_PAGE_SIZE,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST,
                    default=(user_input or {}).get(CONF_HOST, ""),
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT)),
                vol.Required(
                    CONF_USERNAME,
                    default=(user_input or {}).get(CONF_USERNAME, ""),
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
                vol.Required(CONF_PASSWORD): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Optional(
                    CONF_POLL_INTERVAL,
                    default=(user_input or {}).get(
                        CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_POLL_INTERVAL,
                        max=MAX_POLL_INTERVAL,
                        step=0.1,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication when Tapo credentials expire or change."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm updated Tapo credentials."""
        reauth_entry = self._get_reauth_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            host = reauth_entry.data[CONF_HOST]
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]
            try:
                await _validate_hub_connection(host, username, password)
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except (KasaException, OSError, TimeoutError):
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during reauth for %s", host)
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_USERNAME,
                    default=reauth_entry.data.get(CONF_USERNAME, ""),
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
                vol.Required(CONF_PASSWORD): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            errors=errors,
            description_placeholders={"host": reauth_entry.data[CONF_HOST]},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow changing hub IP or credentials without recreating entities."""
        reconfigure_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]
            try:
                info = await _validate_hub_connection(host, username, password)
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except (KasaException, OSError, TimeoutError):
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during reconfigure for %s", host)
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(info["device_id"])
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    title=f"{info['alias']} ({host})",
                    data_updates={
                        CONF_HOST: host,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST,
                    default=reconfigure_entry.data.get(CONF_HOST, ""),
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT)),
                vol.Required(
                    CONF_USERNAME,
                    default=reconfigure_entry.data.get(CONF_USERNAME, ""),
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
                vol.Required(CONF_PASSWORD): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return TapoS200DOptionsFlow(config_entry)


class TapoS200DOptionsFlow(OptionsFlow):
    """Handle options for TP-Link Tapo S200D Button (CTP)."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize options flow."""
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage polling and metadata intervals."""
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data={
                    CONF_POLL_INTERVAL: float(user_input[CONF_POLL_INTERVAL]),
                    CONF_METADATA_INTERVAL: int(user_input[CONF_METADATA_INTERVAL]),
                    CONF_PAGE_SIZE: int(user_input[CONF_PAGE_SIZE]),
                },
            )

        opts = self._config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_POLL_INTERVAL,
                    default=float(opts.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_POLL_INTERVAL,
                        max=MAX_POLL_INTERVAL,
                        step=0.1,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_METADATA_INTERVAL,
                    default=int(
                        opts.get(CONF_METADATA_INTERVAL, DEFAULT_METADATA_INTERVAL)
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=15,
                        max=600,
                        step=5,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_PAGE_SIZE,
                    default=int(opts.get(CONF_PAGE_SIZE, DEFAULT_PAGE_SIZE)),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=5,
                        max=50,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                    )
                ),
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)
