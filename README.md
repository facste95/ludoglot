<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo-light.svg" alt="Ludoglot" width="420">
  </picture>
</p>

# Ludoglot: offline game screen translator for Steam Deck, Mac and Windows

Play games that are not in your language. Ludoglot is a free, open source game translator that reads on-screen text with OCR and writes the translation in its place, offline. Use it as a Decky Loader plugin on Steam Deck, or as a desktop app on Mac and Windows (in testing). It translates English, Japanese and thirteen other languages, and needs no connection.

[**Download**](../../releases/latest) · [Steam Deck](#steam-deck-decky-loader-plugin) · [Mac](#macos-apple-silicon) · [Windows](#windows-in-testing) · [FAQ](#frequently-asked-questions)

[![License: MIT](https://img.shields.io/badge/license-MIT-2f7d6b)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/facste95/ludoglot?label=release&color=2f7d6b)](../../releases/latest)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/readme/dialogue-after.webp">
  <img src="assets/readme/dialogue.webp" width="100%" alt="A harbor at dusk with a lighthouse on a cliff. The three quest lines at the top left and the dialogue box at the bottom change from English to Italian, each in its own place.">
</picture>

*An invented scene, read and translated by Ludoglot itself with Hy-MT3 1.8B, on a computer and not on a Deck.*

| Platform | Status | File | Notes |
|---|---|---|---|
| **Steam Deck** | Works, tried on real games | `Ludoglot-<version>-Steam-Deck-Decky-Loader.zip` | [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin, installed from the ZIP |
| **Mac (Apple Silicon)** | Works, tried on real games | `Ludoglot-<version>-Mac-Apple-Silicon.zip` | macOS 14 or later, native app |
| **Windows (x64)** | In testing | `Ludoglot-<version>-Windows-x64-Testing.zip` | Windows 10 version 2004 or later. First version, never run on a real PC yet: reads on demand, with one local model |

## What it does

- **Keeps you in the game.** Dialogue, choices, menus and table cells are translated where they are. Numbers and icons stay in view.
- **Works offline.** Text recognition (OCR) and translation run on your device. After the first download you need no connection, API key or subscription.
- **Reads when you want.** On Steam Deck and Mac, translate with a shortcut, after each input, or automatically when text changes. On Windows, translate on demand with `Ctrl+Alt+R`.
- **Keeps names right.** Each game and language pair has its own glossary for names, places and fixed terms. You edit it on Steam Deck and Mac.
- **Easy to read.** On Steam Deck and Mac, text scales up to 200% of the game's size, with Atkinson Hyperlegible included offline.
- **Optional online services.** On Steam Deck and Mac you can switch to an online service or CLI. The local model is the default, and Ludoglot asks before it sends any text.

Choose both the game's language and yours from fifteen: English, Italian, Spanish, French, German, Portuguese, Dutch, Polish, Turkish, Russian, Ukrainian, Japanese, Korean, and Simplified and Traditional Chinese. On Mac, source languages depend on your macOS version; on Windows, Ukrainian is target-only. The interface is in English. See [every feature](docs/FEATURES.md) and [what changed](CHANGELOG.md).

## On real games

Real screens, only cropped. Six of the eight were made on a Steam Deck with `Hy-MT3 1.8B` and no connection. In the Spanish one, OpenAI also checked the dialogue. The last one was made on a Mac with Codex CLI.

| In the game | With Ludoglot |
|:---:|:---:|
| <img src="assets/readme/ebb-fr-before.webp" alt="A dialogue of Esoteric Ebb in English, with two ability checks and their results in color."> | <img src="assets/readme/ebb-fr-after.webp" alt="The same dialogue in French. Each line is in its place, in the colors of the game."><br>*Esoteric Ebb · English → French* |
| <img src="assets/readme/options-de-before.webp" alt="The graphics options of The Thaumaturge in English, with tabs, settings, their values and a description."> | <img src="assets/readme/options-de-after.webp" alt="The same page in German. Settings, values and description are in their places. Two dim tabs, Gameplay and Accessibility, are still in English."><br>*The Thaumaturge · English → German* |
| <img src="assets/readme/thaumaturge-es-before.webp" alt="A dialogue of The Thaumaturge in English. A bearded postmaster asks a question, with two replies to choose from."> | <img src="assets/readme/thaumaturge-es-after.webp" alt="The same dialogue in Spanish. Name, question and the two numbered replies stay apart."><br>*The Thaumaturge · English → Spanish* |
| <img src="assets/readme/thaumaturge-ru-before.webp" alt="The same scene of The Thaumaturge with the game in Russian."> | <img src="assets/readme/thaumaturge-ru-after.webp" alt="The Russian dialogue translated into English, with the two numbered replies in their places."><br>*The Thaumaturge · Russian → English* |
| <img src="assets/readme/parades-pt-before.webp" alt="A character page of Zero Parades in English, with drawn masks, a short description and three traits beside colored numbers."> | <img src="assets/readme/parades-pt-after.webp" alt="The same page in Portuguese. The numbers beside the traits are still in view, and the large title CHARISMATIC is still in English."><br>*Zero Parades · English → Portuguese* |
| <img src="assets/readme/ebb-before.webp" alt="A dialogue of Esoteric Ebb in English, with colored skill names, a reply and the word Continue."> | <img src="assets/readme/ebb-after.webp" alt="The same dialogue in Italian. Results, reply and Continue are translated in place, in the colors of the game. The skill names CHARISMA and WISDOM are still in English."><br>*Esoteric Ebb · English → Italian* |
| <img src="assets/readme/spell-before.webp" alt="The description of a spell in Esoteric Ebb in English, with a title, five short lines and a paragraph."> | <img src="assets/readme/spell-after.webp" alt="The same description in Italian. Title, short lines and paragraph are where they were."><br>*Esoteric Ebb · English → Italian* |
| <img src="assets/readme/disco-it-before.webp" alt="The main menu of Disco Elysium on Mac in English, with six entries aligned to the right."> | <img src="assets/readme/disco-it-after.webp" alt="The same menu in Italian. The six entries are still aligned to the right."><br>*Disco Elysium on Mac · English → Italian* |

A few words can stay in the language of the game, such as a dim tab, a drawn heading or a large title: see the [limits](#limits).

*These games belong to their respective owners, who are not affiliated with Ludoglot.*

## Menus and tables

| Before | After |
|:---:|:---:|
| <img src="assets/readme/shop-before.webp" alt="A shop board in English, with a table of goods, how many you own and their prices."> | <img src="assets/readme/shop-after.webp" alt="The same shop board in Italian. Names and headings are translated in their cells, and the numbers of the table are still in view."> |

An invented shop, translated by Ludoglot. Cells stay cells. Each name is translated in its own place, and the numbers in the table stay visible.

## Choose how it translates

### On your device

Downloaded once and run offline via `llama.cpp`. On Steam Deck, the first download adds about 47 MB for the engine and English OCR (other game languages add 1 to 14 MB). Windows uses `Hy-MT3 1.8B` only.

| Model | Download | Good for |
|---|---:|---|
| **Hy-MT3 1.8B** (recommended) | 1.35 GB | Made only to translate. Start with this one. |
| **Qwen3 0.6B** | 640 MB | Smallest download. Can also follow the story. |
| **Qwen3 1.7B** | 1.83 GB | Larger Qwen3. Can also follow the story. |
| **Qwen3 4B** | 2.50 GB | Largest Qwen3. Needs more memory. |
| **Gemma 4 E2B** (experimental) | 3.35 GB | Translates and follows the story in one request. |

To *follow the story*, an optional **Context** role keeps short notes on characters and events during the session. Of these models, only `Hy-MT3 1.8B` has been tried on real games so far.

### Online, if you prefer (Steam Deck and Mac)

| Service | What you need | Where the text goes |
|---|---|---|
| **Google Translate (free, unofficial)** | Nothing | Google |
| **Google Translate · Cloud API** | Your key | Google |
| **Google Gemini**, **Anthropic Claude**, **OpenAI** | Your key | Google, Anthropic or OpenAI |
| **OpenAI-compatible** (such as Ollama) | Server address, and key if needed | That server |
| **Codex CLI** / **Claude Code CLI** | Installed CLI, signed in | OpenAI / Anthropic |

The free Google option is unofficial and may refuse requests or stop working at any time. If it refuses, Ludoglot tells you, pauses and tries again later. The other services may charge you or use up your quota.

### Which one should you choose?

| You want | Choose | Measured time for a page |
|---|---|---|
| No connection and no costs | **Hy-MT3 1.8B** alone | Deck: 4–12 s. Mac: 1–3 s |
| Dialogue that follows the story | **Hy-MT3 1.8B** with an online model in **Context** | Deck: 3–8 s. Mac: 3–9 s |
| The fastest full pages on a Deck, or a better style | An online model for everything | Deck with OpenAI `gpt-6-luna`: 3–5 s. Mac with Codex CLI: 3–6 s |

These are single measurements on different pages, with 4 to 24 texts, so compare them with care: the slowest one is a full page of options. With **Context**, the online model checks the dialogue after the translation, and in **Manual** the page shows when that check is over, or after 15 seconds. In **Automatic** a short subtitle was translated 2–3 s after it changed.

## A look at the settings

| | |
|:---:|:---:|
| <img src="assets/readme/deck-panel.webp" alt="The Ludoglot panel on Steam Deck, open at the right over Zero Parades. Manual, On input and Automatic are three colored buttons, with the two languages, Confirm offline play, Start and Settings below."> | <img src="assets/readme/deck-models.webp" alt="The Model section of the settings page on Steam Deck, listing Hy-MT3 1.8B and Qwen3 models with labels such as Offline, Recommended, Installed and download size."> |
| <img src="assets/readme/deck-reading.webp" alt="The Reading section of the settings page on Steam Deck, with Manual, On input and Automatic cards and Pace below."> | <img src="assets/readme/deck-look.webp" alt="The Look section of the settings page on Steam Deck, with font, text size, colors and background opacity beside a preview of an invented game."> |

<p><img src="assets/readme/mac.webp" width="100%" alt="The Ludoglot window on Mac, with the tabs Window, Modes, Accounts, Shortcuts and Glossary at the left and the session bar at the bottom."></p>

*The panel and settings page on a Steam Deck, and the Mac app.*

## Installation

Download your package from the [latest release](../../releases/latest) or [build from source](#development). To check a file, compare its SHA-256 with the line in `SHA256SUMS`: run `shasum -a 256 <file>` on Mac or Linux, or `Get-FileHash <file> -Algorithm SHA256` in PowerShell on Windows.

### Steam Deck (Decky Loader plugin)

Ludoglot is not in the Decky store; install it from the ZIP. **Save your game before the first try**: on some SteamOS versions, screen capture can crash Gamescope and close the game ([#2641](https://github.com/ValveSoftware/gamescope/issues/2641)).

1. Copy the ZIP to the Deck. In Gaming Mode, open Decky, enable developer mode and choose **Install Plugin from ZIP**.
2. Start an offline game and open **Ludoglot** from Quick Access (`...`).
3. Press **Download Hy-MT3 1.8B** and wait. (After an update from an earlier version, go back in Decky, open Ludoglot again and press **Update the engine** once.)
4. Pick **Translate from** and **Translate to**, then turn on **Confirm offline play** (remembered per game).
5. Press **Start** and close the menu. Reading begins after about five seconds. The main button always shows the next step; more in the [Steam Deck guide](docs/STEAM-DECK.md).

### macOS (Apple Silicon)

1. Extract the ZIP, move **Ludoglot.app** to Applications and open it. The app is not notarized by Apple; if blocked, choose **Open Anyway** in **System Settings → Privacy & Security**.
2. Press **Request permission**, allow Screen Recording for Ludoglot and reopen it. It reads only the chosen window.
3. In **Modes → Models on this Mac**, press **Install** next to **Hy-MT3 1.8B**.
4. In **Window**, pick the game window, **Translate from** and **Translate to**.
5. Tick **Allow reading**, press **Start** and bring the game back to the front. More in the [Mac guide](docs/MACOS.md).

### Windows (in testing)

**This version is for people who want to help test it.** It builds and passes its automated tests, and its core and engine translated a line with Wine, but nobody has run it on a real Windows PC yet. It reads only when you press `Ctrl+Alt+R`, with `Hy-MT3 1.8B` on your computer. Online services, automatic modes, a custom area, font and size, the glossary editor and controller shortcuts are not there yet.

You need:

- Windows 10 version 2004 or later, 64-bit (x64).
- The [Microsoft Visual C++ Redistributable (x64)](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist).
- A game in windowed or borderless mode. Exclusive full screen hides the translations.

1. Extract the whole `Ludoglot-<version>-Windows-x64-Testing.zip` archive and open `Ludoglot.exe`. The app is not signed, so SmartScreen can block it: check the file with `SHA256SUMS` before you allow it.
2. Under **Model on this computer**, press **Install** to download **Hy-MT3 1.8B** (~1.35 GB).
3. Start an offline game in windowed or borderless mode, select it in **Game window** (**Refresh list** if needed), pick **Translate from** and **Translate to**, and tick **Allow Ludoglot to read this window. The game is offline.** If Windows lacks OCR for the game's language, add that language in **Settings → Time & language → Language & region** (no need to change Windows' display language).
4. Press **Start**, switch to the game and press **Ctrl+Alt+R** to translate the window (press again to translate new text or hide the same page; **Ctrl+Alt+X** hides it).

Please [tell us how it went](../../issues), even if it works. `%LOCALAPPDATA%\Ludoglot\journal.txt` lists each step and error, never the text of the game. More in the [Windows guide](docs/WINDOWS.md).

### Troubleshooting

| What you see | What to do |
|---|---|
| **Start** cannot be pressed | Read the line next to it: it says what is missing. |
| Nothing appears on Deck | Close every Steam menu and wait five seconds. In **Manual**, press **L4 + R4** or use **Translate when the menu closes**. |
| Nothing appears on Mac | Bring the game window to the front. Check **Screen & System Audio Recording**, then reopen Ludoglot. |
| Nothing appears on Windows | Use windowed or borderless mode, focus the game and press **Ctrl+Alt+R**. Check `journal.txt`. |
| `No text detected. Check the selected area.` | On Deck, open **Settings → Reading → Choose area**. On Mac, set **Area to read** to **Entire window**. |
| `Google is refusing requests for now.` | Wait for the time shown, or switch to an offline model. |

More messages: [Steam Deck](docs/STEAM-DECK.md#7-troubleshooting), [Mac](docs/MACOS.md#5-troubleshooting) and [Windows](docs/WINDOWS.md#if-something-does-not-work).

## Limits

- **Offline games only.** Continuous reading of online games is not supported, and *Path of Exile 2* is blocked.
- **Translations can be wrong.** Text recognition and models can miss a word, a gender or a tone.
- **Some text stays as it is.** Large or decorated titles, dim italic tabs and small grey text over a moving scene can stay in the language of the game, or be translated only in part. On Mac, a large title can be redrawn in a plain font.
- **Automatic reading can blink on Deck.** The translation leaves the screen for a moment so that the game can be read again: about every 12 seconds on a still page, and every 3 or 4 over a moving scene. **Manual** does not blink.
- **English is read best.** On Deck, Japanese, Korean and Chinese are harder to read: thin, small characters over a drawing are read only in part, and a page takes two or three seconds longer. On Windows, Ukrainian is target-only.
- **Fast subtitles are missed.** Reading and translating take two to four seconds on a Deck; shorter lines disappear first.
- **Heavy 3D games can slow down** briefly while translating (in *The Thaumaturge* on Deck, FPS went from 45 to 25–40 and back).
- **Windows is in testing; no desktop Linux app.** The Windows app has never run on a real PC and supports manual mode with `Hy-MT3 1.8B` only.

## Privacy

- **Pictures of the game never leave your device.**
- **The text stays too, if every model is local.** With a local model for the translation, and **Context** off or local, nothing is sent. If **Context** uses an online service, the dialogue goes to that service even when the translation is local. Ludoglot leaves out what looks like a menu or a label, but it can be wrong.
- **Online services get text only.** They receive the text that was read and, if they use them, glossary terms and notes on the story. Ludoglot names the service and asks first: on Deck in every session, on Mac until you quit or change the settings. With the free Google service it asks in every session on both. The Windows app has no online services.
- **Dialogue is not saved by default.** If you turn on the translation cache, translated text stays local with line fingerprints. Windows `journal.txt` records timings and error types, never game text.
- **API keys stay on your device** and go only to their own service (Keychain on Mac; user-only unencrypted file on Deck).
- **Downloads** come from Hugging Face and GitHub and are verified by size and SHA-256. See [privacy details](docs/FEATURES.md#privacy-consent-and-external-services).

## Frequently asked questions

<details><summary>Is it free?</summary>

Yes. Ludoglot is open source under the MIT license, and the local models cost nothing to download or use. Optional online services that need a key or account may have their own costs.
</details>
<details><summary>Does it need the internet?</summary>

Only for the first model download (and extra OCR language files on Deck). After that it translates offline. Optional online services require a connection while you play.
</details>
<details><summary>Does it work with online games? Can I be banned?</summary>

Ludoglot is for offline games only, and you confirm this before starting. It reads the screen and draws an overlay without touching game memory, files or input. Nobody can promise how an anti-cheat reacts, so do not use it in online games.
</details>
<details><summary>Can it translate a Japanese game offline?</summary>

Yes, along with fourteen other languages. Pick Japanese in **Translate from**. On Deck, Ludoglot downloads the Japanese OCR file once (14.3 MB; other languages are 1 to 14 MB), then runs offline. Mac and Windows use system OCR. If a game also has English, English is read more accurately than Japanese, Korean or Chinese.
</details>
<details><summary>Which model should I choose?</summary>

Start with **Hy-MT3 1.8B**. It is made only to translate, and it is the only local model tried on real games so far. If you want notes on the story too, add a second model in **Context**. Two local models need more memory. See the [measured times](#which-one-should-you-choose).
</details>
<details><summary>Can I use it with a controller only?</summary>

Yes, on Steam Deck. By default, **L5 + R5** hides or shows translations and **L4 + R4** translates in **Manual**; rebind them in **Settings → Keys**. On Mac, **Shortcuts** records controller buttons too (not tested with a physical controller). The game receives those buttons as well.
</details>
<details><summary>Is there a version for Windows?</summary>

Yes, **in testing**. You can download it, but nobody has run it on a real PC yet, and it reads only when you press a shortcut. See [Windows (in testing)](#windows-in-testing) and [what is missing](docs/WINDOWS.md#before-it-leaves-testing).
</details>
<details><summary>Does it work with a console?</summary>

It can read a capture card preview in a window such as OBS. Translations appear on the Mac, Deck or PC, not on the TV. This has not been tested with a physical capture card.
</details>

## Development

A shared Python core (`py_modules/translate_game/`) handles OCR post-processing, translation and layout. Requires **Node.js 26** and [**uv**](https://docs.astral.sh/uv/) (Python 3.12, `ruff`, `mypy`).

```bash
npm ci && npm run check
```

`npm run check` lints, type-checks, runs tests and builds `out/Ludoglot.zip`. Format with `npx biome check --write` and `npm run py -- ruff format`. Build the Mac app with `bash macos/build.sh` (Xcode Command Line Tools and CMake; see the [Mac guide](docs/MACOS.md#1-local-build-and-automated-test)), and the Windows app with `bash windows/build.sh && bash windows/test.sh` (.NET 10 SDK, `uv`, `curl`; works in Git Bash, macOS and Linux). Plugin code lives in `main.py` and `src/`, Mac in `macos/`, Windows in `windows/`, desktop bridge in `desktop/`, and tests in `tests/`, `macos/tests/` and `windows/tests/`.

<details><summary>Publishing a version (maintainers)</summary>

1. Bump the version with `npm version <version> --no-git-tag-version` (shared by the plugin, Mac app and Windows app).
2. Add a `## <version>` section to `CHANGELOG.md`.
3. Test on Mac with `bash macos/build.sh && bash macos/test.sh` (~25 s) and check Windows with `bash windows/build.sh && bash windows/test.sh`.
4. Commit and push to `main`.
5. On an Apple Silicon Mac with the [GitHub CLI](https://cli.github.com) signed in, run `bash scripts/release.sh` (add `--build-only` to skip upload). It builds from a clean copy of `main` into a **draft** release.
</details>

## Problems and ideas

Open an [issue](../../issues) with the version, device and game (plus `journal.txt` on Windows). Do not attach API keys or private text. For security issues, see the [security policy](SECURITY.md).

## License

Ludoglot's code is released under the [MIT](LICENSE) license. Bundled and downloaded components keep their own licenses; see [Third-party components](THIRD_PARTY.md).
