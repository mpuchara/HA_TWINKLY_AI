# Twinkly AI Director 1.1.0 — Spatial Mapping

This folder contains the **Home Assistant OS/Supervisor add-on**. It is separate from the legacy HACS integration under `custom_components/`.

## Download and upgrade (Samba)

Download [Twinkly_AI_Director_1.1.0_Samba.zip](Twinkly_AI_Director_1.1.0_Samba.zip) and extract its `twinkly_ai_director/` directory into your Home Assistant Samba `addons/` or `local_apps/` directory, replacing the older add-on **while stopped**. Refresh the add-on store and update/rebuild the local add-on. Confirm version `1.1.0` in the UI/log. The ZIP contains the five files required to run: `config.yaml`, `Dockerfile`, `director.py`, `renderer.py` and `media.py`.

**Important:** In local add-on options, re-enter/preserve your own private LAN IPv4 address (the published `config.yaml` contains an intentionally **empty** IP). Keep `mode: rt_auto` and `poll_seconds: 120` for the established live workflow. Turn the tree on manually first; if it is still in RT mode from an older add-on session, stop the add-on and select a normal color/effect/movie through the Twinkly app before starting. Never run two RT controllers concurrently.

## Spatial rendering in 1.1.0

- Reads Twinkly's existing **photographic LED layout** locally using `/xled/v1/led/layout/full`, without uploading or replacing the mapping.
- Requires a complete non-linear map for RT; it does not guess LED positions by wiring order.
- Preserves the relative X/Z aspect for true cylindrical angles, supporting `projection: xy` and wrapped 360° `projection: cylinder`.
- Bilinear GIF/PNG/WebP sampling softens nearest-neighbor pixel artifacts.
- Preserves the 8 FPS RGBW/WRGB RT stream, 2 s crossfade, latest-scene polling, 24 h active-scene grace, bounded authentication recovery, and detection of manual overrides.
- Logs **aggregate** map diagnostics without publishing the private per-LED map, device address or auth tokens.

No power-on, global brightness modification, movie deletion or controller network reconfiguration is performed. `diagnostic` mode is non-mutating; `probe` includes the normal authentication handshake. A successful UDP write does **not** prove that the rendered stripes look correct on the real tree.

**Verification:** Local Python unittest suite passed **53/53** before packaging (Pillow 12.3.0). The Home Assistant image build and actual physical 600-LED rendering remain **unverified**. This package keeps legacy modes as provided by 1.0.1; the spatial improvement targets RT media scenes.

SHA-256 of installation ZIP: `f44d5c4b9ea23a12c8b6d76d49dbdbaa7627e9f7ec8966f219121471b211cd80`.
