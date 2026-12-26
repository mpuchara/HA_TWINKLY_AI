# AGENTS.md — Twinkly AI Director

Instructions for coding agents and setup assistants, including Codex. Apply within this repository. A clone provides source access, not permission to access or control any Home Assistant instance.

## Start here

- [Operational configuration guide](docs/CONFIGURATION.md): human setup, assistant prompt, authorized Supervisor API runbook and troubleshooting (English and Polish).
- [App documentation](twinkly_ai_director/DOCS.md), [config.yaml](twinkly_ai_director/config.yaml), [changelog](twinkly_ai_director/CHANGELOG.md). Check the current version and schema first.
- [ChatGPT scheduled publisher setup](docs/PUBLISHER.md): full prompts, authorized access, exact cadence, independent deduplicated retry, validation. Do not create publishing tasks when merely configuring a consumer.
- App: twinkly_ai_director 1.3.0; public scenes/current.json. Preserve legacy custom_components/twinkly_ai unless explicitly working on it.

## Configuring a user's Home Assistant

1. Establish whether HA OS/Supervisor is available, how the user authorized access (UI or terminal/API), and actual Twinkly IP. Ask only for missing information, never request credentials in chat.
2. Discover installed apps and repository source/full slug; do not assume slug or use a fixed example IP. Inspect current options and preserve a private backup. Do not run two instances or controllers concurrently.
3. Follow docs/CONFIGURATION.md, install from this repository only if missing, configure diagnostic first, verify logs. Ask for approval before any active lighting test and physical readiness (lights already on, mapping complete, other app closed).
4. Prefer rt_auto for initial playback on RGB and RGBW, hybrid_auto only for RGBW if desired/accepted. Save valid YAML options `twinkly_ip`, `mode`, `poll_seconds` (default 120, 60–600), `movie_cleanup: 'off'`. Re-read state/options after writes. Report observed logs and scene, not just commands.
5. Roll back only this app on error; restore stored options and stop or restart it as appropriate. Never delete movies, power on, change global brightness, open ports, bypass security, or modify unrelated HA configurations. AI-only movie cleanup is a separate explicit opt-in with strict guards.
6. If authorized UI/terminal/API isn't available, guide the person through UI. Do not claim physical playback or installation without verification.

## Repository development / tests

- Work in a branch when changing runtime code unless the owner explicitly requests direct main changes. Keep documentation consistent with config.yaml, director.py, renderer.py, media.py and CHANGELOG.md.
- Use Python 3.13/Pillow 12.3.0 as in Dockerfile. From twinkly_ai_director run `python -m unittest -v test_director` for runtime changes. Mock hardware/API operations, never test destructive writes against real hardware without explicit authorization.
- Preserve local rendering, manual override guards, no forced power-on, global brightness protection, movie ownership/archive/playlist safeguards. No credentials in source or logs. Do not claim simulated tests prove physical behavior.
- Do not change version or release ZIP without explicit release scope; documentation-only edits don't need a runtime version bump.

## Publishing scenes (only with explicit repository authorization)

- If the owner requests scheduled scene publication, follow docs/PUBLISHER.md, check existing tasks and update rather than duplicate: main hourly :00, verification/retry :15 only if the expected scene is absent. Confirm the saved schedules and actual GitHub write capability. If unavailable, identify the blocker and never claim success from a task status alone.
- Normal installs are read-only consumers of shared scenes/current.json; installation does not create an AI scheduler. Never write the public feed for arbitrary user setup.
- A publisher may generate a new original scene and replace only scenes/current.json: fetch current blob SHA, generate and independently validate media/schema, update_file on main with the current SHA, fetch again and compare full JSON/media bytes. On conflict, re-read and retry without overwriting an unrelated change; never claim success without verified write.
- Schema from renderer.py: UUID id, ASCII name matching [A-Za-z0-9 _-] 1–24, brightness 0.05–1.0, expires_at timezone-aware (future, <=6h). media pattern requires media_b64, projection xy/cylinder, flip_y and white_channel booleans. Decoded media <=192 KiB, <=256×256, <=480 frames / 30 seconds. Native wave/snow/spiral/sparkle/breathing supports 2–5 explicit RGBW colors, cycles 1–2. No unknown fields. Follow current publisher instructions when they require GIF only.
- Conservative GIF: 24×40, 96–160 complete opaque frames, 50ms/frame, loop forever, global palette, no delta rectangles/interlace; validate all frame pixels and loop continuity. W=min(R,G,B) when white_channel=true; stored GIF RGB becomes WRGB. For warm gold avoid greenish yellow: bias R greater than G. Approved reference Jewel Prism Waltz (ce149a30257b103a0bc09ca5097b157cde940658): contrasting sapphire/turquoise/violet/ruby/amber plus white pearls, smooth spatial and temporal gradients. Create new geometries; do not simply replay it. Avoid strobes, neutral fixed columns, sudden color steps. Follow 06:00–22:59 1.0, 23:00–05:59 .08 Europe/Warsaw; calm warm gradients at night.
- Never store private network addresses, mapping data, tokens, or other sensitive info in public scenes. No GitHub Actions changes under routine scene publication.

