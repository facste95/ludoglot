<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo-light.svg" alt="Ludoglot" width="420">
  </picture>
</p>

# Ludoglot: offline game translator for Steam Deck and Mac

Ludoglot is an open-source screen translator for games. It runs on **Steam Deck**, as a **Decky Loader** plugin, and on **Macs with Apple Silicon**. It reads the English text of an offline game, translates it and writes it back in place of the original, in the game's own colors.

By default, text recognition (OCR) and translation both run on your device, with a local model. Once the model is downloaded, you can play without a connection, an API key or a subscription.

## What it does

- **Translates in place.** Dialogue, choices and menus stay where the game put them. The lines of one speech are translated together, and the local model also sees the previous dialogue.
- **Works offline.** It reads the screen with Apple Vision on Mac and Tesseract on Steam Deck. The default model, Hy-MT3 1.8B, is about 1.35 GB and runs with `llama.cpp`. Qwen3 and Gemma 4 E2B are also available.
- **Reads when you want.** With a shortcut of the keyboard or the controller, back buttons of the Deck included, after every button press, or at regular intervals.
- **Respects your terms.** Each game has a glossary for names, places and words to leave untranslated.
- **Accepts other services.** Google Translate, Gemini, Claude, OpenAI, compatible servers such as Ollama, and the `codex` and `claude` CLIs. They are optional and always ask for consent first.

It translates from English to Italian, Spanish, French, German, Portuguese, Dutch, Polish, Turkish, Japanese and Korean. The interface is in English.

The full list is in [Features, limits and privacy](docs/FEATURES.md). Changes in each version are in the [Changelog](CHANGELOG.md).

## Installation

