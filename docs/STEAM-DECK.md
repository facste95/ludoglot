# Ludoglot on Steam Deck (Decky Loader)

> **Test status.** No physical test on a Steam Deck has been run yet. Plugin 0.5.0 was tested with a simulated Steam on the compiled bundle. The automated suite covers RPC calls, OCR, captures and simulated CLIs. The area outline, the overlay with menus closed and the controller still need to be checked on the device. For `Qwen3 1.7B` and `Qwen3 4B`, only the official metadata, license (`Apache-2.0`), sizes and SHA-256 were checked.

Use this guide to install the test ZIP `Ludoglot.zip` and check it in Gaming Mode, without modifying SteamOS and without root privileges.

The panel is in English. This guide gives command names as they appear on screen. The default target language is Italian.

---

## 1. Requirements, SteamOS unknowns and warnings before you start

- **Decky Loader** must already be installed separately ([SteamDeckHomebrew/decky-loader](https://github.com/SteamDeckHomebrew/decky-loader)). The plugin does not request the `root` flag (`"flags": []`).
- **Tools expected on SteamOS.** You need `pw-dump` (PipeWire with a single `Video/Source` source named `gamescope`), `gst-launch-1.0` (GStreamer 1.24+ with `pipewiresrc`, `videorate`, `videoscale`, `videoconvert`, `videocrop`, `fdsink`), `/usr/bin/setpriv --pdeathsig KILL`, system libraries compatible with `llama-server` (`libgomp`, `libssl`, `glibc`) and valid CA certificates for HTTPS downloads. Exact availability changes between SteamOS versions and must be checked on the device.
- **Overlay visibility.** To show translations with the panel closed without taking input away from the game, the plugin uses an internal Steam composition feature. If a SteamOS or Steam update changes or removes it, **Start** stays blocked with `Steam overlay unavailable`.
- **Warning: [Gamescope #2641](https://github.com/ValveSoftware/gamescope/issues/2641).** Capture keeps a single PipeWire connection per session. Even so, run your first tests **without unsaved game progress**. On some SteamOS versions, using or closing PipeWire clients connected to Gamescope can cause instability.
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

With a game open, the panel title shows the game name followed by **Ludoglot 0.5.0**. If the version does not appear, you are using an earlier plugin.

---

## 4. Sources, sizes, local catalog and removal

The ZIP contains no binaries or models. The **Installation on this Deck** section shows the components needed by the roles you chose and the **Local catalog** selector, which also lists models that are installed but not selected. For each entry you see the source, size, required space and free space. The required space includes a reserve of 128 MiB (~134 MB) for extracting `llama-server`. The shared engine and OCR are stored only once.

| Choice | Downloaded files | Download size | Official source |
|---|---|---|---|
| **English OCR** (OCR only) | `tesseract.x86_64` (13.3 MB) + `eng.traineddata` (4.1 MB) | ~17.4 MB | [DanielMYT/tesseract-static](https://github.com/DanielMYT/tesseract-static/releases/tag/tesseract-5.5.6) · [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| **CPU engine + OCR** (shared by the local models) | `llama-b13604-bin-ubuntu-x64.tar.gz` (24.8 MB, ~88 MB extracted) + OCR (17.4 MB) | ~42.2 MB | [ggml-org/llama.cpp b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604) + OCR above |
| **Hy-MT3 1.8B** (default, translation only) | `Hy-MT3-1.8B-Q4_K_M.gguf` | ~1.35 GB (`1,348,432,160` bytes) | [tencent/Hy-MT3-1.8B-GGUF](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF) |
| **Qwen3 0.6B** | `Qwen3-0.6B-Q8_0.gguf` | ~639 MB (`639,446,688` bytes) | [Qwen/Qwen3-0.6B-GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) |
| **Qwen3 1.7B** *(metadata checked)* | `Qwen3-1.7B-Q8_0.gguf` | ~1.83 GB (`1,834,426,016` bytes) | [Qwen/Qwen3-1.7B-GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) |
| **Qwen3 4B** *(metadata checked)* | `Qwen3-4B-Q4_K_M.gguf` | ~2.50 GB (`2,497,280,256` bytes) | [Qwen/Qwen3-4B-GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF) |
| **Gemma 4 E2B · experimental** | `gemma-4-E2B_q4_0-it.gguf` | ~3.35 GB (`3,349,516,256` bytes) | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |
| **Gemma 4 E2B + vision** (optional, for local **Deep analysis**) | `gemma-4-E2B_q4_0-it.gguf` + `gemma-4-E2B-it-mmproj.gguf` (`986,833,664` bytes) | ~4.34 GB (`4,336,349,920` bytes) | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |

- **Download and install** downloads only missing or damaged files. On a model that is already installed, the button becomes **Verify and repair**.
- Every file is checked for exact size and **SHA-256** before use.
- An interrupted or cancelled download stays unusable and does not overwrite a valid copy.
- **Confirmed removal.** Models that are present show **Remove model**. `Gemma 4 E2B + vision` shows **Remove vision component only**, which removes only the projector `gemma-4-E2B-it-mmproj.gguf` and leaves the text weights. **Confirm removal** and **Cancel removal** follow. Removal is blocked during a download or an active session, and it rejects external paths and symbolic links.
- After installation you can turn off the network and translate offline.

---

## 5. Using the controller and settings

The panel is designed for the controller in the Quick Access menu (`...`). The physical test is still to be done. You can change settings only while the session is stopped.

From the top, the panel shows the title with the version, the consents and **Start**, then **Screen**, **Deep analysis**, the saved screens, **Languages**, **Modes**, **Installation on this Deck** and **Glossary**.

### Basic start (local and offline)

For the first test, choose a still screen with a simple English sentence.

1. Start an **offline game**. *Path of Exile 2* (AppID `2694490`) is excluded.
2. Open Quick Access (`...`), then **Ludoglot**.
3. In **Screen**, leave **Area to read** on **Entire screen**.
4. In **Languages**, check **Translate to**. The default is `Italian`.
5. In **Installation on this Deck**, install `Hy-MT3 1.8B` with **Download and install**.
6. At the top, turn on **Confirm offline play**. Below it you see `Read the entire screen` or `Read the selected area`.
7. Press **Start** and close the Quick Access menu right away.
8. To stop, reopen Quick Access, then **Ludoglot**, then **Stop**. **Stop** closes capture, OCR and the model process, clears the overlay and keeps the downloaded files.

### Screen section

- **Area to read.** The only choices are **Entire screen** and **Custom**.
  - **Entire screen** is the default. It reads the text blocks across the whole screen and translates them in place.
  - **Custom** shows an outline over the game and a thumbnail in the panel. Use the controller to adjust the four percentage sliders **Left**, **Top**, **Width** and **Height**. The step is 1% and the minimum size is 5%.
  - **Confirm area** applies the rectangle. **Cancel** discards it. Until you choose, **Start** stays blocked with `Confirm or cancel the selection.`
  - **Edit area** reopens the sliders on an area you already confirmed.
  - Adjusting the area does not start any reading and sends nothing. OCR and images for **Deep analysis** stay inside the confirmed area. An unconfirmed selection is discarded if you close the panel or change game.
- **Reading preset.** Choose **Manual**, **On input** or an automatic frequency: **Fast**, **Balanced** (default) or **Power saver**.
- **Shortcuts.** **Shortcut** translates in **Manual** and defaults to **L4 + R4**. **Hide shortcut** turns the translation off or back on in every mode and defaults to **L5 + R5**. **Open or stop shortcut** is off at first. During a session it stops it. Before one, it opens Decky, where you confirm offline play and press **Start**. A shortcut never confirms for you.
  - With **Record shortcut** you record one to four buttons.
  - **Record on device** appears if the plugin can read `/dev/input`. It adds a combination of a keyboard, a mouse or a gamepad that Steam does not forward, and the buttons keep working. These combinations work only during a session. **Remove device combination** deletes it.
  - A combination contained in another one, such as **L1** and **L1 + Y**, is refused. Connected controllers appear with their own name.
- **Wait 5 seconds.** It is on at first. The countdown begins at **Start**. Reading begins only when the delay has passed and all Steam menus are closed.

### In-place translation and automatic refresh

- **Enhanced OCR.** Turn it on in **Screen** if the text is small or has low contrast. Before reading, Tesseract receives the area with contrast adapted zone by zone and at double size. Coordinates and colors stay the original ones. If reading slows down or some words disappear, try **Custom** on a smaller area or turn the filter off. It is off at first and is saved per game when you start a session with a profile.
- **Several blocks in place without a vision model.** Tesseract `5.5.6` extracts text and coordinates. The lines of one piece of dialogue or one choice become a block, up to 96 per reading, in the position of the original. In automatic reading they appear together. In manual reading each one appears as soon as it is ready. Isolated numbers and counters such as `FPS`, `CPU`, `GPU` and temperatures are discarded. Each stable block appears in its own area, uses the free space below it, then reduces the font size, and finally scrolls if the text does not fit.
- **Cycle without rereading.** To avoid translating its own overlay, capture stops for about 3.6 s after the blocks are shown. Then the overlay is hidden and reading resumes after two clean frames. The cycle continues even if the scene does not change.
- **Result of the last reading.** During an active session, a line at the top of the panel tells you what happened in the last reading. It stays visible when you reopen the menu and reading pauses. It shows only counts and fixed messages, never the text that was read.

### Reading after each input and turning off

- **On input** reads after a press, once the controls have been idle for 0.35 s. If the text looks incomplete, it repeats the reading up to three times.
- **Hide translation** in the panel, or its shortcut, stops OCR and translations without unloading the model. **Show translation** resumes them.
- The plugin receives button presses from Steam. If Steam does not forward them during play, it reads `/dev/input` passively, when the system allows it. It counts presses and remembers only the buttons in your shortcuts.

### Manual reading and session cache

- After **Confirm offline play** and **Start**, wait for loading, for the delay if it is on, and for the Steam menus to close. Without a command, the plugin stays on `Waiting for the shortcut` and does not capture frames.
- The first press in the game reads once and translates in place. With a translation on screen, the next press removes it and reads again. New text is translated. If the page is the same, the screen stays clear.
- If the reading finds no blocks or the request fails, the next command tries again. An error does not close the session.
- Opening a Steam menu or losing the foreground hides the overlay immediately.
- The cache compares the text of each block within the session. Unchanged text is reused immediately, even in another position.
- Controller commands are passive and send no input to the game. The combination may match buttons the game already uses, or Steam may not forward it during play. Choose buttons the game does not use. As an alternative, open the panel during an active session, press **Translate when the menu closes** and go back to the game.
- This mode has not been tested on a physical Steam Deck.

### Deep analysis

**Deep analysis** needs a model and works with every **Reading preset**. It is used to recognize the game's screens and show each text in the right way.

- **What it does.** On a new screen, translation starts right away with generic grouping. Meanwhile the model receives the image and the lines that were read. It names the screen and its zones and indicates which lines form a piece of dialogue, a choice or a label. When it answers, the page is laid out again if it is still visible.
- **When it learns.** With **Manual** and **On input**, each new screen is learned automatically. With interval reading, press **Learn this screen** on the screen you want.
- **What is saved.** The profile keeps up to 24 screens, with name, positions in percent, spacing, colors and zone type. It contains no text or images. From the next time on, the screen is recognized on the device, without requests, even with **Deep analysis** off.
- **Two pages of the same menu.** They are recognized as different screens, for example `Pause menu - Controls` and `Pause menu - Settings`.
- **Where you edit them.** When the session is stopped, the panel lists the saved screens. You can turn off **Translate this screen**, choose **One block**, **Separate labels** or **Do not translate** for each zone, and use **Forget this screen**. Colors per zone can be chosen only on the Mac.
- **Who translates.** Translation stays with the model chosen in **Translation**, even a local one.
- **Which model to choose.** An external service or a CLI that reads images. If the model accepts only text, an external service receives just the lines with their positions. Locally you need `Gemma 4 E2B + vision`. If translation already uses an external generative service, that one is suggested.
- **If the grouping is not right.** During an active session press **Learn again**, then repeat the command on the screen to learn. The new screen replaces the recognized one.
- **Consent.** With an external service or a CLI you must give a separate consent, valid for one session. The image of the chosen area and the text that was read are sent. This may incur costs or use up quota.
- **If the model gets it wrong or does not answer.** Translation continues with generic grouping.

The automatic graphic styles of earlier versions are gone. Old `styles.json` files stay in the profiles but are not read.

#### How to check Enhanced OCR

Open a still menu with small characters, select **Manual** and try first with the filter off. Stop the session, turn on **Enhanced OCR** and read the same area again. Compare names, numbers, missing words and the position of the boxes. Also check a scene with no text, where the filter can increase reading time.

In tests run by the Opus model with Tesseract on 72 synthetic images at 1280 × 800, the share of correct words went from 81% to 98%. On another 46 images with different fonts it went from 83% to 99%. These are emulated tests. Speed, power consumption and results with the fonts of real games still have to be measured on the Deck. The filter applies to readings with coordinates, while old single-band profiles keep using the original reading.

### Modes section

**Modes** brings together translation, context, appearance and timing.

- **Base style.** Choose the font (**Sans serif**, **Serif**, **Monospace**), size, text color, background and opacity. **Same as the game** follows the size of the original text. A size you choose applies to a screen 800 pixels high and adapts to others. If a long translation does not fit, the font size is still reduced. **Automatic** follows the game's background color. With reduced opacity the original text may show through. Start the translation to save the style in the profile. Without a profile the change is temporary.
- **Paragraphs and menus with Hy-MT3.** Normally each paragraph and each choice is sent whole. To preserve keys and placeholders, the parts of the text around these symbols are translated separately. On the Deck, requests are sent one at a time. The text appears while the model writes it. Short menu labels are sent in numbered groups of at most 16.
- **Reasoning effort in the APIs.** With OpenAI `gpt-6-luna` and Claude `claude-haiku-5-5`, choose `none` to turn reasoning off. For Haiku, the minimum effort `low` is also set. **Default** leaves the choice to the service. Use it if the model does not support this parameter.
- **Translation.** In **Provider** choose **On this Deck**, **Google Translate · Cloud API**, **Google Gemini**, **Anthropic Claude**, **OpenAI**, **OpenAI-compatible** (including Ollama), **Codex CLI · OpenAI** or **Claude Code CLI · Anthropic**. The local models are `Hy-MT3 1.8B`, `Qwen3 0.6B`, `Qwen3 1.7B`, `Qwen3 4B` and `Gemma 4 E2B · experimental`.
- **One model for everything.** It appears when translation uses an external generative service, a CLI or the local `Gemma 4 E2B`. If you turn it on, the same model translates, follows the context and, with **Deep analysis** on, learns the layouts.
- **Context analysis.** It starts at **Off**. It accepts a local model other than `Hy-MT3 1.8B`, an external service, a CLI or **Combine with translation**. With Google Translate or `Hy-MT3 1.8B` as the translator, this last choice is not available. Local translation and context can use different models, for example `Hy-MT3 1.8B` for translation and Qwen3 for context. Two different local models use more memory.
- **Narrative analysis.** With context on, open **Narrative options** and choose what information to keep during the session. **Character names and aliases** follows explicit names and aliases, **Places and setting** follows places, and **Current scene** follows events that help understand the next lines of dialogue. **Glossary and translation checks** covers suggestions, automatic insertion, terminology, tone and checks on numbers and negations. Glossary rules always take precedence.
- **Timing.** Open **Frequency and timeouts** to customize the preset chosen in **Screen**.

Several local models together use more RAM. If no role is local, you only need to install **English OCR**.

#### How many requests are sent

- With **Combine with translation**, or with **One model for everything**, translation and narrative analysis are sent in the same request. With CLIs and external generative services, two or more new blocks are sent together, in reading order, up to 96 blocks and 3,200 characters per request. The request carries the glossary rules it needs and, for a model other than `Hy-MT3 1.8B`, the last paragraphs that have already left the screen. If an answer is not valid, Ludoglot retries only the missing blocks. In this case the analysis uses the translation timing.
- You can choose the same service or the same CLI in **Translation** and in **Context analysis** as separate choices. In that case context requests stay separate from translation. They are sent only when the analysis is on and due according to the chosen timing. There is no fixed number of requests per line.
- **Deep analysis** uses a single request for each new screen. Later readings reuse the saved screen without requests. After three errors in a row it stops trying until you press **Learn again**.

#### Google Translate · Cloud API

1. Enable the [Cloud Translation API](https://console.cloud.google.com/apis/library/translate.googleapis.com) in your Google Cloud project. Check billing, quotas and [per-character pricing](https://cloud.google.com/translate/pricing). Create a key restricted to this API.
2. In **Modes → Translation** choose **Google Translate · Cloud API**. Enter the key in **Cloud Translation API key**. It stays in memory and is sent in the HTTPS header. The profile can remember the service, the fixed model `nmt` and the chosen limit.
3. Choose **Character limit per session**. The default limit is 10,000 characters. You can also choose 1,000, 50,000, 100,000 or **Unlimited**. The session shows the count and reports blocked requests. If the group of texts exceeds what is left, Ludoglot stops it before sending. The counter also includes failed attempts. A new session starts again from zero.
4. Choose the target language and allow text to be sent for the session. Try **Manual** on a still page before using automatic reading. To go back offline, choose a local model for any analyses too.

Google requires [active billing](https://docs.cloud.google.com/translate/docs/setup). For NMT text, [the first 500,000 characters per month](https://cloud.google.com/translate/pricing) are covered by a monthly credit. Above that threshold you pay for what you use. Ludoglot does not know your remaining credit or the traffic from other sessions or applications. The local limit does not guarantee a zero bill.

Ludoglot uses [Cloud Translation Basic v2](https://docs.cloud.google.com/translate/docs/reference/rest/v2/translate). It merges identical fragments in the same request and inserts glossary terms locally. Splitting a sentence around a fixed term can affect the grammar. Entries made up only of fixed terms do not need translation. If the request is rejected, check the key, API, quota and connection.

Google Translate does not receive images or history. For **Context analysis** or **Deep analysis** choose another model. The context model can suggest terms, but the Google translator does not use the scene summary. An external analysis service may receive additional data according to the consents shown near **Start**.

#### External services and CLIs

- **Google Gemini**, **Anthropic Claude**, **OpenAI** and **OpenAI-compatible**.
  - The API key or optional token stays only in memory until the plugin is unloaded or the field is cleared. It is never written to disk, profiles or URLs.
  - For **OpenAI-compatible**, the address in **API endpoint** must end in `/v1`, for example `http://192.168.1.20:11434/v1`. HTTP is allowed only on `localhost` or on a private local network, and without a token. In that case the text travels unencrypted over the local network. With a token or outside the local network, HTTPS is required.
  - **Load models** contacts the service even before **Start**, without sending dialogue. You can always type the ID in **Model ID**.
- **Codex CLI · OpenAI** and **Claude Code CLI · Anthropic**.
  - They need `codex` or `claude` already installed in a standard path (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, `/usr/bin`) and already signed in. There is no token field. **Reasoning effort** offers `low`, `medium`, `high` and `xhigh`, plus the default value.
  - They run in an isolated folder without a shell, tools, subagents or automatic attachments. For images, Codex receives a private temporary PNG, removed right after the call. There is no guarantee about subscriptions, costs or logs on the providers' side.

#### Consents per session

- If translation or context use an external service or a CLI, you must turn on **Allow text sharing for this session**. The description lists the recipients of translation and context.
- If **Deep analysis** uses an external service or a CLI, you must also turn on **Allow image sharing**. The image of the chosen area and the text read on new screens are sent. With a local model no sharing consent is needed.
- Both consents are reset whenever you change the area, model, service, connection or profile, and when you reopen the panel, without losing the choices you made. There is no automatic switch to another service.

#### Presets and timing

With **Reading preset** you can switch to **Manual** without losing custom timing. The three automatic presets are **Fast**, **Balanced** and **Power saver**. A preset does not touch models, glossary or area, but it changes the timing of all roles, including those that are off. If the values do not match a preset, **Custom** appears.

| Preset | OCR | Local Translation | External or CLI Translation | Narrative |
|---|---|---|---|---|
| **Fast** | `250 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `3000 ms / 60 s` |
| **Balanced** | `500 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `3000 ms / 60 s` |
| **Power saver** | `1000 ms / 8 s` | `1500 ms / 30 s` | `1500 ms / 90 s` | `15000 ms / 60 s` |

**Frequency and timeouts** opens the individual values, with `interval (ms)` and `timeout (s)` for each active role. With **Manual** and **On input**, `OCR` has only the timeout.


### Profile and glossary

**Glossary profile** is at the bottom of **Installation on this Deck**.

- `Automatic · <Game>` uses the current game.
- `No profile` saves no rules or layouts.
- `Steam · <AppID>` uses the saved glossary of another game. Only the terms carry over. The screens stay those of the current game.

The **Glossary** section shows the target language in its title. In **List** choose one of the three lists.

- **My rules** contains the rules you wrote or confirmed.
- **Added by the model** contains the terms the model added during the session. The model adds them only if **Suggest terms** and **Add suggestions automatically** are both on.
- **Suggestions** contains the proposals you have not accepted yet.

In **Rule** choose an entry or `New entry`. Type the **English text**, then leave **Keep original** or type a **Fixed translation**. **Save rule** saves a rule of yours. On an entry from the model or a suggestion, the button becomes **Save as my rule** and the entry moves to your rules, even if you do not change the value. **Delete rule** deletes the entry.

The model cannot replace one of your rules. Terms saved by earlier versions appear in **My rules**. Each profile and language holds up to 100 rules of 160 characters per field. Profiles do not save keys, addresses or consents.

---

### Testing dialogue and menus in 0.5.0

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

1. Check that the panel title shows **Ludoglot 0.5.0**.
2. Close both Quick Access and the Steam menu, and wait the five seconds if the delay is on.
3. Reopen the panel and read the result of the last reading at the top.

| Message | Meaning and action |
|---|---|
| `Starting…` / `Checking files…` / `Loading the model…` | The session is starting. Wait. |
| `Close the Steam menus` | A Steam menu is open. Reading starts when you close it. |
| `Waiting before reading…` | The **Wait 5 seconds** delay is running. |
| `Waiting for the shortcut` | Manual reading is waiting for the command. |
| `No text detected. Check the selected area.` | OCR found no lines. Check the area or go back to **Entire screen**. |
| `3 lines detected · No translatable text.` | Only discarded lines were read, for example numbers and counters. The number changes with the reading. |
| `Text was still changing when reading paused.` | The text was changing when you opened the menu. |
| `Reading paused while translating.` | The request to the model was in progress when you opened the menu. |
| `Translated blocks · 2 of 3` | Blocks shown out of the total of translatable blocks. |
| `Reading paused before retry.` | After a temporary error the plugin was about to try again. |
| `Translation failed. Check the service and model.` | The model or service returned an error. |

### Other messages

| Message or symptom | Likely cause and action |
|---|---|
| `Steam overlay unavailable` / `Could not detect the Steam menu` / `Could not detect game focus` / `Could not detect sleep mode` / `Game status unavailable` | Steam's internal interface has changed or is not accessible. The session cannot start safely. Write down the SteamOS and Decky versions in the test sheet. |
| `Reading interrupted. Check Gamescope, GStreamer and OCR.` | `pw-dump`, the PipeWire node `gamescope` or a GStreamer plugin is missing, or `tesseract.x86_64` does not start. Check the tools in the checklist. |
| `Invalid file. Try downloading it again.` / `Not enough disk space` | Corrupt or incomplete download, or free space below the file size plus 128 MiB. Free up space and try again. |
| `Download interrupted. Check the network, permissions and disk space.` | The download stopped. Try again with **Download and install**. |
| `Program codex was not found. Install it and sign in` / `Unsupported CLI version. Update the program.` / `Sign in to the CLI from the terminal and try again.` | CLI missing from the standard paths, not up to date or not signed in. This also applies to `claude`. Check from the terminal in Desktop Mode. |
| `Check the model and your account permissions.` / `Usage limit reached. Try again later.` | Model not enabled for the account, or limit reached. |
| `Request timed out. Increase the timeout.` / `Unreadable assistant response` | CLI response timed out or unreadable. Increase the timeout in **Frequency and timeouts** or lower **Reasoning effort**. |
| `Analysis paused. Check the model and restart the session.` | The narrative analysis model returned an error or timed out. Translation continues without analysis until you restart. |
| `Connection to Decky lost` | The panel did not respond to the service in time. Reopen the game and restart by hand. |
| `OCR is slow. Try again with a longer timeout.` | OCR exceeded the timeout. Increase the `OCR` value in **Frequency and timeouts** or reduce the area. |
| `Too much text in the selected area` | Too much text. Reduce the area with **Custom**. |
| `Choose a model for Deep analysis.` | **Deep analysis** is on without a model. Choose one in **Layout model** or turn the option off. |
| `Screen analysis failed. Check its model.` | The model did not return a usable layout. Translation continues with generic grouping. |
| The combination does not respond during play | Use **Translate when the menu closes** or choose another entry in **Shortcut**. |
| **Reload saved profile** appears | The game profile was not loaded. Press the button to read it again. |

---

## 8. Paths on disk, removal and rollback

The plugin uses only the folders provided by Decky Loader.

- **Plugin folder.** Managed by Decky, usually `~/homebrew/plugins/Ludoglot`.
- **Settings, profiles and glossary (`DECKY_PLUGIN_SETTINGS_DIR`).** Usually `~/homebrew/settings/Ludoglot/`. It contains `<AppID>.json`, `glossary/<AppID>-<language>.json`, `profiles/<AppID>/options.json` and `profiles/<AppID>/layout.json`. The `glossary/origins/` subfolder records which terms were added by the model.
- **Models, engine and OCR (`DECKY_PLUGIN_RUNTIME_DIR`).** Usually `~/homebrew/data/Ludoglot/assets/`. If the variable is not set, `assets/` inside `DECKY_PLUGIN_SETTINGS_DIR` is used.

`layout.json` contains only generic names, positions, colors and zone types, with no images and no game text.

**Safe rollback, without destructive commands.**

1. Open **Ludoglot** and press **Stop**.
2. Uninstall **Ludoglot** from the Decky Loader plugin menu.
3. To remove models, layouts and glossaries too, switch to **Desktop Mode** and use the file manager to delete the `Ludoglot` folders inside `~/homebrew/settings/` and `~/homebrew/data/` by hand.

---

## 9. Hardware test checklist

Follow the steps in order in an offline game session **without unsaved progress**. Do not include dialogue or private game content in the reports.

### A. Preliminary system checks (Desktop Mode, user terminal, no root)

- [ ] `which pw-dump gst-launch-1.0 setpriv` finds them all.
- [ ] `for element in pipewiresrc videorate videoscale videoconvert videocrop fdsink; do gst-inspect-1.0 "$element" >/dev/null || echo "$element missing"; done` finds them all. GStreamer version written down.
- [ ] With a game open in Gaming Mode, `pw-dump` shows a single `Video/Source` node with `node.name == "gamescope"` and a positive `object.serial`.
- [ ] `llama-server` compatibility (`libgomp`, `libssl`, `glibc`) at the first local start.

### B. Installation, offline use and in-place translation

- [ ] `Ludoglot.zip` installed successfully. Panel title shows **Ludoglot 0.5.0**. Old `TranslateGame` removed, after a manual copy if needed.
- [ ] Download `Hy-MT3 1.8B` from scratch. Check cancelling, a network interruption, a new attempt and confirmed removal of a test model without damaging valid installations.
- [ ] **Truly offline.** Turn off Wi-Fi, open an offline game, leave **Entire screen** and `Italian`, press **Start** and close Quick Access.
- [ ] **Several blocks and composition.** With the panel closed, several translations appear in their own places without a vision model. The controller still controls the game.
- [ ] **Refresh without rereading.** After about 3.6 s the translations refresh without rereading the overlay and without stopping when the scene stays the same. Write down any flicker.
- [ ] **Result of the last reading.** Reopen the panel on an empty screen, on counters only and on translated text. Check that the line at the top matches.
- [ ] **On input.** Translation after each press, no reading while the controls are idle. Write down whether button presses come from Steam or from `/dev/input`.
- [ ] **Hide translation** from the panel and with **L5 + R5** in every reading mode.
- [ ] **Record shortcut** and, if it appears, **Record on device**, both on the same action. **Open or stop shortcut** before and during a session. Correct controller name.
- [ ] **Manual.** Try **L4 + R4** and **Translate when the menu closes**. The first press reads once, the second translates new text or hides the same page, and opening the menus clears the screen.
- [ ] **Custom with the controller.** The outline is visible over the game while you adjust **Left**, **Top**, **Width** and **Height**. Try **Cancel** and **Confirm area**. Only text in the chosen area is translated. No reading starts before **Start**. Then go back to **Entire screen**.
- [ ] 5 s delay. No reading before 5 s. If you close the menu after 8 s, reading starts from there. **Stop** during the countdown cancels it.
- [ ] Reopen Quick Access or the Steam menu. The overlay disappears immediately and, when you close the menu, reading resumes without late responses.
- [ ] Press **Stop**. No text left on screen and no active `llama-server`, `gst-launch-1.0` or `tesseract` process. Repeat with a game change and with the Deck going to sleep.
- [ ] **Glossary with the controller.** Add one rule with **Keep original** and one with **Fixed translation**. Check that they are still there after reopening and that they are separate for each game and language. Make an entry in **Added by the model** your own with **Save as my rule**.
- [ ] *Path of Exile 2* (`2694490`) is blocked, and nothing is captured on Home and in menus.

### C. Services, single model, presets, Deep analysis and consents

- [ ] **With dummy keys only.** **Start** stays blocked without **Allow text sharing for this session** and, with external **Deep analysis**, without **Allow image sharing**. Change the area, service or **One model for everything** and check that the consents are reset without losing your choices. No keys in the Decky and Steam logs.
- [ ] **English OCR** can be installed on its own when no role uses a local model.
- [ ] **Reading preset** (**Fast**, **Balanced**, **Power saver**) does not change models, glossary or area.
- [ ] **Deep analysis.** First press on a dialogue, immediate translation, then the page laid out again. A second similar screen is recognized without requests. Try **Learn again**. With `No profile`, glossary and screens are not written to disk.
- [ ] **Base style.** Font, size, colors and opacity are still there after reopening.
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
- **Narrative analysis and Deep analysis.** `________________`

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
