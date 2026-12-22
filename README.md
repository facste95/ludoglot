# TranslateGame

Strumento locale di prova per tradurre in tempo reale il testo inglese a schermo di giochi offline, con un solo nucleo Python condiviso tra due interfacce:

- **Steam Deck (Decky Loader)** in Gaming Mode tramite pacchetto ZIP locale (`out/TranslateGame.zip`).
- **macOS Apple Silicon (macOS 14+)** tramite app nativa locale firmata ad hoc (`out/TranslateGame.app`).

> **Solo prova locale.** Questo repository non è pronto per distribuzione pubblica né per il Decky Store. Per il codice di TranslateGame non è ancora stata scelta una licenza.

## Prima prova

Sul Mac apri **TranslateGame.app** nella cartella di consegna. Per Vespro scegli la sua finestra, lascia la traduzione locale in italiano, conferma la lettura, premi **Avvia** e torna al gioco. Per un documento scegli **Senza profilo** e **Intera finestra**. Su Steam Deck usa lo ZIP **TranslateGame.zip**. Le due guide in fondo descrivono i passaggi.

## Stato delle verifiche

- **Steam Deck fisico:** non ancora testato su hardware reale. I test automatici sintetici e la prova locale su Mac sono separati dal collaudo su Steam Deck.
- **macOS Apple Silicon:** eseguiti test automatici sintetici e una prova reale locale **solo offline con Apple Vision + Hy-MT3 1.8B**.
- **Provider esterni, CLI e altri modelli locali:** nessuna verifica reale ancora eseguita su Google Gemini, Anthropic Claude, OpenAI, server compatibili remoti, Codex CLI, Claude Code CLI, Qwen3 o Gemma 4.

## Cosa fa oggi

