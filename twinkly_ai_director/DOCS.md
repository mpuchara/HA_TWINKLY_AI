# Twinkly AI Director 1.1.4

Local animation streaming for mapped Twinkly RGBW lights. No ChatGPT or OpenAI API key is needed to play the public scene feed. The app renders scenes locally and communicates directly with the controller over the LAN.

## Requirements

- Home Assistant OS with Supervisor, on aarch64 (e.g. Raspberry Pi 5) or amd64.
- Twinkly RGBW controller, 1–1200 LEDs, firmware 2.4.14 or newer. Tested physically with 600 RGBW Gen 2 LEDs on 1.1.2; other devices and 1.1.3 hardware operation are not yet verified.
- A complete photographic 2D/3D mapping made in the official Twinkly app (required for spatial modes); 3D depth for cylindrical projection.
- Private LAN IPv4 address, reachable from Home Assistant over HTTP and UDP port 7777. No internet port forwarding. Internet access is needed for the public scene feed, not for the local ribbon.

## First start

1. Stop other Twinkly AI Director instances. If migrating from a Samba-installed local app, back up its configuration and stop it before using the repository version. Do not run both.
2. Open Configuration. Set your controller's own IP address and leave mode at diagnostic. Save and start; check Logs for controller profile and LED count.
3. Turn on the lights in the official Twinkly app, select a normal effect and close the app. Stop competing automations that control the same lights during testing.
4. Set mode to rt_spatial, save and restart. Expect red at the top, yellow in the middle and green at the bottom. This test ends after 60 seconds; the controller may resume its previous movie.
5. Set mode to rt_gif and restart for continuous Blue Ribbon Recovery, or rt_auto for continuous playback of the public scene feed.

Example configuration (replace the example address with your own):

```yaml
twinkly_ip: "192.168.1.100"
mode: rt_auto
poll_seconds: 120
```

## Modes

| Mode | Purpose |
| --- | --- |
| diagnostic | Read controller capabilities; no login or lighting commands |
| probe | Authenticated capability inspection |
| rt_channels | RGBW channel test; 60 seconds |
| rt_index | Wiring-index color groups; 60 seconds |
| rt_spatial | Three spatial height bands; 60 seconds |
| rt_test | Procedural test; 60 seconds |
| rt_gif | Continuous local moving blue ribbon |
| rt_auto | Continuous public scene feed, cached scene and local fallback |
| test / auto | Legacy movie upload modes; not recommended for GIF playback |

## Operation and troubleshooting

The scene feed is checked every 120 seconds by default (60–600 seconds). Its author controls when a new scene is published; this app does not generate scenes with an AI model and does not guarantee hourly changes. The default feed is fixed in the source to this repository's scenes/current.json. New valid scenes crossfade over two seconds. Invalid or uniform frames are rejected. Cached scenes may be retained up to 24 hours after expiry, then the local ribbon takes over. The scene brightness ceiling is 100% from 07:00 to 17:00, 23% from 17:00 to 23:00 and 10% overnight, in Europe/Warsaw (currently hardcoded). The controller's global brightness remains unchanged.

If all lights show one color, test rt_spatial and rt_gif and review frame diagnostics. If RT stops when another client changes the mode or brightness, stop conflicting automations and restart manually. The app intentionally does not force RT after a possible manual override or switch lights on automatically. An HTTP 401 may indicate another client has invalidated the XLED session. UDP has no pixel acknowledgement. A successful log entry does not prove the physical result.

Keep IP addresses, tokens, full LED maps and unredacted logs private. The public feed contains only declarative scenes. It is fetched over HTTPS; no remote code is executed.

## Polski

W konfiguracji wpisz własny adres IPv4 sterownika, ustaw najpierw diagnostic i sprawdź logi. Włącz lampki w oficjalnej aplikacji i wykonaj test rt_spatial (60 s). Następnie wybierz rt_auto albo rt_gif. Nie uruchamiaj dwóch instancji jednocześnie. Przy ręcznej zmianie trybu sterownik nie jest ponownie przejmowany na siłę. Jasność według czasu Europe/Warsaw; ustawienie jest obecnie zapisane w kodzie.

Pełna instrukcja instalacji: https://github.com/mpuchara/HA_TWINKLY_AI#installation
