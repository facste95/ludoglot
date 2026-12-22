# Guida di prova su macOS Apple Silicon

App nativa locale di prova per **Mac Apple Silicon (`arm64`) con macOS 14 o successivo**, firmata ad hoc. Usa lo stesso nucleo Python del plugin Steam Deck collegato tramite pipe private, cattura la singola finestra scelta con CoreGraphics e legge il testo inglese in memoria con Apple Vision.

> **Stato attuale:** l'unica verifica reale eseguita finora su macOS è il flusso **offline con Apple Vision + Hy-MT3 1.8B** (oltre ai test automatici sintetici). Nessuna prova reale è ancora stata eseguita su API cloud (Gemini, Claude, OpenAI, server compatibili remoti), CLI reali (Codex, Claude Code), Qwen3 o Gemma 4. Questa build è solo per uso locale e non è destinata a ridistribuzione.

---

## Prova con la versione pronta

Se hai già **TranslateGame.app**, puoi saltare la compilazione. Scegli una finestra in **Finestra**, imposta **In basso** per i sottotitoli o **Intera finestra** per una pagina e controlla che la traduzione usi Hy-MT3 in italiano. Verifica i permessi indicati sotto, conferma la lettura, premi **Avvia** e riporta il gioco o la pagina in primo piano. Prova con due frasi successive. Premi **⌃⌥T** per fermare la sessione.

Questa versione usa una funzione CoreGraphics deprecata da Apple. L'acquisizione può fallire su versioni future di macOS o con finestre protette. Se la prima lettura è lenta, attendi il caricamento di Vision e del modello.

## 1. Compilazione locale e test automatico

### Prerequisiti
- Mac Apple Silicon (`arm64`) con **macOS 14+** e Xcode Command Line Tools (`clang`, `swiftc`, `codesign`).
- `uv` con Python **3.12** gestito disponibile localmente (`uv python find --offline --managed-python 3.12`).
- Archivio ufficiale macOS arm64 di `llama.cpp` **b13604**: `llama-b13604-bin-macos-arm64.tar.gz` ([Release b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604)). Lo script verifica obbligatoriamente lo SHA-256 `6f1b5a131eb41899f116b56f26fb7d41853b9eafc8d960d6f9e5231b8c109b9a`.

### Compilazione (`macos/build.sh`)

```bash
bash macos/build.sh /percorso/di/llama-b13604-bin-macos-arm64.tar.gz
```

Lo script compila l'app SwiftUI/AppKit, incorpora Python 3.12 standalone da `uv` e `llama-server` arm64 (con librerie `.dylib` e `LICENSE`), applica la firma **ad hoc** (`codesign --sign -`) senza aggirare le protezioni di macOS, e genera:
- `out/TranslateGame.app`
- `out/TranslateGame-macOS-arm64.zip`

### Test automatico locale (`macos/test.sh`)

```bash
bash macos/test.sh
```

- Richiede che `Hy-MT3-1.8B-Q4_K_M.gguf` sia **già installato** in `~/Library/Application Support/TranslateGame/models/` (non scarica nuovi pesi).
- Legge solo una finestra sintetica creata dal processo di test e verifica modelli, consensi, filtro *Path of Exile 2*, divisione in pagine, Vision OCR, traduzione con Hy-MT3, overlay e arresto.

---

## 2. Permessi di macOS e isolamento

TranslateGame non aggira alcuna protezione di macOS e non apre porte di rete in ascolto.

1. Apri `TranslateGame.app` dalla consegna o dalla cartella `out` se l'hai compilata.
2. Se il permesso di registrazione schermo non è concesso, nella scheda **Finestra** compare **Richiedi permesso**.
3. Clicca **Richiedi permesso**: macOS apre **Impostazioni di Sistema → Privacy e sicurezza → Registrazione schermo e audio di sistema**.
4. Abilita **TranslateGame** e **riapri l'app** affinché macOS applichi il permesso.

