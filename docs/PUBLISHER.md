# Scheduled scene publishing with ChatGPT

This guide is for the **authorized owner/operator of a scene feed** (not every user of the Home Assistant app). The installation is separate: [CONFIGURATION.md](CONFIGURATION.md). Read [AGENTS.md](../AGENTS.md) before publishing.

## 1. Choose the correct role

| Role | What to set up |
| --- | --- |
| Ordinary Twinkly AI Director user | Install and configure Home Assistant. The app already reads the public feed. No ChatGPT Tasks, GitHub write access or OpenAI API key required. |
| Authorized operator of the public feed | Configure the two scheduled ChatGPT tasks below, using your own authorized GitHub connection. Only one coordinated publishing pair should own the shared feed. |
| User wanting personal AI-generated scenes | Ask the owner for a separately authorized feed, or maintain a fork and explicitly adapt the app's fixed feed URL in director.py (requires a reviewed app change/rebuild, not just changing a JSON option). Do not point an automatic writer at the public feed without permission. |

The default feed is `mpuchara/HA_TWINKLY_AI`, `main`, `scenes/current.json`; every normal installation sees it. The shared feed must not contain personal IPs, mapping coordinates, credentials or other sensitive data. This guide uses the owner's existing public scene policy (season Dec 1–Jan 6, Europe/Warsaw); coordinate alternate schedules explicitly.

## 2. Prerequisites and authorization

1. In ChatGPT settings, look for Plugins/Apps/Connected accounts and connect **GitHub**. Authorize only the intended repository and permissions. If a login or consent step is required, complete it yourself. A public repository or a read-only GitHub connector is not write authorization.
2. Check that the selected ChatGPT task experience can actually execute code to generate GIF bytes **and perform authorized GitHub file writes**. Features depend on account, plan, workspace policy, allowed tools and execution context. Merely connecting GitHub, having Codex access elsewhere or receiving a scheduled report does not prove a task can write.
3. Before enabling automatic publication, run a manual end-to-end publishing test in an authorized environment and confirm the commit and re-read of the exact JSON. Use a disposable authorized test repo/feed if not ready to affect production; do not casually overwrite the shared feed. Test the actual scheduled execution context as well, because access in an interactive chat may differ.
4. Ask ChatGPT to create two scheduled tasks with exact local timing, as below. Inspect existing tasks before creating; **edit existing equivalents, do not create duplicates**. Confirm title, active status, schedule, timezone, full instructions, required account authorization and next run. If a confirmation is required, approve via the normal UI.
5. The usual publishing target is one new scene per hour. Never create a second publisher with an independent animation schedule; the second task is a deduplicated retry, not another scene every 15 minutes.

Official resources: [Scheduled tasks in ChatGPT](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt), [Connecting GitHub to ChatGPT](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt). UI labels and plan capabilities may change; verify on the actual account.

## 3. Recommended schedule

| Task | Exact schedule (Europe/Warsaw) | Action |
| --- | --- | --- |
| Twinkly — Creative AI Director | Every hour at :00 | Generate, validate, publish and verify one scene |
| Twinkly — Publication check | Every hour at :15 | Read shared feed; if valid scene already published for this hour, do nothing; otherwise perform the same publication procedure |

Both operate during Dec 1–Jan 6 inclusive. Outside the season, take no write action and keep quiet. Pause them after the season if appropriate; do not create a new pair each year. Schedules are hourly and the check is offset; exact execution can still vary. This compensates for missed runs and write failures but does not guarantee service availability. If task creation fails due to plan/limits, keep the primary task or request the owner's decision rather than silently changing cadence.

## 4. Set up in one ChatGPT request

Paste this into ChatGPT **as the repository's authorized publisher** (not into a normal consumer's chat). The assistant should read both task prompts below, create or update the tasks, and return their saved schedules rather than providing only a plan.

