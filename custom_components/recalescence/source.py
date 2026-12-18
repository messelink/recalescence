"""Photo source: any Home Assistant media-source folder."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import aiohttp

from homeassistant.components import media_source
from homeassistant.components.media_player import async_process_play_media_url
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    DOWNLOAD_TIMEOUT,
    FOLDER_BROWSE_DEPTH,
    FOLDER_BROWSE_LIMIT,
    IMAGE_EXTENSIONS,
    MAX_DOWNLOAD_BYTES,
)

_LOGGER = logging.getLogger(__name__)
_LOCAL_PREFIX = "media-source://media_source"
_UNSUPPORTED = ("heic", "heif")


@dataclass(frozen=True, slots=True)
class Photo:
    """One photo in a media-source folder."""

    asset_id: str
    filename: str


def _is_image(child) -> bool:
    ctype = str(child.media_content_type or "")
    if child.can_expand:
        return False
    if child.media_content_id.startswith(_LOCAL_PREFIX):
        return str(child.title or child.media_content_id).lower().endswith(
            IMAGE_EXTENSIONS
        )
    if any(u in ctype.lower() for u in _UNSUPPORTED):
        return False
    return ctype.startswith("image/") or str(child.media_class) == "image"


async def async_list_images(hass: HomeAssistant, folder: str) -> list[Photo]:
    """Images directly inside a folder (not recursive)."""
    try:
        node = await media_source.async_browse_media(hass, folder)
    except HomeAssistantError:
        raise
    except Exception as err:  # noqa: BLE001 - sources raise assorted errors
        raise HomeAssistantError(f"Cannot browse {folder}: {err}") from err
    return [
        Photo(c.media_content_id, str(c.title or c.media_content_id))
        for c in (node.children or [])
        if _is_image(c)
    ]


async def async_list_folders(hass: HomeAssistant) -> dict[str, str]:
    """Expandable nodes below the media-source root: content id -> title path."""
    found: dict[str, str] = {}

    async def walk(content_id: str | None, path: str, depth: int) -> None:
        if depth > FOLDER_BROWSE_DEPTH or len(found) >= FOLDER_BROWSE_LIMIT:
            return
        try:
            node = await media_source.async_browse_media(hass, content_id)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Cannot browse %s: %s", content_id, err)
            return
        for child in node.children or []:
            if not child.can_expand or len(found) >= FOLDER_BROWSE_LIMIT:
                continue
            child_path = f"{path} / {child.title}" if path else str(child.title)
            found[child.media_content_id] = child_path
            await walk(child.media_content_id, child_path, depth + 1)

    await walk(None, "", 1)
    return found


def _read_file(path: Path) -> bytes:
    if path.stat().st_size > MAX_DOWNLOAD_BYTES:
        raise HomeAssistantError(f"{path.name} is too large")
    return path.read_bytes()


async def async_fetch_bytes(hass: HomeAssistant, asset_id: str) -> bytes:
    """Return the bytes of one media-source item."""
    play = await media_source.async_resolve_media(hass, asset_id, None)
    if play.path is not None:
        return await hass.async_add_executor_job(_read_file, play.path)

    url = async_process_play_media_url(hass, play.url)
    session = async_get_clientsession(hass)
    try:
        async with session.get(
            url, timeout=aiohttp.ClientTimeout(total=DOWNLOAD_TIMEOUT)
        ) as resp:
            resp.raise_for_status()
            if (resp.content_length or 0) > MAX_DOWNLOAD_BYTES:
                raise HomeAssistantError("photo is too large")
            data = bytearray()
            async for chunk in resp.content.iter_chunked(65536):
                data += chunk
                if len(data) > MAX_DOWNLOAD_BYTES:
                    raise HomeAssistantError("photo is too large")
            return bytes(data)
    except (aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(f"Cannot download {asset_id}: {err}") from err
