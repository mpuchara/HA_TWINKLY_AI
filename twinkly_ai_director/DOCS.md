# Twinkly AI Director 1.3.0

Local animation playback for spatially mapped Twinkly RGB and RGBW lights. No ChatGPT or OpenAI API key is required to play the shared public scene feed. Rendering and controller commands are local.

**New installation / configuration:** [complete setup guide for users and ChatGPT/Codex](https://github.com/mpuchara/HA_TWINKLY_AI/blob/main/docs/CONFIGURATION.md). Coding-agent instructions: [AGENTS.md](https://github.com/mpuchara/HA_TWINKLY_AI/blob/main/AGENTS.md). Use these instructions for both manual and authorized automatic installation.

**ChatGPT scheduled scene publishing (authorized owner only):** [ready-to-copy publisher and retry task instructions](https://github.com/mpuchara/HA_TWINKLY_AI/blob/main/docs/PUBLISHER.md). Ordinary users consume the shared feed; they do not need to configure these tasks.

## Requirements

- Home Assistant OS with Supervisor, aarch64 or amd64.
- Twinkly RGB and RGBW, 1–1,200 LEDs; RT requires firmware >=2.4.14. A 600 RGBW Gen 2 has been used in hardware testing.
- Complete official photographic 2D/3D layout; cylinder projection needs depth.
- Private controller IPv4 reachable over LAN HTTP and UDP 7777. HTTPS output to GitHub for the feed; no inbound ports.

## RGB compatibility (new in 1.3.0)

The `gestalt` LED profile determines the wire format: RGB is red/green/blue (3 bytes), RGBW remains white/red/green/blue (4 bytes). If the reported byte width disagrees, playback is refused. Both profiles consume the same feed; RGB raster colors retain the original RGB values and native RGBW palettes approximate white with equal RGB components, normalized before brightness scaling. RGB RT playback, cache, diagnostics, crossfades and local recovery use the detected width. XLED RT v3 needs firmware 2.4.14+. RGB hardware testing is still needed. Use `rt_channels` for red, green, blue and simulated white, followed by `rt_spatial` and `rt_auto`. MOVIE/hybrid and legacy auto/test are RGBW-only; the RGB controller is never sent those upload commands.

## First start

1. Check for any existing local/repository version or historical HACS integration. Back up configuration; never run multiple controllers simultaneously.
2. In Configuration enter actual controller IP (not the HA IP), select diagnostic, save/start and check controller profile and LED count in logs.
3. With user's permission, lights already on using official app and other clients closed, select rt_spatial and restart to test mapping for 60 seconds. Expect red top, yellow middle, green bottom. Observe actual tree.
4. Choose rt_auto for initial production use or (RGBW only) hybrid_auto if MOVIE is desired and a brief intentional OFF transaction is acceptable. Save and restart. Check logs and seek physical confirmation. Use rt_gif only for local animation tests.
5. Enable Start on boot only for verified normal operation if desired.

Safe initial options — replace the example address with your actual Twinkly IP:
```yaml
twinkly_ip: "192.168.1.100"
mode: diagnostic
poll_seconds: 120
movie_cleanup: 'off'
```

`poll_seconds` range: 60–600 (default 120). Use `movie_cleanup: 'off'` unless separately authorized; ai_only has destructive bulk-delete implications and strict archive/ownership/playlist guards.

## Modes (1.3.0)

| Mode | Purpose |
| --- | --- |
| diagnostic | Read controller capabilities; no login or lighting commands |
| probe | Authenticated capability inspection |
| rt_channels / rt_index / rt_spatial / rt_test | 60-second channel, wiring, mapping and procedural tests |
| rt_gif | Continuous local moving Blue Ribbon Recovery |
| rt_auto | Continuous public scene feed via 25 FPS RT, cache and built-in local recovery; recommended first production mode |
| hybrid_auto | Prefer guarded stored MOVIE (15 FPS) with safe RT fallback for session; brief intentional OFF transaction; firmware/capacity limitations |
| movie_auto | Advanced MOVIE only; may retain existing safe movie if a new upload fails |
| movie_test / movie_test_color / movie_test_uuid / movie_test_off | Advanced one-shot diagnostic modes; may allocate movie slots and momentarily alter display. Explicit approval before using |
| test / auto | Legacy modes; not recommended for modern GIF playback |

## Operation and troubleshooting

The scene feed is checked every 120 seconds by default; the external publisher controls its frequency. Installation does not create an AI task or guarantee new scenes. The public URL is fixed. Valid RT scenes crossfade over two seconds; invalid/uniform raster output is rejected. Cached RT scenes may be retained up to 24h after expiry, then local ribbon recovery takes over. The scene gain cap is 100% 06:00–22:59 and 8% 23:00–05:59 Europe/Warsaw; lower requested gains are respected. Global brightness remains untouched. A stored MOVIE may retain baked brightness after the app stops.

Look in Logs for `Controller: LEDs=...`, `Spatial map`, `RT active`, `MOVIE confirmed`, `MOVIE unavailable`, `MOVIE -> RT fallback for this session`, `Rejected new scene or feed unavailable`, or `PAUSED`. Verify actual light output separately. On manual override, do not force playback again: confirm user's intent and restart manually. Close competing Twinkly clients if authentication fails. Use the [troubleshooting table](https://github.com/mpuchara/HA_TWINKLY_AI/blob/main/docs/CONFIGURATION.md#6-troubleshooting).

Keep private IPs, tokens, full LED maps and unredacted logs private. Do not expose Supervisor or controller ports to the internet. The feed is declarative data, not remote code.

## Polska instrukcja

[Instrukcja po polsku i gotowy prompt dla ChatGPT/Codexa](https://github.com/mpuchara/HA_TWINKLY_AI/blob/main/docs/CONFIGURATION.md#polska-instrukcja-szybkiego-startu). Zacznij od diagnostic, zweryfikuj log, potem rt_spatial i wybierz rt_auto albo świadomie hybrid_auto. Asystent używa tylko uprawnionego dostępu do HA albo prowadzi przez interfejs. Nie usuwa filmów ani nie zmienia globalnej jasności.

## Historical and advanced MOVIE notes

The following version-specific sections preserve the technical history of diagnostics and upload behavior. For current 1.3.0 production settings, use the mode table and configuration guide above. Later version notes supersede earlier parameters.

## Experimental MOVIE and hybrid modes (1.2.1)

- `movie_auto`: append a new spatially mapped RGBW movie using the validated feed (including GIFs), preserve existing movies/playlists by default and verify the selected UUID by API. No continuous UDP when MOVIE succeeds.
- `hybrid_auto`: prefer MOVIE. If memory, endpoint, upload or initial feed is unavailable, fall back to continuous RT **for the remainder of this add-on session**, only if a fresh read confirms the controller state is unchanged. An uncertain mode change pauses instead of overriding the user. Restart the add-on to try MOVIE again.
- Movies are rendered at 25 FPS, WRGB, with the current scene brightness baked into the frames. A running add-on switches to capped RT before a lower daypart brightness ceiling. If the add-on is stopped or loses control while MOVIE runs, the controller can keep playing the baked brightness; use RT if strict offline night dimming is required.
- No deletion by default; optional AI-only cleanup is described below. No overwrite, power-on or global brightness writes. The finite movie storage fills eventually; safe individual removal was not verified. Locally confirmed identical uploads may be reused. A failed upload may reserve an unused slot; no automatic destructive cleanup.
- Manual OFF, brightness changes or selection of another movie pause the add-on. Read-only retries renew expired authentication. Physical playback and firmware-specific movie upload are not yet verified.
- First test with lights already on, official app closed, and no competing automation. Use `probe` to read free frames; then select `hybrid_auto` and restart. Expect `MOVIE confirmed` or `MOVIE -> RT fallback` in the logs. Existing `rt_auto` remains available.


## 1.2.1: optional AI-only movie memory cleanup

Set `movie_cleanup: ai_only` with `mode: hybrid_auto` or `movie_auto` to enable reclaiming memory only when needed. The default `off` never deletes movies. The XLED API deletes ALL movies and the playlist, and requires a mode other than movie/playlist. Consequently the add-on refuses cleanup if any film is unknown, unbacked, has unexpected metadata, or the playlist is not confirmed empty. Every new uploaded movie is archived as exact WRGB bytes under /data/movie-archive and checked against its locally recorded SHA-256. Films uploaded before 1.2.1 without these archives are protected as well. If the active movie is ours, the add-on briefly switches to the existing color mode, checks the inventory and empty playlist again, issues DELETE once, verifies empty inventory, and uploads the next movie. No power-on or global brightness writes; an ambiguous state change pauses. Other clients must be closed during cleanup: the controller API has no transactional lock. Existing archives are retained locally and may consume disk space over time. Hardware support and physical playback are experimental. If cleanup is refused, hybrid mode falls back to RT only when the controller state is unchanged.


## 1.2.2: MOVIE compatibility diagnostic

Stop the add-on, select a normal movie in the official Twinkly app, close the app and disable competing controllers. Set `mode: movie_test`, `movie_cleanup: 'off'` and restart. The one-shot test uses identical 40 mapped WRGB frames at 8% brightness with 10, 15, 20 and 25 FPS (4.0, 2.67, 2.0 and 1.6 seconds per loop). It logs firmware, existing movie format metadata, free frames, payload sizes and `MOVIE TEST SUMMARY`. A successful upload is selected for five seconds before the next test. Only a clear HTTP 400 at creation with unchanged movie inventory and lighting fingerprint permits trying another FPS. Other ambiguous failures, manual overrides or OFF stop further writes. The test never deletes movies or changes global brightness, and skips attempts with insufficient capacity. At most four new test movies (160 frames) are allocated; verified identical test uploads may be reused. After the test, the last confirmed movie remains selected; if none succeeds the original is unchanged, provided no ambiguous write occurred. Switch back to `rt_auto` or `hybrid_auto` and restart to resume automation. Physical playback and firmware-specific compatibility remain unverified.


## 1.2.3: MOVIE upload from COLOR mode

To test the controller that rejected all four FPS values in 1.2.2, stop the add-on, select an ordinary stored movie in the official app, close the app and disable competing controllers. Set `mode: movie_test_color`, `movie_cleanup: 'off'` and restart. This one-shot test checks the inventory and available capacity before briefly selecting the controller's existing COLOR setting (without writing global brightness or color). It attempts one RGBW movie with 75 mapped frames at 15 FPS, 5 seconds at 8% baked brightness. It selects and verifies the new movie if accepted. A clean HTTP 400 restores the previous movie only if its selection, the full inventory and the COLOR fingerprint are unchanged. Any ambiguous write or override stops further writes; the device may remain in COLOR. No deletion or automatic cleanup occurs in either diagnostic mode. Look for `MOVIE COLOR TEST SUMMARY`. Switch back to `rt_auto` and restart after testing. The original `movie_test` four-FPS sweep is unchanged. The procedural scene schema now also accepts optional validated `projection`, `flip_y` and `white_channel` hints, ignored by the native renderer; all unrelated extra fields remain rejected. Hardware support is not established yet.


## 1.2.4: UUID v4 movie compatibility test

Use `mode: movie_test_uuid` and `movie_cleanup: 'off'` after stopping the add-on, selecting a normal movie in the official app, and closing the app/other controllers. With the same COLOR transition, 75 mapped frames, 15 FPS and 8% baked brightness as 1.2.3, the test sends a fresh lowercase UUID v4, like XLED Plus. Only a clear HTTP 400 with unchanged inventory and original selection permits a second attempt using a fresh uppercase UUID v4. The first successful upload ends the test (at most one new movie). All test requests log metadata JSON and bounded response information without authentication tokens. No deletes or global brightness writes; both clean rejections restore the original movie when all state checks pass. Ambiguous writes stop further writes and may leave COLOR selected. Look for `MOVIE UUID TEST SUMMARY`. Automatic modes still use their previous deterministic IDs pending hardware verification. Return to `rt_auto` and restart to resume hourly scenes. References: https://github.com/Anders-Holst/xled_plus/blob/master/xled_plus/highcontrol.py and https://xled-docs.readthedocs.io/en/latest/rest_api.html#create-new-movie-entry.


## 1.2.5: OFF-mode and XLED library compatibility test

Stop the add-on, start an existing MOVIE in the official app, then close the app and disable other controllers/automations. Set `mode: movie_test_off` and `movie_cleanup: 'off'` and restart. The diagnostic deliberately switches an already lit tree to OFF, then attempts the same 75 mapped RGBW frames at 15 FPS using (1) the previous name and native HTTP, (2) a short name AI and native HTTP, (3) AI via the real XLED 0.7.0 low-level set_movies_new/set_movies_full methods. The library uses the existing verified auth token and a bounded requests transport, not its automatic auth/session or high-level cleanup logic. Only an explicit HTTP 400 with unchanged movie inventory, playlist, brightness and original selection permits another attempt. The first accepted movie is verified and selected; at most one film is added. No deletion, overwrite or global brightness writes. If all attempts cleanly fail, the original movie is restored; ambiguous errors may leave the tree OFF. An external OFF command issued while the test is intentionally OFF cannot be distinguished from the test state, so do not run other controllers during testing. The test respects initial OFF and skips when capacity/slot checks fail. Log marker: `MOVIE OFF TEST SUMMARY`. For normal use switch back to `rt_auto` and restart. Hardware support is not confirmed. The reported max_movies is used if available, otherwise a conservative limit of 15 is applied; it does not experimentally fill the controller. References: https://xled.readthedocs.io/en/latest/_modules/xled/control.html and https://github.com/Anders-Holst/xled_plus/blob/master/xled_plus/highcontrol.py.


## 1.2.6: Automatic MOVIE using the verified upload protocol

Set `mode: hybrid_auto`, `poll_seconds: 120`, `movie_cleanup: 'ai_only'` (or 'off' to prohibit all deletion). The add-on can start from an already lit MOVIE, COLOR, EFFECT or RT controller. It uses the hardware-tested short technical movie name AI, fresh lowercase UUID v4, WRGB frames at 15 FPS (resampled from the 25 FPS source while preserving approximate duration) and a brief intentional OFF transaction. Full scene names remain in logs and cached scene JSON. The device may briefly go dark during upload. Close other controllers: an external OFF command issued during the deliberate OFF window cannot be distinguished from the add-on's own OFF. Initial OFF is never overridden. Ambiguous writes stop further writes and may leave the tree OFF; clean creation rejection restores the original mode when verified. The first successful hardware test was at 75 frames; longer films, duplicate short names, automatic transfers from RT and physical colors still require hardware validation.

Capacity uses the reported movie count limit capped at 55 (fallback 15), with one spare frame. Previously verified movies with the same scene/frame digest can be reused. AI-only cleanup is permitted only with an empty playlist, an owned original selection and verified local archives of every stored film; the controller's bulk delete endpoint is used, never a partial deletion of foreign films. If any foreign film remains, no deletion occurs and hybrid mode falls back to RT for the rest of the session. Restart to retry MOVIE. The same safe fallback applies to clean creation rejection or other pre-write MovieUnavailable conditions. No global brightness writes. In 1.2.7 the day/night ceiling changes at 23:00 and 06:00; bright new MOVIE uploads are deferred in the three minutes before 23:00 to avoid crossing the boundary. Hybrid fallback to RT can maintain the daytime level until 23:00. A movie can remain at its last baked brightness if the add-on stops. Prior diagnostics remain, except the unused XLED library variant, whose dependency has been removed. The legacy auto/test and historical diagnostics retain their old protocol; use hybrid_auto for normal operation.

## 1.2.7: Updated brightness schedule

The local ceiling is 100% from 06:00 to 22:59 and 8% from 23:00 to 05:59, Europe/Warsaw. Lower scene-requested brightness remains honored. There is no 22:00 dimming step or early cap change. New bright MOVIE uploads within three minutes of 23:00 are deferred; hybrid mode can switch to RT. The active MOVIE is updated when the ceiling changes, subject to controller response and memory safeguards. The controller's global brightness is unchanged. The add-on must run to enforce the schedule; a new daytime scene may be needed after a lower-brightness overnight scene. The AI scene publisher designs slightly dimmer colored backgrounds; this is a scene design rule, not a second local dimmer.