> Read https://github.com/mpuchara/HA_TWINKLY_AI/blob/main/docs/PUBLISHER.md and AGENTS.md. I am authorized to publish the specified scene feed. Check my existing scheduled Twinkly tasks and GitHub access. Create or update exactly two active tasks with the complete instructions from sections 5 and 6: Creative AI Director every hour at minute 00 and Publication check at minute 15, Europe/Warsaw, during Dec 1–Jan 6 inclusive. Do not duplicate existing tasks. Verify that the GitHub connection supports writing in the scheduled execution context; request consent if needed. Do not claim success without actual scheduling confirmation. Do not change Home Assistant, repository code, GitHub Actions, or unrelated tasks. Tell me the next run of each task.

If ChatGPT cannot read the document, copy the complete prompts from sections 5–6 into the task creation chat separately. When scheduling, specify the times alongside the prompt; the body of the saved task should be an instruction for a **single run**. If the task UI allows a model/effort choice, use an available model that can execute and verify writes; a fast conversational model is not sufficient if it lacks execution abilities.

## 5. Task 1 — Creative AI Director (full prompt)

Schedule: every hour at minute 00, Europe/Warsaw. Copy the following prompt as the task instructions.

```text
Read AGENTS.md and docs/PUBLISHER.md if accessible; the following instructions are sufficient for one execution. From December 1 through January 6 inclusive, Europe/Warsaw, publish a new original Twinkly RGBW GIF for each hour. This is an execution task, not a reminder or a report. Start with an actual GitHub fetch of mpuchara/HA_TWINKLY_AI, branch main, scenes/current.json. If the owner has selected a different authorized feed, use that explicitly confirmed repository/branch/path instead. Never publish to a repository merely because it is public. Do not use GitHub Actions, a separate API, or substitute procedural/fallback scenes.

Deduplicate: the publishing convention is expires_at = actual publication time + 3h; compare floor((time + 6 minutes)/3600000) for now and the inferred publication time. If the existing valid media scene was already published for this hour, do not overwrite it. If this convention cannot be relied on (e.g. another publisher writes the feed), verify commit history or stop and resolve publisher ownership rather than guessing. Allow the scheduling tolerance without changing the configured daypart brightness. Check actual time in Europe/Warsaw before generating.

Create an original scene with 3–6 contrasting saturated colors (sapphire, turquoise, violet, ruby, amber-orange gold, white), large ribbons, rings, comets, auroras or other distinct geometry, smooth HSV/HSL transitions without strobing, soft 4–8px edges and independent warm white pearls. Reference: Jewel Prism Waltz, commit ce149a30257b103a0bc09ca5097b157cde940658, physically accepted on the reference tree; never just replay it. Bias gold toward orange, avoid greenish yellow. The renderer extracts W=min(R,G,B); encode a desired RGBW mixture with RGB=(r+w,g+w,b+w), min(r,g,b)=0 and max <=255; white_channel=true. Preserve strong chromatic contrast without hard temporal steps. Night 23:00–05:59: only calm warm amber/copper/gold/white gradients, no flashing, sparks or point pulses, brightness 0.08. Day 06:00–22:59: brightness 1.0.

Generate using available executable code in the same run as GitHub tools. Conservative GIF: 24×40, 96–160 complete opaque frames, 50 ms each, max 192 KiB decoded (128 frames/6.4s is a proven profile); GIF89a, global palette, NETSCAPE2.0 loop=0, full x=y=0 descriptors, disposal=2, no transparency/interlace. Simple JS encoder: min LZW code size=8, literals, CLEAR=256 every <=200 pixels, END=257, fixed 9-bit LSB-first codes and subblocks <=255 bytes; programmatically Base64-encode. Independently decode all frames, compare RGB pixels, validate geometry/timing/loop and check 15 FPS resampling including loop boundary. If generation/validation fails, correct or simplify the new GIF within this run, not the publishing obligation. Do not publish malformed or substitute media.

Build full JSON with fresh UUID v4 id, ASCII name 1–24 characters matching [A-Za-z0-9 _-], pattern="media", media_b64, projection="xy", flip_y=true, white_channel=true, brightness according to daypart, expires_at UTC now+3h. No private IPs, tokens, maps or other data.

MANDATORY: use actual GitHub file update with current blob SHA, then fetch the path again and compare the entire JSON, including exact media_b64. On write failure or conflict, re-fetch SHA and content; if intended scene is already present, verify it; if another valid scene was published for this hour, do not overwrite it. Otherwise retry up to 3 additional times. Do not blindly retry an ambiguous write. Do not end after reading, generating or describing a plan if a valid publication can still be attempted. Only report publication success after confirmed write and re-read; give scene name, frame count, brightness, validation result and true commit link. If tools are unavailable or all legitimate attempts fail, report the exact blocker and do not claim success. Never claim physical playback without observation.
```

