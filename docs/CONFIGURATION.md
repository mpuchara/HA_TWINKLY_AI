# Setup and configuration — Twinkly AI Director 1.3.0

This is the operational setup guide for people and AI assistants (ChatGPT, Codex). Read it together with [AGENTS.md](../AGENTS.md) and the [app documentation](../twinkly_ai_director/DOCS.md). Version and valid options are authoritative in [config.yaml](../twinkly_ai_director/config.yaml).

## 1. What this installs

Twinkly AI Director is a Home Assistant OS/Supervisor app (formerly add-on). It maps animations onto an existing photographic layout, renders RGB or WRGB frames locally and controls a Twinkly controller on the local network. The public scene feed is read through HTTPS; no OpenAI API key, inbound internet access, Home Assistant admin token inside this app, or separate cloud account is required. The AI that publishes the shared scene runs separately. Installing the app does **not** create a ChatGPT scheduled task, guarantee new hourly scenes, or give the installer permission to publish to the shared repository.

| Component | Requirement |
| --- | --- |
| HA installation | Home Assistant OS with Supervisor, aarch64 or amd64 |
| Lights | Twinkly RGB and RGBW, 1–1,200 LEDs; 600 RGBW Gen 2 has been used in hardware testing |
| Firmware | RT requires 2.4.14+; MOVIE compatibility varies by firmware |
| Mapping | Complete photographic 2D/3D layout created in official Twinkly app (cylindrical images require depth) |
| Network | Controller's own private IPv4 address (RFC1918); reachable from HA over HTTP and UDP 7777; HTTPS egress to GitHub for shared scenes |

HA Container alone has no Supervisor app store. Do not install the legacy HACS integration and this app for the same controller. XLED is unofficial; successful API responses do not prove which pixels actually lit.

## 2. Before installation (human or AI)

- Confirm that the user owns/administers the intended HA instance and Twinkly controller. Identify the actual controller address using its official app, DHCP/router device list, or an already configured HA Twinkly integration. Do not guess or scan an unrelated network.
- Make the photographic mapping in the official app; save it. A simple linear layout is not accepted for raster playback.
- Check whether a repository-installed app, local Samba-installed copy, or historical HACS integration already controls this device. Back up existing configuration and stop conflicting instances before starting another. Do not uninstall or delete old data without approval.
- Decide whether the user wants only diagnostics, continuous RT, or MOVIE/hybrid. Default to read-only diagnostics until confirmed. The controller must already be on for active playback tests; never force power-on or change the global brightness.

## 3. Install using the Home Assistant UI (recommended)

1. Select **Settings → Apps → Install app** (older versions: Settings → Add-ons → Add-on Store).
2. Open **⋮ → Repositories**, add `https://github.com/mpuchara/HA_TWINKLY_AI`, then install **Twinkly AI Director**. Alternatively use [My Home Assistant – add repository](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmpuchara%2FHA_TWINKLY_AI).
3. Open its **Configuration** tab. Enter the controller's actual LAN IP. Leave the safe initial settings as shown. Save and press **Start**; open **Logs**.
4. Check for `Twinkly AI Director 1.3.0 | mode=diagnostic`, controller LED count, RGB or RGBW profile, bytes per LED and family. Diagnostics should send no lighting commands. Do not continue on a mismatched controller, absent connection or unsupported profile.

```yaml
twinkly_ip: "192.168.1.100"  # EXAMPLE ONLY — replace with your actual controller IP
mode: diagnostic
poll_seconds: 120
movie_cleanup: 'off'
```

5. With permission, ask the person at the lights to switch them on using the official app, choose a normal effect, close the app and disable other automations that send lighting commands. Set `mode: rt_spatial`, save and start/restart. Observe the 60-second mapping test (red at top, yellow middle, green bottom). It may revert to the previous effect afterward.
6. If the mapping is correct, select the desired production mode below, save and start/restart. Verify logs and ask for physical confirmation. Enable **Start on boot** only once the chosen mode is stable and the user wants automatic startup. Diagnostic/test modes are not normal unattended operation.

## 4. Choose the correct production mode

RGB controllers (3 bytes/LED) use `rt_auto` and RT diagnostics; RGBW controllers (4 bytes/LED) retain all existing modes. The app detects the format from the controller. RGB support is software-tested only; run `rt_channels` (red, green, blue, simulated white) before `rt_spatial` and confirm physical colors. Firmware must support XLED RT v3 (2.4.14+).

