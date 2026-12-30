# Ludoglot on Windows (in development)

The Windows app is not released. This page is for those who want to build it and try it.

> **Test status.** The app compiles, and its parts without a window pass their tests on a Mac. The core and the `llama-server` engine for Windows were tried with Wine, where they loaded `Hy-MT3 1.8B` and translated a line. Nothing was tried on a real Windows PC yet: not the capture, the text recognition, the overlay, the shortcuts or the speed.

## What it does now

- It lists the open windows, and you choose the one of an offline game. *Path of Exile 2* is blocked, as on the other platforms.
- **Ctrl+Alt+R** reads the whole window and translates it with `Hy-MT3 1.8B`. Pressed again, it hides the page or translates new text. **Ctrl+Alt+X** hides the page.
- The game window is captured alone, so the translations are never read again.
- Everything runs on the computer. Online services and CLIs are not available yet.

## Requirements

- Windows 10 version 2004 or later, 64 bit (x64).
- The English recognizer of Windows. If it is missing, add **English (United States)** in **Settings → Time & language → Language & region**.
- The [Microsoft Visual C++ Redistributable](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist) (x64), which the engine needs.
- A game in windowed or borderless mode. Exclusive full screen hides every overlay.

## Build

You need the .NET 10 SDK, [uv](https://docs.astral.sh/uv/), `curl` and `unzip`. The scripts work in Git Bash on Windows, on a Mac and on Linux.

```bash
bash windows/build.sh
bash windows/test.sh
```

The first one leaves the app in `out/windows/Ludoglot/` and its ZIP in `out/`. It downloads the official `llama.cpp` **b13604** build with Vulkan, checks its SHA-256 and keeps only the server. The app is not signed, so SmartScreen can block it.

Models, profiles and glossaries are in `%LOCALAPPDATA%\Ludoglot`.

## How it works

| File | Contents |
|---|---|
| `Engine.cs` | Starts the core and exchanges JSON lines with it |
| `Capture.cs` | One picture of the window, with Windows Graphics Capture |
| `ScreenText.cs`, `Pixels.cs` | Text recognition with Windows, rows and colors |
| `Overlay.cs` | Translations over the game, which take no clicks and no focus |
| `MainWindow.xaml` | Settings and session |
| `Native.cs`, `GameWindow.cs`, `Rules.cs` | Windows functions, list of windows, blocked games |

Python has no Unix sockets on Windows, so the engine listens on `127.0.0.1`, on a free port and with a random key. Windows ends the core and the engine when the app ends, even after a crash.

## Before a first release

- [ ] Try it on real PCs with Windows 10 and 11, with NVIDIA, AMD, Intel and no graphics card.
- [ ] Two monitors with different scales, and HDR.
- [ ] Speed of the model, and how much it slows the game.
- [ ] Quality of the Windows recognizer on game fonts, compared with an open one.
- [ ] Panels of text, which on Mac share one size, and long texts on more pages.
- [ ] Choosing an area, the automatic modes and other shortcuts.
- [ ] Licenses of the components in the Windows engine, in `THIRD_PARTY.md`.
- [ ] Installer and code signature.