## 6. Task 2 — Publication check (full prompt)

Schedule: every hour at minute 15, Europe/Warsaw. Use the same repository and policy as task 1. Copy the following prompt.

```text
You are the independent publication verification/retry task, not a competing publisher. During the season, fetch the actual current feed first. If a valid scene for this hour exists, make no write and send no routine notification. If it is missing, execute the entire procedure below to create a normal new original scene, not an emergency substitute. In case of conflict, re-read and respect a valid scene already published for the hour.

Read AGENTS.md and docs/PUBLISHER.md if accessible; the following instructions are sufficient for one execution. From December 1 through January 6 inclusive, Europe/Warsaw, publish a new original Twinkly RGBW GIF for each hour. This is an execution task, not a reminder or a report. Start with an actual GitHub fetch of mpuchara/HA_TWINKLY_AI, branch main, scenes/current.json. If the owner has selected a different authorized feed, use that explicitly confirmed repository/branch/path instead. Never publish to a repository merely because it is public. Do not use GitHub Actions, a separate API, or substitute procedural/fallback scenes.

Deduplicate: the publishing convention is expires_at = actual publication time + 3h; compare floor((time + 6 minutes)/3600000) for now and the inferred publication time. If the existing valid media scene was already published for this hour, do not overwrite it. If this convention cannot be relied on (e.g. another publisher writes the feed), verify commit history or stop and resolve publisher ownership rather than guessing. Allow the scheduling tolerance without changing the configured daypart brightness. Check actual time in Europe/Warsaw before generating.

Create an original scene with 3–6 contrasting saturated colors (sapphire, turquoise, violet, ruby, amber-orange gold, white), large ribbons, rings, comets, auroras or other distinct geometry, smooth HSV/HSL transitions without strobing, soft 4–8px edges and independent warm white pearls. Reference: Jewel Prism Waltz, commit ce149a30257b103a0bc09ca5097b157cde940658, physically accepted on the reference tree; never just replay it. Bias gold toward orange, avoid greenish yellow. The renderer extracts W=min(R,G,B); encode a desired RGBW mixture with RGB=(r+w,g+w,b+w), min(r,g,b)=0 and max <=255; white_channel=true. Preserve strong chromatic contrast without hard temporal steps. Night 23:00–05:59: only calm warm amber/copper/gold/white gradients, no flashing, sparks or point pulses, brightness 0.08. Day 06:00–22:59: brightness 1.0.

Generate using available executable code in the same run as GitHub tools. Conservative GIF: 24×40, 96–160 complete opaque frames, 50 ms each, max 192 KiB decoded (128 frames/6.4s is a proven profile); GIF89a, global palette, NETSCAPE2.0 loop=0, full x=y=0 descriptors, disposal=2, no transparency/interlace. Simple JS encoder: min LZW code size=8, literals, CLEAR=256 every <=200 pixels, END=257, fixed 9-bit LSB-first codes and subblocks <=255 bytes; programmatically Base64-encode. Independently decode all frames, compare RGB pixels, validate geometry/timing/loop and check 15 FPS resampling including loop boundary. If generation/validation fails, correct or simplify the new GIF within this run, not the publishing obligation. Do not publish malformed or substitute media.

Build full JSON with fresh UUID v4 id, ASCII name 1–24 characters matching [A-Za-z0-9 _-], pattern="media", media_b64, projection="xy", flip_y=true, white_channel=true, brightness according to daypart, expires_at UTC now+3h. No private IPs, tokens, maps or other data.

MANDATORY: use actual GitHub file update with current blob SHA, then fetch the path again and compare the entire JSON, including exact media_b64. On write failure or conflict, re-fetch SHA and content; if intended scene is already present, verify it; if another valid scene was published for this hour, do not overwrite it. Otherwise retry up to 3 additional times. Do not blindly retry an ambiguous write. Do not end after reading, generating or describing a plan if a valid publication can still be attempted. Only report publication success after confirmed write and re-read; give scene name, frame count, brightness, validation result and true commit link. If tools are unavailable or all legitimate attempts fail, report the exact blocker and do not claim success. Never claim physical playback without observation.
```