| Mode | When to choose | Meaning |
| --- | --- | --- |
| `rt_auto` | First production deployment; no movie storage writes; strict night dimming while app runs | Continuously streams mapped scenes at 25 FPS, uses two-second transitions; keeps validated cache and local recovery |
| `hybrid_auto` | RGBW only; prefer controller-stored MOVIE playback with RT recovery when safe | Guarded 15 FPS WRGB upload with brief intentional OFF transaction; may switch to RT for the rest of the session |
| `movie_auto` | RGBW only; advanced users explicitly wanting MOVIE | Can keep previous safe movie if a new upload fails; finite controller memory |
| `rt_gif` | Local rendering test without public feed | Continuous built-in Blue Ribbon Recovery animation |

Recommended conservative production configuration: `rt_auto`. If the device is RGBW, MOVIE is desired and its intentional brief blackout is acceptable, choose `hybrid_auto` instead.

```yaml
twinkly_ip: "192.168.1.100"  # replace with your actual controller IP
mode: rt_auto
poll_seconds: 120
movie_cleanup: 'off'
```

All four keys are defined in the app schema:
- `twinkly_ip`: private IPv4 string, not an HA host address, hostname or external IP.
- `mode`: exact enum in config.yaml.
- `poll_seconds`: integer 60–600; 120 recommended. It is the feed check interval, not the publisher's scene generation frequency.
- `movie_cleanup`: quote `'off'` or `'ai_only'` in YAML. Leave `'off'` by default. AI-only cleanup can use an all-movies deletion endpoint and is guarded by full verified local archives and an empty playlist. Never enable it as a troubleshooting shortcut; obtain separate informed approval.

**Brightness:** local scene gain is capped at 100% 06:00–22:59, 8% 23:00–05:59 Europe/Warsaw. Lower requested scene brightness remains respected. The global controller brightness is never intentionally overwritten. A controller-stored movie may retain baked brightness when the add-on is stopped; strict schedule enforcement requires running control. Automatic MOVIE uploads near the night boundary are deferred.

## 5. Codex / assistant: automated setup runbook

Copy the prompt below into ChatGPT or Codex, with the repository opened or linked. A browser-only assistant can guide the UI. A Codex session with authorized access to the actual HA terminal or an appropriate Supervisor API can perform the setup. A clone of the GitHub repository alone is not access to a user's HA installation.

> Configure Twinkly AI Director from https://github.com/mpuchara/HA_TWINKLY_AI on my Home Assistant. Read AGENTS.md, docs/CONFIGURATION.md and twinkly_ai_director/config.yaml first. Find the actual HA instance and confirm the Twinkly IP with me or existing device metadata. Check existing installations; don't run two controllers. Install or update only this app and preserve existing settings. Start in diagnostic and verify logs. Ask me before active mapping or playback, then configure rt_auto (or hybrid_auto for RGBW only if I explicitly choose MOVIE). Use movie_cleanup='off'. Do not expose credentials, turn lights on, change global brightness, delete movies or touch other automations. Report actual version, mode, state, diagnostic and scene verification; distinguish physical confirmation from API success.

### A. Detect access and installation

- Use the user's existing authenticated UI first if no authorized terminal is available. If a browser login or physical operation is required, ask the user to perform it; do not bypass authentication.
- In an existing authorized HA terminal, discover available commands with `ha help` and `ha apps --help` or `ha addons --help` on older CLI versions. Use the actual installed CLI's help rather than guessing subcommands; `ha core info --raw-json` can confirm the environment. If the CLI does not expose a required operation, use the authorized UI or Supervisor API below.
- Only use the Supervisor API from a trusted environment already allowed to access it. A standard Home Assistant Core long-lived token is not automatically a Supervisor administrator credential. Do not enable privileged access or expose the Supervisor API to the internet to make setup work. If the permissions are missing, use UI or hand off.

### B. Supervisor API procedure (when authorized)

The official API uses `http://supervisor` within the Supervisor network with an already provided `SUPERVISOR_TOKEN`. Use the legacy/stable paths below; current HA interfaces may label them Apps. Do not print the token or put it in files, chat, logs or shell history. Commands are examples for the authorized environment, not commands run on an arbitrary PC.

Read-only example (requires curl and jq, or use equivalent JSON tooling):

