"""Photo source: any Home Assistant media-source folder."""

from __future__ import annotations

import asyncio
import logging
import time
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
    FOLDER_BROWSE_TIMEOUT,
    FOLDER_LIST_BUDGET,
    FOLDER_SKIP_SOURCES,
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


async def _browse(hass: HomeAssistant, content_id: str | None):
    async with asyncio.timeout(FOLDER_BROWSE_TIMEOUT):
        return await media_source.async_browse_media(hass, content_id)


async def async_list_folders(hass: HomeAssistant) -> dict[str, str]:
    """Expandable nodes below the media-source root: content id -> title path.

    Each media source is walked on its own, concurrently, with its own limit,
    so one slow or large source cannot hold up or crowd out the others. A
    source still walking when the budget runs out keeps what it found so far.
    """
    try:
        root = await _browse(hass, None)
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Cannot browse the media sources: %s", err)
        return {}

    async def walk(
        found: dict[str, str], content_id: str, path: str, depth: int
    ) -> None:
        if depth > FOLDER_BROWSE_DEPTH or len(found) >= FOLDER_BROWSE_LIMIT:
            return
        try:
            node = await _browse(hass, content_id)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Cannot browse %s: %s", content_id, err)
            return
        for child in node.children or []:
            if not child.can_expand or len(found) >= FOLDER_BROWSE_LIMIT:
                continue
            child_path = f"{path} / {child.title}"
            found[child.media_content_id] = child_path
            await walk(found, child.media_content_id, child_path, depth + 1)

    per_source: list[tuple[str, dict[str, str]]] = []
    tasks: dict[asyncio.Task, str] = {}
    for child in root.children or []:
        cid = child.media_content_id
        if not child.can_expand or cid.startswith(FOLDER_SKIP_SOURCES):
            continue
        found = {cid: str(child.title)}
        per_source.append((cid, found))
        tasks[asyncio.create_task(walk(found, cid, str(child.title), 2))] = cid

    start = time.monotonic()
    if tasks:
        _done, pending = await asyncio.wait(tasks, timeout=FOLDER_LIST_BUDGET)
        for task in pending:
            _LOGGER.info(
                "Folder list: %s took over %s s; showing its folders found so far",
                tasks[task],
                FOLDER_LIST_BUDGET,
            )
            task.cancel()
        if pending:
            await asyncio.wait(pending)
    _LOGGER.debug("Folder list built in %.1f s", time.monotonic() - start)

    folders: dict[str, str] = {}
    for _cid, found in per_source:
        folders.update(found)
    return folders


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
    except aiohttp.ClientResponseError as err:
        raise HomeAssistantError(_http_error(asset_id, err.status)) from err
    except (aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(
            f"Cannot download {asset_id}: {type(err).__name__}"
        ) from err


def _http_error(asset_id: str, status: int) -> str:
    # The URL is not included: it carries a signed access token.
    msg = f"Cannot download {asset_id}: HTTP {status}"
    if asset_id.startswith("media-source://immich/") and status in (401, 403, 404):
        msg += (
            ". Check that the Immich API key has the asset.view and"
            " asset.download permissions"
        )
    return msg
