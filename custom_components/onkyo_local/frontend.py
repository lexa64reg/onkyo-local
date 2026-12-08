"""Serve the bundled dashboard card and register its resource once."""

import logging
from pathlib import Path
from urllib.parse import urlsplit

from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace import LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
CARD_PATH = f"/{DOMAIN}/onkyo-local-card.js"
_LEGACY_PATH = "/local/onkyo-local-card.js"


async def async_setup_card(hass: HomeAssistant) -> None:
    """Use a versioned resource so HACS upgrades also update the card."""
    integration = await async_get_integration(hass, DOMAIN)
    url = f"{CARD_PATH}?v={integration.version}"
    await hass.http.async_register_static_paths([
        StaticPathConfig(CARD_PATH, str(Path(__file__).parent / "www" / "onkyo-local-card.js"), False),
    ])
    resources = hass.data[LOVELACE_DATA].resources
    if not isinstance(resources, ResourceStorageCollection):
        _LOGGER.info("Add this dashboard module to lovelace.resources: %s", url)
        return
    await resources.async_get_info()  # Load storage before examining entries.
    matches = [item for item in resources.async_items()
               if urlsplit(item["url"]).path in (CARD_PATH, _LEGACY_PATH)]
    if not matches:
        await resources.async_create_item({"url": url, "res_type": "module"})
        return
    # Migrate this card's old /local resource and remove duplicate registrations
    # so both versions cannot define the same custom element on a fresh page.
    first, *duplicates = matches
    if first["url"] != url or first["type"] != "module":
        await resources.async_update_item(first["id"], {"url": url, "res_type": "module"})
    for duplicate in duplicates:
        await resources.async_delete_item(duplicate["id"])
