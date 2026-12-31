# Ludoglot on Steam Deck: offline game translator for Decky Loader

> **Test status.** Version 0.9.0 was tried on a real Steam Deck in Gaming Mode with *Zero Parades*, *Disco Elysium* (menus only), *Esoteric Ebb* and *The Thaumaturge*, with `Hy-MT3 1.8B`: the update of the engine, the panel, every page of the settings with the controller, the recording of buttons, **Choose area**, the three modes, **Hide/show**, and the memory that comes back on **Stop** and when the game closes. The OpenAI API was tried too, alone and with `Hy-MT3 1.8B`. The other online services, the other local models, the Deck on sleep and long sessions are covered only by automated tests.
>
> Earlier versions were checked on a Steam Deck in Gaming Mode: downloads, screen capture, text recognition and translation with `Hy-MT3 1.8B` with pictures of a game, the overlay over a real game, a whole page translated in **Manual**, and shortcuts of one button recorded with the physical buttons. The screen reader was checked on a separate, private Gamescope of the Deck, with hundreds of pauses. Combinations that share a button are covered only by simulated tests. For `Qwen3 1.7B` and `Qwen3 4B`, only the official metadata, license (`Apache-2.0`), sizes and SHA-256 were checked.

Use this guide to install the plugin from its ZIP and translate the text of offline games in Gaming Mode, without modifying SteamOS and without root privileges. Ludoglot is not in the Decky store.

The panel is in English. This guide gives command names as they appear on screen. The default target language is Italian.

---

## 1. Requirements, SteamOS unknowns and warnings before you start

