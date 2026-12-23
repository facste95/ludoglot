# Features, limits and privacy

Full reference for what Ludoglot 0.5.0 does on Mac and Steam Deck. To get started, read the [README](../README.md). For individual commands, see the [Mac guide](MACOS.md) and the [Steam Deck guide](STEAM-DECK.md).

## Features

- **Offline games and, on Mac, any window.** The session starts only after explicit confirmation. Ludoglot does not read the game's memory or files and sends it no input.
- **Only two kinds of area.** On Mac, choose **Entire window** or **Custom**. On Deck, choose **Entire screen** or **Custom**. On Mac, **Custom** opens the image of the chosen window and you drag the rectangle with the mouse. `Enter` or **Confirm** applies the area, `Esc` or **Cancel** discards it, **Edit area…** draws it again. On Deck, **Custom** shows an outline over the game and four percentage sliders (**Left**, **Top**, **Width**, **Height**), with **Confirm area** and **Cancel**. Choosing the area starts no reading and sends nothing. OCR and images for the models stay within the confirmed area.
- **In-place translation of several blocks.** OCR reads text and coordinates with Apple Vision on Mac and Tesseract `5.5.6` on Deck. The lines of one speech become one block, up to 96 blocks per reading. Each translation starts at the position of the original, also with **Custom**. Isolated numbers and counters such as `FPS`, `CPU`, `GPU`, `°C` and `ms` are discarded. A changing number does not hold up still text nearby. If the translation is longer, it first uses the free space below the block, then reduces the font size, and finally continues on further pages.
- **Result of the last reading.** During the session, one line says what happened in the last reading. It distinguishes no text, discarded lines, text still changing, translation in progress, blocks shown, waiting for a retry, and error. It shows only counts and fixed messages, never the text that was read. It stays visible when you go back to the panel and reading pauses.
- **Automatic updates without rereading its own translations.** On Mac, the overlay is excluded from capture and only the chosen window is read. On Deck, the cycle shows translations for about 3.6 s, then removes them and reads again. On both platforms, reading pauses when the window or game loses focus or a Steam menu opens. It stops when the game changes, the window closes or the device sleeps.
- **Four ways to read.** **Reading preset** offers **Manual**, **On input** and the interval presets **Fast**, **Balanced** (default) and **Power saver**.
  - **Manual** reads once per command. The first press translates. The next one translates new text or, if the page is the same, hides the translation.
  - **On input** reads after every key, click, wheel movement or controller button, and reads again until the page is still. It only counts presses and does not record which keys you use.
- **Temporary off switch.** **Turn reading off** on Mac and **Hide translation** on Deck remove the translations and stop OCR in every mode. The session and the model stay ready.
- **Shortcuts.** On Mac, the **Shortcuts** tab records keyboard and controller combinations for starting, translating and turning off. The defaults are `⌃⌥T`, `⌃⌥R` and `⌃⌥H`. On Deck, **Record shortcut** records one to four buttons. The defaults are **L4 + R4** and **L5 + R5**. The commands are passive and send no input to the game, but the game receives the same buttons.
- **Deep analysis.** A connected model, local or external, learns each new screen once. It names the screen and identifies its areas, the lines to join and those to ignore. The program measures positions and colors. With **Manual** and **On input**, learning is automatic. With interval reading, it starts from **Learn this screen**. Screens are saved in the profile without text or images. You can rename, exclude or forget them.
- **Modes.** A single section brings together translation, context analysis, frequency and timeouts. The preset is chosen in **Window** on Mac and in **Screen** on Deck. Narrative options appear when context analysis or the single model is on. Manual reading has no automatic OCR interval.
- **One model or separate models.** You can use translation only, a single compatible model for everything, or separate choices. The single model is turned on with **Use this model for every task** on Mac and **One model for everything** on Deck. It is available with external generative services, with the CLIs and with local `Gemma 4 E2B`.
- **How many requests are sent.** With **Combine with translation**, or with the single model, translation and narrative analysis travel in the same request. With CLIs and external generative services, two or more new blocks travel together, up to 96 blocks and 3,200 characters. If an answer is invalid, Ludoglot retries only the missing blocks. If you choose the same service twice in separate roles, context requests stay separate from translation. **Deep analysis** makes a single request for each new screen. An external service or CLI needs separate consent and may involve costs or use up quota. With a local model, only **Allow reading** on Mac and **Confirm offline play** on Deck are required.
- **Local catalog.** The engine is `llama.cpp` `b13604`. GGUF weights are downloaded from Hugging Face only on request, and their size and SHA-256 are verified.
  - `Hy-MT3 1.8B` (~1.35 GB, default, translation only)
  - `Qwen3 0.6B` (~639 MB)
  - `Qwen3 1.7B` (~1.83 GB, metadata verified)
  - `Qwen3 4B` (~2.50 GB, metadata verified)
  - `Gemma 4 E2B` (~3.35 GB, experimental) and the optional `Gemma 4 E2B + vision` projector (+~987 MB for local **Deep analysis**)
  - On Deck, English OCR alone (~17.4 MB) is also available when no role is local.

  Removing a model asks for confirmation. Removal is blocked during a download or an active session, and refuses paths outside the catalog and symbolic links.
