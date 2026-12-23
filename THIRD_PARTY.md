# Third-party components and licenses

This document lists the dependencies verified in the lockfile, the artifacts downloaded at the user's request, and the components included in the macOS app.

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
| `@biomejs/biome` | `2.6.10` | `MIT OR Apache-2.0` | Frontend linter |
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
| `llama-b13604-bin-ubuntu-x64.tar.gz` | `llama.cpp b13604` | `MIT` | `24,796,188` bytes (~24.8 MB; ~88 MB extracted) | `67a0d80fd05b0deaaf26825eeae23508dc96aef8083047dd6e8029b0a859fd49` | [Release b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604) |
| `tesseract.x86_64` | `5.5.6` (third-party static build) | `Apache-2.0` (Tesseract; check the embedded static libraries before any distribution) | `13,318,456` bytes (~13.3 MB) | `887f6ead680ac1a875dea0d9a7afbdef4231ae44af06e8bdad3dbb3e44e3dbd8` | [DanielMYT/tesseract-static](https://github.com/DanielMYT/tesseract-static/releases/tag/tesseract-5.5.6) |
| `eng.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `4,113,088` bytes (~4.1 MB) | `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |

### Local GGUF models (Steam Deck and macOS)

| ID | File | License | Size | SHA-256 | Source |
|---|---|---|---|---|---|
| `hy-mt3` | `Hy-MT3-1.8B-Q4_K_M.gguf` | `Apache-2.0` | `1,348,432,160` bytes (~1.35 GB) | `bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942` | [tencent/Hy-MT3-1.8B-GGUF](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF) |
| `qwen3` | `Qwen3-0.6B-Q8_0.gguf` | `Apache-2.0` | `639,446,688` bytes (~639 MB) | `9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031` | [Qwen/Qwen3-0.6B-GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) |
| `qwen3-1.7b` | `Qwen3-1.7B-Q8_0.gguf` | `Apache-2.0` | `1,834,426,016` bytes (~1.83 GB) | `061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a` | [Qwen/Qwen3-1.7B-GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) |
| `qwen3-4b` | `Qwen3-4B-Q4_K_M.gguf` | `Apache-2.0` | `2,497,280,256` bytes (~2.50 GB) | `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5` | [Qwen/Qwen3-4B-GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF) |
| `gemma4-e2b` | `gemma-4-E2B_q4_0-it.gguf` | `Apache-2.0` | `3,349,516,256` bytes (~3.35 GB) | `fa401b55b07ee70a54c6dae3903c783a6e65064312529ea57175cb5f8dec6634` | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |
| `gemma-vision` (projector) | `gemma-4-E2B-it-mmproj.gguf` | `Apache-2.0` | `986,833,664` bytes (~987 MB; `4.336.349.920` bytes with the text model) | `021059cce659fe7f9170d5599761d7bbaf644b798dab9503aca30dc43e6beb14` | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |

> **Note on the additional models (`qwen3-1.7b` and `qwen3-4b`):** only the official metadata on Hugging Face was verified (source, `Apache-2.0` license, sizes and SHA-256). The weights are not included in the repository and were not downloaded or run during development.

---

## 4. macOS app for Apple Silicon (`macos/build.sh`)

`Ludoglot.app` contains the following components. The license texts are in [macos/licenses](macos/licenses) and are copied to `Ludoglot.app/Contents/Resources/licenses/`.

### Engine, from `llama-b13604-bin-macos-arm64.tar.gz`

`llama-server` and its libraries come unmodified from the [official b13604 release](https://github.com/ggml-org/llama.cpp/releases/tag/b13604), verified with SHA-256 `6f1b5a131eb41899f116b56f26fb7d41853b9eafc8d960d6f9e5231b8c109b9a`.

| Component | License | Text |
|---|---|---|
| llama.cpp and ggml | `MIT` | `engine/llama.cpp.txt` |
| BoringSSL `0.20261208.0` | `Apache-2.0` and others, in the text | `engine/boringssl.txt` |
| cpp-httplib | `MIT` | `engine/cpp-httplib.txt` |
| nlohmann/json | `MIT` | `engine/nlohmann-json.txt` |
| Wuffs | `MIT` and `Apache-2.0` | `engine/wuffs.txt` |
| miniaudio | Public domain or `MIT-0` | `engine/miniaudio.txt` |
| sha256, xxHash, rotate-bits | Public domain, `BSD-2-Clause`, `MIT` | `engine/sha256.txt`, `engine/xxhash.txt`, `engine/rotate-bits.txt` |
| sha1, subprocess.h | Public domain | No notice required |
| llama.cpp web interface | `MIT`, plus the bundled npm packages | `engine/llama-ui.txt` |

> **To complete before a public release.** The official file contains the llama.cpp web interface. Ludoglot turns it off with `--no-ui`, but the code stays in the binary. The notices of the interface's individual npm packages have not been collected yet, and one of them, `@ggml-org/llama-brand`, also declares `CC-BY-NC-4.0`. The cleanest solution is to build `llama-server` without the interface.

### Python 3.12, from `python-build-standalone` through `uv`

| Component | License | Text |
|---|---|---|
| CPython | `PSF-2.0` | `python/cpython.txt` |
| Code incorporated in CPython | In the text | `python/cpython-incorporated.rst` |
| OpenSSL 3 | `Apache-2.0` | `python/openssl-3.txt` |
| SQLite | Public domain | `python/sqlite.txt` |
| bzip2, liblzma, libffi, Expat, mpdecimal | In the texts | `python/bzip2.txt`, `python/liblzma.txt`, `python/libffi.txt`, `python/expat.txt`, `python/mpdecimal.txt` |

zlib, libedit, ncurses and the Apple frameworks (SwiftUI, AppKit, CoreGraphics, Vision, Carbon) are provided by macOS and are not included.

---

## 5. Optional external services and CLIs

When the user explicitly chooses an external service (Google Translate, Google Gemini API, Anthropic Claude API, OpenAI API, or an OpenAI-compatible server such as Ollama) or a local CLI (`codex`, `claude`), its use is governed by the licenses, terms of service and any costs of that provider. None of this software is included in the repository or the packages.

---

## 6. Logo

The **Ludoglot** mark and wordmark in `assets/` were drawn for the project. The line in the social preview (`assets/social-preview.svg` and `.png`) uses the outlines of **Noto Sans Regular** (`OFL-1.1`, [source](https://github.com/notofonts/latin-greek-cyrillic)). The font file is not included.
