# Componenti di terze parti e licenze

Questo documento elenca le dipendenze verificate nel lockfile, gli artefatti scaricati su richiesta dall'utente e i componenti inclusi nell'app per macOS.

**Licenza di Ludoglot:** `MIT`, nel file [LICENSE](LICENSE). I componenti elencati sotto mantengono le proprie licenze.

---

## 1. Pacchetti runtime del plugin Decky (`package-lock.json`)

| Pacchetto | Versione | Licenza | Uso | Origine ufficiale |
|---|---|---|---|---|
| `@decky/api` | `1.2.0` | `LGPL-2.1` | Incluso nel bundle `dist/index.js` | [GitHub](https://github.com/SteamDeckHomebrew/loader-api) · [npm tarball](https://registry.npmjs.org/@decky/api/-/api-1.2.0.tgz) |
| `@decky/ui` | `5.0.4` | `LGPL-2.1` | Fornito a runtime da Decky Loader | [GitHub](https://github.com/SteamDeckHomebrew/decky-frontend-lib) · [npm tarball](https://registry.npmjs.org/@decky/ui/-/ui-5.0.4.tgz) |

- **React** è fornito a runtime dall'ambiente Steam / Decky Loader e non è incluso nel bundle.
- Il layout del plugin prende a riferimento [decky-plugin-template](https://github.com/SteamDeckHomebrew/decky-plugin-template) (`BSD-3-Clause`).

### Avviso LGPL-2.1 per `@decky/api` e `@decky/ui`

Ludoglot utilizza le librerie `@decky/api` (`1.2.0`) e `@decky/ui` (`5.0.4`), rilasciate sotto licenza **GNU Lesser General Public License v2.1** (`LGPL-2.1`). Il testo integrale della licenza è riportato in [docs/LGPL-2.1.txt](docs/LGPL-2.1.txt).

Poiché `dist/index.js` incorpora `@decky/api`, chi riceve il pacchetto può ottenere il sorgente della libreria dai collegamenti ufficiali sopra (npm / GitHub), modificare o sostituire `@decky/api` nel repository e ricompilare `dist/index.js` e lo ZIP del plugin (`out/Ludoglot.zip`) con:

```bash
npm ci
npm run package
```

---

## 2. Dipendenze di sviluppo e build (`package-lock.json` e `package.json`)

Nessuna di queste dipendenze viene distribuita nello ZIP del plugin.

| Strumento | Versione | Licenza | Note |
|---|---|---|---|
| `@decky/rollup` | `1.0.2` | `BSD-3-Clause` | Preset Rollup per plugin Decky |
| `rollup` | `4.71.1` | `MIT` | Bundler frontend |
| `typescript` | `5.9.3` | `Apache-2.0` | Compilatore e controllo tipi |
| `@types/react` | `19.1.1` | `MIT` | Definizioni di tipo React |
| `@biomejs/biome` | `2.6.10` | `MIT OR Apache-2.0` | Linter frontend |
| `tslib` | `2.9.1` | `0BSD` | Helper TypeScript di build |
| `ruff` | `0.17.8` | `MIT` | Linter/formatter Python via `uv` |
| `mypy` | `2.5.0` | `MIT` | Controllo tipi Python via `uv` |

Le dipendenze indirette di sviluppo presenti in `package-lock.json` risultano rilasciate con licenze `MIT`, `ISC`, `BlueOak-1.0.0`, `0BSD`, `Apache-2.0`, `BSD-3-Clause` e `MIT OR Apache-2.0`.

---

## 3. Artefatti scaricati su richiesta dall'utente (non inclusi nello ZIP Decky)

Lo ZIP del plugin (`out/Ludoglot.zip`) non contiene binari nativi né pesi di modelli. Quando l'utente avvia un'installazione locale, il programma scarica i file fissati nel catalogo direttamente dalle origini ufficiali e ne verifica dimensione e SHA-256.

### Motore e OCR per Steam Deck (Linux x86_64)

| Componente | Versione / Revisione | Licenza | Dimensione | SHA-256 | Origine |
|---|---|---|---|---|---|
| `llama-b13604-bin-ubuntu-x64.tar.gz` | `llama.cpp b13604` | `MIT` | `24.796.188` byte (~24,8 MB; ~88 MB estratti) | `67a0d80fd05b0deaaf26825eeae23508dc96aef8083047dd6e8029b0a859fd49` | [Release b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604) |
| `tesseract.x86_64` | `5.5.6` (build statica di terze parti) | `Apache-2.0` (Tesseract; verificare le librerie statiche incorporate prima di qualsiasi distribuzione) | `13.318.456` byte (~13,3 MB) | `887f6ead680ac1a875dea0d9a7afbdef4231ae44af06e8bdad3dbb3e44e3dbd8` | [DanielMYT/tesseract-static](https://github.com/DanielMYT/tesseract-static/releases/tag/tesseract-5.5.6) |
| `eng.traineddata` | `tessdata_fast` rev. `8741641` | `Apache-2.0` | `4.113.088` byte (~4,1 MB) | `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2` | [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |

### Modelli locali GGUF (Steam Deck e macOS)

| ID | File | Licenza | Dimensione | SHA-256 | Origine |
|---|---|---|---|---|---|
| `hy-mt3` | `Hy-MT3-1.8B-Q4_K_M.gguf` | `Apache-2.0` | `1.348.432.160` byte (~1,35 GB) | `bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942` | [tencent/Hy-MT3-1.8B-GGUF](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF) |
| `qwen3` | `Qwen3-0.6B-Q8_0.gguf` | `Apache-2.0` | `639.446.688` byte (~639 MB) | `9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031` | [Qwen/Qwen3-0.6B-GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) |
| `qwen3-1.7b` | `Qwen3-1.7B-Q8_0.gguf` | `Apache-2.0` | `1.834.426.016` byte (~1,83 GB) | `061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a` | [Qwen/Qwen3-1.7B-GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) |
| `qwen3-4b` | `Qwen3-4B-Q4_K_M.gguf` | `Apache-2.0` | `2.497.280.256` byte (~2,50 GB) | `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5` | [Qwen/Qwen3-4B-GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF) |
| `gemma4-e2b` | `gemma-4-E2B_q4_0-it.gguf` | `Apache-2.0` | `3.349.516.256` byte (~3,35 GB) | `fa401b55b07ee70a54c6dae3903c783a6e65064312529ea57175cb5f8dec6634` | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |
| `gemma-vision` (proiettore) | `gemma-4-E2B-it-mmproj.gguf` | `Apache-2.0` | `986.833.664` byte (~987 MB; `4.336.349.920` byte con il modello testo) | `021059cce659fe7f9170d5599761d7bbaf644b798dab9503aca30dc43e6beb14` | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |

> **Nota sui modelli aggiuntivi (`qwen3-1.7b` e `qwen3-4b`):** sono stati verificati solo i metadati ufficiali su Hugging Face (origine, licenza `Apache-2.0`, dimensioni e SHA-256). I pesi non sono inclusi nel repository e non sono stati scaricati o collaudati in esecuzione durante lo sviluppo.

---

## 4. App per macOS Apple Silicon (`macos/build.sh`)

`Ludoglot.app` contiene i componenti seguenti. I testi delle licenze sono in [macos/licenses](macos/licenses) e vengono copiati in `Ludoglot.app/Contents/Resources/licenses/`.

### Motore, da `llama-b13604-bin-macos-arm64.tar.gz`

`llama-server` e le sue librerie provengono senza modifiche dalla [release ufficiale b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604), verificata con SHA-256 `6f1b5a131eb41899f116b56f26fb7d41853b9eafc8d960d6f9e5231b8c109b9a`.

| Componente | Licenza | Testo |
|---|---|---|
| llama.cpp e ggml | `MIT` | `engine/llama.cpp.txt` |
| BoringSSL `0.20261208.0` | `Apache-2.0` e altre, nel testo | `engine/boringssl.txt` |
| cpp-httplib | `MIT` | `engine/cpp-httplib.txt` |
| nlohmann/json | `MIT` | `engine/nlohmann-json.txt` |
| Wuffs | `MIT` e `Apache-2.0` | `engine/wuffs.txt` |
| miniaudio | Pubblico dominio o `MIT-0` | `engine/miniaudio.txt` |
| sha256, xxHash, rotate-bits | Pubblico dominio, `BSD-2-Clause`, `MIT` | `engine/sha256.txt`, `engine/xxhash.txt`, `engine/rotate-bits.txt` |
| sha1, subprocess.h | Pubblico dominio | Nessun avviso richiesto |
| Interfaccia web di llama.cpp | `MIT`, più i pacchetti npm inclusi | `engine/llama-ui.txt` |

> **Da completare prima di una release pubblica.** Il file ufficiale contiene l'interfaccia web di llama.cpp. Ludoglot la disattiva con `--no-ui`, ma il codice resta nel binario. Gli avvisi dei singoli pacchetti npm dell'interfaccia non sono ancora raccolti e uno di essi, `@ggml-org/llama-brand`, dichiara anche `CC-BY-NC-4.0`. La soluzione più pulita è compilare `llama-server` senza interfaccia.

### Python 3.12, da `python-build-standalone` tramite `uv`

| Componente | Licenza | Testo |
|---|---|---|
| CPython | `PSF-2.0` | `python/cpython.txt` |
| Codice incorporato in CPython | Nel testo | `python/cpython-incorporated.rst` |
| OpenSSL 3 | `Apache-2.0` | `python/openssl-3.txt` |
| SQLite | Pubblico dominio | `python/sqlite.txt` |
| bzip2, liblzma, libffi, Expat, mpdecimal | Nei testi | `python/bzip2.txt`, `python/liblzma.txt`, `python/libffi.txt`, `python/expat.txt`, `python/mpdecimal.txt` |

zlib, libedit, ncurses e i framework Apple (SwiftUI, AppKit, CoreGraphics, Vision, Carbon) sono forniti da macOS e non sono inclusi.

---

## 5. Servizi esterni e CLI facoltativi

Quando l'utente sceglie esplicitamente un servizio esterno (Google Gemini API, Anthropic Claude API, OpenAI API, server compatibile OpenAI come Ollama) oppure una CLI locale (`codex`, `claude`), l'uso resta regolato dalle licenze, dalle condizioni di servizio e dagli eventuali costi del rispettivo fornitore. Nessuno di questi software è incluso nel repository o nei pacchetti.

---

## 6. Logo

Il marchio e la scritta **Ludoglot** in `assets/` sono disegnati per il progetto. La frase nell'anteprima social (`assets/social-preview.svg` e `.png`) usa i contorni di **Noto Sans Regular** (`OFL-1.1`, [origine](https://github.com/notofonts/latin-greek-cyrillic)). Il file del font non è incluso.
