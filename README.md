# Twinkly AI Director — 1.3.0

Local, spatial RGB and RGBW animation playback for Home Assistant OS. Twinkly AI Director uses the controller's existing photographic mapping, renders frames locally and plays a public animated scene feed over the LAN. No OpenAI API key, inbound internet access or extra cloud account is required to play it.

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmpuchara%2FHA_TWINKLY_AI)

## Start here

| I want to… | Instructions |
| --- | --- |
| Install and configure with Home Assistant | [Complete installation and configuration guide](docs/CONFIGURATION.md) |
| Use ChatGPT or Codex to configure the app | [Copyable assistant prompt and automatic setup runbook](docs/CONFIGURATION.md#5-codex--assistant-automated-setup-runbook) |
| Set up hourly ChatGPT scene publishing and retry tasks (authorized publisher only) | [Scheduled publisher guide and ready-to-copy prompts](docs/PUBLISHER.md) |
| Let a coding agent work on this repository | [AGENTS.md](AGENTS.md) |
| Diagnose an installation / advanced MOVIE modes | [App documentation](twinkly_ai_director/DOCS.md) · [Troubleshooting](docs/CONFIGURATION.md#6-troubleshooting) |
| Read Polish instructions | [Polska instrukcja](docs/CONFIGURATION.md#polska-instrukcja-szybkiego-startu) |

## Installation

**RGB controllers:** use the same installer and select `rt_auto` after diagnostics. No custom feed or separate white-channel configuration is needed. MOVIE and legacy auto/test modes are restricted to RGBW until RGB movie uploads are hardware-verified.

1. **Home Assistant OS:** Settings → Apps → Install app (older versions: Settings → Add-ons → Add-on Store) → ⋮ → Repositories. Add `https://github.com/mpuchara/HA_TWINKLY_AI`, then install **Twinkly AI Director**.
2. Enter your Twinkly controller's actual private IPv4 address under Configuration. First select `diagnostic`, save, start and check the log for RGB or RGBW profile, bytes per LED and LED count.
3. Ensure a complete photographic layout in the official Twinkly app. With the lights already on and other lighting controllers closed/stopped, select `rt_spatial` and restart to check the 60-second mapping test.
4. Choose `rt_auto` for straightforward continuous scene playback, or (RGBW only) `hybrid_auto` if you explicitly prefer stored MOVIE playback and accept a brief blackout during upload. Save, start/restart and verify logs and the physical lights.
5. Enable Start on boot only after testing a normal production mode if desired.

Example safe first-start configuration, **replace the example IP with your own**:

```yaml
twinkly_ip: "192.168.1.100"
mode: diagnostic
poll_seconds: 120
movie_cleanup: 'off'
```

For normal operation, change `diagnostic` to `rt_auto`. Advanced RGBW MOVIE users may choose `hybrid_auto`. Do not enable movie cleanup merely to fix a problem.

For manual Samba installation: [1.3.0 ZIP](https://github.com/mpuchara/HA_TWINKLY_AI/raw/main/releases/Twinkly_AI_Director_1.3.0_Samba.zip). Extract its twinkly_ai_director directory into the local app share and follow the [manual installation steps](docs/CONFIGURATION.md#7-manual-samba-installation--upgrade). Stop and back up any existing local installation before using the repository version; never run both. To update the repository version, refresh the app store and select Update.

## Configure with ChatGPT or Codex

Copy into your assistant:

> Install and configure Twinkly AI Director from https://github.com/mpuchara/HA_TWINKLY_AI. Read AGENTS.md and docs/CONFIGURATION.md first. Verify my Home Assistant type, actual Twinkly IP and existing installations. Install only this add-on, start diagnostic, verify logs, then ask for physical confirmation before mapping and normal playback. Prefer rt_auto, keep movie_cleanup='off', and preserve all other settings. If you have authorized HA access, carry out the documented steps; otherwise guide me in the UI. Do not claim installation or physical playback without evidence.

The [agent setup guide](docs/CONFIGURATION.md#5-codex--assistant-automated-setup-runbook) contains a staged, idempotent Supervisor API procedure, safe options, read-only discovery, acceptance checks and troubleshooting. A repository clone does not grant access to your HA server; an authorized connection is required for hands-on automation.

## Compatibility and features

- Home Assistant OS/Supervisor; aarch64 and amd64. HA Container alone does not provide the app store.
- Twinkly RGB and RGBW, 1–1,200 LEDs; RT requires firmware 2.4.14+; complete photographic 2D/3D mapping for raster scenes. Cylindrical projection requires depth coordinates. A 600-LED RGBW Gen 2 has been used in hardware tests; full firmware/device coverage is not established.
- RT playback at 25 FPS; automatic RGB (3 bytes) or WRGB (4 bytes) output. RGB support is new and software-tested, not yet hardware-verified. RGBW scenes work on RGB lights: raster colors are preserved and native white is mixed into RGB. Continuous RT scene playback, two-second crossfades, validated cache and built-in local recovery.
- Optional RGBW-only MOVIE/hybrid playback uploads 15 FPS WRGB movies using guarded brief OFF transaction. The current hardware-tested protocol uses short technical movie name AI and UUID v4; full automatic operation varies by firmware and capacity. No deletion by default. AI-only cleanup requires explicit opt-in and archive/ownership/playlist safeguards.
- Local scene brightness cap (Europe/Warsaw): 100% 06:00–22:59, 8% 23:00–05:59; honor lower scene-requested values. No intentional global brightness writes. A stored MOVIE can retain baked brightness when the add-on is stopped.
- No forced power-on, remote code execution, or network configuration changes. Manual override may pause operation; restart manually when desired.
- See [detailed app documentation](twinkly_ai_director/DOCS.md) and [changelog](twinkly_ai_director/CHANGELOG.md).

## Shared scene feed

[scenes/current.json](scenes/current.json) is a public, read-only-from-the-app HTTPS feed. The separate publisher may replace it with a new scene; the add-on polls every 120 seconds by default (60–600). Installation does not create an AI automation or guarantee hourly publication. All normal installations use the same public scene, mapped locally to their own lights. Never publish IP addresses, mapping coordinates, credentials or other private information.

Schema: media (base64 GIF/PNG/WebP; decoded size ≤192 KiB, dimensions ≤256×256, ≤480 source frames and ≤30 seconds playback; projection xy or cylinder, flip_y, white_channel) or native patterns (wave, snow, spiral, sparkle, breathing; RGBW palette of 2–5 colors, cycles 1–2). Both use UUID id, ASCII name 1–24, brightness 0.05–1.0, pattern, timezone-aware future expiry no more than six hours ahead. Uniform spatial output can be rejected. Authorized publishers: see [scheduled ChatGPT task setup](docs/PUBLISHER.md), including two coordinated hourly tasks, publication verification, retry and deduplication, and [AGENTS.md](AGENTS.md#publishing-scenes-only-with-explicit-repository-authorization).

## Polska instrukcja

1. Dodaj repozytorium z przycisku na górze lub w **Ustawienia → Aplikacje/Dodatki → Sklep → ⋮ → Repozytoria**.
2. Zainstaluj Twinkly AI Director, wpisz rzeczywisty adres IP lampek, ustaw `diagnostic`, `poll_seconds: 120` i `movie_cleanup: 'off'`. Zapisz, uruchom i sprawdź log.
3. Sprawdź mapę fotograficzną w oficjalnej aplikacji Twinkly. Przy już włączonych lampkach zamknij aplikację i przetestuj `rt_spatial`. Następnie wybierz `rt_auto` lub (tylko RGBW) świadomie `hybrid_auto`, zapisz i uruchom ponownie.

[Pełna instrukcja i gotowe polecenie do ChatGPT/Codexa](docs/CONFIGURATION.md#polska-instrukcja-szybkiego-startu). [Zadania cykliczne w ChatGPT – instrukcja dla uprawnionego publikującego](docs/PUBLISHER.md#polska-instrukcja). Zwykły odbiorca feedu nie wymaga tych zadań. Nie trzeba mieć klucza OpenAI. Asystent może sam wykonać instalację tylko wtedy, gdy ma uprawniony dostęp do Twojego Home Assistant; inaczej poprowadzi przez interfejs.

## Development and limitations

Run from the app directory: `python -m unittest -v test_director` (Python 3.13 and Pillow 12.3.0 as in Dockerfile). Hardware coverage varies; XLED is unofficial and UDP cannot acknowledge displayed pixels. The historic HACS integration under custom_components/twinkly_ai is separate and should not control the same lights concurrently. See [legacy installation notes](docs/legacy-hacs.md).

Protocol reference: https://xled-docs.readthedocs.io/en/latest/rest_api.html

