# Recalescence

A Home Assistant integration for battery-powered colour e-paper photo frames (13.3" Spectra 6).

The frame sleeps most of the time and wakes on a schedule. Home Assistant picks a photo from a Media folder, dithers it to the panel's six colours and serves it when the frame checks in. The frame also reports battery, signal and firmware status as sensors.

Status: early development.

Named after the Tribes map, and the moment cooling metal glows again: a display that keeps its picture without power.

## Install

- In HACS, add `https://github.com/messelink/recalescence` as a custom repository (category: Integration).
- Install Recalescence, restart Home Assistant, then add the integration under Settings, Devices & services.
- Add one entry per frame. Each frame gets its own token, used in the `X-Frame-Token` header.

## Options

- Photo folder: any Home Assistant media folder (local media, or an Immich album through HA's Immich integration). JPEG, PNG and WebP; HEIC is not supported. Not recursive.
- Daily rotation time (default 06:00): the frame moves to a new photo, unless pinned.

## Services

Each takes `config_entry_id` (the frame).

- `recalescence.next`: pick a random photo not shown yet in this cycle, render it, clear the pin.
- `recalescence.pin` / `recalescence.unpin`: skip or allow the daily rotation.

## Endpoints

`/api/recalescence/<frame_id>/current.bin` and `current.json` (version, asset_id, filename, pinned, rendered_at, sha256), with the `X-Frame-Token` header. 404 until the first render. Files are kept in `<config>/recalescence/<frame_id>/` and removed with the frame.

## License

Apache-2.0, see [LICENSE](LICENSE).
