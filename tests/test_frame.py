"""Photo source, options flow, next/pin, rotation, view and cleanup."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components import media_source
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.recalescence import source
from custom_components.recalescence.const import DOMAIN

from .fixtures.gen import FIXTURES

TOKEN = "t0ken-for-tests"
H = {"X-Frame-Token": TOKEN}
FOLDER = "media-source://media_source/local/photos"


@pytest.fixture
def media(hass: HomeAssistant, tmp_path: Path) -> Path:
    """A real local media folder with 3 images and some non-images."""
    hass.config.config_dir = str(tmp_path / "config")
    photos = tmp_path / "media" / "photos"
    photos.mkdir(parents=True)
    for n, name in enumerate(("gradient", "bars", "pattern")):
        FIXTURES[name]().convert("RGB").resize((120, 160)).save(photos / f"{n}.jpg")
    (photos / "notes.txt").write_text("x")
    (photos / "pic.heic").write_bytes(b"x")
    (photos / "sub").mkdir()
    hass.config.media_dirs = {"local": str(tmp_path / "media")}
    return photos


async def _setup(hass, options=None, frame_id="porch") -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=frame_id,
        data={"name": frame_id, "frame_id": frame_id, "token": TOKEN},
        options={"media_folder": FOLDER} if options is None else options,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _call(hass, service, entry):
    await hass.services.async_call(
        DOMAIN, service, {"config_entry_id": entry.entry_id}, blocking=True
    )


def _frame(hass, entry):
    return hass.data[DOMAIN]["entries"][entry.entry_id]


# listing


async def test_list_local_images_filters(hass, media) -> None:
    await _setup(hass)
    photos = await source.async_list_images(hass, FOLDER)
    assert sorted(p.filename for p in photos) == ["0.jpg", "1.jpg", "2.jpg"]


async def test_list_mocked_source_filters(hass) -> None:
    def child(cid, ctype, title, expand=False, cls="image"):
        return SimpleNamespace(
            media_content_id=cid,
            media_content_type=ctype,
            title=title,
            can_expand=expand,
            media_class=cls,
        )

    node = SimpleNamespace(
        children=[
            child("media-source://immich/a", "image/jpeg", "a.jpg"),
            child("media-source://immich/b", "image/heic", "b.heic"),
            child("media-source://immich/c", "video/mp4", "c.mp4", cls="video"),
            child("media-source://immich/d", "", "d", expand=True, cls="directory"),
            child("media-source://immich/e", "", "e", cls="image"),
        ]
    )
    with patch.object(media_source, "async_browse_media", AsyncMock(return_value=node)):
        photos = await source.async_list_images(hass, "media-source://immich/x")
    assert [p.asset_id for p in photos] == [
        "media-source://immich/a",
        "media-source://immich/e",
    ]


async def test_fetch_local_and_remote(hass, media) -> None:
    await _setup(hass)
    data = await source.async_fetch_bytes(hass, FOLDER + "/0.jpg")
    assert data == (media / "0.jpg").read_bytes()

    class Resp:
        content_length = 3

        def raise_for_status(self):
            pass

        class content:
            @staticmethod
            async def iter_chunked(_n):
                yield b"abc"

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    session = SimpleNamespace(get=lambda url, **kw: Resp())
    play = media_source.PlayMedia("/immich/x", "image/jpeg")
    with (
        patch.object(media_source, "async_resolve_media", AsyncMock(return_value=play)),
        patch.object(source, "async_get_clientsession", return_value=session),
        patch.object(source, "async_process_play_media_url", return_value="http://h/x"),
    ):
        assert await source.async_fetch_bytes(hass, "media-source://immich/x") == b"abc"
        with patch.object(source, "MAX_DOWNLOAD_BYTES", 2), pytest.raises(
            HomeAssistantError
        ):
            await source.async_fetch_bytes(hass, "media-source://immich/x")


async def test_list_folders(hass, media) -> None:
    await _setup(hass)
    folders = await source.async_list_folders(hass)
    assert folders[FOLDER].endswith("photos")
    assert FOLDER + "/sub" in folders


async def test_list_folders_reaches_immich_albums(hass) -> None:
    """Immich albums sit four levels down; they are listed but not browsed themselves."""

    def node(cid, title, children=(), expand=True):
        return SimpleNamespace(media_content_id=cid, title=title, can_expand=expand, children=list(children))

    tree = {
        None: node(None, "root", [node("ms://immich", "Immich")]),
        "ms://immich": node("ms://immich", "Immich", [node("ms://immich/u", "User")]),
        "ms://immich/u": node("ms://immich/u", "User", [node("ms://immich/u/albums", "albums")]),
        "ms://immich/u/albums": node(
            "ms://immich/u/albums", "albums", [node("ms://immich/u/albums/frame", "Frame")]
        ),
    }
    browsed: list = []

    async def browse(_hass, content_id):
        browsed.append(content_id)
        return tree[content_id]

    with patch.object(source.media_source, "async_browse_media", side_effect=browse):
        folders = await source.async_list_folders(hass)

    assert folders["ms://immich/u/albums/frame"] == "Immich / User / albums / Frame"
    assert "ms://immich/u/albums/frame" not in browsed


async def test_list_folders_slow_and_skipped_sources(hass) -> None:
    """A slow source is cut off at the budget; others still list; radio is skipped."""
    import asyncio

    def node(cid, title, children=(), expand=True):
        return SimpleNamespace(media_content_id=cid, title=title, can_expand=expand, children=list(children))

    tree = {
        None: node(None, "root", [
            node("media-source://radio_browser", "Radio"),
            node("ms://slow", "Slow"),
            node("ms://fast", "Fast"),
        ]),
        "ms://fast": node("ms://fast", "Fast", [node("ms://fast/a", "A")]),
        "ms://fast/a": node("ms://fast/a", "A"),
        "ms://slow": node("ms://slow", "Slow", [node("ms://slow/b", "B")]),
    }
    browsed: list = []

    async def browse(_hass, content_id):
        browsed.append(content_id)
        if content_id == "ms://slow/b":
            await asyncio.sleep(10)
        return tree[content_id]

    with (
        patch.object(source.media_source, "async_browse_media", side_effect=browse),
        patch.object(source, "FOLDER_LIST_BUDGET", 0.2),
    ):
        folders = await source.async_list_folders(hass)

    assert folders == {
        "ms://slow": "Slow",
        "ms://slow/b": "Slow / B",
        "ms://fast": "Fast",
        "ms://fast/a": "Fast / A",
    }
    assert "media-source://radio_browser" not in browsed


async def test_fetch_immich_http_error_hint(hass) -> None:
    import aiohttp

    class Resp:
        def raise_for_status(self):
            raise aiohttp.ClientResponseError(
                SimpleNamespace(real_url="http://h/immich/x?authSig=secret"), (), status=404
            )

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    session = SimpleNamespace(get=lambda url, **kw: Resp())
    play = media_source.PlayMedia("/immich/x", "image/jpeg")
    with (
        patch.object(media_source, "async_resolve_media", AsyncMock(return_value=play)),
        patch.object(source, "async_get_clientsession", return_value=session),
        patch.object(source, "async_process_play_media_url", return_value="http://h/x"),
        pytest.raises(HomeAssistantError) as exc,
    ):
        await source.async_fetch_bytes(hass, "media-source://immich/x")
    assert "HTTP 404" in str(exc.value)
    assert "asset.view" in str(exc.value)
    assert "authSig" not in str(exc.value)


# options flow


async def test_options_flow(hass, media) -> None:
    entry = await _setup(hass, options={})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    values = [o["value"] for o in result["data_schema"].schema["media_folder"].config["options"]]
    assert FOLDER in values

    # a folder without images is rejected
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"media_folder": FOLDER + "/sub", "rotation_time": "07:30:00"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"media_folder": "no_images"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"media_folder": FOLDER, "rotation_time": "07:30:00"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"media_folder": FOLDER, "rotation_time": "07:30:00"}


async def test_options_flow_unbrowsable(hass, media) -> None:
    entry = await _setup(hass, options={})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch(
        "custom_components.recalescence.config_flow.async_list_images",
        AsyncMock(side_effect=HomeAssistantError("gone")),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"media_folder": FOLDER, "rotation_time": "06:00:00"}
        )
    assert result["errors"] == {"media_folder": "cannot_browse"}


# next / pin


async def test_next_no_repeat_and_history_reset(hass, media) -> None:
    entry = await _setup(hass)
    frame = _frame(hass, entry)
    seen = []
    for _ in range(3):
        await _call(hass, "next", entry)
        seen.append(frame.store.asset_id)
    assert len(set(seen)) == 3
    assert frame.store.version == 3
    assert sorted(frame.store.history) == sorted(seen)

    await _call(hass, "next", entry)  # cycle done: history resets, no immediate repeat
    assert frame.store.asset_id != seen[-1]
    assert frame.store.history == [seen[-1], frame.store.asset_id]
    assert frame.store.version == 4


async def test_next_retries_bad_file(hass, media) -> None:
    (media / "0.jpg").write_bytes(b"not an image")
    (media / "1.jpg").write_bytes(b"not an image")
    entry = await _setup(hass)
    await _call(hass, "next", entry)
    assert _frame(hass, entry).store.asset_id.endswith("/2.jpg")


async def test_next_all_bad_raises(hass, media) -> None:
    for n in range(3):
        (media / f"{n}.jpg").write_bytes(b"bad")
    entry = await _setup(hass)
    with pytest.raises(HomeAssistantError, match="None of the 3 photos.*Last error"):
        await _call(hass, "next", entry)
    assert _frame(hass, entry).store.version == 0


async def test_next_without_folder_or_images(hass, media) -> None:
    entry = await _setup(hass, options={})
    with pytest.raises(HomeAssistantError):
        await _call(hass, "next", entry)
    entry2 = await _setup(
        hass, options={"media_folder": FOLDER + "/sub"}, frame_id="other"
    )
    with pytest.raises(HomeAssistantError):
        await _call(hass, "next", entry2)


async def test_pin_unpin_and_next_clears_pin(hass, media) -> None:
    entry = await _setup(hass)
    frame = _frame(hass, entry)
    await _call(hass, "pin", entry)
    assert frame.store.pinned is True
    assert frame.store.version == 0  # pin only sets the flag
    await _call(hass, "unpin", entry)
    assert frame.store.pinned is False
    await _call(hass, "pin", entry)
    await _call(hass, "next", entry)
    assert frame.store.pinned is False


async def test_service_unknown_entry(hass, media) -> None:
    await _setup(hass)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "next", {"config_entry_id": "nope"}, blocking=True
        )


# rotation


async def test_rotation_fires_at_time_and_skips_when_pinned(hass, media) -> None:
    entry = await _setup(hass, options={"media_folder": FOLDER, "rotation_time": "06:00:00"})
    frame = _frame(hass, entry)
    now = dt_util.now()
    fire = now.replace(hour=6, minute=0, second=0, microsecond=0)
    if fire <= now:
        fire += timedelta(days=1)

    await frame.async_set_pinned(True)
    with patch.object(type(frame), "async_next", AsyncMock()) as nxt:
        async_fire_time_changed(hass, fire)
        await hass.async_block_till_done()
        nxt.assert_not_called()

        await frame.async_set_pinned(False)
        async_fire_time_changed(hass, fire + timedelta(days=1))
        await hass.async_block_till_done()
        nxt.assert_called_once()


async def test_rotation_unsubscribed_on_unload(hass, media) -> None:
    entry = await _setup(hass)
    frame = _frame(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    with patch.object(type(frame), "async_next", AsyncMock()) as nxt:
        async_fire_time_changed(hass, dt_util.now() + timedelta(days=2))
        await hass.async_block_till_done()
        nxt.assert_not_called()


# view and files


async def test_view_serves_bin_and_json(hass, media, hass_client_no_auth) -> None:
    entry = await _setup(hass)
    client = await hass_client_no_auth()
    base = "/api/recalescence/porch/"
    assert (await client.get(base + "current.bin", headers=H)).status == 404
    assert (await client.get(base + "current.json", headers=H)).status == 404

    await _call(hass, "next", entry)
    for name in ("current.bin", "current.json"):
        assert (await client.get(base + name)).status == 401
        assert (await client.get(base + name, headers={"X-Frame-Token": "x"})).status == 401

    resp = await client.get(base + "current.bin", headers=H)
    assert resp.status == 200
    body = await resp.read()
    assert len(body) == 960000

    meta = await (await client.get(base + "current.json", headers=H)).json()
    assert set(meta) == {
        "version",
        "asset_id",
        "filename",
        "pinned",
        "rendered_at",
        "sha256",
        "interval_min",
    }
    assert meta["version"] == 1
    assert meta["pinned"] is False
    assert meta["sha256"] == hashlib.sha256(body).hexdigest()
    assert meta["asset_id"].startswith(FOLDER)

    d = Path(hass.config.path("recalescence", "porch"))
    assert (d / "current.png").is_file()
    assert not list(d.glob("*.tmp"))


async def test_files_removed_with_entry(hass, media) -> None:
    entry = await _setup(hass)
    await _call(hass, "next", entry)
    d = Path(hass.config.path("recalescence", "porch"))
    assert (d / "current.bin").is_file()
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not d.exists()