```sh
# Never enable shell tracing while handling credentials.
test -n "$SUPERVISOR_TOKEN" || { echo "No authorized Supervisor token; use HA UI."; exit 1; }
sv_get() {
  curl --silent --show-error --fail-with-body --max-time 30 \
    -H "Authorization: Bearer $SUPERVISOR_TOKEN" "http://supervisor$1"
}
sv_get /addons | jq -e 'if .result=="ok" then .data.addons | map(select(.name=="Twinkly AI Director")) else error(.message) end'
sv_get /store/repositories | jq -e 'if .result=="ok" then .data else error(.message) end'
```

Execute the following operations **one at a time** and check HTTP status, JSON `result == "ok"`, and relevant data after every step. An empty successful response is not proof of installation; re-read state.

| Step | Method and path | Payload / required check |
| --- | --- | --- |
| 1 | GET /addons | Find existing installed app(s), state and full slug; if multiple, resolve which to retain |
| 2 | GET /store/repositories | Find repository by actual source URL; if present skip adding |
| 3 | POST /store/repositories | JSON: `{"repository":"https://github.com/mpuchara/HA_TWINKLY_AI"}`; only if missing and authorized |
| 4 | POST /store/reload; GET /store/addons | If required, refresh and discover actual full slug for correct source; do not hardcode a hash |
| 5 | GET /store/addons/{slug}/availability | Confirm availability; stop on incompatible architecture |
| 6 | POST /store/addons/{slug}/install | If not installed, body `{"background":false}`; wait for completion and re-read installed list; no duplicate |
| 7 | GET /addons/{slug}/info | Check installed version, existing options/state; preserve private backup of options. If update is requested, use app store Update/backup or POST /store/addons/{slug}/update with `{"backup":true,"background":false}` |
| 8 | POST /addons/{slug}/options | Save complete options object with confirmed IP, `diagnostic`, 120, `off`; merge any existing valid options; do not overwrite unrelated app settings |
| 9 | POST /addons/{slug}/start (or /restart if already started) | Verify log output through GET /addons/{slug}/logs and GET /addons/{slug}/info |
| 10 | User confirms physical readiness | Proceed to rt_spatial only with authorization |
| 11 | POST /addons/{slug}/options then /start or /restart | Select approved production mode; verify log, state and actual options; report any unresolved issue |

Example **options** payload, substituting only the real confirmed IP and selected mode:

```json
{
  "options": {
    "twinkly_ip": "192.168.1.100",
    "mode": "diagnostic",
    "poll_seconds": 120,
    "movie_cleanup": "off"
  }
}
```