## 7. Validate and troubleshoot the tasks

- Inspect the task list/history and GitHub file history after the first full hour and the :15 check. Verify a new UUID, valid future expiration and **a real commit** with full scene media. Inspect `scenes/current.json` independently if possible. Verify no duplicate commit if the first task worked.
- Verify that ChatGPT generated media and actually used the repository update action. An automation marked completed can still have produced only a report; this is not success.
- Check the Home Assistant log separately (`RT scene changed`, `RT active` or `MOVIE confirmed`). A repository commit does not prove Home Assistant downloaded it, and API confirmation does not prove physical LEDs. Ask for physical observation when necessary.
- If the task reports missing GitHub write access or tool access, inspect the task's environment/permissions; reconnect through official UI, approve operations if required, and test again. Do not embed tokens in prompts or weaken security.
- If the first task misses publication, the independent :15 task attempts it. If both keep failing before any tool call, verify model/task capability and plan limits; do not just extend the prompt or report repeated success. Ask the owner whether to adopt a different dedicated publisher architecture if scheduled execution cannot reliably write. Do not enable GitHub Actions or alter repository architecture without authorization.
- To stop publishing: pause both tasks, not the Home Assistant app. The app's cache and local recovery may keep existing animation visible; these are playback safeguards, not publisher substitutes.

## Polska instrukcja

1. Zwykły użytkownik dodatku nie musi niczego planować w ChatGPT — korzysta ze wspólnej sceny odczytywanej przez Home Assistant.
2. Jeśli masz **uprawnienia do publikacji własnego lub wspólnego feedu**, połącz GitHub w ustawieniach ChatGPT i potwierdź, że zadania mają dostęp do odczytu, obliczeń i zapisu. Nie podawaj tokenów w rozmowie.
3. Wklej polecenie poniżej. Jeśli ChatGPT nie może odczytać instrukcji z GitHuba, skopiuj pełne prompty z sekcji 5 i 6. Zweryfikuj, że zadania rzeczywiście istnieją, a nie tylko zostały opisane.

> Przeczytaj https://github.com/mpuchara/HA_TWINKLY_AI/blob/main/docs/PUBLISHER.md i AGENTS.md. Mam uprawnienia do publikowania wskazanego feedu. Sprawdź moje istniejące zadania Twinkly oraz dostęp GitHub. Utwórz lub zaktualizuj dokładnie dwa aktywne zadania: Twinkly – kreatywny AI Director co godzinę o pełnej godzinie oraz Twinkly – kontrola publikacji co godzinę w minucie 15, strefa Europe/Warsaw, sezon 1 grudnia–6 stycznia włącznie. Użyj kompletnej treści sekcji 5 i 6 dokumentu. Drugie zadanie ma publikować tylko wtedy, gdy pierwsze nie opublikowało poprawnej nowej sceny w tej godzinie. Nie twórz duplikatów, nie używaj animacji zastępczych ani GitHub Actions, nie zmieniaj innych zadań. Potwierdź faktyczne zapisanie harmonogramów i weryfikację dostępu, a następnie podaj daty kolejnych wykonań.

4. Po pierwszym przebiegu sprawdź faktyczny commit i nowy identyfikator sceny w GitHub. Po :15 sprawdź, czy nie została niepotrzebnie opublikowana druga scena. W Home Assistant sprawdź logi oraz fizyczną choinkę. Stan „ukończone” w ChatGPT bez nowego commitu nie oznacza zrealizowania zadania.
