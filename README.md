# Twinkly AI Director

## Local Supervisor add-on (Samba), 1.1.x

The local add-on is distinct from the legacy HACS integration documented below. It streams individual LED frames over XLED RT, using the public declarative scene feed. Hardware tested: Twinkly 600 RGBW, family AB.

### Installation and diagnostics
Stop the existing local add-on, replace its files with the matching Samba package, refresh the add-on store, rebuild and start. Preserve local configuration. Do not publish controller IP, credentials or layout.

| Mode | Expected result | Hardware status |
|---|---|---|
| rt_index | Six groups of 100 LEDs | Grouped colors observed |
| rt_spatial | Red top, yellow middle, green bottom | Confirmed |
| rt_gif | Moving blue horizontal band | Pending explicit confirmation |
| rt_channels | Sequential RGBW channels | Pending |
| rt_auto | Scene feed animation | Known issue: uniform frames |

Diagnostic modes in 1.1.2 may stop after 60 seconds; the controller can then resume its previous movie. Start with the tree already lit; avoid simultaneous RT clients. Version 1.1.2 resumes existing RT mode.

### Hardware findings (2026-12-07)
The original photographic layout returned 600 unique XY positions, depth present, synthesized=false. Spatial test generated three colors and the user confirmed correct vertical bands. Index test generated six colors. Frames are 2400 WRGB bytes; logged UDP payload fragments are 900/900/600 bytes. UDP has no pixel acknowledgement. Silent Frost Candle in rt_auto generated 48 frames with one unique color per frame; root cause remains open (source, decoding, mapping or brightness quantization). Do not treat successful HTTP responses as proof of visual playback.

### Next steps
Verify rt_gif and rt_channels; compare source raster, mapped pixels and brightness-scaled output; reject unintended uniform scenes and retain a known-good spatial fallback. These are planned changes, not released fixes.

See [release packages](releases/) for available archives. The legacy HACS integration is separate and does not provide the same RT diagnostic modes.

## Legacy HACS integration — 0.1.0 (experimental)

Custom integration for Home Assistant, not a Supervisor add-on. Uses the existing Twinkly light as an on/off guard and generates new 600-LED (or other supported RGBW counts) movies locally via the unofficial XLED API. No OpenAI API key, inbound port, or HA token required.

## Installation
1. HACS > three dots > Custom repositories > add https://github.com/mpuchara/HA_TWINKLY_AI as **Integration** > Download. If HACS does not offer a version, download the source ZIP from GitHub and copy custom_components/twinkly_ai into /config/custom_components/.
2. Restart HA. Settings > Devices & services > Add integration > Twinkly AI Director. Enter your private IPv4 address and existing light entity ID. The IP and entity are stored only in HA.
3. Turn on the tree manually. Developer tools > Actions > twinkly_ai.test_animation. Check the persistent notification and the physical lights.
4. Only after a successful test, run twinkly_ai.enable_ai if you want autonomous changes. Run twinkly_ai.disable_ai to stop. After a HA restart repeat the test and enable steps. The test allocates one movie slot each time.

## Scene feed
The fixed public file scenes/current.json is a read-only outbound HTTPS feed. Anyone can read it; only trusted repository writers should have write access. Never put passwords, IP addresses, names of residents, occupancy or other private information in the feed. A scheduled ChatGPT task can write a new declarative scene using its GitHub connector, if it has access at execution time. Example schema (replace UUID and expiry each time; expiry UTC 1–6 hours ahead):
```json
{"id":"5019efc2-2484-4a2d-b1ab-40df59653986","name":"Golden Snow","pattern":"snow","palette":[[5,15,65,20],[180,115,15,40],[0,0,0,220]],"brightness":0.3,"cycles":1,"expires_at":"2026-12-06T21:00:00Z"}
```
Patterns: wave, snow, spiral, sparkle, breathing. Palette is RGBW (2–5 colors); brightness 0.05–0.35, cycles 1–2. Fixed 48 frames at 8 FPS. The controller's layout is read if available; otherwise LED index is used. RGBW output is converted to WRGB bytes. The local integration reads the feed every two minutes while enabled; it never executes remote code.

## Limitations
Experimental; not tested on physical hardware or a running HA instance. Requires multi-movie firmware and free capacity. Each distinct scene consumes a movie slot/48 frames. No automatic deletion; when full the integration pauses. Clear unwanted movies manually using supported Twinkly tools only if you intend to delete them. No automatic off/on, no network configuration writes, no global brightness changes. Manual changes are checked against mode, movie and brightness when a fresh scene arrives; races and changes made and reversed between checks cannot be fully detected. AI is disabled on restart. The XLED login may invalidate a token used by another app; test coexistence with the built-in HA integration before enabling AI. No delivery acknowledgement is sent to GitHub; local HA notification confirms only what the controller reports, not visual appearance. Public feed access is opt-in; use a private authenticated feed in a later version if needed.

Protocol reference: https://xled-docs.readthedocs.io/en/latest/rest_api.html