Garanzie di isolamento:
- Viene acquisita **solo la finestra selezionata** (`CGWindowListCreateImage` sul singolo ID finestra), mai il desktop intero né altre applicazioni.
- Quando cambi applicazione, la lettura va in pausa e l'overlay scompare.
- L'overlay non intercetta mouse né tastiera (`ignoresMouseEvents`) ed è escluso dalla cattura schermo (`sharingType = .none`).
- *Path of Exile 2* (e finestre senza titolo `PathOfExile` / `Wine`) non compaiono nell'elenco.
- La chiusura della finestra scelta, la sospensione del Mac o la chiusura dell'app fermano automaticamente la sessione e il processo del modello.

---

## 3. Uso dell'app

### Scheda Finestra
- **Finestra o gioco:** scegli la finestra da leggere (usa **Aggiorna elenco** se l'hai aperta dopo).
- **Profilo del glossario:**
  - `Senza profilo`: adatto a finestre o pagine generiche; non salva glossario, stili né opzioni su disco.
  - `Automatico · <App>`: disponibile per giochi riconoscibili (es. app Steam con AppID o titoli riconosciuti).
  - `Scegli per nome`: consente di creare o richiamare un profilo salvato dal menu **Profili salvati**.
- **Lingue:** partenza `Inglese`, 10 lingue di arrivo selezionabili.
- **Sottotitoli:** area da leggere (`In alto`, `Al centro`, `In basso`, `Intera finestra`), posizione traduzione (`In alto`, `In basso`), opzione **Attendi 5 secondi** (disattivabile per avvio a 0 s).
- **Pagine lunghe:** testi molto lunghi (ad es. con `Intera finestra`) vengono suddivisi in pagine fino a ~340 caratteri e mostrati a rotazione ogni ~10 secondi finché la schermata sorgente resta invariata.

### Scorciatoia globale `Ctrl+Option+T` (`⌃⌥T`)
- Se la traduzione è **attiva**: la ferma.
- Se è **ferma e pronta** (finestra scelta e conferme già spuntate): la avvia.
- Altrimenti: porta in primo piano la finestra di TranslateGame.

### Scheda Modelli
- **Traduzione** e **Analisi del contesto** (predefinita `Disattivata`) accettano indipendentemente:
  - **Su questo Mac:** `Hy-MT3 1.8B` (~1,35 GB, solo traduzione), `Qwen3 0.6B` (~639 MB), `Gemma 4 E2B` (~3,35 GB). Più modelli locali contemporanei sono ammessi, ma aumentano il consumo di memoria.
  - **Google Gemini**, **Anthropic Claude**, **OpenAI**, **Compatibile OpenAI** (Ollama incluso): chiave/token in `SecureField` **solo in memoria** (svuota il campo per rimuoverla); **Carica modelli** contatta il servizio anche prima di `Avvia` senza inviare dialoghi; elenco eventualmente incompleto e ID modello inseribile a mano. HTTP ammesso solo su `localhost`/IP privati senza token; altrimenti serve HTTPS.
  - **Codex CLI** e **Claude Code CLI:** usano l'installazione locale già autenticata nei percorsi standard (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, `/usr/bin`), senza token e con selettore **Ragionamento** (`Predefinito`, `low`, `medium`, `high`, `xhigh`). Nessuna garanzia su abbonamento, costi o log di terze parti; Codex riceve un PNG temporaneo privato rimosso a fine chiamata.
  - **Unisci alla traduzione** (solo per Analisi del contesto): una sola risposta strutturata dal traduttore (non disponibile con `Hy-MT3` locale).
- **Installazione su questo Mac:** il motore `llama-server` è già incluso nell'app. Da qui scarichi (con verifica SHA-256) o verifichi i soli pesi richiesti, compreso `Gemma 4 E2B + visione` (`986.833.664` byte di proiettore + ~3,35 GB di modello testo) se attivi l'analisi grafica locale.

### Scheda Analisi e tempi
- **Analisi narrativa:** attiva quando il servizio di analisi non è `Disattivata`. Opzioni indipendenti: personaggi e relazioni, ambientazione, aggiorna contesto, analizza glossario, suggerisci nuovi termini, aggiungi automaticamente i suggerimenti, coerenza dei termini, tono e registro, revisione linguistica. Le note narrative restano solo in memoria (max 400 caratteri) e le regole del glossario prevalgono sempre.
- **Frequenza e attesa massima:** imposta intervallo minimo (`ms min.`) e timeout (`s max.`) per `OCR`, `Traduzione`, `Narrativa` e `Grafica`. Contenuti invariati non generano richieste ripetute.

### Scheda Grafica
- **Modalità:** `Sottotitoli` (predefinita), `Overlay adattivo`, `Sostituzione visiva`.
  - La sostituzione visiva è prudente (richiede confidenza `>= 0,9` e spazio sufficiente nella regione); in caso contrario ripiega automaticamente su overlay adattivo o sottotitoli.
- **Modello visivo e Stili:** configurabili solo fuori dalla modalità `Sottotitoli`. Consenso immagini separato se il modello visivo è esterno o CLI. Nessuna immagine viene salvata nel profilo.
- A sessione attiva: pulsante **Analizza schermata adesso** (eseguito appena torni alla finestra scelta) ed editor **Correggi stili** per modificare carattere, allineamento, dimensione, colori e coordinate della regione (`Applica correzione`) o azzerare il layout (`Ripristina layout`).

### Scheda Glossario
- Disponibile quando è selezionato un profilo (automatico o manuale).
- Mostra eventuali **Aggiungi dai suggerimenti** prodotti dall'analisi narrativa.
- Permette di aggiungere, modificare ed eliminare termini (`Conserva originale` oppure `Traduzione fissa`, max 100 regole da 160 caratteri), con salvataggio manuale (**Salva** / `⌘S`).

### Barra di sessione (in basso)
- Conferma obbligatoria: **Autorizzo la lettura della finestra scelta. Per i giochi, confermo la partita offline.**
- Consensi separati per sessione (quando presenti ruoli esterni/CLI): invio del testo e invio di immagini. Si azzerano a ogni cambio di impostazioni o profilo e dopo `Avvia`.
- **Avvia** / **Ferma** (`⌘↩`).

---

## 4. Percorsi di archiviazione su macOS e rimozione

- **App:** `out/TranslateGame.app` (o la posizione in cui l'hai spostata).
- **Modelli locali:** `~/Library/Application Support/TranslateGame/models/`
- **Profili (glossari, preferenze funzionali senza credenziali/consensi, stili salvati):** `~/Library/Application Support/TranslateGame/profiles/<sha256-del-profilo>/` (`1-<lingua>.json`, `options.json`, `styles.json`).
- **Nomi dei profili manuali:** `UserDefaults` del bundle `it.translategame.desktop` (chiave `namedProfiles`).

I profili non salvano mai chiavi API, token, indirizzi base né consensi. Per rimuovere l'app e i suoi dati, chiudi `TranslateGame` e sposta nel Cestino dal Finder `TranslateGame.app` e la cartella `~/Library/Application Support/TranslateGame/`.

---

## 5. Checklist rapida di collaudo locale

- [ ] Build riuscita con archivio `b13604` verificato (`bash macos/build.sh ...`).
- [ ] `bash macos/test.sh` superato con `Hy-MT3` già installato (`STOP OK`).
- [ ] Permesso registrazione schermo concesso e finestra scelta rilevata in **Finestra**.
- [ ] Prova offline con `Hy-MT3`: avvio, 2 frasi diverse tradotte, cambio applicazione (overlay scompare), ritorno, `Ferma` e scorciatoia `⌃⌥T`.
- [ ] Prova `Senza profilo`, profilo manuale (salvataggio/richiamo glossario) e pagine lunghe (`Intera finestra`).
- [ ] Verifica blocco `Avvia` senza consenso testo/immagini con provider esterni o CLI (usando solo chiavi fittizie) e azzeramento delle chiavi al cambio provider/indirizzo.
- [ ] Con `Overlay adattivo` / `Sostituzione visiva`: verifica pulsante `Analizza schermata adesso`, correzione stile e `Ripristina layout`.
