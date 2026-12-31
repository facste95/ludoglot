# Ludoglot on Windows (in testing)

The Windows app can be downloaded, but it is **in testing**: it is for people who want to try it and say what happens. For an app tried on real games, use the [Steam Deck](STEAM-DECK.md) or the [Mac](MACOS.md) version.

> **Test status.** The app compiles, and its parts without a window pass their tests on a Mac. The core and the `llama-server` engine for Windows were tried with Wine, where they loaded `Hy-MT3 1.8B` and translated a line. Nothing was tried on a real Windows PC yet: not the capture, the text recognition, the overlay, the shortcuts or the speed.

## What it does now

- It lists the open windows, and you choose the one of an offline game. *Path of Exile 2* is blocked, as on the other platforms.
- You choose the language of the game in **Translate from** and yours in **Translate to**. Windows has no recognizer for Ukrainian, so that one is only a language to translate to.
- **Ctrl+Alt+R** reads the whole window and translates it with `Hy-MT3 1.8B`. Pressed again, it hides the page or translates new text. **Ctrl+Alt+X** hides the page.
- The game window is captured alone, so the translations are never read again.
- Everything runs on the computer. Online services and CLIs are not available yet.

## Requirements

- Windows 10 version 2004 or later, 64 bit (x64).
- The recognizer of Windows for the language of the game. If it is missing, the app says so. Add that language, for example **English (United States)**, in **Settings → Time & language → Language & region**. You do not have to change the language of Windows.
- The [Microsoft Visual C++ Redistributable](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist) (x64), which the engine needs.
- A game in windowed or borderless mode. Exclusive full screen hides every overlay.

## Install

1. Install the Visual C++ Redistributable above, if you do not have it.
2. Download `Ludoglot-<version>-Windows-x64-Testing.zip` from the [latest release](../../../releases/latest). In PowerShell, run `Get-FileHash <file> -Algorithm SHA256` and compare the result with its line in `SHA256SUMS`.
3. Extract the whole ZIP and open `Ludoglot.exe`. The app is not signed, so SmartScreen can block it.
4. Under **Model on this computer**, press **Install** and wait for `Hy-MT3 1.8B` (1.35 GB).
5. Start an offline game in a window or borderless. Choose it in **Game window**, choose the two languages and tick **Allow Ludoglot to read this window. The game is offline.**
6. Press **Start**, go back to the game and press **Ctrl+Alt+R**.

Then [open an issue](../../../issues) with your version of Windows, the graphics card, the game and what you saw, even if everything works.

## Build

You need the .NET 10 SDK, [uv](https://docs.astral.sh/uv/) and `curl`. The scripts work in Git Bash on Windows, on a Mac and on Linux.

```bash
bash windows/build.sh
bash windows/test.sh
```

The first one leaves the app in `out/windows/Ludoglot/` and its ZIP in `out/`. It downloads the official `llama.cpp` **b13604** build with Vulkan, checks its SHA-256 and keeps only the server.

Models, profiles and glossaries are in `%LOCALAPPDATA%\Ludoglot`.

## If something does not work

`%LOCALAPPDATA%\Ludoglot\journal.txt` lists what the app did, with the time of each step and the kind of each error. `journal-before.txt` is the one of the time before. They have the version of Windows, the name of the game's program, the size of its window and how many rows were read. They never have the text of the game, and they stay on the computer unless you share them.

## How it works

| File | Contents |
|---|---|
| `Engine.cs` | Starts the core and exchanges JSON lines with it |
| `Capture.cs` | One picture of the window, with Windows Graphics Capture |
| `ScreenText.cs`, `Pixels.cs` | Text recognition with Windows, rows and colors |
| `Overlay.cs` | Translations over the game, which take no clicks and no focus |
| `MainWindow.xaml` | Settings and session |
| `Journal.cs` | The steps and errors of the last two runs |
| `Native.cs`, `GameWindow.cs`, `Rules.cs` | Windows functions, list of windows, blocked games |

Python has no Unix sockets on Windows, so the engine listens on `127.0.0.1`, on a free port and with a random key. Windows ends the core and the engine when the app ends, even after a crash.

## Before it leaves testing

- [ ] Try it on real PCs with Windows 10 and 11, with NVIDIA, AMD, Intel and no graphics card.
- [ ] Two monitors with different scales, and HDR.
- [ ] Speed of the model, and how much it slows the game.
- [ ] Quality of the Windows recognizer on game fonts, compared with an open one.
- [ ] Panels of text, which on Mac share one size, and long texts on more pages.
- [ ] Choosing an area, the automatic modes and other shortcuts.
- [ ] Installer and code signature.
