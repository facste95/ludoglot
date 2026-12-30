# Ludoglot on Steam Deck: offline game translator for Decky Loader

> **Test status.** On a Steam Deck in Gaming Mode, downloads, screen capture, text recognition and translation with `Hy-MT3 1.8B` were checked with pictures of a game, and the overlay was seen over a real game. The screen reader was checked on a separate, private Gamescope of the Deck, with hundreds of pauses. The panel was tested with a simulated Steam on the compiled bundle, and on the Deck over a real game with simulated button presses: tabs, menus, saved changes and the area picker. The automated suite covers RPC calls, OCR, captures and simulated CLIs. On the Deck, shortcuts of one button were recorded with the physical buttons, and a whole page of a game was translated in **Manual**. Combinations that share a button are covered only by simulated tests. For `Qwen3 1.7B` and `Qwen3 4B`, only the official metadata, license (`Apache-2.0`), sizes and SHA-256 were checked.

Use this guide to install the plugin from its ZIP and translate the English text of offline games in Gaming Mode, without modifying SteamOS and without root privileges. Ludoglot is not in the Decky store.

The panel is in English. This guide gives command names as they appear on screen. The default target language is Italian.

---

## 1. Requirements, SteamOS unknowns and warnings before you start

- **Decky Loader** must already be installed separately ([SteamDeckHomebrew/decky-loader](https://github.com/SteamDeckHomebrew/decky-loader)). The plugin does not request the `root` flag (`"flags": []`).
- **Tools expected on SteamOS.** You need `pw-dump` (PipeWire with a single `Video/Source` source named `gamescope`), `/usr/bin/python3` with its GStreamer bindings (`python-gobject`, GStreamer 1.24+ with `pipewiresrc`, `queue`, `videoscale`, `videoconvert`, `appsink`), `/usr/bin/setpriv` for the local model, system libraries compatible with `llama-server` (`libgomp`, `libssl`, `glibc`) and valid CA certificates for HTTPS downloads. Exact availability changes between SteamOS versions and must be checked on the device.
- **Overlay visibility.** To show translations with the panel closed without taking input away from the game, the plugin uses an internal Steam composition feature. If a SteamOS or Steam update changes or removes it, **Start** stays blocked with `Steam overlay unavailable`.
- **Sleep.** When the Deck goes to sleep, reading stops and the session stays open. When it wakes up, translation goes on by itself.
- **Warning: [Gamescope #2641](https://github.com/ValveSoftware/gamescope/issues/2641).** Gamescope can crash, and close the game, when a program that reads the screen connects or leaves. Ludoglot opens one connection at the first reading and keeps it until the plugin is unloaded. Between two readings the connection is paused and costs nothing. Even so, **save the game** before the first test and before updating or removing the plugin.
- **Offline games only.** Continuous reading of online games is not supported, and *Path of Exile 2* (AppID `2694490`) is blocked.
- **First test offline.** You do not need API keys or CLIs for the first test.

---

## 2. Moving from TranslateGame to Ludoglot

Decky Loader gives each plugin its own folders (`DECKY_PLUGIN_SETTINGS_DIR` and `DECKY_PLUGIN_RUNTIME_DIR`), usually named after the plugin name in `plugin.json`. With the new name, Decky provides new folders, usually `~/homebrew/settings/Ludoglot/` and `~/homebrew/data/Ludoglot/`. Ludoglot does not read or migrate files from the old `TranslateGame` folders.

If you already had `TranslateGame` installed, follow these steps.

1. Open **TranslateGame** in Gaming Mode and stop the session.
2. Switch to **Desktop Mode** and copy the old folders by hand. They are usually `~/homebrew/settings/TranslateGame/` for settings, glossaries and profiles, and `~/homebrew/data/TranslateGame/` for models, engine and OCR.
3. Uninstall **TranslateGame** from Decky Loader. Do not keep both plugins installed or active at the same time.
4. Install `Ludoglot.zip` as described below. To reuse glossaries, profiles or files you already downloaded, copy them by hand into the new **Ludoglot** folders while the session is stopped. Then use **Verify and repair** in the local catalog to check the SHA-256 hashes again.

---

## 3. Local installation from ZIP

1. Take the ZIP with `Decky-Loader` in its name from the [Releases](../../../releases) page and copy it to the Steam Deck, for example to `Downloads`. You can compare the result of `shasum -a 256` on the file with its line in `SHA256SUMS`. If you start from the source code, `npm ci && npm run check` builds the same package in `out/Ludoglot.zip`.
2. Switch to **Gaming Mode** and press the **Quick Access (`...`)** button.
3. Open **Decky**, then its settings with the gear icon, and turn on developer mode (**Developer**).
4. In the developer tab, choose **Install Plugin from ZIP** and select the ZIP.
5. Open **Ludoglot** from the Decky plugin list.

With a game open, the panel title shows the game name followed by **Ludoglot** and the version you installed.

---

## 4. Sources, sizes, local catalog and removal

The ZIP contains no binaries or models. The **Model** tab shows the components needed by the roles you chose and the **Local catalog** selector, which also lists models that are installed but not selected. Under its button you see the size, or the space needed and the free space. The sources are in the table below. The required space includes a reserve of 128 MiB (~134 MB) for extracting `llama-server`. The shared engine and OCR are stored only once.

| Choice | Downloaded files | Download size | Official source |
|---|---|---|---|
| **English OCR** (OCR only) | `tesseract.x86_64` (13.3 MB) + `eng.traineddata` (4.1 MB) | ~17.4 MB | [DanielMYT/tesseract-static](https://github.com/DanielMYT/tesseract-static/releases/tag/tesseract-5.5.6) · [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| **CPU engine + OCR** (shared by the local models) | `llama-b13604-bin-ubuntu-x64.tar.gz` (24.8 MB, ~88 MB extracted) + OCR (17.4 MB) | ~42.2 MB | [ggml-org/llama.cpp b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604) + OCR above |
| **Hy-MT3 1.8B** (default, translation only) | `Hy-MT3-1.8B-Q4_K_M.gguf` | ~1.35 GB (`1,348,432,160` bytes) | [tencent/Hy-MT3-1.8B-GGUF](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF) |
| **Qwen3 0.6B** | `Qwen3-0.6B-Q8_0.gguf` | ~639 MB (`639,446,688` bytes) | [Qwen/Qwen3-0.6B-GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) |
| **Qwen3 1.7B** *(metadata checked)* | `Qwen3-1.7B-Q8_0.gguf` | ~1.83 GB (`1,834,426,016` bytes) | [Qwen/Qwen3-1.7B-GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) |
| **Qwen3 4B** *(metadata checked)* | `Qwen3-4B-Q4_K_M.gguf` | ~2.50 GB (`2,497,280,256` bytes) | [Qwen/Qwen3-4B-GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF) |
| **Gemma 4 E2B · experimental** | `gemma-4-E2B_q4_0-it.gguf` | ~3.35 GB (`3,349,516,256` bytes) | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |

- **Download and install** downloads only missing or damaged files. On a model that is already installed, the button becomes **Verify and repair**.
- Every file is checked for exact size and **SHA-256** before use.
- An interrupted or cancelled download stays unusable and does not overwrite a valid copy.
- **Confirmed removal.** Models that are present show **Remove model**. **Confirm removal** and **Cancel removal** follow. Removal is blocked during a download or an active session, and it rejects external paths and symbolic links.
- After installation you can turn off the network and translate offline.

---

## 5. Using the controller and settings

The panel is designed for the controller in the Quick Access menu (`...`). You can change settings only while the session is stopped.

Use left and right on the tab row and press **A** to open a tab. Ludoglot remembers the tab when you close the menu. A choice with an arrow opens a list below it: **A** selects and **B** closes only the list. Every change is saved at once for the game, except with **No profile**.

- **Play** shows languages, permissions, session controls and the last reading.
- **Screen** sets the reading area, preset, OCR, delay, appearance and timing.
- **Keys** sets the shortcuts.
- **Model** selects the translation and context services and manages downloads.
- **Words** manages profiles, saved translations, rules and suggestions.

Without a game, **Play** explains how to begin and **Model** offers local downloads. During play, only session controls and status appear.

### Basic start (local and offline)

For the first test, choose a still screen with a simple English sentence.

1. Start an **offline game**. *Path of Exile 2* (AppID `2694490`) is excluded.
2. Open Quick Access (`...`), then **Ludoglot**.
3. In **Screen**, check that **Choose area** shows **Entire screen**.
4. In **Play**, check **Translate to**. The default is `Italian`.
5. In **Model**, install `Hy-MT3 1.8B` with **Download and install**.
6. In **Play**, turn on **Confirm offline play**. Below it you see `Read the entire screen` or `Read the selected area`.
7. Press **Start** and close the Quick Access menu right away.
8. To stop, reopen Quick Access, then **Ludoglot**, then **Stop**. **Stop** closes capture, OCR and the model process, clears the overlay and keeps the downloaded files.

### Screen

- **Choose area** closes Quick Access and takes one local picture of the game. If the picture is unavailable, the picker shows a grid. The picture stays in memory only until you leave the picker. No OCR or translation runs.
- Move the rectangle with the D-pad. A tap moves 1% and holding moves faster. Press **X** to switch between **Move** and **Resize**. Resize moves the bottom right corner. The minimum width and height are 5%.
- Press **Y** for the whole screen. **A** confirms and **B** cancels. Either brings you back to the game with the panel open. Changing games discards an unfinished selection. You cannot start until you confirm or cancel.
- With touch or a mouse, drag inside to move, a corner to resize or empty space to draw. Try **Bottom third** for subtitles, **Centre** or **Whole**.
- **Reading preset** offers **Manual**, **On input**, **Fast**, **Balanced** (default) and **Power saver**.
- **Wait 5 seconds** is on at first. The countdown begins at **Start**. Reading begins after the delay and once all Steam menus are closed.

### Keys

- **Translate** appears in **Manual** and defaults to **L4 + R4**. **Hide/show** defaults to **L5 + R5**. **Open/stop** starts at **None**. It opens Decky before a session and stops a running session. A shortcut never confirms for you.
- The plugin reads the buttons of the Deck by itself, back buttons included, and only listens. While you hold **Steam** or **...**, shortcuts do nothing.
- Open an action to choose a preset, **None** or **Record buttons…**. Hold one to four buttons together and release, or touch **Cancel**. While recording, the buttons do not move or close the panel, and after 10 seconds without buttons it ends by itself. Two actions can share a button, for example **R4** and **L4 + R4**. Then **L4 + R4** answers at once, and **R4** alone answers when you release it. Only the same combination for two actions is refused, and the reason appears below the action.
- A keyboard or a mouse that the plugin can read is recorded in the same way, and is added to the buttons as a second combination. Choose **Remove** followed by the combination to delete it.

### In-place translation and automatic refresh

- **Enhanced OCR.** It is on for a new game, because the text on this screen is often small and over a drawn background. Before reading, Tesseract receives the area with contrast adapted zone by zone and at double size. Coordinates and colors stay the original ones. If reading slows down or some words disappear, select a smaller area or turn the filter off. The choice is saved per game, with a profile.
- **Several blocks in place.** Tesseract `5.5.6` extracts text and coordinates. The lines of one piece of dialogue or one choice become a block, up to 96 per reading, in the position of the original. The whole page appears together, when every translation is ready. Isolated numbers and counters such as `FPS`, `CPU`, `GPU` and temperatures are discarded. Each stable block appears in its own area with the height and width of the original letters. In a column of dialogue a longer translation first gets up to 20% smaller to stay in its place. Then the text uses the free space below it, reduces the font size further, and finally scrolls if the text does not fit.
- **Cycle without rereading.** To avoid translating its own overlay, capture stops for about 3.6 s after the blocks are shown. Then the overlay is hidden and reading resumes after two clean frames. The cycle continues even if the scene does not change.
- **Result of the last reading.** During an active session, a line at the top of the panel tells you what happened in the last reading. It stays visible when you reopen the menu and reading pauses. It shows only counts and fixed messages, never the text that was read.

### Reading after each input and turning off

- **On input** reads after a press, once the controls have been idle for 0.35 s. If the text looks incomplete, it repeats the reading up to three times.
- In the modes that read by themselves, **Hide translation** in the panel, or its shortcut, stops OCR and translations without unloading the model. **Show translation** resumes them.
- In **Manual**, the **Hide/show** shortcut only hides the translation on screen, and shows it again as it was, without a new reading. **Translate** works also while a translation is hidden, and shows the page again even if it is the same. Opening a Steam menu ends the page, so after it there is nothing to show again.
- During play the plugin reads the controls of the Deck (`/dev/hidraw`) and other devices (`/dev/input`) passively, when the system allows it. It counts presses and remembers only the buttons in your shortcuts.

### Manual reading and session cache

- After **Confirm offline play** and **Start**, wait for loading, for the delay if it is on, and for the Steam menus to close. Without a command, the plugin stays on `Waiting for the shortcut` and does not capture frames.
- The first press in the game reads once and translates in place. With a translation on screen, the next press removes it and reads again. New text is translated. If the page is the same, the screen stays clear.
- If the reading finds no blocks or the request fails, the next command tries again. An error does not close the session.
- A short notice at the top of the game says what is happening: loading, your shortcut when the plugin is ready, reading, translating, no text, translation off. It is never on screen while the screen is read.
- Opening a Steam menu or losing the foreground hides the overlay immediately.
- **Translation cache.** In **Words**, **Keep on this Deck** saves 500, 5,000 or 20,000 translated lines of the game, so they are ready the next time you play. The file has the translated text and fingerprints of the lines, without images or keys. The lines unused for longest are removed first. **Session only** (default) erases them and saves nothing. **Clear cache** erases every language of the game and keeps the limit. With **No profile** nothing is saved.
- The cache compares the text of each block within the session. Unchanged text is reused immediately, even in another position.
- Controller commands are passive and send no input to the game. The combination may match buttons the game already uses. Choose buttons the game does not use. As an alternative, open the panel during an active session, press **Translate when the menu closes** and go back to the game.
- This mode was used on a Steam Deck over *Disco Elysium*, with the back buttons.

#### How to check Enhanced OCR

Open a still menu with small characters, select **Manual** and try first with the filter off. Stop the session, turn on **Enhanced OCR** and read the same area again. Compare names, numbers, missing words and the position of the boxes. Also check a scene with no text, where the filter can increase reading time.

In tests run by the Opus model with Tesseract on 72 synthetic images at 1280 × 800, the share of correct words went from 81% to 98%. On another 46 images with different fonts it went from 83% to 99%. These are emulated tests. Speed, power consumption and results with the fonts of real games still have to be measured on the Deck. The filter applies to readings with coordinates, while old single-band profiles keep using the original reading.

### Model and Screen

Choose translation and context in **Model**. Open **Screen** for appearance and timing.

- **Font, colors and opacity.** Choose the font (**Sans serif**, **Serif**, **Monospace**), size, text color, background and opacity. **Same as the game** follows the size of the original text. A size you choose applies to a screen 800 pixels high and adapts to others. If a long translation does not fit, the font size is still reduced. **Automatic** follows the game's background color. With reduced opacity the original text may show through. The style is saved at once in the profile. Without a profile the change is temporary.
- **Paragraphs and menus with Hy-MT3.** Normally each paragraph and each choice is sent whole. To preserve keys and placeholders, the parts of the text around these symbols are translated separately. On the Deck, requests are sent one at a time. Short menu labels are sent in numbered groups of at most 16.
- **Reasoning effort in the APIs.** With OpenAI `gpt-6-luna` and Claude `claude-haiku-5-5`, choose `none` to turn reasoning off. For Haiku, the minimum effort `low` is also set. **Default** leaves the choice to the service. Use it if the model does not support this parameter.
- **Translation.** In **Provider** choose **On this Deck**, **Google Translate · Cloud API**, **Google Gemini**, **Anthropic Claude**, **OpenAI**, **OpenAI-compatible** (including Ollama), **Codex CLI · OpenAI** or **Claude Code CLI · Anthropic**. The local models are `Hy-MT3 1.8B`, `Qwen3 0.6B`, `Qwen3 1.7B`, `Qwen3 4B` and `Gemma 4 E2B · experimental`.
- **One model for everything.** It appears when translation uses an external generative service, a CLI or the local `Gemma 4 E2B`. If you turn it on, the same model translates and follows the context in one request.
- **Context.** Optional, off at first. It helps dialogue most, less so menus and buttons. **Remember the dialogue** keeps short notes on who is present and what is happening, for the session only, so the next lines have the right meaning and tone. `Hy-MT3 1.8B` and Google Translate cannot read notes, so with them it works in two steps: after the translation, the context model checks the dialogue of the page in one request. In manual reading the page shows already corrected, after at most 15 more seconds. Automatic reading shows the translation first and corrects it on screen. Menus and labels are not sent for this check. **Suggest names** proposes characters and places in **Glossary**, and nothing changes until you accept one. **Accept names automatically** puts them in **Added by the model** without asking. It accepts a local model other than `Hy-MT3 1.8B`, an external service, a CLI or **Combine with translation**. With Google Translate or `Hy-MT3 1.8B` as the translator, this last choice is not available. Two different local models use more memory.
- **Timing.** Open **Frequency and timeouts** to customize the preset chosen in **Screen**.

Several local models together use more RAM. If no role is local, you only need to install **English OCR**.

#### How many requests are sent

- With **Combine with translation**, or with **One model for everything**, translation and context are sent in the same request. With CLIs and external generative services, two or more new blocks are sent together, in reading order, up to 96 blocks and 3,200 characters per request. The request carries the glossary rules it needs and, for a model other than `Hy-MT3 1.8B`, the last paragraphs that have already left the screen. If an answer is not valid, Ludoglot retries only the missing blocks. In this case the analysis uses the translation timing.
- You can choose the same service or the same CLI in **Translation** and in **Context** as separate choices. In that case context requests stay separate from translation. They are sent only when the analysis is on and due according to the chosen timing. There is no fixed number of requests per line.

#### Google Translate · Cloud API

1. Enable the [Cloud Translation API](https://console.cloud.google.com/apis/library/translate.googleapis.com) in your Google Cloud project. Check billing, quotas and [per-character pricing](https://cloud.google.com/translate/pricing). Create a key restricted to this API.
2. In **Model → Translation** choose **Google Translate · Cloud API**. Enter the key in **Cloud Translation API key**. It is saved on the Deck and sent in the HTTPS header. The profile can remember the service, the fixed model `nmt` and the chosen limit.
3. Choose **Character limit per session**. The default limit is 10,000 characters. You can also choose 1,000, 50,000, 100,000 or **Unlimited**. The session shows the count and reports blocked requests. If the group of texts exceeds what is left, Ludoglot stops it before sending. The counter also includes failed attempts. A new session starts again from zero.
4. Choose the target language and allow text to be sent for the session. Try **Manual** on a still page before using automatic reading. To go back offline, choose a local model for any analyses too.

Google requires [active billing](https://docs.cloud.google.com/translate/docs/setup). For NMT text, [the first 500,000 characters per month](https://cloud.google.com/translate/pricing) are covered by a monthly credit. Above that threshold you pay for what you use. Ludoglot does not know your remaining credit or the traffic from other sessions or applications. The local limit does not guarantee a zero bill.

Ludoglot uses [Cloud Translation Basic v2](https://docs.cloud.google.com/translate/docs/reference/rest/v2/translate). It merges identical fragments in the same request and inserts glossary terms locally. Splitting a sentence around a fixed term can affect the grammar. Entries made up only of fixed terms do not need translation. If the request is rejected, check the key, API, quota and connection.

Google Translate does not receive images or history. For **Context** choose another model. The context model can suggest terms, but the Google translator does not use the scene summary. An external analysis service may receive additional data according to the consents shown near **Start**.

#### External services and CLIs

- **Google Gemini**, **Anthropic Claude**, **OpenAI** and **OpenAI-compatible**.
  - API keys, and the address and optional token of a compatible server, are saved in `~/homebrew/settings/Ludoglot/accounts.json` and shared by every game and by both roles. Only your user can open the file, but it is not encrypted, unlike the Keychain on Mac: use keys with a spending limit. Clear the field to remove a key. Keys are never written to profiles, logs or URLs.
  - For **OpenAI-compatible**, the address in **API endpoint** must end in `/v1`, for example `http://192.168.1.20:11434/v1`. HTTP is allowed only on `localhost` or on a private local network, and without a token. In that case the text travels unencrypted over the local network. With a token or outside the local network, HTTPS is required.
  - **Load models** contacts the service even before **Start**, without sending dialogue. You can always type the ID in **Model ID**.
- **Codex CLI · OpenAI** and **Claude Code CLI · Anthropic**.
  - They need `codex` or `claude` already installed in a standard path (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, `/usr/bin`) and already signed in. There is no token field. **Reasoning effort** offers `low`, `medium`, `high` and `xhigh`, plus the default value.
  - They run in an isolated folder without a shell, tools, subagents or automatic attachments. There is no guarantee about subscriptions, costs or logs on the providers' side.

#### Consents per session

- If translation or context use an external service or a CLI, you must turn on **Allow text sharing for this session**. The description lists the recipients of translation and context.
- Images of the game are never sent. With a local model no sharing consent is needed.
- The consent is reset whenever you change the area, model, service, connection or profile, and when you reopen the panel, without losing the choices you made. There is no automatic switch to another service.

#### Presets and timing

With **Reading preset** you can switch to **Manual** without losing custom timing. The three automatic presets are **Fast**, **Balanced** and **Power saver**. A preset does not touch models, glossary or area, but it changes the timing of all roles, including those that are off. If the values do not match a preset, **Custom** appears.

| Preset | OCR | Local Translation | External or CLI Translation | Context |
|---|---|---|---|---|
| **Fast** | `250 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `3000 ms / 60 s` |
| **Balanced** | `500 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `3000 ms / 60 s` |
| **Power saver** | `1000 ms / 8 s` | `1500 ms / 30 s` | `1500 ms / 90 s` | `15000 ms / 60 s` |

**Frequency and timeouts** opens the individual values, with `interval (ms)` and `timeout (s)` for each active role. With **Manual** and **On input**, `OCR` has only the timeout.


### Profile and glossary

**Glossary profile** is in **Words**.

- `Automatic · <Game>` uses the current game.
- `No profile` saves no rules.
- `Steam · <AppID>` uses the saved glossary of another game. Only the terms carry over.

The **Glossary** section shows the target language in its title. In **List** choose one of the three lists.

- **My rules** contains the rules you wrote or confirmed.
- **Added by the model** contains the names found by the context model. It adds them only if **Suggest names** and **Accept names automatically** are both on. They only advise the model, and common words among them are ignored. `Hy-MT3 1.8B` uses one only where the sentence clearly writes it as a name.
- **Suggestions** contains the proposals you have not accepted yet.

In **Rule** choose an entry or `New entry`. Type the **English text**, then leave **Keep original** or type a **Fixed translation**. **Save rule** saves a rule of yours. On an entry from the model or a suggestion, the button becomes **Save as my rule** and the entry moves to your rules, even if you do not change the value. **Delete rule** deletes the entry.

The model cannot replace one of your rules. Terms saved by earlier versions appear in **My rules**. Each profile and language holds up to 100 rules of 160 characters per field. Profiles do not save keys, addresses or consents.

---

### Testing dialogue and menus

1. Choose Hy-MT3, Italian and in-place replacement. Enter a conversation and advance by one line of dialogue. Check that the prefix `YOU` becomes `TU` and that recurring names stay recognizable. Also try with an entry in your glossary for the character.
2. Go from the pause menu to the settings. If both show `SAVE GAME` and `LOAD GAME`, the translation of `QUICK SAVE` must always be `SALVATAGGIO RAPIDO`. Isolated entries outside these menus are left to the model.
3. Try a paragraph that exceeds the available space. Pages last from 3.5 to 18 seconds, calculated at about 17 characters per second. Check again after a screen change.

Names recognized automatically stay in memory for the session. Translations can be saved in the cache if it is turned on. A name recognized later does not change translations already stored. Hy-MT3 receives names as hints and translates one sentence at a time, so it can get gender and register wrong. Google uses the explicit glossary without these automatic hints.

## 6. Console in a preview window

Ludoglot does not open an HDMI input and does not use the camera. On the Deck it reads only the app that Steam shows through Gamescope.

- The console must be connected to a capture card.
- The program that shows the preview, for example OBS, must run in Gaming Mode and be recognized by Steam as the active app.
- With **Custom**, crop to the video only and leave out borders and player controls.
- The translation appears on the Deck's screen, not on the TV.

This path has not been tested on a Deck or with a physical capture card.

---

## 7. Troubleshooting

### No translation after Start

1. Check that the panel title shows **Ludoglot** and the version you installed.
2. Close both Quick Access and the Steam menu, and wait the five seconds if the delay is on.
3. Reopen the panel and read the result of the last reading at the top.

| Message | Meaning and action |
|---|---|
| `Starting…` / `Checking files…` / `Loading the model…` | The session is starting. Wait. |
| `Close the Steam menus` | A Steam menu is open. Reading starts when you close it. |
| `Waiting before reading…` | The **Wait 5 seconds** delay is running. |
| `Waiting for the shortcut` | Manual reading is waiting for the command. |
| `No text detected. Check the selected area.` | OCR found no lines. Check the area or select **Whole** and confirm. |
| `3 lines detected · No translatable text.` | Only discarded lines were read, for example numbers and counters. The number changes with the reading. |
| `Text was still changing when reading paused.` | The text was changing when you opened the menu. |
| `Reading paused while translating.` | The request to the model was in progress when you opened the menu. |
| `Translated blocks · 2 of 3` | Blocks shown out of the total of translatable blocks. |
| `Reading paused before retry.` | After a temporary error the plugin was about to try again. |
| `Translation failed. Check the service and model.` | The model or service returned an error. |

### Other messages

| Message or symptom | Likely cause and action |
|---|---|
| `Steam overlay unavailable` / `Could not detect the Steam menu` / `Could not detect game focus` / `Game status unavailable` | Steam's internal interface has changed or is not accessible. The session cannot start safely. Write down the SteamOS and Decky versions in the test sheet. |
| `Reading interrupted. Check Gamescope, GStreamer and OCR.` | `pw-dump`, the PipeWire node `gamescope` or a GStreamer plugin is missing, or `tesseract.x86_64` does not start. Check the tools in the checklist. |
| `Invalid file. Try downloading it again.` / `Not enough disk space` | Corrupt or incomplete download, or free space below the file size plus 128 MiB. Free up space and try again. |
| `Download interrupted. Check the network, permissions and disk space.` | The download stopped. Try again with **Download and install**. |
| `Program codex was not found. Install it and sign in` / `Unsupported CLI version. Update the program.` / `Sign in to the CLI from the terminal and try again.` | CLI missing from the standard paths, not up to date or not signed in. This also applies to `claude`. Check from the terminal in Desktop Mode. |
| `Check the model and your account permissions.` / `Usage limit reached. Try again later.` | Model not enabled for the account, or limit reached. |
| `Request timed out. Increase the timeout.` / `Unreadable assistant response` | CLI response timed out or unreadable. Increase the timeout in **Frequency and timeouts** or lower **Reasoning effort**. |
| `Analysis paused. Check the model and restart the session.` | The context model returned an error or timed out. Translation continues without analysis until you restart. |
| `Connection to Decky lost` | The panel did not respond to the service in time. Reopen the game and restart by hand. |
| `OCR is slow. Try again with a longer timeout.` | OCR exceeded the timeout. Increase the `OCR` value in **Frequency and timeouts** or reduce the area. |
| `Too much text in the selected area` | Too much text. Use **Screen → Choose area** to reduce the area. |
| The combination does not respond during play | Use **Translate when the menu closes** or choose another combination in **Keys → Translate**. |
| **Reload saved profile** appears | The game profile was not loaded. Press the button to read it again. |

---

## 8. Paths on disk, removal and rollback

The plugin uses only the folders provided by Decky Loader.

- **Plugin folder.** Managed by Decky, usually `~/homebrew/plugins/Ludoglot`.
- **Settings, profiles and glossary (`DECKY_PLUGIN_SETTINGS_DIR`).** Usually `~/homebrew/settings/Ludoglot/`. It contains `<AppID>.json`, `glossary/<AppID>-<language>.json` and `profiles/<AppID>/options.json`. `accounts.json` has the API keys, and `profiles/<AppID>/translations.sqlite3` the translations you chose to keep. The `glossary/origins/` subfolder records which terms were added by the model.
- **Models, engine and OCR (`DECKY_PLUGIN_RUNTIME_DIR`).** Usually `~/homebrew/data/Ludoglot/assets/`. If the variable is not set, `assets/` inside `DECKY_PLUGIN_SETTINGS_DIR` is used.

A `layout.json` file left in a profile by 0.7.0 or earlier is not used and can be deleted.

**Safe rollback, without destructive commands.**

1. Open **Ludoglot** and press **Stop**.
2. Uninstall **Ludoglot** from the Decky Loader plugin menu.
3. To remove API keys, models, kept translations and glossaries too, switch to **Desktop Mode** and use the file manager to delete the `Ludoglot` folders inside `~/homebrew/settings/` and `~/homebrew/data/` by hand.

---

## 9. Hardware test checklist

Follow the steps in order in an offline game session **without unsaved progress**. Do not include dialogue or private game content in the reports.

### A. Preliminary system checks (Desktop Mode, user terminal, no root)

- [ ] `which pw-dump setpriv` finds them, and `/usr/bin/python3 -c "import gi; gi.require_version('Gst', '1.0')"` ends without errors.
- [ ] `for element in pipewiresrc queue videoscale videoconvert appsink; do gst-inspect-1.0 "$element" >/dev/null || echo "$element missing"; done` finds them all. GStreamer version written down.
- [ ] With a game open in Gaming Mode, `pw-dump` shows a single `Video/Source` node with `node.name == "gamescope"` and a positive `object.serial`.
- [ ] `llama-server` compatibility (`libgomp`, `libssl`, `glibc`) at the first local start.

### B. Installation, offline use and in-place translation

- [ ] `Ludoglot.zip` installed successfully. Panel title shows the installed version. Old `TranslateGame` removed, after a manual copy if needed.
- [ ] Download `Hy-MT3 1.8B` from scratch. Check cancelling, a network interruption, a new attempt and confirmed removal of a test model without damaging valid installations.
- [ ] **Truly offline.** Turn off Wi-Fi, open an offline game, leave **Entire screen** and `Italian`, press **Start** and close Quick Access.
- [ ] **Several blocks and composition.** With the panel closed, several translations appear in their own places. The controller still controls the game.
- [ ] **Refresh without rereading.** After about 3.6 s the translations refresh without rereading the overlay and without stopping when the scene stays the same. Write down any flicker.
- [ ] **Result of the last reading.** Reopen the panel on an empty screen, on counters only and on translated text. Check that the line at the top matches.
- [ ] **On input.** Translation after each press, no reading while the controls are idle.
- [ ] **Hide translation** from the panel and with **L5 + R5** in the modes that read by themselves.
- [ ] **Hide/show** in **Manual**: it hides and shows the same page, and **Translate** works in both cases.
- [ ] **Record buttons…** with the back buttons, with **B** and with a keyboard. The panel stays open and the focus returns to the action. **Open/stop** before and during a session.
- [ ] Change a setting in every tab and close the menu. The panel opens again on the same tab, and the changes are still there after a restart of Steam without pressing **Start**.
- [ ] **Manual.** Try **L4 + R4** and **Translate when the menu closes**. The first press reads once, the second translates new text or hides the same page, and opening the menus clears the screen.
- [ ] **Custom with the controller.** Check the picture proportions, **Move**, **Resize**, **Cancel** and **Confirm**. Only text in the chosen area is translated. No reading starts before **Start**. Then select **Whole** and confirm.
- [ ] 5 s delay. No reading before 5 s. If you close the menu after 8 s, reading starts from there. **Stop** during the countdown cancels it.
- [ ] Reopen Quick Access or the Steam menu. The overlay disappears immediately and, when you close the menu, reading resumes without late responses.
- [ ] Press **Stop**. No text left on screen and no active `llama-server` or `tesseract` process. One `screen_reader.py` stays, idle, until the plugin is unloaded. Repeat with a game change.
- [ ] Put the Deck to sleep during a session and wake it up. The translation starts again by itself, without pressing **Start**.
- [ ] **Glossary with the controller.** Add one rule with **Keep original** and one with **Fixed translation**. Check that they are still there after reopening and that they are separate for each game and language. Make an entry in **Added by the model** your own with **Save as my rule**.
- [ ] *Path of Exile 2* (`2694490`) is blocked, and nothing is captured on Home and in menus.

### C. Services, single model, presets and consents

- [ ] **With dummy keys only.** **Start** stays blocked without **Allow text sharing for this session**. Change the area, service or **One model for everything** and check that the consent is reset without losing your choices. No keys in the Decky and Steam logs.
- [ ] **English OCR** can be installed on its own when no role uses a local model.
- [ ] **Reading preset** (**Fast**, **Balanced**, **Power saver**) does not change models, glossary or area.
- [ ] With `No profile`, the glossary is not written to disk.
- [ ] After a restart, a saved key and the translations kept for the game are still there. **Session only** and an empty key field erase them.
- [ ] **Font, colors and opacity.** Font, size, colors and opacity are still there after reopening.
- [ ] If there is enough memory, check the larger models separately (`Qwen3 1.7B`, `Qwen3 4B`, `Gemma 4 E2B`) and write down actual RAM use and times.
- [ ] Video preview of a console in Gaming Mode with **Custom** on the video only, if you have a capture card.

---

## 10. Hardware measurement sheet (blank, no private content)

Run the comparison on the **same offline scene**, without the plugin and with the plugin active, warm, on at least **30 lines of dialogue** of 3–12 words, each visible for at least 3 s.

### Test metadata

- **Date.** `____-__-__`
- **Steam Deck.** `LCD / OLED`
- **SteamOS version.** `________________`
- **Steam client version.** `________________`
- **Decky Loader version.** `________________`
- **GStreamer version.** `________________`
- **Ludoglot version in the panel title.** `________________`
- **Offline game (title or AppID only, no private text).** `________________`
- **Game and screen resolution.** `________ x ________`
- **Area and Reading preset.** `________________`
- **Language, model and service.** `________________`
- **Context.** `________________`

### Comparison table (30 lines of dialogue, warm)

| Metric | Without plugin | With plugin | Notes |
|---|---|---|---|
| Cold start time (from **Start** to ready) | n/a | `______ s` | |
| Latency from stable text → overlay `p50` | n/a | `______ ms` | |
| Latency from stable text → overlay `p95` | n/a | `______ ms` | |
| Lines of dialogue: total / translated / missed or wrong | n/a | `___ / ___ / ___` | |
| Flicker in the refresh cycle (3.6 s) | n/a | `None / Slight / Obvious` | |
| Average / minimum FPS | `____ / ____` | `____ / ____` | |
| RAM used (system / model process) | `______ MB` | `______ MB` | |
| Average power draw (watts) | `______ W` | `______ W` | |
| Crashes, orphan processes or Gamescope issues | `Yes / No` | `Yes / No` | |
