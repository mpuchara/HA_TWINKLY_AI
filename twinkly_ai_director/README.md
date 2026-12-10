# Twinkly AI Director 1.1.5 – Continuous Animation

Lokalny dodatek Home Assistant Supervisor, instalowany przez Sambę. Nie jest to integracja HACS.

## Aktualizacja

1. Zatrzymaj dotychczasowy dodatek i zachowaj kopię jego katalogu oraz konfiguracji.
2. Rozpakuj ZIP do udziału `addons`, zastępując pliki w istniejącym katalogu `twinkly_ai_director` (nie twórz podwójnego zagnieżdżenia).
3. W HA odśwież sklep dodatków i użyj opcji aktualizacji lub przebudowy lokalnego dodatku. Sprawdź, czy wersja to 1.1.5.
4. Pozostaw dotychczasowy `twinkly_ip`. W konfiguracji ustaw `mode: rt_auto`, `poll_seconds: 120`. Włącz choinkę normalnie, zamknij aplikację Twinkly i uruchom dodatek. Nie uruchamiaj drugiego klienta RT równocześnie.
5. W logach powinny pojawić się `Twinkly AI Director 1.1.5`, `RT start` oraz później `RT active`. Po przyjęciu nowej sceny pojawi się `RT scene changed`.

## Tryby

- `rt_auto`: ciągłe odtwarzanie; sprawdzenie feedu co 120 s (konfigurowalne 60–600 s), nowe sceny przyjmowane automatycznie po walidacji. Harmonogram publikowania scen jest osobnym zadaniem zewnętrznym, nie częścią dodatku.
- `rt_gif`: ciągła, lokalna animacja Blue Ribbon Recovery, oparta na testowym GIF-ie z 1.1.2. Bez pobierania scen z GitHuba. Działa do zatrzymania lub wykrycia ręcznej zmiany stanu.
- `rt_channels`, `rt_index`, `rt_spatial`, `rt_test`: testy ograniczone do 60 s; po zakończeniu sterownik może wrócić do poprzedniego filmu.
- `diagnostic`, `probe`, `test`, `auto`: zachowane starsze tryby. Do animacji GIF używaj RT.

## Zmiany 1.1.5

- Usunięto 60-sekundowy limit dla `rt_gif`; lokalny GIF nie wygasa również po upływie daty ważności używanej w schemacie scen.
- `rt_auto` zaczyna od ostatniej zaakceptowanej sceny albo ruchomej niebieskiej wstęgi. Pobieranie i dekodowanie nowych scen odbywa się w tle. Zły feed nie przerywa pętli. Sceny po upływie 24 godzin od wygaśnięcia zastępuje lokalna animacja, a nie zatrzymanie RT.
- Lokalny cache `/data/rt_last_scene.json` zawiera wyłącznie deklaratywną scenę z publicznego feedu. Nie zawiera mapy LED ani danych logowania. Zapis atomowy; po restarcie scena jest ponownie renderowana i walidowana.
- Odrzucenie scen, w których mniej niż połowa klatek ma przynajmniej dwa różne kolory LED, również po redukcji do limitu nocnego. Jednolite sceny celowo nie są dopuszczane do `rt_auto`.
- Diagnostyka liczby kolorów GIF przed mapowaniem, po mapowaniu i po skalowaniu. Zachowane mapowanie fotograficzne 3D i format WRGB, 25 FPS, fragmenty UDP 900/900/600 dla 600 LED. Płynne przejścia 2 s pozostają aktywne.
- Limit jasności sceny (nie globalnego sterownika): 100% 07:00–21:59, 23% 22:00–22:59, 10% 23:00–06:59, Europe/Warsaw z obsługą zmiany czasu. Niższa wartość zadana w scenie pozostaje zachowana.
- Ponawianie odczytów po przejściowych błędach komunikacji. Brak automatycznego wymuszania RT, jeśli sterownik przeszedł do innego trybu albo zmieniono jasność. Nie można pewnie odróżnić automatycznego fallbacku sterownika od ręcznego wyboru filmu. W takiej sytuacji potrzebny jest restart dodatku; wyłączenie choinki zawsze ma pierwszeństwo.

## Weryfikacja

`python -m unittest -v test_director` (Python + Pillow + strefy czasowe). 16 przypadków testowych (nowe testy wymagają uruchomienia), w tym symulowany zegar i transport UDP: `rt_gif` oraz `rt_auto` z błędnym feedem działają przez 135 s czasu symulowanego, `rt_index` nadal kończy po 60 s, kontrola cache, jasności, jednolitych klatek, ręcznego wyłączenia, ponowień i crossfade. Nie są to testy fizycznego sprzętu ani budowania obrazu Supervisor. Wersja 1.1.5 wymaga potwierdzenia na choince. UDP nie potwierdza wyświetlenia pikseli.

Nie publikuj prywatnego adresu IP, mapowania ani tokenów sterownika.
