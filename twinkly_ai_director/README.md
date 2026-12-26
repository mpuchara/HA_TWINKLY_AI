# Twinkly AI Director 1.3.0 – RGB + RGBW

Lokalny dodatek Home Assistant Supervisor, instalowany przez Sambę. Nie jest to integracja HACS.

RGB i RGBW są wykrywane automatycznie. Dla RGB używaj `rt_channels`, `rt_spatial` i `rt_auto`; wymagane oprogramowanie 2.4.14+ z RT v3. Tryby MOVIE/hybrid i starsze auto/test pozostają tylko dla RGBW. RGB zweryfikowano testami programowymi, nie na fizycznych lampkach.

## Aktualizacja

1. Zatrzymaj dotychczasowy dodatek i zachowaj kopię jego katalogu oraz konfiguracji.
2. Rozpakuj ZIP do udziału `addons`, zastępując pliki w istniejącym katalogu `twinkly_ai_director` (nie twórz podwójnego zagnieżdżenia).
3. W HA odśwież sklep dodatków i użyj opcji aktualizacji lub przebudowy lokalnego dodatku. Sprawdź, czy wersja to 1.3.0.
4. Pozostaw dotychczasowy `twinkly_ip`. W konfiguracji ustaw `mode: rt_auto`, `poll_seconds: 120`. Włącz choinkę normalnie, zamknij aplikację Twinkly i uruchom dodatek. Nie uruchamiaj drugiego klienta RT równocześnie.
5. W logach powinny pojawić się `Twinkly AI Director 1.3.0`, `RT start` oraz później `RT active`. Po przyjęciu nowej sceny pojawi się `RT scene changed`.

## Tryby

- `rt_auto`: ciągłe odtwarzanie; sprawdzenie feedu co 120 s (konfigurowalne 60–600 s), nowe sceny przyjmowane automatycznie po walidacji. Harmonogram publikowania scen jest osobnym zadaniem zewnętrznym, nie częścią dodatku.
- `rt_gif`: ciągła, lokalna animacja Blue Ribbon Recovery, oparta na testowym GIF-ie z 1.1.2. Bez pobierania scen z GitHuba. Działa do zatrzymania lub wykrycia ręcznej zmiany stanu.
- `rt_channels`, `rt_index`, `rt_spatial`, `rt_test`: testy ograniczone do 60 s; po zakończeniu sterownik może wrócić do poprzedniego filmu.
- `diagnostic`, `probe`, `test`, `auto`: zachowane starsze tryby. Do animacji GIF używaj RT.

## Zmiany 1.2.1

- Usunięto 60-sekundowy limit dla `rt_gif`; lokalny GIF nie wygasa również po upływie daty ważności używanej w schemacie scen.
- `rt_auto` zaczyna od ostatniej zaakceptowanej sceny albo ruchomej niebieskiej wstęgi. Pobieranie i dekodowanie nowych scen odbywa się w tle. Zły feed nie przerywa pętli. Sceny po upływie 24 godzin od wygaśnięcia zastępuje lokalna animacja, a nie zatrzymanie RT.
- Lokalny cache `/data/rt_last_scene.json` zawiera wyłącznie deklaratywną scenę z publicznego feedu. Nie zawiera mapy LED ani danych logowania. Zapis atomowy; po restarcie scena jest ponownie renderowana i walidowana.
- Odrzucenie scen, w których mniej niż połowa klatek ma przynajmniej dwa różne kolory LED, również po redukcji do limitu nocnego. Jednolite sceny celowo nie są dopuszczane do `rt_auto`.
- Diagnostyka liczby kolorów GIF przed mapowaniem, po mapowaniu i po skalowaniu. Zachowane mapowanie fotograficzne 3D i format WRGB, 25 FPS, fragmenty UDP 900/900/600 dla 600 LED. Płynne przejścia 2 s pozostają aktywne.
- Limit jasności sceny (nie globalnego sterownika): 100% 06:00–22:59, 8% 23:00–05:59, Europe/Warsaw z obsługą zmiany czasu. Niższa wartość zadana w scenie pozostaje zachowana.
- Ponawianie odczytów po przejściowych błędach komunikacji. Brak automatycznego wymuszania RT, jeśli sterownik przeszedł do innego trybu albo zmieniono jasność. Nie można pewnie odróżnić automatycznego fallbacku sterownika od ręcznego wyboru filmu. W takiej sytuacji potrzebny jest restart dodatku; wyłączenie choinki zawsze ma pierwszeństwo.

## Weryfikacja

`python -m unittest -v test_director` (Python + Pillow + strefy czasowe). 16 przypadków testowych (nowe testy wymagają uruchomienia), w tym symulowany zegar i transport UDP: `rt_gif` oraz `rt_auto` z błędnym feedem działają przez 135 s czasu symulowanego, `rt_index` nadal kończy po 60 s, kontrola cache, jasności, jednolitych klatek, ręcznego wyłączenia, ponowień i crossfade. Nie są to testy fizycznego sprzętu ani budowania obrazu Supervisor. Wersja 1.2.1 wymaga potwierdzenia na choince. UDP nie potwierdza wyświetlenia pikseli.

Nie publikuj prywatnego adresu IP, mapowania ani tokenów sterownika.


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