- **Reading presets.** **Fast**, **Balanced** and **Power saver** change intervals and timeouts without touching models, glossary or area. A preset changes the timing of every role, including those turned off. Individual values can still be edited.
- **OCR on Mac.** Apple Vision starts in fast mode. **Accurate OCR for small text** is optional and the first reading may take longer. If reading stops responding, turn it off and reopen Ludoglot. Accurate recognition is prepared as soon as the session starts.
- **Glossary with three lists.** **My rules** contains the rules you wrote or confirmed. **Added by the model** contains terms added by the model when **Add suggestions automatically** is on. **Suggestions** contains proposals not yet accepted. The model cannot replace one of your rules. To make a model entry yours, use **Pin** and then **Save** on Mac, or **Save as my rule** on Deck. Terms saved by earlier versions stay among your rules. Each profile and language holds up to 100 rules of 160 characters per field.
- **Base style.** Choose font (**Sans serif**, **Serif**, **Monospace**), size, text color, background and opacity. **Same as the game** follows the size of the original text. A chosen size applies to a screen 800 pixels high and scales to others. If a long translation does not fit, the font still shrinks. **Automatic** follows the game's background color. With reduced opacity, the original text may show through. Start translation to save the style in the profile. Without a profile, the change is temporary.
- **Paragraphs and menus with Hy-MT3.** Normally each paragraph and each choice travels whole. To preserve keys and placeholders, the text around these symbols is translated separately. On Mac, up to four requests run in parallel. Text appears while the model writes it. Short menu labels travel in numbered groups of at most 16.
- **Reasoning effort in the APIs.** With OpenAI `gpt-6-luna` and Claude `claude-haiku-5-5`, choose `none` to turn reasoning off. For Haiku, the minimum effort `low` is also set. **Default** leaves the choice to the service. Use **Default** if the model does not support this parameter.
- **Translation cache on Mac.** When you reopen a menu during the session, Ludoglot reuses the lines already translated and reads their positions again. With a profile, **Window → Translation cache** lets you keep 500, 5,000 or 20,000 lines between sessions. The local SQLite database contains the translated text and fingerprints of the lines, with no images or API keys. The least recently used entries are removed first. Language, model and glossary keep translations apart. With the session stopped, **Clear cache** empties every language of the profile and keeps the limit. **Session only** (default) deletes saved translations and turns saving off. Glossary and screens are unchanged.
- **Profiles.** The profile is automatic for recognized games, chosen by name on Mac, or a saved Steam profile on Deck. With **No profile**, glossary and screens stay in memory and are not written to disk. Profiles do not store API keys, addresses or consent.
- **Local CLIs (`codex`, `claude`).** They run only from standard paths, in an isolated temporary folder, with no shell, tools, subagents or automatic attachments. **Stop** ends the whole process group.
- **Languages.** The source language is English. There are ten target languages (`it`, `es`, `fr`, `de`, `pt`, `nl`, `pl`, `tr`, `ja`, `ko`). The internal instructions to the models are also in English.

## Privacy, consent and external services