- **Giochi offline e, su Mac, anche finestre generiche.** la sessione parte solo dopo conferma esplicita. Non legge memoria o file del gioco e non invia input. *Path of Exile 2* (Steam AppID `2694490`) è bloccato.
- **Lingue:** partenza inglese (`en`); dieci lingue di arrivo selezionabili (`it`, `es`, `fr`, `de`, `pt`, `nl`, `pl`, `tr`, `ja`, `ko`).
- **Predefinito locale e offline:** traduzione sul dispositivo con `llama.cpp` `b13604` e modelli GGUF scaricati su richiesta da Hugging Face con controllo di dimensione e SHA-256 (`Hy-MT3 1.8B` predefinito, `Qwen3 0.6B`, `Gemma 4 E2B` sperimentale, più il proiettore opzionale `Gemma 4 E2B + visione` da `986.833.664` byte per l'analisi grafica locale). Su Deck è disponibile anche l'installazione **Solo OCR** (`ocr-only`) se nessun ruolo usa un modello locale. Si possono usare più modelli locali insieme, con maggiore consumo di memoria.
- **Provider opzionali per ruolo:** **Traduzione**, **Analisi del contesto** e **Analisi grafica** sono configurabili in modo indipendente con modello locale, **Google Gemini**, **Anthropic Claude**, **OpenAI**, **Compatibile OpenAI** (incluso Ollama), oppure le CLI locali già installate e autenticate **Codex CLI** (`codex`) e **Claude Code CLI** (`claude`). Nessun failover automatico verso altri servizi.
- **Analisi narrativa (disattivata per default):** può essere disattivata, unita alla traduzione (`Unisci alla traduzione`, non disponibile con `Hy-MT3` locale) oppure eseguita in background con un riepilogo volatile in RAM (fino a 400 caratteri, può saltare battute se occupata). Offre opzioni indipendenti (personaggi, ambientazione, contesto, glossario, suggerimenti, inserimento automatico facoltativo, coerenza, tono, revisione). Le regole del glossario hanno sempre la precedenza.
- **Analisi grafica e modalità di visualizzazione (predefinita `Sottotitoli`):** supporta `Sottotitoli` (classico), `Overlay adattivo` e `Sostituzione visiva` prudente (solo testi brevi ad alta confidenza nella fascia letta; se non rientra ripiega su overlay adattivo o sottotitoli; su Deck sospende la cattura per 3,6 s e riprende dopo breve pulizia per evitare di rileggere l'overlay). L'analisi grafica parte dal pulsante manuale a sessione attiva o in automatico al cambio layout, permette di correggere o ripristinare gli stili e salva nel profilo solo i dati di stile se richiesto. Per le immagini con Codex CLI vedi la nota sotto.
- **Tempi e anti-ripetizione:** intervallo minimo (ms) e timeout massimo (s) configurabili per OCR, traduzione, narrativa e grafica; le battute invariate non generano nuove richieste e le risposte obsolete vengono scartate.
- **Profili e glossario:** profilo automatico (per giochi identificabili), manuale per nome/AppID oppure `Senza profilo` (nessun dato persistito). Il glossario salva fino a 100 regole per profilo e lingua (conserva originale o traduzione fissa, max 160 caratteri per campo). I profili non salvano mai chiavi API, indirizzi base né consensi.

La prima versione tratta il testo letto come un blocco. Se ci sono più aree, sceglie lo stile della regione più adatta. Non sostituisce simultaneamente tutte le scritte dello schermo.

## Privacy, consensi e servizi esterni

- **Modalità locale predefinita:** dopo l'installazione dei file locali, la traduzione funziona senza rete e senza salvare dialoghi o schermate su disco o nei log.
- **Consensi separati per sessione:** l'invio di testo e l'invio di immagini richiedono conferme distinte, valide per una sola sessione e azzerate a ogni modifica. Le API e le CLI possono generare costi e seguono i termini del rispettivo fornitore.
- **Chiavi solo in RAM:** le chiavi API e i token restano solo in memoria fino allo scaricamento del plugin, alla chiusura dell'app o allo svuotamento del campo. Non vengono salvati su disco, nei profili o negli URL. Non c'è garanzia che componenti di terze parti (Decky o Steam) non registrino log locali: nelle prove iniziali usa solo chiavi fittizie.
- **`Carica modelli`:** contatta il provider scelto anche prima di `Avvia`, senza inviare dialoghi. L'elenco restituito può essere incompleto; puoi sempre scrivere l'ID del modello a mano verificandone la compatibilità presso il fornitore.
- **Rete e HTTPS:** i servizi cloud usano endpoint fissi in HTTPS. Per i server compatibili, HTTP è consentito solo su `localhost` o indirizzi IP privati di rete locale **e senza token** (il testo viaggia in chiaro in LAN); fuori dalla rete locale o con token serve HTTPS.
- **CLI esterne (`codex`, `claude`):** usano l'installazione locale già autenticata nei percorsi standard, senza campo token e senza eseguire shell o istruzioni nel testo del gioco. Per l'invio di immagini, Codex riceve un PNG temporaneo in una cartella privata rimosso subito dopo la chiamata. Non c'è garanzia sulla copertura del piano/abbonamento né sull'assenza di log presso i fornitori.

## Documentazione

- [Guida Steam Deck e scheda di collaudo](docs/PROVA-DECK.md) — installazione ZIP locale, fonti e dimensioni, uso con controller, avvisi SteamOS/Gamescope, rimozione e scheda misure in bianco.
- [Guida macOS Apple Silicon](docs/PROVA-MAC.md) — compilazione ad hoc, permessi, scorciatoia `Ctrl+Option+T`, profili, pagine lunghe, percorsi e collaudo locale.
- [Componenti di terze parti e licenze](THIRD_PARTY.md) — dipendenze dal lockfile, artefatti scaricati su richiesta e avvisi LGPL-2.1 ([docs/LGPL-2.1.txt](docs/LGPL-2.1.txt)).

Riferimenti di contesto: [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader), [Gamescope #2641](https://github.com/ValveSoftware/gamescope/issues/2641) e l'esempio video multi-area al [minuto 24:23](https://www.youtube.com/watch?v=L9zU41Y2qB8&t=1463s) (senza pubblicare contenuti di gioco).

## Sviluppo e verifiche locali

Requisiti di sviluppo: **Node.js 26**, **uv** (gestisce Python **3.12** isolato con `ruff` e `mypy` per i controlli) e **Python 3.11+** come target runtime del plugin.

```bash
npm ci
npm run check
```

`npm run check` esegue:
1. Lint TypeScript/JS (`biome`) e Python (`ruff check`, `ruff format --check`).
2. Controllo tipi (`tsc --noEmit` e `mypy`).
3. Bundle frontend (`rollup`) e creazione dello ZIP ripetibile `out/TranslateGame.zip` (`scripts/build_zip.py`).
4. Test automatici JS (`node --experimental-strip-types --test`) e Python (`unittest`), con server, OCR ed eseguibili sintetici.

Per compilare e provare l'app macOS locale vedi [docs/PROVA-MAC.md](docs/PROVA-MAC.md).
