# Third-party components and licenses

This document lists the dependencies verified in the lockfile, the artifacts downloaded at the user's request, and the components included in the macOS and Windows apps.

**Ludoglot's license:** `MIT`, in the [LICENSE](LICENSE) file. The components listed below keep their own licenses.

---

## 1. Runtime packages of the Decky plugin (`package-lock.json`)

| Package | Version | License | Use | Official source |
|---|---|---|---|---|
| `@decky/api` | `1.2.0` | `LGPL-2.1` | Included in the `dist/index.js` bundle | [GitHub](https://github.com/SteamDeckHomebrew/loader-api) · [npm tarball](https://registry.npmjs.org/@decky/api/-/api-1.2.0.tgz) |
| `@decky/ui` | `5.0.4` | `LGPL-2.1` | Provided at runtime by Decky Loader | [GitHub](https://github.com/SteamDeckHomebrew/decky-frontend-lib) · [npm tarball](https://registry.npmjs.org/@decky/ui/-/ui-5.0.4.tgz) |

- **React** is provided at runtime by the Steam / Decky Loader environment and is not included in the bundle.
- The plugin layout is modeled on [decky-plugin-template](https://github.com/SteamDeckHomebrew/decky-plugin-template) (`BSD-3-Clause`).

### LGPL-2.1 notice for `@decky/api` and `@decky/ui`

Ludoglot uses the libraries `@decky/api` (`1.2.0`) and `@decky/ui` (`5.0.4`), released under the **GNU Lesser General Public License v2.1** (`LGPL-2.1`). The full license text is in [docs/LGPL-2.1.txt](docs/LGPL-2.1.txt).

Because `dist/index.js` embeds `@decky/api`, anyone who receives the package can get the library's source from the official links above (npm / GitHub), modify or replace `@decky/api` in the repository, and rebuild `dist/index.js` and the plugin ZIP (`out/Ludoglot.zip`) with:

```bash
npm ci
npm run package
```

---

## 2. Development and build dependencies (`package-lock.json` and `package.json`)

None of these dependencies is distributed in the plugin ZIP.

| Tool | Version | License | Notes |
|---|---|---|---|
| `@decky/rollup` | `1.0.2` | `BSD-3-Clause` | Rollup preset for Decky plugins |
| `rollup` | `4.71.1` | `MIT` | Frontend bundler |
| `typescript` | `5.9.3` | `Apache-2.0` | Compiler and type checker |
| `@types/react` | `19.1.1` | `MIT` | React type definitions |
| `@biomejs/biome` | `2.6.10` | `MIT OR Apache-2.0` | Frontend linter and formatter |
| `tslib` | `2.9.1` | `0BSD` | TypeScript build helper |
| `ruff` | `0.17.8` | `MIT` | Python linter/formatter via `uv` |
| `mypy` | `2.5.0` | `MIT` | Python type checker via `uv` |

The indirect development dependencies in `package-lock.json` are released under the licenses `MIT`, `ISC`, `BlueOak-1.0.0`, `0BSD`, `Apache-2.0`, `BSD-3-Clause` and `MIT OR Apache-2.0`.

---

## 3. Artifacts downloaded at the user's request (not included in the Decky ZIP)

The plugin ZIP (`out/Ludoglot.zip`) contains no native binaries or model weights. When the user starts a local installation, the program downloads the files pinned in the catalog directly from their official sources and verifies their size and SHA-256.

### Engine and OCR for Steam Deck (Linux x86_64)

| Component | Version / revision | License | Size | SHA-256 | Source |
|---|---|---|---|---|---|
| `llama-b13604-bin-ubuntu-vulkan-x64.tar.gz` | `llama.cpp b13604` (with Vulkan) | `MIT` | `29,464,858` bytes (~29.5 MB; ~102 MB extracted) | `ca16e37f13ef9aa99fc2bfc5cddf6ff9fc69f0168c45d0fbb97624de1733b205` | [Release b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604) |
| `tesseract.x86_64` | `5.5.6` (third-party static build) | `Apache-2.0` (Tesseract; check the embedded static libraries before any distribution) | `13,318,456` bytes (~13.3 MB) | `887f6ead680ac1a875dea0d9a7afbdef4231ae44af06e8bdad3dbb3e44e3dbd8` | [DanielMYT/tesseract-static](https://github.com/DanielMYT/tesseract-static/releases/tag/tesseract-5.5.6) |
| `eng.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `4,113,088` bytes (~4.1 MB) | `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `jpn.traineddata` | `tessdata_best` rev. `62367fe` | `Apache-2.0` | `14,330,109` bytes (~14.3 MB) | `36bdf9ac823f5911e624c30d0553e890b8abc7c31a65b3ef14da943658c40b79` | [tesseract-ocr/tessdata_best](https://github.com/tesseract-ocr/tessdata_best) |
| `chi_sim.traineddata` | `tessdata_best` rev. `62367fe` | `Apache-2.0` | `13,077,423` bytes (~13.1 MB) | `4fef2d1306c8e87616d4d3e4c6c67faf5d44be3342290cf8f2f0f6e3aa7e735b` | [tesseract-ocr/tessdata_best](https://github.com/tesseract-ocr/tessdata_best) |
| `chi_tra.traineddata` | `tessdata_best` rev. `62367fe` | `Apache-2.0` | `12,985,735` bytes (~13.0 MB) | `1aa60488574cafa69486d919284f079ca9b68fcc7f6ad8dc1ff1b318dfd97028` | [tesseract-ocr/tessdata_best](https://github.com/tesseract-ocr/tessdata_best) |
| `kor.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `1,677,415` bytes (~1.7 MB) | `6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `rus.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `3,861,738` bytes (~3.9 MB) | `e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `ukr.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `3,825,102` bytes (~3.8 MB) | `d59e53e2bded32f4445f124b4b00240fcac7e8044c003ab822ccb94f0b3db59b` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `fra.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `1,130,365` bytes (~1.1 MB) | `ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `deu.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `1,525,436` bytes (~1.5 MB) | `19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `spa.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `2,294,433` bytes (~2.3 MB) | `6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `por.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `1,982,756` bytes (~2.0 MB) | `c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `ita.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `2,701,314` bytes (~2.7 MB) | `b8f89e1e785118dac4d51ae042c029a64edb5c3ee42ef73027a6d412748d8827` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `nld.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `6,050,296` bytes (~6.1 MB) | `ced0e5e046a84c908a6aa7accbef9a232c4a5d9a8276691b81c6ee64d02963f6` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `pol.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `4,765,518` bytes (~4.8 MB) | `c4476cdbc0e33d898d32345122b7be1cbf85ace15f920f06c7714756e1ef79b2` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| `tur.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `4,550,554` bytes (~4.6 MB) | `7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |

### Local GGUF models (Steam Deck and macOS)

| ID | File | License | Size | SHA-256 | Source |
|---|---|---|---|---|---|
| `hy-mt3` | `Hy-MT3-1.8B-Q4_K_M.gguf` | `Apache-2.0` | `1,348,432,160` bytes (~1.35 GB) | `bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942` | [tencent/Hy-MT3-1.8B-GGUF](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF) |
| `qwen3` | `Qwen3-0.6B-Q8_0.gguf` | `Apache-2.0` | `639,446,688` bytes (~639 MB) | `9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031` | [Qwen/Qwen3-0.6B-GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) |
| `qwen3-1.7b` | `Qwen3-1.7B-Q8_0.gguf` | `Apache-2.0` | `1,834,426,016` bytes (~1.83 GB) | `061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a` | [Qwen/Qwen3-1.7B-GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) |
| `qwen3-4b` | `Qwen3-4B-Q4_K_M.gguf` | `Apache-2.0` | `2,497,280,256` bytes (~2.50 GB) | `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5` | [Qwen/Qwen3-4B-GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF) |
| `gemma4-e2b` | `gemma-4-E2B_q4_0-it.gguf` | `Apache-2.0` | `3,349,516,256` bytes (~3.35 GB) | `fa401b55b07ee70a54c6dae3903c783a6e65064312529ea57175cb5f8dec6634` | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |

> **Note on the additional models (`qwen3-1.7b` and `qwen3-4b`):** only the official metadata on Hugging Face was verified (source, `Apache-2.0` license, sizes and SHA-256). The weights are not included in the repository and were not downloaded or run during development.

---

## 4. macOS app for Apple Silicon (`macos/build.sh`)

`Ludoglot.app` contains the following components. The license texts are in [macos/licenses](macos/licenses) and are copied to `Ludoglot.app/Contents/Resources/licenses/`.

### Engine, from the `llama.cpp` b13604 source

`macos/engine.sh` builds `llama-server` from commit [`eab7ba7`](https://github.com/ggml-org/llama.cpp/tree/eab7ba7ffcc21ecc0ec05004cf14c7ebdfc3cb2d), without changes to the source. The build leaves out the web interface with its npm packages, HTTPS with BoringSSL, and the RPC backend.

| Component | License | Text |
|---|---|---|
| llama.cpp and ggml | `MIT` | `engine/llama.cpp.txt` |
| sgemm from llamafile, YaRN (inside ggml) | `MIT` | `engine/ggml-parts.txt` |
| cpp-httplib | `MIT` | `engine/cpp-httplib.txt` |
| nlohmann/json | `MIT` | `engine/nlohmann-json.txt` |
| Wuffs | `MIT` and `Apache-2.0` | `engine/wuffs.txt` |
| miniaudio | Public domain or `MIT-0` | `engine/miniaudio.txt` |
| sha256, xxHash, rotate-bits | Public domain, `BSD-2-Clause`, `MIT` | `engine/sha256.txt`, `engine/xxhash.txt`, `engine/rotate-bits.txt` |
| sha1, subprocess.h | Public domain | No notice required |

### Python 3.12, from `python-build-standalone` through `uv`

| Component | License | Text |
|---|---|---|
| CPython | `PSF-2.0` | `python/cpython.txt` |
| Code incorporated in CPython | In the text | `python/cpython-incorporated.rst` |
| OpenSSL 3 | `Apache-2.0` | `python/openssl-3.txt` |
| SQLite | Public domain | `python/sqlite.txt` |
| bzip2, liblzma, libffi, Expat, mpdecimal | In the texts | `python/bzip2.txt`, `python/liblzma.txt`, `python/libffi.txt`, `python/expat.txt`, `python/mpdecimal.txt` |

zlib, libedit, ncurses and the Apple frameworks (SwiftUI, AppKit, CoreGraphics, Vision, Security, Carbon) are provided by macOS and are not included.

---

## 5. Optional external services and CLIs

When the user explicitly chooses an external service (Google Translate, Google Gemini API, Anthropic Claude API, OpenAI API, or an OpenAI-compatible server such as Ollama) or a local CLI (`codex`, `claude`), its use is governed by the licenses, terms of service and any costs of that provider. None of this software is included in the repository or the packages.

---

## 6. Reading font

The Decky plugin embeds **Atkinson Hyperlegible Next Medium** (WOFF2) in its frontend. The macOS app includes the TTF. Both come from [revision 7925f50](https://github.com/googlefonts/atkinson-hyperlegible-next/tree/7925f50f649b3813257faf2f4c0b381011f434f1) under the [SIL Open Font License 1.1](assets/fonts/OFL.txt). The license is in `assets/fonts/OFL.txt` in the plugin and `Contents/Resources/licenses/OFL.txt` in the app.

---

## 7. Logo

The **Ludoglot** mark and wordmark in `assets/` were drawn for the project. The line in the social preview (`assets/social-preview.svg` and `.png`) uses the outlines of **Noto Sans Regular** (`OFL-1.1`, [source](https://github.com/notofonts/latin-greek-cyrillic)). The font file is not included.

---

## 8. Pictures in the README

The two background pictures of the game scenes in the README (`assets/readme/dialogue*` and `assets/readme/shop*`) were made for this project with an image generator of OpenAI. They show an invented game and contain no artwork of a real one. The text on them is ours.

---

## 9. Windows x64 app, in testing (`windows/build.sh`)

Keep the `licenses/` folder, `python/LICENSE.txt` and `engine/LICENSE-LLVM-OpenMP` with the app. The ZIP includes Ludoglot's own code under MIT. The terms below apply to the other files. The model is downloaded separately.

### Microsoft files

| Files | Redistribution and notices |
|---|---|
| [.NET 10 host and runtime](https://www.nuget.org/packages/Microsoft.NETCore.App.Runtime.win-x64) and [Windows Desktop / WPF](https://www.nuget.org/packages/Microsoft.WindowsDesktop.App.Runtime.win-x64), including their native helpers | Microsoft publishes these runtime packs under MIT. Keep the packs' licenses, .NET third-party notices and [WPF notices](https://github.com/dotnet/wpf/blob/main/THIRD-PARTY-NOTICES.TXT) in `licenses/`. This includes the private runtime files such as `vcruntime140_cor3.dll` and `D3DCompiler_47_cor3.dll` as supplied in the packs. |
| [Windows SDK projections](https://www.nuget.org/packages/Microsoft.Windows.SDK.NET.Ref), `Microsoft.Windows.SDK.NET.dll` and `WinRT.Runtime.dll` | [Microsoft's list](https://learn.microsoft.com/legal/windows-sdk/redist#microsoftwindowssdknetref) permits these files unchanged with an app that calls WinRT. The [SDK terms](https://aka.ms/WinSDKLicenseURL) in `licenses/windows-sdk.txt` apply. Keep all notices, display the app copyright, require equally protective terms for users and distributors, and observe the indemnity and other distribution conditions. |

The exact pack versions are in `Ludoglot.deps.json`. The app uses Segoe UI, Georgia and Consolas from Windows. It includes no Atkinson font. Python and the engine use the installed [Visual C++ Redistributable](https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files). The ZIP leaves out Python's copies of `vcruntime140.dll` and `vcruntime140_1.dll`, whose separate redistribution requires a Visual Studio license.

### Python

The [Windows build of Python 3.12](https://github.com/astral-sh/python-build-standalone/blob/main/cpython-windows/build.py) comes through uv. We keep the interpreter, standard library and extension modules, omitting Tk, pip, IDLE and test files. Redistribution is allowed under the following terms. The notices are in `licenses/python/`.

| Files | License and notices |
|---|---|
| `python.exe`, `python3.dll`, `python312.dll`, `Lib/` and `.pyd` modules | [PSF-2.0 and incorporated code](https://docs.python.org/3.12/license.html). Keep the Python license, copyright, change summary and `cpython-incorporated.rst`. |
| `libcrypto-3-x64.dll`, `libssl-3-x64.dll` | [OpenSSL 3](https://github.com/openssl/openssl/blob/openssl-3.5.10/LICENSE.txt), Apache-2.0. Keep `openssl-3.txt` and attribution to the OpenSSL Authors. |
| `libffi-8.dll`, `pyexpat.pyd` and Expat in `_elementtree.pyd` | [libffi](https://github.com/libffi/libffi/blob/v3.8.3/LICENSE) and [Expat](https://github.com/python/cpython/blob/3.12/Modules/expat/COPYING), MIT. Keep copyright and permission notices. |
| `sqlite3.dll` | [SQLite](https://sqlite.org/copyright.html), public domain. No notice required. |
| `zlib1.dll` and built-in zlib | [zlib](https://zlib.net/zlib_license.html). Keep the origin and license in source copies. |
| `_bz2.pyd`, `_lzma.pyd`, `_decimal.pyd` | [bzip2](https://sourceware.org/bzip2/), [liblzma](https://github.com/tukaani-project/xz/blob/master/COPYING) (0BSD), [mpdecimal](https://github.com/python/cpython/blob/3.12/Modules/_decimal/libmpdec/mpdecimal.h) (BSD-2-Clause). Keep the copyright, terms and disclaimers for bzip2 and mpdecimal. |

### Engine

The [official b13604 Vulkan x64 ZIP](https://github.com/ggml-org/llama.cpp/releases/tag/b13604) supplies these files unchanged. Redistribution is allowed with the notices below.

| Files | License and notices |
|---|---|
| `llama-server.exe`, `llama-server-impl.dll`, `llama-common.dll`, `llama.dll`, `mtmd.dll`, `ggml.dll`, `ggml-base.dll`, `ggml-vulkan.dll` and all `ggml-cpu-*.dll` variants | [llama.cpp and ggml](https://github.com/ggml-org/llama.cpp/tree/b13604), MIT. Keep the engine notices from section 4, including those for the embedded libraries, in `licenses/engine/`. |
| Vulkan shaders | [Shaderc, SPIRV-Tools and related code](https://github.com/ggml-org/llama.cpp/blob/b13604/licenses/LICENSE-shaderc). Keep the Apache-2.0, BSD, MIT and vendor notices in `shaderc.txt`. |
| `libomp.dll` | [LLVM OpenMP](https://github.com/llvm/llvm-project/blob/main/openmp/LICENSE.TXT), Apache-2.0 with LLVM exceptions. Keep the supplied license beside the DLL. |
| HTTPS in the server | [BoringSSL 0.20261208.0](https://github.com/google/boringssl/blob/0.20261208.0/LICENSE), Apache-2.0. Keep `boringssl.txt`. |
| [Llama Chat](https://github.com/ggml-org/llama.cpp/tree/b13604/ui/apps/chat) in `llama-server-impl.dll` | Keep `llama-chat.txt` with the copyright, permission and disclaimer texts for the UI, including Svelte, CodeMirror, Lucide, Tailwind, KaTeX and its fonts, PDF.js, highlight.js and their dependencies (MIT, ISC, BSD, Apache-2.0 and public domain). We use DOMPurify under Apache-2.0. |
| Llama Sans and Llama Mono, logo and icon glyphs in Llama Chat | [ggml-org/llama-brand](https://github.com/ggml-org/llama-brand). Keep the Geist copyright and OFL-1.1 with the fonts. The marks are CC BY-NC 4.0 with [additional permission](https://github.com/ggml-org/llama-brand/blob/master/BRAND-USAGE.md) for software distribution, including commercial distribution, to identify Llama.cpp. Keep the source credit and terms in `llama-chat.txt`. No endorsement is implied. |

The CPU DLLs have the suffixes `alderlake`, `cannonlake`, `cascadelake`, `cooperlake`, `haswell`, `icelake`, `ivybridge`, `piledriver`, `sandybridge`, `sapphirerapids`, `skylakex`, `sse42`, `x64` and `zen4`.
