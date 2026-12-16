# Recalescence

A Home Assistant integration for battery-powered colour e-paper photo frames (13.3" Spectra 6).

The frame sleeps most of the time and wakes on a schedule. Home Assistant picks a photo from a Media folder, dithers it to the panel's six colours and serves it when the frame checks in. The frame also reports battery, signal and firmware status as sensors.

Status: early development, not ready for use yet.

Named after the Tribes map, and the moment cooling metal glows again: a display that keeps its picture without power.

## Install

- In HACS, add `https://github.com/messelink/recalescence` as a custom repository (category: Integration).
- Install Recalescence, restart Home Assistant, then add the integration under Settings, Devices & services.
- Add one entry per frame. Each frame gets its own token, used in the `X-Frame-Token` header.

Current status: only the skeleton exists (config flow, token auth, `/api/recalescence/<frame_id>/current.json`). Image rendering is not implemented yet.

## License

Apache-2.0, see [LICENSE](LICENSE).