Published packages are on the [Releases](../../releases) page. If it is empty, you can [build them from source](#development).

| Device | File | Requirements |
|---|---|---|
| Mac | `Ludoglot-<version>-Mac-Apple-Silicon.zip` | Apple Silicon, macOS 14 or later |
| Steam Deck | `Ludoglot-<version>-Steam-Deck-Decky-Loader.zip` | [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) already installed |

`SHA256SUMS` contains the checksums of both archives. To check one, run `shasum -a 256 <file>` and compare the result.

### macOS (Apple Silicon)

1. Extract the ZIP and move **Ludoglot.app** to Applications.
2. Open the app. It is ad hoc signed and not notarized by Apple, so macOS may block it. If that happens, go to **System Settings → Privacy & Security** and choose **Open Anyway**.
3. Grant the **Screen Recording** permission, which is needed to read the game window.
4. In **Modes**, install **Hy-MT3 1.8B**.
5. In **Window**, choose the game window, tick **Allow reading** and press **Start**.
6. Bring the game back to the front.

If something goes wrong, the [Mac guide](docs/MACOS.md) covers permissions, shortcuts and error messages.

### Steam Deck (Decky Loader plugin)

Ludoglot is not in the Decky store. You install it from the ZIP.

1. Copy the Decky Loader ZIP to the Deck.
2. In Gaming Mode, open Decky, turn on developer mode and choose **Install Plugin from ZIP**.
3. Start an offline game and open **Ludoglot** from the Quick Access menu (`...`).
4. In **Installation on this Deck**, install **Hy-MT3 1.8B**.
5. Turn on **Confirm offline play**, press **Start** and close the menu.

Make sure you have no unsaved progress the first time you try it. On some SteamOS versions, screen capture can make Gamescope unstable ([#2641](https://github.com/ValveSoftware/gamescope/issues/2641)). Details are in the [Steam Deck guide](docs/STEAM-DECK.md).

## Limits

- **Offline games only.** Continuous reading of online games is not supported, and *Path of Exile 2* is blocked.
- **The game is left alone.** Ludoglot does not read the game's memory or files and sends it no input.
- **Translations can be wrong.** Text recognition and models can get words, gender or tone wrong.
- **Desktop Windows and Linux** are not available. The Windows app is [in development](#roadmap-windows-version).

## Privacy

Images of the game never leave your device, and with the local model neither does the text. Dialogue is not saved, unless you turn on the translation cache, which keeps translated text only. If you choose an external service, Ludoglot shows who will receive the text and asks for consent first. On Mac, API keys are saved in the Keychain. On Steam Deck they are in a file that only your user can open, without encryption. They are never written to profiles. See the [details](docs/FEATURES.md#privacy-consent-and-external-services).

## Frequently asked questions

**Does it change the game?**
No. It reads the picture on the screen and draws the translation on top. It does not touch the game's files or memory and sends it no input.

**Can it translate a game from Japanese or another language?**
Not yet. It only reads English.

**Does it work with a console?**
It can read the preview of a capture card shown in another window, such as OBS. The translation appears on the Mac or the Deck, not on the TV. This has not been tested with a physical card.

## Roadmap: Windows version

A Windows app is in development and cannot be downloaded yet. There is no release date. The [Windows guide](docs/WINDOWS.md) explains how to build it and what is missing.

| Step | Status |
|---|:---:|
| Translation core shared between platforms | ✅ |
| Glossary and game profiles | ✅ |
| Catalog of downloadable local models | ✅ |
| Core and local engine running on Windows | 🚧 |
| Game window selection and capture | 🚧 |
| Text recognition on Windows | 🚧 |
| Translations drawn over the game | 🚧 |
| Keyboard shortcuts | 🚧 |
| App interface | 🚧 |
| Online services, glossary editor and controller shortcuts | ❌ |
| Installer | ❌ |
| Tests with real games | ❌ |

✅ Already working on Mac and Steam Deck, and reused on Windows. 🚧 A first version is written and still has to be tried on a Windows PC. ❌ Still to do.

## Development

A shared Python core handles text recognition, translation and text layout.

| Folder | Contents |
|---|---|
| `py_modules/translate_game/` | Shared core |
| `main.py`, `src/` | Decky plugin, backend and panel |
| `desktop/` | Channel between a desktop app and the core |
| `macos/` | SwiftUI and AppKit app for Mac |
| `windows/` | WPF app for Windows, in development |
| `tests/`, `macos/tests/`, `windows/tests/` | Automated tests |

You need **Node.js 26** and [**uv**](https://docs.astral.sh/uv/), which sets up Python 3.12 with `ruff` and `mypy`.

```bash
npm ci
npm run check
```

`npm run check` runs linting, type checks and tests, and leaves the plugin in `out/Ludoglot.zip`. `npx biome check --write` and `npm run py -- ruff format` fix the formatting. The Mac app also needs the Xcode Command Line Tools and CMake. The first build compiles the `llama.cpp` engine, as explained in the [Mac guide](docs/MACOS.md#1-local-build-and-automated-test).

```bash
bash macos/build.sh
```

### Publishing a version

1. Update the number with `npm version <version> --no-git-tag-version`. The Mac app and the plugin both take it from `package.json`.
2. Add a `## <version>` section to `CHANGELOG.md`.
3. Test the app on a Mac with `bash macos/build.sh && bash macos/test.sh`. This test uses the screen and the model for about 25 seconds.
4. Commit and push to `main`.
5. On a Mac with Apple Silicon, run `bash scripts/release.sh`. It needs the [GitHub CLI](https://cli.github.com), signed in.

The script takes a clean copy of `main` from GitHub, runs the checks, builds both packages and uploads them to a **draft** release. It becomes public only when you press **Publish release**. To build without uploading, add `--build-only`.

## Problems and ideas

Open an [issue](../../issues) with the version, the device and the game. Do not attach API keys or private text. For a security problem, follow the [security policy](SECURITY.md).

## License

Ludoglot's code is released under the [MIT](LICENSE) license. Libraries, engine and models have their own licenses, listed in [Third-party components](THIRD_PARTY.md).
