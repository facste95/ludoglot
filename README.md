<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo-light.svg" alt="Ludoglot" width="420">
  </picture>
</p>

<p align="center">
  Traduce il testo dei giochi direttamente sullo schermo, nel punto in cui compare.<br>
  Per <b>Steam Deck</b> e <b>Mac con Apple Silicon</b>.
</p>

Ludoglot legge il testo inglese di un gioco offline, lo traduce e lo riscrive al posto dell'originale, con i colori del gioco. Per impostazione predefinita OCR e traduzione girano sul tuo dispositivo. Dopo aver scaricato il modello puoi giocare senza connessione.

> [!WARNING]
> **Versione di prova.** L'app per Mac è stata provata con *Disco Elysium* e *Writ of Flight*. Il plugin per Steam Deck è stato provato solo in simulazione, mai su una console reale.

## Cosa fa

- **Traduce sul posto.** Dialoghi, scelte e menu restano dove li ha messi il gioco. Le righe di una battuta vengono tradotte insieme.
- **Funziona in locale.** Il modello iniziale, Hy-MT3 1.8B, pesa circa 1,35 GB e non richiede chiavi o abbonamenti.
- **Legge quando vuoi tu.** A comando, dopo ogni pulsante premuto oppure a intervalli regolari.
- **Riconosce le schermate.** Con **Deep analysis** un modello impara la disposizione di una schermata una volta sola. Dalla volta dopo basta il dispositivo.
- **Rispetta i tuoi termini.** Ogni gioco ha un glossario per nomi, luoghi e parole da non tradurre.
- **Accetta altri servizi.** Google Translate, Gemini, Claude, OpenAI, server compatibili come Ollama e le CLI `codex` e `claude`. Sono facoltativi e chiedono il consenso a ogni sessione.

Traduce dall'inglese a italiano, spagnolo, francese, tedesco, portoghese, olandese, polacco, turco, giapponese e coreano. L'interfaccia è in inglese.

L'elenco completo è in [Funzioni, limiti e privacy](docs/FUNZIONI.md). Le modifiche di ogni versione sono nelle [Novità](CHANGELOG.md).

## Installazione

I pacchetti pubblicati si trovano nella pagina [Releases](../../releases). Se è vuota, puoi [compilarli dal sorgente](#sviluppo).

| Dispositivo | File | Requisiti |
|---|---|---|
| Mac | `Ludoglot-macOS-arm64.zip` | Apple Silicon, macOS 14 o successivo |
| Steam Deck | `Ludoglot.zip` | [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) già installato |

`SHA256SUMS` contiene le impronte dei due archivi. Per controllarne uno esegui `shasum -a 256 <file>` e confronta il risultato.

### Mac

1. Estrai lo ZIP e sposta **Ludoglot.app** in Applicazioni.
2. Apri l'app. È firmata ad hoc e non è notarizzata da Apple, quindi macOS può bloccarla. In quel caso vai in **Impostazioni di Sistema → Privacy e sicurezza** e scegli **Apri comunque**.
3. Concedi il permesso **Screen Recording**, che serve a leggere la finestra del gioco.
4. In **Modes** installa **Hy-MT3 1.8B**.
5. In **Window** scegli la finestra del gioco, spunta **Allow reading** e premi **Start**.
6. Riporta il gioco in primo piano.

Se qualcosa non va, la [guida Mac](docs/PROVA-MAC.md) spiega permessi, scorciatoie e messaggi di errore.

### Steam Deck

1. Copia `Ludoglot.zip` sul Deck.
2. In Gaming Mode apri Decky, attiva la modalità sviluppatore e scegli **Install Plugin from ZIP**.
3. Avvia un gioco offline e apri **Ludoglot** dal menu Quick Access (`...`).
4. In **Installation on this Deck** installa **Hy-MT3 1.8B**.
5. Attiva **Confirm offline play**, premi **Start** e chiudi il menu.

Fai la prima prova senza progressi non salvati. Su alcune versioni di SteamOS la cattura dello schermo può rendere instabile Gamescope ([#2641](https://github.com/ValveSoftware/gamescope/issues/2641)). I dettagli sono nella [guida Steam Deck](docs/PROVA-DECK.md).

## Limiti

- **Solo giochi offline.** La lettura continua dei giochi online non è supportata e *Path of Exile 2* è bloccato.
- **Il gioco non viene toccato.** Ludoglot non legge la memoria o i file del gioco e non invia comandi.
- **La traduzione può sbagliare.** OCR e modelli possono confondere parole, genere o tono.
- **Windows e Linux desktop** non sono disponibili.

## Privacy

Con il modello locale il testo e le immagini restano sul dispositivo. Il testo dei dialoghi e le immagini non vengono salvati, a meno che tu non attivi la cache delle traduzioni su Mac, che conserva solo testo tradotto. Se scegli un servizio esterno, Ludoglot indica a chi invierà i dati e chiede consensi separati per testo e immagini. Le chiavi API restano in memoria e non vengono scritte nei profili. Vedi i [dettagli](docs/FUNZIONI.md#privacy-consensi-e-servizi-esterni).

## Sviluppo

Un nucleo Python condiviso gestisce OCR, traduzione e disposizione del testo.

| Cartella | Contenuto |
|---|---|
| `py_modules/translate_game/` | Nucleo comune |
| `main.py`, `src/` | Plugin Decky, backend e pannello |
| `macos/` | App SwiftUI e AppKit |
| `tests/`, `macos/tests/` | Test automatici |

Servono **Node.js 26** e [**uv**](https://docs.astral.sh/uv/), che prepara Python 3.12 con `ruff` e `mypy`.

```bash
npm ci
npm run check
```

`npm run check` esegue lint, controllo dei tipi e test, poi lascia il plugin in `out/Ludoglot.zip`. Per l'app Mac servono anche gli Xcode Command Line Tools e l'archivio `llama.cpp` indicato nella [guida Mac](docs/PROVA-MAC.md#1-compilazione-locale-e-test-automatico).

```bash
bash macos/build.sh /percorso/di/llama-b13604-bin-macos-arm64.tar.gz
```

### Pubblicare una versione

1. Aggiorna il numero con `npm version <versione> --no-git-tag-version` e cambialo anche in `macos/build.sh`, dove va aumentato `CFBundleVersion`.
2. In `CHANGELOG.md` aggiungi la sezione `## <versione>`.
3. Prova l'app su un Mac con `bash macos/test.sh`. Questo test usa lo schermo e il modello, quindi non gira su GitHub.
4. Fai commit, poi crea e invia il tag `v<versione>`.

GitHub Actions controlla che i numeri coincidano, esegue i test, compila i due pacchetti e prepara una release in **bozza**. Diventa pubblica solo quando premi **Publish release**. Per una prova senza release avvia a mano il workflow **Release**.

## Licenza

Il codice di Ludoglot è distribuito con licenza [MIT](LICENSE). Librerie, motore e modelli hanno le proprie licenze, elencate in [Componenti di terze parti](THIRD_PARTY.md).
