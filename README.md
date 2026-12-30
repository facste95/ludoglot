<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo-light.svg" alt="Ludoglot" width="420">
  </picture>
</p>

# Ludoglot: offline game translator for Steam Deck and Mac

Play games that are not in your language as if they were. Ludoglot reads the text on the screen and writes the translation in its place, without a connection.

[**Download**](../../releases/latest) · [Steam Deck](#steam-deck-decky-loader-plugin) · [Mac](#macos-apple-silicon) · [FAQ](#frequently-asked-questions)

[![License: MIT](https://img.shields.io/badge/license-MIT-2f7d6b)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/facste95/ludoglot?label=release&color=2f7d6b)](../../releases/latest)
[![Platforms: Steam Deck and Mac with Apple Silicon](https://img.shields.io/badge/platforms-Steam%20Deck%20%7C%20Mac%20Apple%20Silicon-2f7d6b)](#installation)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/readme/dialogue-after.webp">
  <img src="assets/readme/dialogue.webp" width="100%" alt="A harbour at dusk with a lighthouse on a cliff. The three quest lines at the top left and the dialogue box at the bottom change from English to Italian, each in its own place.">
</picture>

*An invented scene, read and translated by Ludoglot itself with Hy-MT3 1.8B, on a computer and not on a Deck.*

## What it does

- **Keeps you in the game.** Dialogue, choices and menus are translated where they are, in the shades of the game around them.
- **Works offline.** Text recognition (OCR) and translation run on your device. After the first download you need no connection, key or subscription.
- **Reads when you want.** Press a shortcut on the controller or the keyboard, or let it read after every button press or when the text changes.
- **Keeps names right.** Each game has a glossary for names, places and words to leave as they are.
- **Is easy to read.** Text can grow up to twice the size of the game's, with a font made for legibility. A preview shows the result.
- **Leaves the choice to you.** You can use an online service instead. It is never the default, and Ludoglot asks before it sends any text.

You choose the language of the game and yours, among fifteen: English, Italian, Spanish, French, German, Portuguese, Dutch, Polish, Turkish, Russian, Ukrainian, Japanese, Korean, and Simplified and Traditional Chinese. The interface is in English. On Steam Deck it is a **Decky Loader plugin**. On Mac it is an app for Apple Silicon. See [every feature](docs/FEATURES.md) and [what changed](CHANGELOG.md).

## On real games

Taken on a Steam Deck, with `Hy-MT3 1.8B` and no connection.

| English | Italian |
|:---:|:---:|
| <img src="assets/readme/ebb-before.webp" alt="A dialogue of Esoteric Ebb in English, with coloured skill names, a reply and the word Continue."> | <img src="assets/readme/ebb-after.webp" alt="The same dialogue in Italian. Each line is in its place and keeps the colour that it has in the game."> |
| <img src="assets/readme/thaumaturge-before.webp" alt="A scene of The Thaumaturge with a long subtitle in English."> | <img src="assets/readme/thaumaturge-after.webp" alt="The same scene with the subtitle in Italian, on a soft background with the shades of the scene."> |
| <img src="assets/readme/spell-before.webp" alt="The description of a spell in Esoteric Ebb in English, with a title, five short lines and a paragraph."> | <img src="assets/readme/spell-after.webp" alt="The same description in Italian. Title, short lines and paragraph are where they were."> |

*Esoteric Ebb and The Thaumaturge belong to their authors, who have no connection with Ludoglot.*

## Menus and tables

| Before | After |
|:---:|:---:|
| <img src="assets/readme/shop-before.webp" alt="A shop board in English, with a table of goods, how many you own and their prices."> | <img src="assets/readme/shop-after.webp" alt="The same shop board in Italian. Names and headings are translated in their cells, and the numbers of the table are still in view."> |

Cells stay cells. Each name is translated in its own place, and the amounts in the table are not covered.

## Choose how it translates

### On your device

These models work offline. The size is that of the model file, downloaded once. The first download on a Deck adds about 47 MB for the engine and the text recognition.

| Model | Download | Good for |
|---|---:|---|
| **Hy-MT3 1.8B** (recommended) | 1.35 GB | Made only to translate. Start with this one. |
| **Qwen3 0.6B** | 640 MB | The smallest download. It can also follow the story. |
| **Qwen3 1.7B** | 1.83 GB | A larger Qwen3. It can also follow the story. |
| **Qwen3 4B** | 2.50 GB | The largest Qwen3. It needs more memory. |
| **Gemma 4 E2B** (experimental) | 3.35 GB | It can translate and follow the story in one request. |

To *follow the story*, a model keeps short notes on who is present and what happens. It is called **Context**, and it is optional. Of these models, only Hy-MT3 1.8B has been tried on real games so far.

### Online, if you prefer

| Service | What you need | Where the text goes |
|---|---|---|
| **Google Translate (free, unofficial)** | Nothing | Google |
| **Google Translate · Cloud API** | Your key | Google |
| **Google Gemini** | Your key | Google |
| **Anthropic Claude** | Your key | Anthropic |
| **OpenAI** | Your key | OpenAI |
| **OpenAI-compatible**, such as Ollama | The address of the server, and its key if it has one | That server |
| **Codex CLI** | The program, signed in to your account | OpenAI |
| **Claude Code CLI** | The program, signed in to your account | Anthropic |

The free Google service is unofficial: it may refuse requests or stop working at any time. If it refuses, Ludoglot tells you, waits and tries again later. The other services may charge you or use up your quota.

## A look at the settings

<p><img src="assets/readme/deck-panel.webp" width="100%" alt="The Ludoglot panel on Steam Deck, open at the right over a game. Manual, On input and Automatic are three coloured buttons, with Start and Settings below."></p>

<p><img src="assets/readme/deck-models.webp" width="100%" alt="The Model section of the settings page on Steam Deck. Each model and service has a row with one sentence and labels such as Offline, Recommended, Installed or its size."></p>

<p><img src="assets/readme/deck-reading.webp" width="100%" alt="The Reading section of the settings page on Steam Deck, with three cards that say when Ludoglot translates and the timing below."></p>

<p><img src="assets/readme/deck-look.webp" width="100%" alt="The Look section of the settings page on Steam Deck, with font, text size, colors and background opacity beside a preview of an invented game."></p>

<p><img src="assets/readme/mac.webp" width="100%" alt="The Ludoglot window on Mac, with the tabs Window, Modes, Accounts, Shortcuts and Glossary at the left and the session bar at the bottom."></p>

*The panel and the settings page on a Steam Deck, and the Mac app.*

## Installation

Download the package for your device from the [latest release](../../releases/latest). You can also [build it from source](#development).

| Device | File | Requirements |
|---|---|---|
| Steam Deck | `Ludoglot-<version>-Steam-Deck-Decky-Loader.zip` | [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) already installed |
| Mac | `Ludoglot-<version>-Mac-Apple-Silicon.zip` | Apple Silicon, macOS 14 or later |

To check a file, run `shasum -a 256 <file>` and compare the result with its line in `SHA256SUMS`.

### Steam Deck (Decky Loader plugin)

Ludoglot is not in the Decky store. You install it from the ZIP. **Save your game before the first try**: on some SteamOS versions, screen capture can make Gamescope crash and close the game ([#2641](https://github.com/ValveSoftware/gamescope/issues/2641)).

1. Copy the ZIP to the Deck. In Gaming Mode, open Decky, turn on developer mode and choose **Install Plugin from ZIP**.
2. Start an offline game and open **Ludoglot** from the Quick Access menu (`...`).
3. Press **Download Hy-MT3 1.8B** and wait for the end.
4. Choose the language of the game in **Translate from** and yours in **Translate to**, then turn on **Confirm offline play**. Ludoglot remembers it for that game.
5. Press **Start** and close the menu. Reading begins after about five seconds.

The main button always shows the next step. Everything else is in **Settings**. More in the [Steam Deck guide](docs/STEAM-DECK.md).

### macOS (Apple Silicon)

1. Extract the ZIP, move **Ludoglot.app** to Applications and open it. The app is not notarized by Apple. If macOS blocks it, go to **System Settings → Privacy & Security** and choose **Open Anyway**.
2. Press **Request permission**, allow Ludoglot to record the screen and open it again. It reads only the window you choose.
3. In **Modes**, under **Models on this Mac**, press **Install** next to **Hy-MT3 1.8B**.
4. In **Window**, choose the window of the game, its language in **Translate from** and yours in **Translate to**.
5. At the bottom, tick **Allow reading**, press **Start** and bring the game back to the front.

More in the [Mac guide](docs/MACOS.md).

### Troubleshooting

| What you see | What to do |
|---|---|
| **Start** cannot be pressed | Read the line next to it: it says what is missing. |
| Nothing appears on Deck | Close every Steam menu and wait five seconds. In **Manual**, press **L4 + R4**. If the shortcut does not respond, use **Translate when the menu closes**. |
| Nothing appears on Mac | Bring the game window to the front. Check that Ludoglot is on in **Screen & System Audio Recording**, then open it again. |
| `No text detected. Check the selected area.` | On Deck, open **Settings → Reading → Choose area**. On Mac, set **Area to read** to **Entire window**. |
| The download on Deck stops | Read the reason under the button, free some space if needed and press **Try again**. |
| `Google is refusing requests for now.` | Wait for the time shown, or choose a model that works offline. |

Other messages are explained in the guides for [Steam Deck](docs/STEAM-DECK.md#7-troubleshooting) and [Mac](docs/MACOS.md#5-troubleshooting).

## Limits

- **Offline games only.** Continuous reading of online games is not supported, and *Path of Exile 2* is blocked.
- **Translations can be wrong.** Text recognition and models can miss a word, a gender or a tone.
- **On Deck, automatic reading can blink.** On a still page the translation stays. When the scene behind it moves, it leaves the screen for a moment every few seconds, so that the game can be read again. **Manual** does not do this.
- **English is read best.** It is the language Ludoglot was tried with the most. On Deck, Japanese, Korean and Chinese are harder to read: some words are missed or wrong, and a page takes two or three seconds longer.
- **Fast subtitles are missed.** Reading and translating take two to four seconds on a Deck. A line that stays on screen for less is gone before its translation.
- **A heavy 3D game can slow down** for a few seconds while a page is translated. In *The Thaumaturge* it went from 45 to 25–40 frames per second, and back.
- **Titles over a drawing** and very decorated letters may stay as they are.
- **No desktop app for Windows or Linux.** The Windows app is [in development](#roadmap-windows-version).

## Privacy

- **Pictures of the game never leave your device.** With a local model, neither does the text.
- **Online services get text only.** They receive the text that was read and, if they use them, glossary terms and notes on the story. Ludoglot names the service and asks first: on Deck in every session, on Mac until you quit or change the settings. With the free Google service it asks in every session on both.
- **Dialogue is not saved.** If you turn on the translation cache, the translated text stays on your device, with fingerprints of the original lines. The glossary keeps its terms.
- **API keys stay on your device** and go only to their own service. On Mac they are in the Keychain. On Deck they are in a file that only your user can open, without encryption.
- **Downloads** of models, engine and text recognition come from Hugging Face and GitHub, and each file is verified. See the [details](docs/FEATURES.md#privacy-consent-and-external-services).

## Frequently asked questions

<details><summary>Is it free?</summary>

Yes. The code is open source with the MIT license, and the local models cost nothing to download or use. Online services that need a key or an account may have their own costs.
</details>
<details><summary>Does it need the internet?</summary>

Only to download a model the first time. Then it reads and translates offline. If you choose an online service, it needs a connection while you play.
</details>
<details><summary>Does it work with online games? Can I be banned?</summary>

Ludoglot is made for offline games, and you confirm this before you start. It reads the picture on the screen and draws on top of it. It does not read or change the game's memory or files, and it sends the game no input. Nobody can promise how an anti-cheat system reacts, so do not use it in online games.
</details>
<details><summary>Can it translate a game from Japanese or another language?</summary>

Yes. Choose it in **Translate from**. On Deck, Ludoglot then downloads what reads that language, from 1 to 14 MB. If the game has English too, English is read better than Japanese, Korean or Chinese.
</details>
<details><summary>Which model should I choose?</summary>

Start with **Hy-MT3 1.8B**. It is made only to translate, and it is the only local model tried on real games so far. If you want notes on the story too, add a second model in **Context**. Two local models need more memory.
</details>
<details><summary>Can I use it with the controller only?</summary>

Yes, on Steam Deck. At first, **L5 + R5** hides and shows the translation, and in **Manual** **L4 + R4** translates. You can record other buttons in **Settings → Keys**. On Mac, the **Shortcuts** tab records controller buttons too, but this has not been tried with a physical controller. The game receives the same buttons.
</details>
<details><summary>Is there a version for Windows?</summary>

Not yet. An app is in development and has never run on a real Windows PC. See the [roadmap](#roadmap-windows-version).
</details>
<details><summary>Does it work with a console?</summary>

It can read the preview of a capture card shown in another window, such as OBS. The translation appears on the Mac or the Deck, not on the TV. This has not been tried with a physical card.
</details>

## Roadmap: Windows version

The Windows app cannot be downloaded yet, and there is no release date. The [Windows guide](docs/WINDOWS.md) explains how to build it.

| Part | Status |
|---|---|
| Translation core, glossary and local models | Shared with Mac and Steam Deck. Core and engine tried with Wine only. |
| Window capture, text recognition, translations over the game, shortcuts and interface | First version written, to be tried on a Windows PC |
| Online services, glossary editor and controller shortcuts | To do |
| Installer and tests with real games | To do |

## Development

A shared Python core (`py_modules/translate_game/`) handles text recognition, translation and layout. You need **Node.js 26** and [**uv**](https://docs.astral.sh/uv/), which sets up Python 3.12 with `ruff` and `mypy`.

```bash
npm ci
npm run check
```

`npm run check` runs linting, type checks and tests, and leaves the plugin in `out/Ludoglot.zip`. `npx biome check --write` and `npm run py -- ruff format` fix the formatting. The Mac app is built with `bash macos/build.sh`. It also needs the Xcode Command Line Tools and CMake. The first build compiles the `llama.cpp` engine, as explained in the [Mac guide](docs/MACOS.md#1-local-build-and-automated-test).

The plugin is in `main.py` and `src/`, the Mac app in `macos/` and the Windows app in `windows/`. `desktop/` connects a desktop app to the core. The tests are in `tests/`, `macos/tests/` and `windows/tests/`.

### Publishing a version

<details><summary>Steps for maintainers</summary>

1. Update the number with `npm version <version> --no-git-tag-version`. The Mac app and the plugin both take it from `package.json`.
2. Add a `## <version>` section to `CHANGELOG.md`.
3. Test the app on a Mac with `bash macos/build.sh && bash macos/test.sh`. This test uses the screen and the model for about 25 seconds.
4. Commit and push to `main`.
5. On a Mac with Apple Silicon, run `bash scripts/release.sh`. It needs the [GitHub CLI](https://cli.github.com), signed in.

The script takes a clean copy of `main` from GitHub, runs the checks, builds both packages and uploads them to a **draft** release. It becomes public only when you press **Publish release**. To build without uploading, add `--build-only`.
</details>

## Problems and ideas

Open an [issue](../../issues) with the version, the device and the game. Do not attach API keys or private text. For a security problem, follow the [security policy](SECURITY.md).

## License

Ludoglot's code is released under the [MIT](LICENSE) license. Libraries, engine, font and models have their own licenses, listed in [Third-party components](THIRD_PARTY.md).