- **Decky Loader** must already be installed separately ([SteamDeckHomebrew/decky-loader](https://github.com/SteamDeckHomebrew/decky-loader)). The plugin does not request the `root` flag (`"flags": []`).
- **Tools expected on SteamOS.** You need `pw-dump` (PipeWire with a single `Video/Source` source named `gamescope`), `/usr/bin/python3` with its GStreamer bindings (`python-gobject`, GStreamer 1.24+ with `pipewiresrc`, `queue`, `videoscale`, `videoconvert`, `appsink`), `/usr/bin/setpriv` for the local model, system libraries compatible with `llama-server` (`libgomp`, `libssl`, `glibc`) and valid CA certificates for HTTPS downloads. Exact availability changes between SteamOS versions and must be checked on the device.
- **Overlay visibility.** To show translations with the panel closed without taking input away from the game, the plugin uses an internal Steam composition feature. If a SteamOS or Steam update changes or removes it, **Start** stays blocked with `Steam overlay unavailable`.
- **Sleep.** When the Deck goes to sleep, reading stops, the local model leaves memory and the session stays open. When it wakes up, translation goes on by itself, and the model loads again with the next reading.
- **Warning: [Gamescope #2641](https://github.com/ValveSoftware/gamescope/issues/2641).** Gamescope can crash, and close the game, when a program that reads the screen connects or leaves. Ludoglot opens one connection at the first reading and keeps it until the plugin is unloaded. Between two readings the connection is paused and costs nothing. Even so, **save the game** before the first test and before updating or removing the plugin.
- **Offline games only.** Continuous reading of online games is not supported, and *Path of Exile 2* (AppID `2694490`) is blocked.

---

## 2. Moving from TranslateGame to Ludoglot

Decky Loader gives each plugin its own folders (`DECKY_PLUGIN_SETTINGS_DIR` and `DECKY_PLUGIN_RUNTIME_DIR`), usually named after the plugin name in `plugin.json`. With the new name, Decky provides new folders, usually `~/homebrew/settings/Ludoglot/` and `~/homebrew/data/Ludoglot/`. Ludoglot does not read or migrate files from the old `TranslateGame` folders.

If you already had `TranslateGame` installed, follow these steps.

1. Open **TranslateGame** in Gaming Mode and stop the session.
2. Switch to **Desktop Mode** and copy the old folders by hand. They are usually `~/homebrew/settings/TranslateGame/` for settings, glossaries and profiles, and `~/homebrew/data/TranslateGame/` for models, engine and OCR.
3. Uninstall **TranslateGame** from Decky Loader. Do not keep both plugins installed or active at the same time.
4. Install `Ludoglot.zip` as described below. To reuse glossaries, profiles or files you already downloaded, copy them by hand into the new **Ludoglot** folders while the session is stopped. Then use **Verify** in **Settings → Model** to check the SHA-256 hashes again.

---

## 3. Local installation from ZIP

1. Take the ZIP with `Decky-Loader` in its name from the [Releases](../../../releases) page and copy it to the Steam Deck, for example to `Downloads`. You can compare the result of `shasum -a 256` on the file with its line in `SHA256SUMS`. If you start from the source code, `npm ci && npm run check` builds the same package in `out/Ludoglot.zip`.
2. Switch to **Gaming Mode** and press the **Quick Access (`...`)** button.
3. Open **Decky**, then its settings with the gear icon, and turn on developer mode (**Developer**).
4. In the developer tab, choose **Install Plugin from ZIP** and select the ZIP.
5. Open **Ludoglot** from the Decky plugin list.

The panel title shows the name of the game followed by **Ludoglot** and the version you installed.

---

## 4. Sources, sizes, local catalog and removal

The ZIP contains no binaries or models. The main button of the panel downloads what the chosen model needs. In **Settings → Model** you find the same files with their size, or the space needed and the free space. **Other downloads** also lists the models that are not in use. The sources are in the table below. The required space includes a reserve of 128 MiB (~134 MB) for extracting `llama-server`. The shared engine and OCR are stored only once.

| Choice | Downloaded files | Download size | Official source |
|---|---|---|---|
| **Text recognition** (OCR only) | `tesseract.x86_64` (13.3 MB) + `eng.traineddata` (4.1 MB) | ~17.4 MB | [DanielMYT/tesseract-static](https://github.com/DanielMYT/tesseract-static/releases/tag/tesseract-5.5.6) · [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| **Another language of the game** | One `.traineddata` file: Japanese 14.3 MB, Simplified Chinese 13.1 MB, Traditional Chinese 13.0 MB, Korean 1.7 MB, Russian 3.9 MB, Ukrainian 3.8 MB, French 1.1 MB, German 1.5 MB, Spanish 2.3 MB, Portuguese 2.0 MB, Italian 2.7 MB, Dutch 6.1 MB, Polish 4.8 MB, Turkish 4.6 MB | 1.1–14.3 MB | [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast), and [tessdata_best](https://github.com/tesseract-ocr/tessdata_best) for Japanese and Chinese |
| **Engine + OCR** (shared by the local models) | `llama-b13604-bin-ubuntu-vulkan-x64.tar.gz` (29.5 MB, ~102 MB extracted) + OCR (17.4 MB) | ~46.9 MB | [ggml-org/llama.cpp b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604) + OCR above |
| **Hy-MT3 1.8B** (default, translation only) | `Hy-MT3-1.8B-Q4_K_M.gguf` | ~1.35 GB (`1,348,432,160` bytes) | [tencent/Hy-MT3-1.8B-GGUF](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF) |
| **Qwen3 0.6B** | `Qwen3-0.6B-Q8_0.gguf` | ~639 MB (`639,446,688` bytes) | [Qwen/Qwen3-0.6B-GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) |
| **Qwen3 1.7B** *(metadata checked)* | `Qwen3-1.7B-Q8_0.gguf` | ~1.83 GB (`1,834,426,016` bytes) | [Qwen/Qwen3-1.7B-GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) |
| **Qwen3 4B** *(metadata checked)* | `Qwen3-4B-Q4_K_M.gguf` | ~2.50 GB (`2,497,280,256` bytes) | [Qwen/Qwen3-4B-GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF) |
| **Gemma 4 E2B · experimental** | `gemma-4-E2B_q4_0-it.gguf` | ~3.35 GB (`3,349,516,256` bytes) | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |

- The panel and **Download and install** in **Model** download only missing or damaged files. On an installed model, the button in **Model** becomes **Verify**. After an update of Ludoglot that brings a newer engine, the button is **Update the engine**: it downloads only the engine, and the model stays.
- During a download the button becomes **Cancel** with the percentage. If the download fails, the panel says why and offers **Try again**.
- Every file is checked for exact size and **SHA-256** before use.
- An interrupted or cancelled download stays unusable and does not overwrite a valid copy.
- **Confirmed removal.** Models that are present show **Remove**. **Confirm removal** and **Cancel removal** follow. Removal is blocked during a download or an active session, and it rejects external paths and symbolic links.
- After installation you can turn off the network and translate offline.

---

## 5. Playing with Ludoglot

Everything works with the controller. The **panel** in Quick Access (`...`) has what you need to play. The **settings page** has the rest.

### First start (local and offline)

Choose a still screen with a simple sentence. You need no API keys or CLIs.

1. Start an **offline game**.
2. Open Quick Access (`...`), then **Ludoglot**.
3. Check **Translate to**. The default is `Italian`.
4. Press **Download Hy-MT3 1.8B** and wait. You can also do this before you open a game.
5. Turn on **Confirm offline play**. Below it you see `Read the entire screen` or `Read the selected area`. Ludoglot remembers this confirmation for the game.
6. Press **Start** and close the Quick Access menu right away.
7. To stop, open the panel again and press **Stop**. It closes capture, OCR and the model process, clears the overlay and keeps the downloaded files.

### The panel

- **When to translate** sets when the screen is read. See [When to translate](#when-to-translate).
- **Translate from** is the language of the game, and **Translate to** is yours. Choosing the same language twice swaps them. If Steam knows the language of the game, the panel says which one it is. Change it if the text on the screen is in another one. A language that was never used needs a small download, and the main button offers it.
- Below them you see the buttons of your shortcuts, for example `L4 + R4 · Translate`.
- **The main button** always holds the next step: **Download** with the name of the model, **Cancel**, **Try again**, **Go to Model**, **Start** or **Stop**. When it is off, the line below it says what is missing.
- **Settings** opens the settings page. It is not there during a session: press **Stop** first.

During a session the panel also shows the result of the last reading, **Turn reading off** in the modes that read by themselves and **Translate when the menu closes** in **Manual**.

### The settings page

The sections are on the left: **Model**, **Reading**, **Look**, **Keys** and **Words**. Without a game there is only **Model**, for the downloads.

**B** closes an open list first, then goes back to the game. A choice with an arrow opens a list below it: **A** selects. Every change is saved at once for the game, except with **No profile**. If you open the page during a session, it only shows `Translation is running. Stop it in the panel to change settings.`

### When to translate

| Choice | When it reads |
|---|---|
| **Manual** | Only when you press the shortcut. |
| **On input** | After a press, once the controls have been idle for 0.35 s. If the text looks incomplete, it repeats the reading up to three times. |
| **Automatic · Fast**, **Automatic · Balanced** (default), **Automatic · Power saver** | By itself, at the pace you choose. |

**Custom** appears when you have changed the timing by hand.

#### Manual

- After **Start**, wait for loading and close the Steam menus. The plugin stays on `Waiting for the shortcut` and does not capture frames.
- The first press reads once and translates in place. With a translation on screen, the next press removes it and reads again. New text is translated. If the page is the same, the screen stays clear.
- **Hide/show** hides the translation and shows it again as it was, without a new reading. While it is hidden, **Translate** still works, and shows the page again even if it is the same.
- If the reading finds no text or the request fails, the next press tries again. An error does not close the session.
- If the shortcut does not work, open the panel, press **Translate when the menu closes** and go back to the game.
- Opening a Steam menu ends the page, so after it there is nothing to show again.

This mode was used on a Steam Deck over *Disco Elysium*, with the back buttons, with an earlier version.

#### Modes that read by themselves

- To avoid translating its own overlay, Ludoglot hides it and waits for two clean frames before it reads again. While the page is shown, it looks at the screen twice a second, without text recognition. If nothing changes, the translation stays for about 12 s. If the page changes, it is read at once. If the text or most of the scene is moving, new text could go unnoticed, so the page is read again after about 3.6 s. Only a number for each small part of the screen is kept to compare it, never a picture.
- **Turn reading off** in the panel, or the **Hide/show** shortcut, stops OCR and translations and keeps the session open. **Turn reading on** resumes them.

#### Notices over the game

A short notice at the top says what is happening: loading, your shortcut when the plugin is ready, reading, translating, no text, translation off, or a service that refuses requests. It is never on screen while the screen is read. Opening a Steam menu or losing the foreground hides the overlay immediately.

### Model

Press the button beside **Translation** or **Context** to open the list. Each row has a name, a sentence and some labels: **Offline** or **Online**, **Recommended**, **Installed** or the size of the download, **Free**, **Your key** or **Your account**. **Key missing** and **Address missing** say what the service still needs.

| Group | Choices for **Translation** |
|---|---|
| **On this Deck** | `Hy-MT3 1.8B` (recommended), `Qwen3 0.6B`, `Qwen3 1.7B`, `Qwen3 4B`, `Gemma 4 E2B` (experimental) |
| **Online, free** | **Google Translate (free, unofficial)** |
| **Online, with your key** | **Google Translate · Cloud API**, **Google Gemini**, **Anthropic Claude**, **OpenAI**, **OpenAI-compatible** (including Ollama) |
| **Online, with your account** | **Codex CLI · OpenAI**, **Claude Code CLI · Anthropic** |

The keys and options of the chosen service are below, in **Translation settings** and **Context settings**. If no role is local, you only need to install **Text recognition**.

#### Memory

After ten minutes without a reading, or when the Deck goes to sleep, the local model leaves memory, so the game can use it. The session stays open. The next reading, or the next press in **Manual**, loads the model again and shows `Ludoglot · Loading the model…`. That press is not lost: its page is translated when the model is ready. Several local models together use more memory.

#### Context

Optional, off at first. It helps dialogue most, less so menus and buttons.

- **Remember the dialogue** keeps short notes on who is present and what is happening, for the session only, so the next lines have the right meaning and tone.
- **Suggest names** proposes characters and places in **Words**, and nothing changes until you accept one. **Accept names automatically** puts them in **Added by the model** without asking.
- `Hy-MT3 1.8B` and Google Translate cannot read notes, so with them it works in two steps: after the translation, the context model checks the dialogue of the page in one request. In **Manual** the page shows already corrected, after at most 15 more seconds. Automatic reading shows the translation first and corrects it on screen. What looks like a menu or a label is left out of this check, but the guess can be wrong.
- **Context** accepts a local model other than `Hy-MT3 1.8B`, a service with a key, a CLI or **Combine with translation**. This last choice is not available with Google Translate or `Hy-MT3 1.8B` as the translator.
- **One model for everything** appears when translation uses a generative service, a CLI or the local `Gemma 4 E2B`.

#### Google Translate (free, unofficial)

It needs no key and no account, and it is never the default. Choose it only if you accept its limits.

- **What it sends.** The text read on the screen and the target language go to Google over HTTPS. Images, notes on the dialogue and the glossary list are not sent. Your fixed terms are inserted on the Deck.
- **It is unofficial.** Ludoglot uses an address of Google Translate that Google does not document. It may be slow, refuse requests or stop at any time.
- **If Google refuses**, Ludoglot pauses the requests and says so once over the game, for example `Google is refusing requests for now. Trying again in 1 min.` The first pause is one minute. Each new refusal doubles it, up to one hour. The session stays open, and lines already translated still appear. Ludoglot does not try to get around the refusal and does not switch to another service.
- **An answer that does not match the request** is an error and is never shown as a translation.
- **Requests.** The lines of a page travel together, up to 4,000 characters or 100 texts per request, one request at a time.

#### Google Translate · Cloud API

1. Enable the [Cloud Translation API](https://console.cloud.google.com/apis/library/translate.googleapis.com) in your Google Cloud project. Check billing, quotas and [per-character pricing](https://cloud.google.com/translate/pricing). Create a key restricted to this API.
2. In **Model → Translation** choose **Google Translate · Cloud API**. Enter the key in **Cloud Translation API key**. It is sent in the HTTPS header.
3. Choose **Character limit per session**. The default is 10,000 characters. You can also choose 1,000, 50,000, 100,000 or **Unlimited**. The panel shows the count and reports blocked requests. If the group of texts exceeds what is left, Ludoglot stops it before sending. The counter also includes failed attempts. A new session starts again from zero.
4. Try **Manual** on a still page before using automatic reading.

Google requires [active billing](https://docs.cloud.google.com/translate/docs/setup). For NMT text, [the first 500,000 characters per month](https://cloud.google.com/translate/pricing) are covered by a monthly credit. Above that threshold you pay for what you use. Ludoglot does not know your remaining credit or the traffic from other sessions or applications. The local limit does not guarantee a zero bill.

Ludoglot uses [Cloud Translation Basic v2](https://docs.cloud.google.com/translate/docs/reference/rest/v2/translate). It merges identical fragments in the same request and inserts glossary terms locally. Splitting a sentence around a fixed term can affect the grammar. If the request is rejected, check the key, API, quota and connection.

Google Cloud receives no images and no notes on the dialogue. For **Context** choose another model, which can receive more: the panel lists who gets the text.

#### Services with a key and CLIs

- **Keys.** API keys, and the address and optional token of a compatible server, are saved in `~/homebrew/settings/Ludoglot/accounts.json` and shared by every game and by both roles. Only your user can open the file, but it is not encrypted, unlike the Keychain on Mac: use keys with a spending limit. Clear the field to remove a key. Keys are never written to profiles, logs or URLs.
- **OpenAI-compatible.** The address in **API endpoint** must end in `/v1`, for example `http://192.168.1.20:11434/v1`. HTTP is allowed only on `localhost` or on a private local network, and without a token. In that case the text travels unencrypted over the local network. With a token or outside the local network, HTTPS is required.
- **Load models** contacts the service even before **Start**, without sending dialogue. You can always type the ID in **Model ID**.
- **Codex CLI · OpenAI** and **Claude Code CLI · Anthropic** need `codex` or `claude` already installed in a standard path (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, `/usr/bin`) and already signed in. There is no token field. They run in an isolated folder without a shell, tools, subagents or automatic attachments. There is no guarantee about subscriptions, costs or logs on the providers' side.
- **Reasoning effort** appears when you turn on **Advanced**. The CLIs, OpenAI and Claude offer `low`, `medium`, `high` and `xhigh`. OpenAI `gpt-6-luna` and Claude `claude-haiku-5-5` also have `max`, and `none`, which turns reasoning off and is the first choice for them, because a page is ready much sooner. For Haiku, the minimum effort `low` is also set. **Default** leaves the choice to the service. Use it if the model does not support this parameter.

#### Consents

- **Confirm offline play** is remembered for each game, except with **No profile**.
- **Allow text sharing for this session** appears in the panel when translation or context uses an online service or a CLI. The description lists who receives the text. It is asked in every session, and again when you reopen the panel or change a setting. With local models it is not needed.
- Images of the game are never sent. There is no automatic switch to another service.

#### How many requests are sent

- With a generative service or a CLI, two or more new blocks are sent together, in reading order, up to 96 blocks and 3,200 characters per request. The request carries the glossary rules it needs and the last paragraphs that have already left the screen. If an answer is not valid, Ludoglot retries only the missing blocks.
- With **Combine with translation**, or with **One model for everything**, translation and context are sent in the same request. If you choose the same service twice, in **Translation** and in **Context**, their requests stay separate. There is no fixed number of requests per line.
- With `Hy-MT3 1.8B`, each paragraph and each choice is translated whole, with up to three requests at the same time. Short menu labels go in numbered groups of at most 16. The parts of the text around keys and placeholders are translated separately, to preserve them.

### Reading

- **Choose area** closes the page and takes one local picture of the game. If the picture is unavailable, you see a grid. The picture stays in memory only until you leave the picker. No OCR or translation runs.
  - Move the rectangle with the D-pad. A tap moves 1% and holding moves faster. Press **X** to switch between **Move** and **Resize**. Resize moves the bottom right corner. The minimum width and height are 5%.
  - Press **Y** for the whole screen. **A** confirms and **B** cancels. Either brings you back to **Reading**. Changing games discards an unfinished selection.
  - With touch or a mouse, drag inside to move, a corner to resize or empty space to draw. Try **Bottom third** for subtitles, **Centre** or **Whole**.
- **Enhanced OCR** is on for a new game, because the text on this screen is often small and over a drawn background. Before reading, Tesseract receives the area with contrast adapted zone by zone and at double size. If reading slows down or some words disappear, select a smaller area or turn it off.
- **Wait 5 seconds** is on at first and gives you time to close the menu after **Start**. It does not appear in **Manual**, which waits for your press.
- **Advanced** opens the timing.

#### Timing

Under **Advanced** you find `interval (ms)` and `timeout (s)` for each active role. With **Manual** and **On input**, `OCR` has only the timeout. The three automatic choices of **When to translate** change the timing of all roles, but not models, glossary or area. **Manual** keeps your custom timing.

| Choice | OCR | Local Translation | External or CLI Translation | Context |
|---|---|---|---|---|
| **Fast** | `250 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `3000 ms / 60 s` |
| **Balanced** | `500 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `3000 ms / 60 s` |
| **Power saver** | `1000 ms / 8 s` | `1500 ms / 30 s` | `1500 ms / 90 s` | `15000 ms / 60 s` |

#### How the page is read

- Tesseract `5.5.6` extracts text and coordinates. The lines of one piece of dialogue or one choice become a block, up to 96 per reading.
- The cells of a table, the columns of a menu, each choice of a list and the name of who speaks are translated apart, each in its place. If it is not clear where a row should be split, it stays whole.
- Amounts and icons are left in view. Isolated numbers and counters such as `FPS`, `CPU`, `GPU` and temperatures are not translated.
- The whole page appears together, when every translation is ready. In **Automatic** it waits four seconds at most: then it shows the lines that are ready, and the others join them. Text already translated in the session is reused immediately, even in another position.

#### How to check Enhanced OCR

In **Manual**, read a still menu with small characters with the filter off, then on. Compare names, numbers, missing words and the position of the boxes. Also check a scene with no text, where the filter can increase reading time.

In tests run by the Opus model with Tesseract on 72 synthetic images at 1280 × 800, with an earlier version of the filter, the share of correct words went from 81% to 98%. On another 46 images with different fonts it went from 83% to 99%. These are emulated tests. Speed, power consumption and results with the fonts of real games still have to be measured on the Deck.

### Look

The preview beside the choices changes at once. It shows an invented game, drawn like the translations over a real one.

- **Font** offers **Sans serif**, **Serif**, **Monospace** and **Easy to read**, which is Atkinson Hyperlegible. It is part of the plugin and works offline. Japanese and Korean keep the system font.
- **Text size** is **Same as the game**, `125%`, `150%`, `175%` or `200%` of the original, so a title stays larger than the text below it. A fixed size chosen with an earlier version stays as `Fixed` with its number, until you choose another one.
- **Text color** and **Background** follow the game with **Automatic**.
- **Background opacity** is a slider. With less opacity the original text may show through.

With automatic colors and full opacity, a translation over a drawn background takes the shades of the game around the text, with soft edges. On an even background it keeps one color.

If a translation is longer than the original, a menu entry first uses the free space beside it. In a column of dialogue the text first gets up to 20% smaller to stay in its place, then uses the free space below, then gets smaller again, and finally scrolls. This also limits a larger **Text size**.

With **No profile** the look is temporary.

### Keys

| Action | Default | Effect |
|---|---|---|
| **Translate** (only in **Manual**) | **L4 + R4** | Reads and translates the page. |
| **Hide/show** | **L5 + R5** | Hides the translation or shows it again. In the other modes it turns reading off or on. |
| **Open/stop** | **Off** | Opens Decky before a session and stops a running one. It never starts a session. |

- Open an action to choose a preset, **Off** or **Record buttons…**. Hold one to four buttons together and release, or touch **Cancel**. After 10 seconds without buttons it ends by itself.
- If another action already uses the same combination, Ludoglot says which one and what it would lose. **Use them here** moves the buttons to the new action. **Keep things as they are** changes nothing.
- Two actions can share a button, for example **R4** and **L4 + R4**. Then **L4 + R4** answers at once, and **R4** alone answers when you release it.
- A keyboard or a mouse that the plugin can read is recorded in the same way, and is added to the buttons as a second combination. Choose **Remove** followed by the combination to delete it.
- The plugin reads the buttons of the Deck (`/dev/hidraw`) and other devices (`/dev/input`) by itself, back buttons included, when the system allows it. It only listens, counts presses and remembers only the buttons in your shortcuts. The game receives the same buttons, so choose some it does not use. While you hold **Steam** or **...**, shortcuts do nothing.

### Words

**Glossary profile** says whose rules you use.

- `Automatic · <Game>` uses the current game.
- `No profile` saves no rules, no settings and no translations.
- `Steam · <AppID>` uses the saved glossary of another game. Only the terms carry over.

**Translation cache.** **Keep on this Deck** saves 500, 5,000 or 20,000 translated lines of the game, so they are ready the next time you play. The file has the translated text and fingerprints of the lines, without images or keys. The lines unused for longest are removed first. **Session only** (default) erases them and saves nothing. **Clear cache** erases every language of the game and keeps the limit.

**Glossary** shows the two languages in its title, and each pair has its own. In **List** choose one of the three lists.

- **My rules** contains the rules you wrote or confirmed.
- **Added by the model** contains the names found by the context model. It adds them only if **Suggest names** and **Accept names automatically** are both on. They only advise the model, and common words among them are ignored. `Hy-MT3 1.8B` uses one only where the sentence clearly writes it as a name.
- **Suggestions** contains the proposals you have not accepted yet.

In **Rule** choose an entry or `New entry`. Type the text of the game, then leave **Keep original** or type a **Fixed translation**. **Save rule** saves a rule of yours. On an entry from the model or a suggestion, the button becomes **Save as my rule** and the entry moves to your rules, even if you do not change the value. **Delete rule** deletes the entry.

The model cannot replace one of your rules. Terms saved by earlier versions appear in **My rules**. Each profile and language holds up to 100 rules of 160 characters per field. Profiles do not save keys, addresses or the consent to send text.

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
- With **Reading → Choose area**, crop to the video only and leave out borders and player controls.
- The translation appears on the Deck's screen, not on the TV.

This path has not been tested on a Deck or with a physical capture card.

---

## 7. Troubleshooting

### No translation after Start

1. Close both Quick Access and the Steam menu, and wait the five seconds if the delay is on.
2. In **Manual**, press the shortcut.
3. Reopen the panel and read the result of the last reading and the line below **Stop**.

| Message | Meaning and action |
|---|---|
| `Starting…` / `Checking files…` / `Loading the model…` | The session is starting, or the model is coming back after a pause. Wait. |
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
| `Google is refusing requests for now. Trying again in 1 min.` | The free Google Translate refuses requests. The number of minutes changes. Wait, or stop and choose a local model. |

### Other messages

| Message or symptom | Likely cause and action |
|---|---|
| `Steam overlay unavailable` / `Could not detect the Steam menu` / `Could not detect game focus` / `Game status unavailable` | Steam's internal interface has changed or is not accessible. The session cannot start safely. Write down the SteamOS and Decky versions in the test sheet. |
| `Reading interrupted. Check Gamescope, GStreamer and OCR.` | `pw-dump`, the PipeWire node `gamescope` or a GStreamer plugin is missing, or `tesseract.x86_64` does not start. Check the tools in the checklist. |
| `Invalid file. Try downloading it again.` / `Not enough disk space` | Corrupt or incomplete download, or free space below the file size plus 128 MiB. Free up space and try again. |
| `Download interrupted. Check the network, permissions and disk space.` | The download stopped. Press **Try again** in the panel. |
| **Go to Model** instead of **Start** | A choice or a file is missing. The line below the button says which one. |
| `Confirm or cancel the area in Reading.` | A selection of the area is not finished. Open **Settings → Reading**. |
| `Google Translate (free) did not answer. Check the connection.` / `Google Translate (free) gave an unexpected answer. It may have changed.` | The free service did not work. In **Manual**, press again. In the automatic modes the session stops: press **Start** again or choose another service. |
| `Program codex was not found. Install it and sign in` / `Unsupported CLI version. Update the program.` / `Sign in to the CLI from the terminal and try again.` | CLI missing from the standard paths, not up to date or not signed in. This also applies to `claude`. Check from the terminal in Desktop Mode. |
| `Check the model and your account permissions.` / `Usage limit reached. Try again later.` | Model not enabled for the account, or limit reached. |
| `Request timed out. Increase the timeout.` / `Unreadable assistant response` | CLI response timed out or unreadable. Increase the timeout under **Reading → Advanced** or lower **Reasoning effort**. |
| `Analysis paused. Check the model and restart the session.` | The context model returned an error or timed out. Translation continues without analysis until you restart. |
| `Connection to Decky lost` / `Lost connection to the game` | The panel did not respond to the service in time. Reopen the game and restart by hand. |
| `OCR is slow. Try again with a longer timeout.` | OCR exceeded the timeout. Increase the `OCR` timeout under **Reading → Advanced** or reduce the area. |
| `Too much text in the selected area` | Too much text. Use **Reading → Choose area** to reduce the area. |
| The combination does not respond during play | Use **Translate when the menu closes** or choose another combination in **Keys → Translate**. |
| **Reload saved profile** appears | The game profile was not loaded. Press the button to read it again. |

---

## 8. Paths on disk, removal and rollback

The plugin uses only the folders provided by Decky Loader.

- **Plugin folder.** Managed by Decky, usually `~/homebrew/plugins/Ludoglot`.
- **Settings, profiles and glossary (`DECKY_PLUGIN_SETTINGS_DIR`).** Usually `~/homebrew/settings/Ludoglot/`. It contains `<AppID>.json`, `glossary/<AppID>-<language>.json` for games in English, `glossary/<AppID>-<from>-<to>.json` for the others, and `profiles/<AppID>/options.json`. `accounts.json` has the API keys, and `profiles/<AppID>/translations.sqlite3` the translations you chose to keep. The `glossary/origins/` subfolder records which terms were added by the model.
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
- [ ] **First start.** On a new install, **Download Hy-MT3 1.8B**, **Confirm offline play** and **Start** are enough. Check **Cancel**, a network interruption and **Try again**. Then check the confirmed removal of a test model in **Model**, without damaging valid installations.
- [ ] **Truly offline.** Turn off Wi-Fi, open an offline game, leave the entire screen and `Italian`, press **Start** and close Quick Access.
- [ ] **Several blocks and composition.** With the panel closed, several translations appear in their own places. The controller still controls the game.
- [ ] **Cells and names.** In an inventory, a table and a menu with columns, each cell has its own translation, and amounts and icons stay in view. The name of who speaks stays apart from the line.
- [ ] **Shades.** Over a drawn background the text is readable and the edges are soft.
- [ ] **Refresh without rereading.** On a still page the translations stay for about 12 s. Over a moving scene they refresh after about 3.6 s. The overlay is never read. Write down any flicker.
- [ ] **Result of the last reading.** Reopen the panel on an empty screen, on counters only and on translated text. Check that the line about it matches.
- [ ] **On input.** Translation after each press, no reading while the controls are idle.
- [ ] **Turn reading off** from the panel and with **L5 + R5** in the modes that read by themselves.
- [ ] **Hide/show** in **Manual**: it hides and shows the same page, and **Translate** works in both cases.
- [ ] **Record buttons…** with the back buttons, with **B** and with a keyboard. The page stays open and the focus returns to the action. With a combination already in use, try **Use them here** and **Keep things as they are**. **Open/stop** before and during a session.
- [ ] **Settings page.** Open every section with the controller and change a setting in each. **B** goes back to the game. The changes are still there after a restart of Steam without pressing **Start**. During a session **Settings** is not in the panel.
- [ ] **Manual.** Try **L4 + R4** and **Translate when the menu closes**. The first press reads once, the second translates new text or hides the same page, and opening the menus clears the screen.
- [ ] **Choose area with the controller.** Check the picture proportions, **Move**, **Resize**, **Cancel** and **Confirm**, and the return to **Reading**. Only text in the chosen area is translated. No reading starts before **Start**. Then select **Whole** and confirm.
- [ ] 5 s delay. No reading before 5 s. If you close the menu after 8 s, reading starts from there. **Stop** during the countdown cancels it.
- [ ] Reopen Quick Access or the Steam menu. The overlay disappears immediately and, when you close the menu, reading resumes without late responses.
- [ ] Press **Stop**. No text left on screen and no active `llama-server` or `tesseract` process. One `screen_reader.py` stays, idle, until the plugin is unloaded. Repeat with a game change.
- [ ] Put the Deck to sleep during a session and wake it up. The model loads again and the translation goes on by itself, without pressing **Start**.
- [ ] **Memory.** In **Manual**, leave the session for more than ten minutes without a reading. The `llama-server` process ends. The next press shows `Ludoglot · Loading the model…` and translates that page. Write down how long it takes.
- [ ] **Glossary with the controller.** Add one rule with **Keep original** and one with **Fixed translation**. Check that they are still there after reopening and that they are separate for each game and language. Make an entry in **Added by the model** your own with **Save as my rule**.
- [ ] *Path of Exile 2* (`2694490`) is blocked, and nothing is captured on Home and in menus.

### C. Services, single model, presets and consents

- [ ] **With dummy keys only.** **Start** stays blocked without **Allow text sharing for this session**. Change the area, service or **One model for everything** and check that the consent is reset without losing your choices. **Confirm offline play** stays on. No keys in the Decky and Steam logs.
- [ ] **Google Translate (free, unofficial).** The consent is asked again after **Stop**. If Google refuses, the notice appears once and the session stays open.
- [ ] **Text recognition** can be installed on its own when no role uses a local model.
- [ ] **When to translate** (**Fast**, **Balanced**, **Power saver**) does not change models, glossary or area.
- [ ] With `No profile`, the glossary is not written to disk.
- [ ] After a restart, a saved key and the translations kept for the game are still there. **Session only** and an empty key field erase them.
- [ ] **Look.** Font, text size, colors and opacity change the preview at once and are still there after reopening. Try **Easy to read** and `200%` on a dialogue and on a menu.
- [ ] If there is enough memory, check the larger models separately (`Qwen3 1.7B`, `Qwen3 4B`, `Gemma 4 E2B`) and write down actual RAM use and times.
- [ ] Video preview of a console in Gaming Mode with **Choose area** on the video only, if you have a capture card.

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
- **Area and When to translate.** `________________`
- **Language, model and service.** `________________`
- **Context.** `________________`

### Comparison table (30 lines of dialogue, warm)

| Metric | Without plugin | With plugin | Notes |
|---|---|---|---|
| Cold start time (from **Start** to ready) | n/a | `______ s` | |
| Time to load the model again after a pause | n/a | `______ s` | |
| Latency from stable text → overlay `p50` | n/a | `______ ms` | |
| Latency from stable text → overlay `p95` | n/a | `______ ms` | |
| Lines of dialogue: total / translated / missed or wrong | n/a | `___ / ___ / ___` | |
| Flicker in the refresh cycle (3.6 s, or 12 s on a still page) | n/a | `None / Slight / Obvious` | |
| Average / minimum FPS | `____ / ____` | `____ / ____` | |
| RAM used (system / model process) | `______ MB` | `______ MB` | |
| Average power draw (watts) | `______ W` | `______ W` | |
| Crashes, orphan processes or Gamescope issues | `Yes / No` | `Yes / No` | |