For POST calls use the same local authorization header and `Content-Type: application/json`. Do not send the example IP to the actual app. Check `GET /addons/{slug}/info` to validate stored options; `/addons/self/options/config` reads only the calling app's validated configuration, not the target app's. On 401/403, stop rather than broadening permissions. On ambiguous timeout or 409, re-read state before retrying; never blindly repeat a controller write. Use official [Supervisor API overview](https://contributors.home-assistant.io/apps/supervisor-api/), [store endpoints](https://contributors.home-assistant.io/apps/supervisor-api/store/) and [app endpoints](https://contributors.home-assistant.io/apps/supervisor-api/apps/) for current details. API procedure is documented from those sources, not tested against a live HA instance here.

### C. Acceptance and rollback

- Installation confirmed: correct app source, slug, version, options, one active controller instance.
- Diagnostic confirmed: RGB or RGBW profile, LED count matches actual setup, controller reachable. Mapping confirmed: user observes correct orientation in rt_spatial. Normal playback: `RT active` or `MOVIE confirmed` and scene name; physical observation still required.
- If the user reports flicker, bad mapping or unexpected light state, stop only this app, restore prior options from backup, and let the user resume their usual effect in the official app. Do not force global brightness, power or movie deletion.

## 6. Troubleshooting

| Symptom / relevant log | Action |
| --- | --- |
| Cannot see app | Check HA OS/Supervisor, repository added and store refreshed, architecture aarch64/amd64; review Supervisor build logs |
| Controller unreachable | Confirm exact private IP, LAN connectivity from HA, HTTP/UDP 7777, device online; no port forwarding |
| `Incomplete LED map` / `Degenerate spatial map` | Recreate photographic map in Twinkly app; inspect rt_spatial. Avoid linear mapping |
| `PAUSED` / manual override | Do not automatically override user; close other Twinkly clients, confirm lights already on, restart manually if authorized |
| `Rejected new scene or feed unavailable` | Distinguish invalid/expired JSON, media validation or HTTPS failure; inspect feed and scene expiry |
| `MOVIE unavailable` / `MOVIE -> RT fallback for this session` | Use RT if suitable; check inventory with probe; restart hybrid only when user wants retry. Do not enable deletion |
| `MOVIE confirmed` but incorrect lights | API verification is not physical; inspect actual tree, LED channels and mapping; use RT diagnostic if approved |
| No hourly changes | Check public scene timestamp/ID and HA logs separately. The add-on polls; the external publisher is responsible for a new scene |
| Night dimming not applied | Check effective requested brightness, timezone, operating mode; MOVIE baked gain may remain when the app is stopped |

For advanced technical diagnostics and historical versions, see [DOCS.md](../twinkly_ai_director/DOCS.md). Do not use legacy `test`/`auto` as first choice for modern GIF playback.

## 7. Manual Samba installation / upgrade

Only if the repository method is unsuitable: [download the 1.3.0 Samba ZIP](https://github.com/mpuchara/HA_TWINKLY_AI/raw/main/releases/Twinkly_AI_Director_1.3.0_Samba.zip), extract the `twinkly_ai_director` directory in the HA local apps/addons share (commonly `addons` via Samba). Refresh app store, install or rebuild the local app. Follow steps 2–4 above. Local and repository builds have separate full slugs. Stop old instance first, back up configuration, do not overwrite another app or remove data. For repository upgrade use normal store Update; no manual source edits to the installed container.

## 8. Publisher / scene integration (optional, developers only)

For the authorized publisher, use [ChatGPT scheduled publishing setup](PUBLISHER.md) with two ready-to-copy task prompts (main at :00, deduplicated verification/retry at :15). Do not create publisher tasks for everyday consumers; they already read the shared feed. A personal feed requires a separate authorized target and an explicit app feed URL change/rebuild.

A normal user needs only the public [scene feed](../scenes/current.json). The fixed URL is `https://raw.githubusercontent.com/mpuchara/HA_TWINKLY_AI/main/scenes/current.json`. This is a shared feed for all installations. Only a repository-authorized publisher may write it; never publish private addresses, mapping coordinates, credentials, or user data.

Scene schema and artistic guidance: [AGENTS.md](../AGENTS.md) and [renderer.py](../twinkly_ai_director/renderer.py). Installing locally doesn't require a GitHub token. The publishing service must generate valid new media, write using current SHA and re-read to verify; do not claim a new scene based on task status alone. No automatic changes to GitHub Actions or user automation configuration.

## Polska instrukcja szybkiego startu

1. W Home Assistant OS wejdź w **Ustawienia → Aplikacje/Dodatki → Zainstaluj aplikację/Sklep dodatków → ⋮ → Repozytoria**. Dodaj `https://github.com/mpuchara/HA_TWINKLY_AI`.
2. Zainstaluj **Twinkly AI Director**. W Konfiguracji wstaw rzeczywisty adres IP sterownika Twinkly, nie przykładowy adres. Ustaw `mode: diagnostic`, `poll_seconds: 120`, `movie_cleanup: 'off'`.
3. Zapisz, uruchom, sprawdź logi. Przy lampkach już włączonych i zamkniętej aplikacji Twinkly uruchom `rt_spatial` i oceń fizycznie mapowanie.
4. Ustaw `rt_auto` (zalecany na początek) lub `hybrid_auto` (tylko RGBW; jeżeli świadomie chcesz MOVIE i akceptujesz krótkie wygaszenie przy zmianie filmu). Zapisz i uruchom ponownie. Zweryfikuj logi i rzeczywisty efekt.

**Wklej do ChatGPT/Codexa:**

> Skonfiguruj Twinkly AI Director z https://github.com/mpuchara/HA_TWINKLY_AI w moim Home Assistant. Przeczytaj AGENTS.md, docs/CONFIGURATION.md oraz twinkly_ai_director/config.yaml. Ustal faktyczny adres IP Twinkly i rodzaj instalacji HA, sprawdź poprzednie instancje, zachowaj ustawienia i zainstaluj wyłącznie ten dodatek. Zacznij od diagnostic i zweryfikuj logi. Po mojej zgodzie przetestuj mapowanie i ustaw rt_auto (hybrid_auto tylko dla RGBW i jeśli zdecyduję się na MOVIE). Nie kasuj filmów, nie zmieniaj globalnej jasności, nie włączaj lampek samodzielnie ani nie zmieniaj innych automatyzacji. Jeśli nie masz dostępu do mojego HA, poprowadź mnie krok po kroku. Podaj faktyczny wynik, nie tylko plan.