- **Local mode by default.** Once the local files are installed, translation works offline. By default, dialogue and screenshots are not saved to disk or in logs.
- **Separate consent for each session.** Next to **Start** you see the active area and the services that will receive data. Sending text, glossary and context, and sending images, have two distinct consents. Text consent is needed only if translation or context uses an external service or a CLI. Image consent is needed only if **Deep analysis** uses an external service or a CLI. A local model needs no consent for sending data out and has no external costs. **Allow reading** on Mac and **Confirm offline play** on Deck are still required locally. Consent lasts for one session and is reset when you change area, service, model, connection or profile, without losing your choices. APIs and CLIs may have costs and follow the provider's terms.
- **Keys in memory only.** API keys and tokens stay in memory until the app closes, the plugin is unloaded or the field is cleared. They do not end up on disk, in profiles or in URLs. There is no guarantee that Decky or Steam do not write local logs. Use only dummy keys in your first tests.
- **`Load models`.** It contacts the chosen service even before **Start**, without sending dialogue. The list may be incomplete, and you can always type the model ID by hand.
- **Network and HTTPS.** Cloud services use fixed HTTPS endpoints. For OpenAI-compatible servers (`/v1`), HTTP is allowed only on `localhost` or private local network addresses, and without a token. In that case the text travels unencrypted on the local network. Outside the local network, or with a token, HTTPS is required.
- **External CLIs.** They use the local installation you have already signed in to, with no token field. For images, Codex receives a temporary PNG in a private folder, removed at the end of the call. Claude Code receives the PNG in memory. There is no guarantee about subscription coverage or the absence of logs at the providers.

## Test status and known limits

- **Online games and *Path of Exile 2*.** Continuous reading of online games is out of scope. *Path of Exile 2* is blocked through Steam AppID `2694490` and, on macOS, through filters on `PathOfExile`, `PoE2` and untitled `Wine` windows.
- **macOS Apple Silicon.** Version 0.4.0 was tested on *Disco Elysium* in English with `Hy-MT3 1.8B`, and Codex CLI for **Deep analysis**. The tests covered dialogue, pause menu and options, **On input**, interval reading, turning off and resuming. The full feature test with synthetic windows finished without errors. No physical controller was connected, so recording its buttons is covered only by simulated tests. The checks on later versions are in the [Mac guide](MACOS.md).
- **External services.** **Deep analysis** was tested with real requests to Codex CLI (`gpt-6-luna`, effort `low`), with answers in 5–10 s, and with 0.3.0 on Claude Code (Sonnet). The direct Anthropic and OpenAI APIs were tested only with 0.2.0. Google Translate, Google Gemini and remote compatible servers are covered only by automated tests with simulated data.
- **Physical Steam Deck.** Not yet tested on real hardware. Interface and engine are covered by tests with a simulated Steam. Still to be checked on the device: offline game, button codes, `/dev/input` permissions, area outline, overlay with menus closed, flicker, latency, RAM and power use.
- **Console through a capture card.** Cropping the video was tested only with a synthetic window. Neither a physical HDMI card nor OBS was tested.
- **Additional local models.** For `Qwen3 1.7B` and `Qwen3 4B`, only the official Hugging Face metadata, license (`Apache-2.0`), sizes and SHA-256 were verified. The weights are not included in the repository. Local models other than `Hy-MT3 1.8B` have not been tested on games.
- **Desktop Windows and Linux.** Desktop apps for Windows and Linux are not available yet.

## Console in a preview window

Ludoglot does not open an HDMI input and does not use the camera. It reads the video that another program already shows in a window.

1. Connect the console to a capture card.
2. Open the preview in OBS or the card's viewer and bring it to the front.
3. Choose that window as the source. On Mac, it is in **Game or video preview**.
4. With **Custom**, crop to the video alone and leave out the player's borders and controls.

The translation appears only on the device running Ludoglot, not on the TV. On Deck, the preview program must run in Gaming Mode and be recognized by Steam and Gamescope as the active app. This path has not been tested with a physical card.

## Moving from TranslateGame to Ludoglot

The project used to be called **TranslateGame**.

- **macOS.** `Ludoglot.app` still uses the data folder `~/Library/Application Support/TranslateGame/` and the bundle ID `it.translategame.desktop`. Downloaded models, profiles, glossaries and profile names remain available without moving files. Ludoglot does not run alongside another copy. If it finds `TranslateGame.app` or another `Ludoglot.app` open, it shows **Another copy is open** and waits. Close the other copy and press **Retry**. Ludoglot does not close other apps, and at startup it does not move or delete files.
- **Steam Deck.** Decky assigns data folders based on the plugin name, usually `~/homebrew/settings/Ludoglot/` and `~/homebrew/data/Ludoglot/`. Ludoglot does not read the old `TranslateGame` folders. Before uninstalling the old plugin, stop the session and copy its folders by hand in Desktop Mode. Do not keep both plugins active together. The steps are in the [Steam Deck guide](STEAM-DECK.md).
