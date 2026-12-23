# Ludoglot on macOS (Apple Silicon)

Ludoglot for **Apple Silicon Macs (`arm64`) with macOS 14 or later** is a local native app with an ad hoc signature. It uses the same Python core as the Steam Deck plugin, connected through private pipes. It captures only the window you choose with CoreGraphics, and reads the English text and its coordinates in memory with Apple Vision.

The interface is in English. This guide gives the names of the controls as they appear in the app. The default target language is Italian.

> **Test status.** This is a test build. Continuous reading of online games and *Path of Exile 2* is excluded. Section 7 has the details of what has been tested.

---

## Moving from TranslateGame to Ludoglot

`Ludoglot.app` replaces `TranslateGame.app`. It keeps the data folder `~/Library/Application Support/TranslateGame/` and the bundle ID `it.translategame.desktop`.

- Downloaded models, profiles, glossaries, options and profile names still work, with no files to move.
- Ludoglot does not run alongside another copy that uses the same data. If it finds `TranslateGame.app` or another `Ludoglot.app` open, the window shows **Another copy is open** and the text `Quit TranslateGame or Ludoglot and try again.` Close the other copy and press **Retry**.
- Ludoglot does not close other apps. It does not move or delete files at launch.
- The **Screen Recording** permission is tied to the build. After replacing the app, check that **Ludoglot** is still enabled.

---

## Trying the ready-made version

Published files are on the [Releases](../../../releases) page: the ZIP with `Mac-Apple-Silicon` in its name contains the app, the one with `Decky-Loader` is for Steam Deck. To check a file, run `shasum -a 256` on it and compare the result with its line in `SHA256SUMS`.

For the first test, use a still screen with a simple English sentence and stay offline.

1. Open `Ludoglot.app`. The window title shows the installed version.
2. If **Screen Recording permission required** appears, follow section 2 and reopen the app.
3. In **Window**, choose the window in **Game or video preview**. If you opened it after Ludoglot, press **Refresh list**.
4. In **Area to read**, leave **Entire window**.
5. In **Modes**, check that **Translation** uses **On this Mac** with `Hy-MT3 1.8B`. If it is missing, install it from **Models on this Mac**.
6. In the bar at the bottom, tick **Allow reading · Entire window · Offline game**.
7. Press **Start** and bring the chosen window back to the front. With **Wait 5 seconds** on, you have five seconds to do it.
8. To stop, press **Stop** or `⌃⌥T`.

Ludoglot does not bring the window to the front by itself. It reads only when the chosen window is in front of the others. If it is not, the status becomes `Paused. Bring the selected window to the front.` and reading resumes when you bring the window back to the front.

This version uses `CGWindowListCreateImage`, a CoreGraphics function deprecated by Apple. Capture may fail on future versions of macOS or with protected windows.

---

## 1. Local build and automated test

### Prerequisites

