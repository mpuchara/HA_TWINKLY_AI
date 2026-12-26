## 1.3.0 — RGB + RGBW RT compatibility

- Automatically detects RGB (3 bytes) or RGBW (4 bytes) via XLED gestalt; rejects inconsistent reported widths.
- RGB and RGBW share the existing feed. RGB raster rendering retains neutral tones; RGB approximates native white, while WRGB output stays unchanged.
- RT UDP fragmentation, diagnostic patterns, spatial variation checks, cache, feed refresh and crossfades respect controller pixel width.
- RGB supports RT v3 (firmware 2.4.14+) and read-only diagnostics. Movie/hybrid and legacy auto/test stay RGBW-only until RGB movie uploads are hardware-tested.
- Adds software regression tests for profile detection, RGB rendering, white conversion, RT packet lengths and streaming, cache and guarded rejection of RGB movie mode. Physical RGB playback is not yet verified.

# Changelog

## 1.2.7 — Day/night schedule

- Local scene ceiling 100% from 06:00 to 23:00 and 8% overnight, Europe/Warsaw; no 22:00 intermediate threshold.
- Both automatic RT and MOVIE honor the new schedule. Bright new uploads near 23:00 are deferred; global brightness untouched. Scene-requested lower brightness remains honored.
- Physical timing depends on active control, network and movie upload. No change to movie ownership or cleanup protections.

## 1.2.6 — Automatic MOVIE

- Use successful OFF, short AI name, UUID v4 and 15 FPS upload path in movie_auto and hybrid_auto.
- Resample source frames, retain full scene names in logs/cache, reuse verified scene digests, honor device slot limits and protect existing movies/playlists.
- Guarded RT startup handoff; automatic scheduled brightness transitions with early downward caps; safe RT fallback for the session, ambiguous writes stop.
- Remove unused XLED dependency and third OFF diagnostic variant. Hardware validation of full automatic operation pending.

## 1.2.5 — OFF and XLED library diagnostic

- New explicit `movie_test_off`: starts only from a lit stored movie, preserves full inventory and playlist; temporarily turns off the LEDs. Attempts the same 75-frame/15-FPS movie from OFF, then a short name, then the short name via XLED 0.7.0 low-level methods. Only a verified unchanged HTTP 400 permits the next attempt.
- Uses the reported `max_movies` when available (conservative ceiling 16, fallback 15), reserves one spare frame, logs selected device configuration and bounded response data.
- XLED library uses the existing verified token with a bounded requests transport, no automatic retries or redirects; never invokes high-level forced uploads or deletion methods.
- No deletes, global brightness changes or forced writes after ambiguous errors. Clean failures restore the original movie; ambiguous failures may leave lights OFF. Intentional OFF cannot be distinguished from an external OFF command issued during that window; close other controllers.
- Previous diagnostics and normal modes retained; hardware compatibility unverified.

## 1.2.4 — UUID v4 movie compatibility diagnostic

- New `movie_test_uuid`: same 75 mapped RGBW frames at 15 FPS from COLOR mode, fresh UUID v4 lowercase first, uppercase only after explicit HTTP 400 and unchanged inventory/selection. Stop after first success; at most one new film per run.
- Log exact movie metadata JSON and bounded response information without logging auth tokens or arbitrary response values.
- Canonicalize UUID for ownership and playback checks regardless of case. No deletions in diagnostics. Clean rejection restores original movie; ambiguous writes stop.
- Existing automatic modes retain deterministic UUID v5 until compatibility is established. Prior diagnostics and procedural schema fix remain available.

## 1.2.3 — COLOR-mode movie diagnostic

- New `movie_test_color`: guarded MOVIE → COLOR transition, then one 75-frame RGBW upload at 15 FPS (5 seconds), matching parameters observed on the AB controller with firmware 2.11.0.
- Never deletes movies or playlists in this diagnostic; checks available frames, exact inventory, previous selection and brightness. Restores original MOVIE after explicit HTTP 400 only if all safety checks pass. Ambiguous results stop writes.
- Accept optional, type-checked raster projection hints on procedural scenes; native rendering ignores these hints. Unknown fields and invalid palettes remain rejected.
- Previous four-FPS diagnostic remains available. Physical firmware compatibility still unverified.

## 1.2.2 — MOVIE compatibility diagnostic

- New one-shot `movie_test` mode: 10, 15, 20 and 25 FPS, identical 40 mapped WRGB frames at 8% brightness.
- Log firmware, existing movie format metadata, free frames, payload size, creation/selection result and a summary.
- Continue after HTTP 400 at creation only if the entire inventory and controller fingerprint are unchanged; stop on ambiguous writes or overrides. Never delete in test mode.
- Keep last confirmed test movie selected; test does not resume automatic playback. Maximum four new movies (160 frames), subject to free space.
- Added regression tests; hardware validation pending.

## 1.2.1 — Opt-in AI-only movie cleanup

- New `movie_cleanup: off|ai_only` option (default off).
- Archive exact rendered WRGB bytes locally and verify SHA-256 before allowing cleanup.
- Reclaim capacity only when every stored movie is locally verified and backed up, and the playlist is confirmed empty twice.
- Temporarily switch from an owned movie to the stored color mode before DELETE, verify unchanged controller brightness and inventory, then upload the next scene. No forced power-on, global brightness writes or deletion retries.
- Foreign/unknown movies, missing archives, playlists, unsupported API or ambiguous state block cleanup. Hardware validation pending.

## 1.2.0 — Experimental MOVIE / hybrid

- Spatially mapped GIF and native RGBW movie upload at 25 FPS; confirms listed metadata and selected movie UUID.
- Append only; no movie/playlist deletions, power-on or global brightness writes.
- Guarded RT fallback for the rest of the session when MOVIE fails; restart to retry movie playback.
- Baked brightness and handoff to capped RT before lower daypart limits while the add-on is running.
- Added six mocked regression tests. Firmware compatibility and physical playback are not yet verified.

## 1.1.5 — 25 FPS RT

- 25 FPS (40 ms) RT playback, 150 procedural frames per six-second loop and 200 frames for the eight-second local ribbon.
- Preserve source GIF timing; accept up to 480 source frames and 750 playback frames (30 s), within existing media byte limit.
- Two-second transitions now use 50 frames; diagnostic duration preserved.
- Daytime brightness ceiling 100% until 22:00, evening 23% until 23:00, night 10%; global brightness untouched.
- Added timing regression coverage; Supervisor build and physical 25 FPS operation not verified.

## 1.1.4 — Daytime brightness

- Accept scene brightness up to 100%; daytime cap 100%, evening cap 23%, overnight cap 10% (Europe/Warsaw).
- Full-brightness local fallback, still subject to daypart caps. Preserve lower explicitly requested scene brightness.
- Log validation rejection reason and requested/effective brightness and existing controller brightness.
- No global brightness writes; manual override and power-state protection unchanged.
- Added regression coverage; hardware and Supervisor build not yet verified.

## 1.1.3 — Continuous Animation

- Continuous local GIF and automatic scene playback, with cached scenes and a local blue ribbon fallback.
- Reject unintended uniform frames at normal and night brightness.
- Keep two-second transitions, photographic mapping, and bounded connection recovery.
- Preserve manual control; do not force RT after a possible manual override.
- Public Supervisor repository metadata and installation documentation.
- 14 local tests passed; Supervisor build and physical 1.1.3 playback remain unverified.

