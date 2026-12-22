# Recalescence

A Home Assistant integration for battery-powered colour e-paper photo frames (13.3" Spectra 6).

The frame sleeps most of the time and wakes on a schedule. Home Assistant picks a photo from a Media folder, dithers it to the panel's six colours and serves it when the frame checks in.

Status: early development.

Named after the Tribes map, and the moment cooling metal glows again: a display that keeps its picture without power.

## Install

- In HACS, add `https://github.com/messelink/recalescence` as a custom repository (category: Integration).
- Install Recalescence, restart Home Assistant, then add the integration under Settings, Devices & services.
- Add one entry per frame. Each frame gets its own token, used in the `X-Frame-Token` header.

## Entities

One device per frame, with:

- Photo (image): preview of the current rendered photo.
- Sensors: last check-in, image version, rendered at, photo file name.
- Pinned (switch) and Next photo (button).
- Wake interval (number, 15 to 1440 minutes in steps of 15). It is stored and served in `current.json` as `interval_min`; the frame does not use it yet.
- A repair issue appears when the frame has not checked in for max(3 hours, 3 x wake interval).

Battery, signal and firmware sensors come later, with the new device protocol.

## Options

- Photo folder: any Home Assistant media folder (local media, or an Immich album through HA's Immich integration). JPEG, PNG and WebP; HEIC is not supported. Not recursive.
- Daily rotation time (default 06:00): the frame moves to a new photo, unless pinned.

## Services

Each takes `config_entry_id` (the frame).

- `recalescence.next`: pick a random photo not shown yet in this cycle, render it, clear the pin.
- `recalescence.pin` / `recalescence.unpin`: skip or allow the daily rotation.

## Endpoints

`/api/recalescence/<frame_id>/current.bin` and `current.json` (version, asset_id, filename, pinned, rendered_at, sha256, interval_min), with the `X-Frame-Token` header. 404 until the first render. Files are kept in `<config>/recalescence/<frame_id>/` and removed with the frame.

## License

Apache-2.0, see [LICENSE](LICENSE).
