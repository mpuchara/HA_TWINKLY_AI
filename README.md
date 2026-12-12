# Twinkly AI Director — 1.2.7

Local, spatial animation playback for Twinkly RGBW lights in Home Assistant. The app uses the existing photographic map, renders frames locally and streams them over XLED RT. It can play the shared, externally generated AI scene feed or a built-in animation. No OpenAI API key or inbound internet access is required.

**Recommended:** Home Assistant OS / Supervisor app (formerly add-on). The older HACS integration is separate and is not version 1.1.3.

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmpuchara%2FHA_TWINKLY_AI)

## Installation

### Option A — Home Assistant app store (recommended)

1. In Home Assistant OS, go to **Settings → Apps → Install app** (older versions: Settings → Add-ons → Add-on Store).
2. Open the top-right menu → Repositories and add:
   `https://github.com/mpuchara/HA_TWINKLY_AI`
   Alternatively use the My Home Assistant button above.
3. Find **Twinkly AI Director** and install. The Supervisor builds the Docker image locally; no Samba or HACS is needed.
4. Open Configuration, enter your own private LAN IPv4 address of the Twinkly controller and set mode to diagnostic. Save, start and check the log.
5. Turn the lights on in the official app, select a normal movie/effect, then close that app. Stop conflicting automations. Use rt_spatial for a 60-second test, then rt_gif for continuous local playback or rt_auto for the shared scene feed. Save and restart after changing mode.

Example options (replace the example IP):

```yaml
twinkly_ip: "192.168.1.100"
mode: hybrid_auto
poll_seconds: 120
movie_cleanup: 'off'
```

For updates, refresh the app store and use Update when a new version appears. Back up your settings first. A local Samba installation and the repository installation are separate instances: stop the old one before starting the new one and re-enter its options. Do not run both.

### Option B — Samba / manual installation

Download [Twinkly AI Director 1.2.7 Samba ZIP](https://github.com/mpuchara/HA_TWINKLY_AI/raw/main/releases/Twinkly_AI_Director_1.2.7_Samba.zip). Extract its twinkly_ai_director directory into the Home Assistant local apps/addons share (commonly addons via Samba). Refresh the app store, find the local app and install or rebuild it. Follow the same configuration steps. When upgrading, stop the app before replacing files and preserve a backup.

## Compatibility and features

- Home Assistant OS / Supervisor; aarch64 and amd64. HA Container does not support Supervisor apps.
- RGBW lights, 1–1200 LEDs; RT requires firmware 2.4.14 or later and a complete spatial map for mapped modes. Other RGB/RGB+W variants are not claimed to work. A 600-LED RGBW Gen 2 controller was used in hardware tests of 1.1.2.
- Existing photographic 2D/3D layout; XY and cylindrical projection (requires depth). 25 FPS RT streaming, WRGB output.
- Continuous rt_gif and rt_auto, two-second transitions, validated local cache and a built-in fallback. Rejected/unavailable feed does not intentionally stop the animation.
- Local brightness ceiling based on Europe/Warsaw: 100% 06:00–23:00, 8% 23:00–06:00. No global brightness write.
- No forced power-on, remote code execution or network configuration changes. Manual mode/brightness changes stop RT; restart manually when desired.
- See [app documentation](twinkly_ai_director/DOCS.md) and [changelog](twinkly_ai_director/CHANGELOG.md).

## Scene feed

[scenes/current.json](scenes/current.json) is a public, read-only-from-the-app HTTPS feed. The external publisher may replace it with a new scene. This app does not itself generate AI animations; installation does not create an AI automation or guarantee a publishing schedule. The current feed URL is fixed in source. All installations using rt_auto receive the same public scene, mapped locally to their own lights. Do not place IP addresses, mapping coordinates, credentials or other private information in the feed.

The strict JSON schema supports media (base64 GIF/PNG/WebP; max 192 KiB decoded, max 256×256, up to 480 source frames / 750 playback frames (30 s); projection xy or cylinder, flip_y, white_channel) or procedural patterns (wave, snow, spiral, sparkle, breathing; RGBW palette of 2–5 colors, cycles 1–2). Both require id, ASCII name (1–24 characters), brightness (0.05–1.0), pattern and expires_at (UTC, no more than six hours ahead). Uniform spatial output, including at the overnight brightness limit, is rejected by rt_auto.

## Tests and limitations

Run from the app directory: `python -m unittest -v test_director` with Python and Pillow 12.3.0. The 1.2.1 source adds experimental MOVIE/hybrid and mocked safety regression tests; run the suite locally. Supervisor store installation/build and physical 1.2.1 playback have not yet been verified. The 1.2.1 Samba ZIP contains the current add-on source and regression tests. XLED is unofficial; firmware may differ. Authentication may conflict with another controller client. UDP does not acknowledge pixels.

## Instalacja po polsku

**Ustawienia → Aplikacje/Dodatki → Zainstaluj aplikację/Sklep dodatków → ⋮ → Repozytoria.** Dodaj adres tego repozytorium lub kliknij przycisk My Home Assistant na górze. Zainstaluj Twinkly AI Director. W konfiguracji podaj adres IP własnego sterownika. Zacznij od diagnostic i rt_spatial, a następnie wybierz rt_auto lub rt_gif. Uruchom lampki wcześniej w aplikacji Twinkly i nie używaj dwóch sterowników RT jednocześnie. W razie migracji z Samby zatrzymaj poprzednią instancję. Alternatywnie użyj paczki ZIP z katalogu releases.

## Legacy HACS integration

The historical 0.1.0 integration remains under custom_components/twinkly_ai. It uses movie uploads rather than the current continuous RT app. It is not updated to 1.1.3 and should not control the same lights concurrently. See [legacy installation notes](docs/legacy-hacs.md).

Protocol reference: https://xled-docs.readthedocs.io/en/latest/rest_api.html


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