- An Apple Silicon Mac (`arm64`) with **macOS 14+** and the Xcode Command Line Tools (`clang`, `swiftc`, `codesign`).
- `uv` with managed Python **3.12** available locally (`uv python find --offline --managed-python 3.12`).
- [CMake](https://cmake.org) (`brew install cmake`), and a connection the first time, to download the `llama.cpp` source.

### Build (`macos/build.sh`)

```bash
bash macos/build.sh
```

The script compiles the SwiftUI and AppKit app with optimizations, takes the version from `package.json`, and bundles standalone Python 3.12 from `uv` and the `llama-server` engine. It applies an **ad hoc** signature (`codesign --sign -`) without bypassing macOS protections. The first time, `macos/engine.sh` builds `llama-server` from the pinned `llama.cpp` **b13604** source and keeps it in `out/engine-b13604/`. It leaves out the web interface, HTTPS and the remote backend, which Ludoglot does not use.

- `out/Ludoglot.app`
- `out/Ludoglot-macOS-arm64.zip`

### Local automated test (`macos/test.sh`)

```bash
bash macos/test.sh
```

- It needs `out/Ludoglot.app` already built and `Hy-MT3-1.8B-Q4_K_M.gguf` already installed in `~/Library/Application Support/TranslateGame/models/`. It does not download weights.
- It runs five independent groups at the same time and takes about 25 seconds.
- It reads only synthetic windows created by the test. One belongs to a second process and takes the foreground for a few seconds.
- It checks the area and cropping, multi-block OCR, local translation with `Hy-MT3`, pause and resume, the result of the last reading, the block on a second copy, **Modes**, the glossary, profiles, **Deep analysis** and stopping.
- The test has passed only if the last line is `STOP OK`.

---

## 2. macOS permissions and isolation

Ludoglot does not bypass macOS protections and does not open any listening network ports.

1. Open `Ludoglot.app` from the release folder, or from `out` if you built it.
2. Without the permission, **Window** shows **Screen Recording permission required** with the **Request permission** button.
3. Press **Request permission**. macOS opens **System Settings → Privacy & Security → Screen & System Audio Recording**.
4. Enable **Ludoglot** and reopen the app.

Isolation guarantees.

- Only the selected window is captured, never the whole desktop or other applications.
- When you switch applications or bring another window of the same app to the front, reading pauses and the overlay disappears.
- The overlay does not intercept the mouse or keyboard and is excluded from screen capture (`sharingType = .none`).
- *Path of Exile 2* (`2694490`, `PoE2` and the untitled windows `PathOfExile` and `Wine`) does not appear in the list.
- Closing the chosen window, putting the Mac to sleep or quitting the app stops the session and the model process.

---

## 3. Using the app

The sidebar has five tabs: **Window**, **Modes**, **Screens**, **Shortcuts** and **Glossary**. The session bar at the bottom is always visible.

### Window tab

- **Game or video preview.** Choose the window to read. **Refresh list** updates the list.
- **Area to read.** The only choices are **Entire window** and **Custom**.
  - **Entire window** is the default, including for recognized games.
  - **Custom** opens a panel with the image of the chosen window. The image stays on the Mac and is not sent to the models. Drag to draw the rectangle. `Enter` or **Confirm** applies the area. `Esc` or **Cancel** discards it and keeps the previous area.
  - After you confirm, you see **Selected area** with its width and height as percentages. **Edit area…** reopens the panel so you can redraw it.
  - Choosing the area does not start OCR and does not send anything. After every change to the area you must tick **Allow reading** again.
  - **Entire window** goes back to reading the full window.
- **Reading.** **When to translate** has five choices. The profile remembers the choice, the area and accurate reading. Shortcuts apply to all games and are set only in **Shortcuts**.
  - **Manual.** Only when you press the shortcut, `⌃⌥R`.
  - **On input.** After each key, click or controller button.
  - **Automatic · Fast**, **Balanced** (default) and **Power saver.** Ludoglot looks at the window every 0.15, 0.35 or 1 second. **Power saver** also sends fewer requests, so text appears a little later.
- **Show status over the game.** It is on at first. See [Status over the game](#status-over-the-game).
- **Wait 5 seconds.** It is on at first and gives you time to go back to the window after **Start**. **Manual** does not need it, because it waits for your press.
- **Languages.** **Source language** is `English`. In **Translate to**, choose one of the ten target languages.
- **Profile.** Choose which profile the glossary, options and screens belong to.
  - `No profile` suits generic windows or pages. The glossary and screens stay temporary and are not written to disk.
  - `Automatic · <App>` appears for games that can be recognized.
  - `Choose by name` uses the name you type in **Profile name**. Use the same name to open it again, or choose it from **Saved profiles**.

### Translation in place

- The app translates several blocks of text at the position read by OCR, even without a vision model.
- The lines of a single piece of dialogue or choice become one block, up to 96 blocks per reading. Each block appears as soon as it is ready, at the position of the original, including with **Custom**. Isolated numbers and indicators such as `FPS`, `CPU`, `GPU`, `°C` and `ms` are discarded. A changing counter does not stop the other text from being translated.
- Paragraphs in the same column share a single box and a single text size. Menu items stay separate, and a longer translation uses the free space next to it.
- The Mac measures the background and letter colors of each line and reuses them, except for colors chosen in **Base style** or in **Screens**. An unreadable color is corrected. To cover the edges of the letters, it reserves up to two pixels inside the chosen area, only if nearby lines leave room. In columns it recognizes shared margins. If the text does not fit, it uses the free space below the block, then reduces the font size, and finally shows several pages. Each page stays visible for 3.5 to 18 seconds, depending on the amount of text.

### Shortcuts

The **Shortcuts** tab contains three actions. Each one accepts a keyboard combination, a controller combination or both.

| Action | Default | Effect |
|---|---|---|
| **Start or stop** | `⌃⌥T` | Starts or stops the session. If it cannot start, it brings Ludoglot to the front and says what is missing. |
| **Translate now** | `⌃⌥R` | In **Manual** it translates a new page or hides the same one. In the other modes it reads again right away. |
| **Turn reading off or on** | `⌃⌥H` | Removes the translations and stops OCR, then resumes them. The model stays loaded. |

- Press **Change** or **Record** and then the combination. `Esc` cancels.
- A keyboard combination needs Control, Option or Command, or a function key. A combination already used by macOS or by another action is rejected.
- Connected controllers appear by name in **Connected controllers**. A combination can have up to four buttons. The game receives them too, so choose buttons it does not use.
- During a session, the same actions are in the bar at the bottom and in the Ludoglot icon in the menu bar.

### Reading after each input

With **When to translate** set to **On input** there is no fixed interval.

- The first reading starts by itself. The next ones start after a key, a click, the scroll wheel or a controller button.
- Ludoglot waits 0.35 s, reads, and repeats a few readings until two are the same. This way it also follows text that appears a little at a time.
- If the page has not changed, the translation stays in place.
- If input continues for more than 1.2 s, for example while you walk, the translations disappear and come back when you stop.
- macOS only reports how many times keys and the mouse have been used. Ludoglot does not know which keys you press and does not ask for other permissions.
- Text that changes by itself, without input, is not read. Press `⌃⌥R` or use an automatic mode.

### Manual reading

With **When to translate** set to **Manual**, reading happens only on command.

- Tick the consents, press **Start** and go back to the chosen window. The status becomes `Press ⌃⌥R to translate the window.`, with the combination you chose.
- The first press reads once and translates the blocks in their position.
- A press is never lost. If the model or accurate OCR is still getting ready, the reading starts as soon as it can.
- A press while a page is being translated does not cancel it. If the page has changed, the new one takes its place.
- With a translation on screen, the next press reads again. New text replaces the old. If the page is the same, the translation is hidden.
- If the reading finds no blocks or the request fails, the next press tries again. An error does not close the session.
- Pausing or losing the foreground hides the overlay right away. Ludoglot does not send input to the window.
- If the combination is already used by the system, a warning appears with the chosen combination, for example `⌃⌥R is in use. Choose another combination in Shortcuts.`
- Within the session, the cache compares the text block by block. Unchanged text reuses its translation right away, even if it moves.

### Status over the game

A small translucent symbol at the top right of the game says what Ludoglot is doing. It ignores the mouse and is not part of the capture.

- A turning ring means that the press was received and the page is being read or translated. With the other modes it appears only if the translation takes more than 0.3 seconds.
- A check mark means that the page is complete.
- A short sentence appears when something is missing, for example `Loading the model…`, `Preparing accurate OCR…`, `No text detected. Check the selected area.` or `Same page · Translation hidden`.

Turn it off with **Show status over the game** in **Window**.

### Deep analysis

**Deep analysis** is in **Modes**. It needs a model and works in every reading mode. It is used to recognize the game's screens and show each piece of text in the right way.

- **What it does.** On a new screen, translation starts right away with generic grouping. Meanwhile the model receives the image and the lines that were read. It names the screen and its zones, and indicates which lines form a piece of dialogue, a choice or a label. When it answers, the page is laid out again if it is still visible.
- **When it learns.** With **Manual** and **On input**, each new screen is learned automatically. With interval reading, press **Learn this screen** on the screen you want.
- **What is saved.** The profile keeps up to 24 screens, with name, positions as percentages, spacing, colors and zone type. It contains no text or images. From the next time on, the screen is recognized on the device, without requests, even with **Deep analysis** off.
- **How to stop using the screens.** Turn off **Use learned screens** in **Modes** or in **Screens**. Text is then grouped by its position and size only. The saved screens are kept, but not used or changed, and nothing new is learned. Try this if a game mixes up its pages.
- **Two pages of the same menu.** They are recognized as different screens, for example `Pause menu - Controls` and `Pause menu - Settings`.
- **Where to edit them.** The **Screens** tab shows the profile's screens with a map of the zones. You can change the name, choose **Do not translate this screen**, forget the screen or all of them and, for each zone, choose **One block**, **Separate labels** or **Do not translate** and set the background and text color.
- **What translates.** Translation stays with the model chosen in **Translation**, including a local one.
- **Which model to choose.** An external service or a CLI that reads images. If the model accepts only text, an external service receives just the lines with their positions. Locally you need `Gemma 4 E2B + vision`. You choose the model in **Modes**.
- **If the grouping is not right.** With the session active, press **Learn again**, then repeat the command on the screen to learn. The new screen replaces the recognized one.
- **Consent.** An external service or a CLI needs a separate consent. The image of the chosen area and the text that was read are sent. There may be charges or quota usage.
- **If the model gets it wrong or does not answer.** Translation continues with generic grouping.

The automatic graphic styles of earlier versions are gone. Old `styles.json` files stay in the profiles but are not read.

### Modes tab

**Modes** brings together translation, context, the **Deep analysis** model, timing and installed models.

- **Base style.** Choose the font (**Sans serif**, **Serif**, **Monospace**), size, text color, background and opacity. **Same as the game** follows the size of the original text. A size you choose applies to a screen 800 pixels high and adapts to others. If a long translation does not fit, the font size is reduced anyway. **Automatic** follows the game's background color. With reduced opacity the original text may show through. Start translation to save the style in the profile. Without a profile the change is temporary.
- **Paragraphs and menus with Hy-MT3.** Normally each paragraph and each choice is sent whole. To preserve keys and placeholders, the parts of text around these symbols are translated separately. Up to four requests run in parallel. The text appears as the model writes it. Short menu labels are sent in numbered groups of at most 16.
- **Reasoning effort in the APIs.** With OpenAI `gpt-6-luna` and Claude `claude-haiku-5-5`, choose **None · no reasoning** to turn reasoning off. For Haiku, the minimum effort `low` is also set. **Default** leaves the choice to the service. Use it if the model does not support this parameter.
- **Translation.** In **Service**, choose **On this Mac**, **Google Translate · Cloud API**, **Google Gemini**, **Anthropic Claude**, **OpenAI**, **OpenAI-compatible** (including Ollama), **Codex CLI** or **Claude Code CLI**. The local models are `Hy-MT3 1.8B`, `Qwen3 0.6B`, `Qwen3 1.7B`, `Qwen3 4B` and `Gemma 4 E2B`.
- **Use this model for every task.** It appears when the translator is an external generative service, a CLI or the local `Gemma 4 E2B`. The same model translates, follows the context and, with **Deep analysis** on, learns the layouts.
- **Context analysis.** It changes the words: a model takes notes on characters, places and the current scene, so that names and tone stay the same from one line to the next. It is optional and starts as **Off**. It accepts a local model other than `Hy-MT3 1.8B`, an external service, a CLI or **Combine with translation**. This last choice is not available with Google Translate or `Hy-MT3 1.8B`. Two different local models use more memory.
- **What to keep track of.** With context on, choose which information to keep during the session. **Character names and aliases** follows explicit names and aliases, **Places and setting** follows places, and **Current scene** follows events that help to understand the next lines of dialogue. **Glossary and translation checks** groups suggestions, automatic insertion, terminology, tone and checks on numbers and negations. Glossary rules always take precedence.
- **Screens and Deep analysis.** It changes how text is grouped, where it goes and its colors, never the words. **Use learned screens** recognizes the saved pages. **Deep analysis · Learn new screens** adds new ones. Choose the service and model that learn the layouts. If translation already uses an external generative service, that one is suggested.
- **Small text and OCR vocabulary.** The capture keeps the Retina pixels, and images up to 2.3 megapixels are enlarged before reading. Apple Vision receives the English entries of the current glossary as hints. For a name that is read badly, try saving the original spelling in the glossary and turn on **Accurate OCR for small text**.
- **Frequency and timeouts.** It contains **Accurate OCR for small text** and **Adjust timing**. With **Manual** and **On input** it is called **Request limits**. The limits between requests do not start new readings.
- **Models on this Mac.** The `llama-server` engine is already in the app. For each model you see its status, size, source and the roles that use it, with **Install** or **Verify** and **Remove**. During a download the section is called **Installation on this Mac** and offers **Cancel download**. **Remove** asks for confirmation with `Remove this model?`. For `Gemma 4 E2B + vision` it removes only the vision component. Removal is blocked while a session is active or during a download.

#### How many requests are sent

- **Translation cache on Mac.** When you reopen a menu during the session, Ludoglot reuses the lines already translated and reads the positions again. With a profile, in **Window → Translation cache** you can choose whether to keep 500, 5,000 or 20,000 lines between sessions. The local SQLite database contains the translated text and fingerprints of the lines, without images or API keys. The least recently used entries are removed first. Translations are kept separate by language, model and glossary. With the session stopped, **Clear cache** empties all the profile's languages and keeps the limit. **Session only** (default) deletes the saved translations and turns saving off. The glossary and screens are not changed.
- With **Combine with translation**, or with **Use this model for every task**, translation and narrative analysis travel in the same request. With CLIs and external generative services, two or more new blocks travel together, in reading order, up to 96 blocks and 3,200 characters per request. The request carries the glossary rules it needs and, for a model other than `Hy-MT3 1.8B`, the last paragraphs that have already left the screen. If an answer is not valid, Ludoglot retries only the missing blocks. In this combined mode, the analysis uses the translation timing.
- You can choose the same service or the same CLI in **Translation** and in **Context analysis** as separate choices. In that case, context requests stay separate from translation. They are sent only when the analysis is on and due according to the chosen timing. There is no fixed number of requests per line.
- **Deep analysis** uses a single request for each new screen. Later readings reuse the saved screen without requests. After three errors in a row it stops trying until you press **Learn again**.

#### Google Translate · Cloud API

1. Enable the [Cloud Translation API](https://console.cloud.google.com/apis/library/translate.googleapis.com) in your Google Cloud project. Check billing, quotas and [per-character pricing](https://cloud.google.com/translate/pricing). Create a key restricted to this API.
2. In **Modes → Translation**, choose **Google Translate · Cloud API**. Enter the key in **Cloud Translation API key**. It stays in memory and is sent in the HTTPS header. The profile can remember the service, the fixed model `nmt` and the chosen limit.
3. Choose **Character limit per session**. The default limit is 10,000 characters. You can also choose 1,000, 50,000, 100,000 or **Unlimited**. The session shows the count and reports blocked requests. If the group of texts exceeds what is left, Ludoglot stops it before sending. The counter also includes failed attempts. A new session starts again from zero.
4. Choose the target language and authorize sending text. Try **Manual** on a still page before using automatic reading. To go back offline, choose a local model for any analysis as well.

Google requires [active billing](https://docs.cloud.google.com/translate/docs/setup). For NMT text, [the first 500,000 characters per month](https://cloud.google.com/translate/pricing) are covered by a monthly credit. Above that threshold you pay for what you use. Ludoglot does not know the remaining credit or the traffic of other sessions or applications. The local limit does not guarantee a zero bill.

Ludoglot uses [Cloud Translation Basic v2](https://docs.cloud.google.com/translate/docs/reference/rest/v2/translate). It merges identical fragments in the same request and inserts glossary terms locally. Splitting a sentence around a fixed term can affect the grammar. Entries made up only of fixed terms do not need translation. If the request is rejected, check the key, API, quota and connection.

Google Translate does not receive images or history. For **Context analysis** or **Deep analysis**, choose another model. The context model can suggest terms, but the Google translator does not use the scene summary. An external analysis service may receive additional data according to the consents shown next to **Start**.

#### External services and CLIs

- For services with an API, the key stays only in memory. Clear the field to remove it. **Load models** contacts the service even before **Start**, without sending dialogue. You can always type the ID in **Model ID**. HTTP is allowed only on `localhost` or on private addresses without a token. In all other cases HTTPS is required.
- **Codex CLI** and **Claude Code CLI** use the executable already installed and signed in, in a standard path (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, `/usr/bin`). They have no token field. **Reasoning effort** offers `Default`, `low`, `medium`, `high` and `xhigh`. The CLIs start in an isolated temporary folder, without a shell, tools, subagents or automatic attachments.
- Changing language, tab, options or model list does not clear your current choices. Profiles restore functional choices without saving keys or consents.

#### Presets and timing

With **When to translate** you can switch to **Manual** without losing your custom timing. The three automatic presets are **Fast**, **Balanced** and **Power saver**. A preset does not touch models, glossary or area, but it changes the timing of all roles, including those that are off. If the values do not match a preset, **Custom** appears.

| Preset | OCR | Local translation | External or CLI translation | Context |
|---|---|---|---|---|
| **Fast** | `150 ms / 8 s` | `0 ms / 30 s` | `0 ms / 90 s` | `1500 ms / 60 s` |
| **Balanced** | `350 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `4000 ms / 60 s` |
| **Power saver** | `1000 ms / 8 s` | `1500 ms / 30 s` | `1500 ms / 90 s` | `15000 ms / 60 s` |

**Adjust timing** opens a table with **Task**, **Interval (ms)** from `0` to `300000` and **Timeout (s)** from `1` to `180`. It shows only the active roles. With **Manual** and **On input** the `OCR` row has no interval. Unchanged text is translated only once.

**Accurate OCR for small text** is off at first. Apple Vision uses fast reading. Turn it on if small text is read badly. It gets ready when you turn it on or open a profile that uses it, with the status `Preparing accurate OCR…`. The first time on a Mac it can take many seconds. If reading does not respond, turn it off and reopen Ludoglot.

### Glossary tab

It is available once you have chosen a window and a profile. The header shows the profile and language.

- **My rules** contains the rules you have written or confirmed.
- **Added by the model** contains the terms added by the model during the session. The model adds them only if **Suggest new terms** and **Add suggestions automatically** are on in **What to keep track of**.
- **Suggestions** is a menu at the top with the proposals not yet accepted. Choose one to add it to your rules, then save.

For each row, type the English text and choose **Keep original** or a **Fixed translation**. **Add** (`⇧⌘N`) creates a row. The trash icon deletes it. Changes apply after **Save** (`⌘S`), with the session stopped. Save before starting or before changing game or language.

To make a model entry your own, edit it or press **Pin**, then **Save**. The model cannot replace one of your rules. Terms saved by earlier versions appear in **My rules**.

Each profile and language has up to 100 rules of 160 characters per field. If the glossary file cannot be read, `Cannot read the glossary. You can replace it in Glossary.` appears. The **Replace…** button asks for confirmation with `Replace the unreadable glossary?` and replaces all entries for that profile and language with those on screen. Without your confirmation the file is not touched.

### Session bar

- **Allow reading** shows the active area, `Entire window` or `Selected area`, and the words `Offline game`.
- If translation or context uses an external service or a CLI, `Send text, glossary and context to <services> · Until you quit or change these settings. Charges may apply.` appears.
- With **Deep analysis** on an external service or a CLI, `Send pictures and text of new screens to <service> · Until you quit or change these settings. Charges may apply.` appears. With a local model no sending consent is needed.
- While a session is active, the bar shows the name of the recognized screen, for example `Screen · Dialogue`, and the **Learn this screen** or **Learn again** button.
- Consents last until you quit Ludoglot. This way `⌃⌥T` can stop and start again from the game. They are reset at launch and at every change of window, area, profile, glossary, model, connection or options, without losing the choices you made.
- **Activity** shows or hides the list of what Ludoglot did: sessions, presses received and why they waited, lines read, blocks translated with their times, screens and errors. It keeps the last 200 entries until you quit, never contains game text and is not written to disk. **Copy** puts it on the clipboard.
- **Start** and **Stop** also respond to `⌘↩`. While a session is active there is also **Turn reading off**.
- While a session is active, the bar shows the result of the last reading. It stays visible even when you go back to Ludoglot and reading pauses.

---

### Testing dialogue and menus

1. Choose Hy-MT3, Italian and in-place replacement. Enter a conversation and advance by one line. Check that the prefix `YOU` becomes `TU` and that recurring names stay recognizable. Also try with an entry for the character in your glossary.
2. Go from the pause menu to the settings. If both show `SAVE GAME` and `LOAD GAME`, the translation of `QUICK SAVE` must always be `SALVATAGGIO RAPIDO`. Isolated entries outside these menus are left to the model.
3. Try a paragraph that exceeds the available space. Pages last from 3.5 to 18 seconds, calculated at about 17 characters per second. Check again after a change of screen.

Names recognized automatically stay in memory for the session. Translations can be saved in the cache if it is on. A name recognized later does not change translations already stored. Hy-MT3 receives names as hints and translates one sentence at a time, so it can get gender and register wrong. Google uses the explicit glossary without these automatic hints.

## 4. Console in a preview window

Ludoglot does not open an HDMI input and does not ask for camera permission. It reads the video that another program shows in a window.

1. Connect the console to a capture card.
2. Open the preview in OBS or in the card's viewer.
3. In **Game or video preview**, choose the preview window.
4. Choose **Custom** and draw the rectangle over the video only. Borders and player controls stay outside.
5. Press **Start** and bring the preview back to the front.

The translation appears on the Mac, over the preview window, and not on the TV. Cropping has been tested with a synthetic video window with margins. A physical HDMI card and OBS have not been tested.

---

## 5. Troubleshooting

### No translation after Start

1. Check that the window title is **Ludoglot** followed by the version you installed.
2. Check that **Ludoglot** is enabled in **Screen & System Audio Recording**, then reopen the app.
3. Bring the chosen window to the front and wait the five seconds, if that option is on.
4. Read the status and the result of the last reading in the bar at the bottom.

| Message | Meaning and action |
|---|---|
| `Starting…` / `Loading the model…` | The engine is starting. Wait. |
| `Waiting before reading the window…` | The **Wait 5 seconds** delay is running. |
| `Paused. Bring the selected window to the front.` | The chosen window is not in front of the others. |
| `Press ⌃⌥R to translate the window.` | Manual reading is waiting for the command. |
| `Reading after each key, click or controller button.` | **On input** is waiting for the next input. |
| `Reading is off. Press ⌃⌥H to turn it on.` | You turned off reading and translations. The session is still open. |
| `Recognizing text…` | Apple Vision is reading. The first reading can be slow. |
| `No text detected. Check the selected area.` | OCR found no lines. Check the area or go back to **Entire window**. |
| `3 lines detected · No translatable text.` | Only discarded lines were read, for example numbers and counters. The number changes with the reading. |
| `Waiting for stable text.` | The text is changing. Translation starts when it stops. |
| `Translating…` | The request to the model is in progress. |
| `Translated blocks · 2 of 3` | Blocks shown out of the total translatable blocks. |
| `Waiting to retry.` | A temporary error. Ludoglot is retrying. |
| `Translation failed. Check the service and model.` | The model or service returned an error. |
| `Window closed or hidden.` | The window is no longer available and the session has stopped. |

### Other messages

| Message or symptom | Likely cause and action |
|---|---|
| `Another copy is open` | `TranslateGame.app` or another `Ludoglot.app` is open. Close it and press **Retry**. |
| `Could not read the window. Check Screen Recording permission.` | Permission not enabled for **Ludoglot**, a protected window or a CoreGraphics limit. Grant the permission and reopen the app. |
| `Window unavailable. Refresh the list.` | The window was closed or has changed. Press **Refresh list**. |
| `Slow OCR. Increase the timeout.` | Apple Vision exceeded the maximum time. Increase **Timeout (s)** for `OCR` in **Adjust timing** or reduce the area with **Custom**. |
| `Accurate OCR is not ready yet.` | The first time on a Mac it can take many seconds. If it goes on, turn off **Accurate OCR for small text** and reopen the app. |
| `Bring the game to the front, then press ⌃⌥R again.` | The chosen window was not in front, so the press was not used. |
| `Accurate OCR timed out.` or `Turn off accurate OCR and reopen Ludoglot.` | Accurate reading did not respond. Turn off **Accurate OCR for small text** and reopen the app. |
| `Too much text. Select a smaller area.` | Too much text in the area. Reduce the area with **Custom**. |
| `Select Allow reading to start.` or `Allow the text to be sent to start.` | A consent is missing next to **Start**. |
| `Choose the Deep analysis model in Modes.` | **Deep analysis** is on without a model. Choose one there or turn the option off. |
| `Screen analysis failed. Check its model.` | The model did not return a usable layout. Translation continues with generic grouping. |
| `Finish setup in Modes.` / `Install in Modes · <model>` | A choice or a model is missing. Complete **Modes**. |
| `Hy-MT3 only translates. Choose another model for context.` | `Hy-MT3 1.8B` cannot do context analysis. |
| `Program codex was not found. Install it and sign in` | The executable is missing from the standard paths. This also applies to `claude`. |
| `Unsupported CLI version. Update the program.` | The CLI does not accept the required isolation options. Update it. |
| `Sign in to the CLI from the terminal and try again.` | The CLI session is not signed in or has expired. |
| `Check the model and your account permissions.` / `Usage limit reached. Try again later.` | The model is not available for the account, or the limit has been reached. |
| `Request timed out. Increase the timeout.` / `Unreadable assistant response` | The CLI response is slow or unreadable. Increase the maximum time in **Adjust timing** or lower **Reasoning effort**. |
| `Engine unavailable. Reopen Ludoglot.` | The internal Python bridge has closed. Quit and reopen the app. |

---

## 6. macOS paths and removal

Ludoglot keeps the paths and bundle ID of the previous version.

- **App.** `out/Ludoglot.app` if you built it, or wherever you moved it.
- **Local models.** `~/Library/Application Support/TranslateGame/models/`
- **Profiles.** `~/Library/Application Support/TranslateGame/profiles/<profile-sha256>/` with `1-<language>.json` for the glossary, `options.json` for preferences and `layout.json` for screens. The `origins` subfolder records which terms were added by the model.
- **Profile names.** `UserDefaults` of the bundle `it.translategame.desktop`, key `namedProfiles`.

Profiles do not save API keys, tokens, addresses or consents. `layout.json` contains only generic names, positions, colors and zone types, without images and without game text. To remove the app and its data, quit Ludoglot and move `Ludoglot.app` and the folder `~/Library/Application Support/TranslateGame/` to the Trash.

---

## 7. What has been verified

For very small text, try **Accurate OCR for small text**. On a synthetic 1280 × 800 image with Helvetica at 14 points, fast mode confused “rn” with “m” in “Return” several times. Accurate mode read all 20 repetitions of the sentence correctly. Results depend on the font and background.

With 0.7.0 I ran `macos/test.sh` through to `STOP OK`, and used the app's code on two open games in Italian with **Accurate OCR for small text**.

- ***Disco Elysium*, dialogue with four choices.** A press during the start waited for the model, and a second one canceled nothing. All 7 blocks were shown in place in 2.0 s with Hy-MT3 and in 4.8 s with Codex CLI (`gpt-6-luna`, effort `low`). With **Use learned screens** off, speeches and choices were still divided correctly.
- ***Writ of Flight*, Expansion.** 17 blocks in 3.1 s with Hy-MT3, in **Manual** and in **Balanced**.
- **Names of screens.** Three *Disco Elysium* captures, learned again with Codex CLI, became `Pause menu - Settings`, `Pause menu - Controls` and `Dialogue`. Six captures out of six were then recognized.

Earlier versions.

- **0.6.0.** *Writ of Flight*, Expansion screen, with Hy-MT3 and accurate reading. All 17 blocks were read and shown in place, the first ones in about 1.5 s. The abbreviation `0 AM`, a unit of the game, became `0 ORE`: a glossary entry fixes cases like this. Processor use of the app on the still screen, as a share of one core: about 7% with **Balanced**, 2% with **On input** and 1% when paused. Version 0.5.0 used about 37%, 17% and 14%. Each value is one measurement of six seconds.
- **0.5.0.** The readings of 16 screens, 15 of *Disco Elysium* and one of *Writ of Flight*, repeated with the same OCR data. The 377 selected blocks were shown with no overlaps between backgrounds. In five consecutive dialogue screens, the player prefix became `TU` in all 14 occurrences.
- **0.4.0.** *Disco Elysium* in a full-size window, with `Hy-MT3 1.8B` and accurate reading. Dialogue, pause menu and options were learned from scratch with Codex CLI (`gpt-6-luna`, effort `low`) in 5–10 s each. Fourteen captures were then recognized with the saved screens in about 1 ms. **On input**, turning off and resuming, and the **Fast** preset on a custom area were used in the game.
- **0.3.0.** One real **Deep analysis** request to Claude Code (Sonnet).
- **0.2.0.** The direct Anthropic and OpenAI APIs.

Reading errors, names translated literally and wrong meanings of a single word are still possible.

These tests do not cover the following.

- A physical controller. Button recording is covered only by simulated tests.
- A session with translation handled by an external API, from start to stop.
- Other games and other *Disco Elysium* screens.
- A physical HDMI card and OBS.
- Google Translate, Google Gemini and remote compatible servers, covered only by automated tests with simulated data.
- `Qwen3 1.7B` and `Qwen3 4B`, for which only metadata, license, size and SHA-256 were verified.

---

## 8. Quick local test checklist

- [ ] Installed version in the title and no other copy open. With a second copy, **Another copy is open** appears.
- [ ] **Screen Recording** permission on for **Ludoglot**. Earlier models and profiles visible.
- [ ] If you build it, successful build with the `b13604` archive verified and `bash macos/test.sh` ending with `STOP OK`.
- [ ] Offline test with `Hy-MT3 1.8B` on a still sentence. **Entire window**, several pieces of text translated in place, pause when the window changes, resume, **Stop** and `⌃⌥T`.
- [ ] **Custom**. Dragging, `Enter`, `Esc`, **Edit area…**, return to **Entire window** and ticking **Allow reading** again.
- [ ] Result of the last reading. Empty screen, counters only, still text, return to Ludoglot with reading paused.
- [ ] **Shortcuts**. Changing a keyboard combination and, with a controller connected, its name and the recorded buttons.
- [ ] **On input**. Translation after a click, no flicker on a still screen, translations hidden while you walk.
- [ ] **Turn reading off** with the button and `⌃⌥H` in **Manual**, **On input** and **Balanced**.
- [ ] **Screens**. Changed name, excluded zone and fixed color visible in the next session. With **Use learned screens** off, no screen name in the bar.
- [ ] **Manual** with `⌃⌥R`. One reading on the first press, new text translated with a single press, same page hidden, no reading without a command. A press right after `⌃⌥T` is served when the model is ready.
- [ ] **Status over the game**. Ring, check mark and reason for a missed press. Nothing with the option off.
- [ ] **Activity**. Shown, hidden and copied, with no game text.
- [ ] **Modes**. **Use this model for every task**, narrative options appearing with context on or with the single model, change of language and tab without losing your choices.
- [ ] **When to translate**. **Fast**, **Balanced** and **Power saver** do not change models, glossary or area.
- [ ] Consents. **Start** stays blocked without consent for text or images, using only dummy keys. Consents are reset when the area or service changes, and are kept after **Stop**.
- [ ] **Glossary**. Rule in **My rules**, entry in **Added by the model** made your own with **Pin** and **Save**, values still there after closing and reopening.
- [ ] **Deep analysis**. First press on a dialogue, status `Learning this screen…`, page laid out again, second similar screen recognized without requests, **Learn again**.
- [ ] **Base style**. Font, size, colors and opacity still there on reopening.
- [ ] Video preview in a window with **Custom** on the video only, if you have a capture card.
