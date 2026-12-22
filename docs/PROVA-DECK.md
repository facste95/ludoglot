# Guida di prova su Steam Deck (Decky Loader)

> **Stato attuale:** nessuna prova fisica su Steam Deck è ancora stata eseguita. I test svolti finora (suite automatica sintetica e prova locale su macOS con Vision + Hy-MT3) sono separati dal collaudo su hardware reale. Nessuna verifica reale è ancora stata eseguita su API cloud, CLI, Qwen3 o Gemma 4.

Questa guida serve per installare e verificare localmente lo ZIP di prova (`out/TranslateGame.zip`) in Gaming Mode, senza modificare SteamOS e senza privilegi di root.

---

## 1. Requisiti, incertezze SteamOS e avvisi prima di iniziare

- **Decky Loader** deve essere già installato separatamente ([SteamDeckHomebrew/decky-loader](https://github.com/SteamDeckHomebrew/decky-loader)). Il plugin non richiede il flag `root` (`"flags": []`).
- **Strumenti attesi su SteamOS:** `pw-dump` (PipeWire con un'unica sorgente `Video/Source` di nome `gamescope` e `keepalive-time`), `gst-launch-1.0` (GStreamer 1.24+ con `pipewiresrc`, `videorate`, `videoscale`, `videoconvert`, `videocrop`, `fdsink`), `/usr/bin/setpriv --pdeathsig KILL`, librerie di sistema compatibili con `llama-server` (`libgomp`, `libssl`, `glibc`) e certificati CA validi per i download HTTPS. La disponibilità esatta può variare tra versioni di SteamOS e va verificata sul dispositivo.
- **Rischio visibilità overlay (`COMPOSITION`):** per mostrare i sottotitoli a pannello chiuso senza rubare il controllo al gioco, il plugin cerca una funzione interna di composizione di Steam (livello notifica). Se un aggiornamento di SteamOS/Steam la cambia o la rimuove, il pannello blocca `Avvia` mostrando `Overlay Steam non disponibile`.
- **Avviso [Gamescope #2641](https://github.com/ValveSoftware/gamescope/issues/2641):** la cattura mantiene una sola connessione PipeWire per sessione invece di riconnettersi a ogni fotogramma. Esegui comunque le prime prove **senza progressi di gioco non salvati**, perché su alcune versioni di SteamOS la chiusura o l'uso di client PipeWire verso Gamescope può provocare instabilità.
- **Prima prova offline:** per il primo collaudo non serve inserire alcuna chiave API reale né configurare CLI.

---

## 2. Installazione locale da ZIP

1. Copia `TranslateGame.zip` dalla cartella di consegna allo Steam Deck, per esempio in `Downloads`. Se parti dal sorgente, `npm ci && npm run check` genera lo stesso pacchetto in `out/`.
2. Passa in **Gaming Mode** e premi il pulsante **Quick Access (`...`)**.
3. Apri **Decky** → icona **Impostazioni** (ingranaggio) → attiva la modalità **Sviluppatore** (Developer).
4. Nella scheda **Sviluppatore**, scegli **Installa plugin da ZIP** (*Install Plugin from ZIP*) e seleziona `TranslateGame.zip`.
5. Apri **TranslateGame** dall'elenco dei plugin di Decky.

---

## 3. Fonti, dimensioni e download su richiesta

Lo ZIP non contiene binari né modelli. Nella sezione **Installazione sul Deck** vedi fonte, dimensione, spazio richiesto (inclusa una riserva di 128 MiB / ~134 MB per estrarre `llama-server`) e spazio libero prima di confermare.

| Scelta | File scaricati | Dimensione download | Origine ufficiale |
|---|---|---|---|
| **Solo OCR** (`ocr-only`) | `tesseract.x86_64` (13,3 MB) + `eng.traineddata` (4,1 MB) | ~17,4 MB | [DanielMYT/tesseract-static](https://github.com/DanielMYT/tesseract-static/releases/tag/tesseract-5.5.6) · [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| **Motore CPU + OCR** (condivisi tra i modelli locali) | `llama-b13604-bin-ubuntu-x64.tar.gz` (24,8 MB; ~88 MB estratti) + OCR (17,4 MB) | ~42,2 MB | [ggml-org/llama.cpp b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604) + OCR sopra |
| **Hy-MT3 1.8B** (predefinito) | `Hy-MT3-1.8B-Q4_K_M.gguf` | ~1,35 GB (`1.348.432.160` byte) | [tencent/Hy-MT3-1.8B-GGUF](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF) |
| **Qwen3 0.6B** | `Qwen3-0.6B-Q8_0.gguf` | ~639 MB (`639.446.688` byte) | [Qwen/Qwen3-0.6B-GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) |
| **Gemma 4 E2B** (sperimentale) | `gemma-4-E2B_q4_0-it.gguf` | ~3,35 GB (`3.349.516.256` byte) | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |
| **Gemma 4 E2B + visione** (opzionale per grafica locale) | `gemma-4-E2B_q4_0-it.gguf` + `gemma-4-E2B-it-mmproj.gguf` (`986.833.664` byte) | ~4,34 GB (`4.336.349.920` byte) | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |

- Ogni file viene controllato tramite **SHA-256** prima di essere usato.
- Un download interrotto o annullato resta inutilizzabile e non sovrascrive una copia valida già installata.
- Dopo l'installazione locale puoi disattivare la rete e tradurre completamente offline.

---

## 4. Uso con controller e impostazioni

Il pannello è progettato per il controller nel menu Quick Access (`...`). La prova fisica è ancora da eseguire. Le impostazioni sono modificabili solo a sessione ferma.

### Avvio base (locale e offline)

1. Avvia un **gioco offline** (*Path of Exile 2*, AppID `2694490`, è escluso).
2. Apri Quick Access (`...`) → **TranslateGame**.
3. In **Lingue** scegli la lingua di arrivo (10 lingue disponibili, predefinita `Italiano`).
4. In **Installazione sul Deck** installa `Hy-MT3 1.8B` (o il modello scelto).
5. In **Sottotitoli** imposta:
   - **Area da leggere:** `In alto`, `Al centro` o `In basso`.
   - **Mostra traduzione:** se leggi in alto o in basso la fascia tradotta viene spostata sul lato opposto per non coprire l'originale; con `Al centro` puoi scegliere `In alto` o `In basso`.
   - **Attendi 5 secondi:** attivo per default (oppure 0 s). Il conteggio parte al clic su `Avvia`; la lettura comincia solo quando il ritardo è trascorso **e** tutti i menu Steam sono chiusi.
6. Attiva **Confermo la partita offline**, premi **Avvia** e chiudi subito il menu Quick Access.
7. Per fermare, riapri Quick Access → **TranslateGame** → **Ferma**. `Ferma` chiude cattura, OCR e processo del modello, svuota l'overlay e mantiene i file scaricati.

### Provider opzionali per Traduzione, Analisi del contesto e Analisi grafica

Puoi configurare ogni ruolo separatamente:

- **Sul Deck (locale):** usa i modelli installati. Se usi più modelli locali insieme (es. `Hy-MT3` per tradurre e `Qwen3` o `Gemma` per analisi/grafica), entrambi vengono caricati in memoria con maggiore consumo di RAM. Per l'analisi narrativa `Hy-MT3` non è selezionabile. Per l'analisi grafica locale viene usato `Gemma 4 E2B + visione`. Se nessun ruolo è locale, puoi installare **Solo OCR**.
- **Google Gemini**, **Anthropic Claude**, **OpenAI** e **Compatibile OpenAI** (incluso Ollama):
  - Inserisci la chiave API (o il token facoltativo) nel campo mascherato. Le credenziali restano **solo in RAM** fino allo scaricamento del plugin o allo svuotamento del campo; non vengono mai salvate su disco, nei profili o negli URL.
  - Per **Compatibile OpenAI** l'indirizzo deve terminare in `/v1` (es. `http://192.168.1.20:11434/v1`). **HTTP** è consentito solo su `localhost` o rete locale privata **senza token** (il testo viaggia in chiaro sulla LAN); con token o fuori LAN è obbligatorio **HTTPS**.
  - **Carica modelli** contatta il provider scelto anche prima di `Avvia`, senza inviare dialoghi. L'elenco può essere incompleto; puoi inserire qualsiasi ID modello valido a mano verificandone la compatibilità presso il provider.
- **Codex CLI** e **Claude Code CLI:**
  - Richiedono l'eseguibile `codex` o `claude` già installato in un percorso standard (`~/.local/bin`, `/usr/local/bin`, `/usr/bin`) e già autenticato. Nessun campo token.
  - Puoi scegliere il livello **Ragionamento** (`Predefinito`, `low`, `medium`, `high`, `xhigh`).
  - Vengono eseguiti in modalità ristretta senza shell o strumenti; per le immagini, Codex riceve un PNG temporaneo in cartella privata rimosso subito dopo la chiamata. Non c'è garanzia su copertura dell'abbonamento, quote, costi o assenza di log presso i fornitori.
- **Consensi per sessione:** con qualsiasi provider esterno o CLI devi attivare **Autorizzo l'invio per questa sessione** (testo) e, se la grafica usa un servizio esterno/CLI, anche **Autorizzo l'invio di immagini**. Entrambi si azzerano a ogni modifica, cambio gioco o riapertura del pannello. Non esiste failover automatico verso altri provider.

### Narrativa, Grafica, Tempi e Profilo glossario

- **Narrativa** (attiva se l'analisi non è `Disattivata`): puoi usare `Unisci alla traduzione` (una sola risposta strutturata dal traduttore, se compatibile) oppure un modello separato in background (riepilogo volatile fino a 400 caratteri, può saltare battute se occupato). Le opzioni (`Personaggi`, `Ambientazione`, `Aggiorna il contesto`, `Analizza il glossario`, `Suggerisci termini`, `Aggiungi automaticamente`, `Coerenza terminologica`, `Tono`, `Revisione`) sono indipendenti. Le proposte compaiono nella sezione **Glossario**; le regole del glossario prevalgono sempre.
- **Aspetto e Analisi grafica:** predefinita su `Sottotitoli`. Con `Overlay adattivo` o `Sostituzione se affidabile` puoi scegliere un modello visivo e le opzioni stile (`Analisi automatica dei nuovi layout`, `Aree`, `Tipi di testo`, `Carattere simile`, `Dimensione`, `Colore`, `Allineamento`, `Posizione`, `Sfondo`, `Salva stili nel profilo`, `Riusa stili`).
  - **Sostituzione prudente:** la sostituzione nella fascia si attiva solo per testi brevi (fino a 50 caratteri) con confidenza alta (`>= 0,9`) e spazio sufficiente; su Deck mette in pausa la cattura per **3,6 s** e nasconde brevemente l'overlay prima di riprendere, così da non rileggere la propria traduzione. Se le condizioni non valgono, ripiega su overlay adattivo o sottotitoli.
  - A sessione attiva compaiono **Stili della partita**: pulsante **Analizza schermata adesso**, modifica manuale dei campi (`Colore #RRGGBB`, `Sfondo #RRGGBB`, `Dimensione`, `Allineamento`, `Carattere`) con **Applica correzione**, e **Ripristina layout**.
- **Tempi:** attiva **Regola frequenza e timeout** per impostare intervallo minimo (ms) e attesa massima (s) di OCR, Traduzione, Narrativa e Grafica.
- **Profilo glossario:** `Automatico · <Gioco>`, `Senza profilo` (non salva regole né stili), oppure un profilo Steam già salvato. Nel **Glossario** puoi creare, modificare ed eliminare fino a 100 regole (`Conserva originale` o `Traduzione fissa`, max 160 caratteri). I profili non salvano chiavi, indirizzi base o consensi.

---

## 5. Risoluzione problemi

| Messaggio o sintomo | Causa probabile e azione |
|---|---|
| `Overlay Steam non disponibile` / `Menu Steam non rilevabile` / `Primo piano non rilevabile` / `Sospensione non rilevabile` | Interfaccia interna di Steam cambiata o non accessibile. La sessione non può partire in sicurezza: registra versione SteamOS e Decky nella scheda di collaudo. |
| `Lettura interrotta. Verifica Gamescope, GStreamer e OCR.` | Manca `pw-dump`, il nodo PipeWire `gamescope`, un plugin GStreamer richiesto oppure `tesseract.x86_64` non si avvia. Verifica gli strumenti di sistema indicati nella checklist. |
| `Troppo testo nella fascia selezionata` | La fascia supera 512 caratteri. Scegli un’altra fascia o aspetta schermate con meno testo. |
| `File non valido. Riprova il download.` / `Spazio su disco insufficiente` | Download corrotto/incompleto o spazio libero inferiore a file + 128 MiB. Libera spazio e riprova il download. |
| `Analisi sospesa. Verifica il modello e riavvia la sessione.` | Il modello di analisi narrativa ha restituito un errore o è scaduto il timeout. La traduzione continua senza analisi finché non riavvii. |
| `Connessione a Decky interrotta` | Il pannello/overlay non ha inviato heartbeat entro 2 s. Riapri il gioco e riavvia manualmente. |
| Nessun testo tradotto a pannello chiuso | Controlla di aver chiuso sia QAM sia il menu Steam, di aver atteso gli eventuali 5 s e che l'area scelta copra i sottotitoli inglesi. |

---

## 6. Percorsi su disco, rimozione e rollback

Il plugin usa le directory fornite da Decky Loader:

- **Cartella plugin:** gestita da Decky (tipicamente `~/homebrew/plugins/TranslateGame`).
- **Impostazioni, profili e glossario (`DECKY_PLUGIN_SETTINGS_DIR`):** tipicamente `~/homebrew/settings/TranslateGame/` (contiene `<AppID>.json`, `glossary/<AppID>-<lingua>.json`, `profiles/<AppID>/options.json` e `profiles/<AppID>/styles.json`).
- **Modelli, motore e OCR (`DECKY_PLUGIN_RUNTIME_DIR`):** tipicamente `~/homebrew/data/TranslateGame/assets/` (se la variabile runtime non è impostata, `assets/` dentro `DECKY_PLUGIN_SETTINGS_DIR`).

**Rollback sicuro (senza comandi distruttivi):**
1. Apri TranslateGame e premi **Ferma**.
2. Disinstalla **TranslateGame** dal menu di Decky Loader (Impostazioni → Plugin).
3. Se vuoi rimuovere anche modelli scaricati, stili e glossari, passa in **Desktop Mode** ed elimina manualmente le cartelle `TranslateGame` dentro `~/homebrew/settings/` e `~/homebrew/data/` dal gestore file.

---

## 7. Checklist di collaudo hardware (AC1–AC14 e R19–R22)

Esegui i passi in ordine su una sessione di gioco offline **senza progressi non salvati**. Non includere dialoghi o contenuti privati del gioco nei verbali.

### A. Controlli preliminari di sistema (Desktop Mode / terminale utente, senza root)
- [ ] `which pw-dump gst-launch-1.0 setpriv` presenti.
- [ ] `for element in pipewiresrc videorate videoscale videoconvert videocrop fdsink; do gst-inspect-1.0 "$element" >/dev/null || echo "$element assente"; done` tutti presenti; versione GStreamer annotata.
- [ ] Con un gioco aperto in Gaming Mode, `pw-dump` mostra un solo nodo `Video/Source` con `node.name == "gamescope"` e `object.serial` positivo.
- [ ] Verifica compatibilità di `llama-server` (`libgomp`, `libssl`, `glibc`) al primo avvio locale.

### B. Prima prova e funzionamento offline (AC1–AC9, AC10–AC11)
- [ ] Installazione ZIP da Decky Developer riuscita; plugin visibile in QAM.
- [ ] Download da zero di `Hy-MT3 1.8B`: verifica annullamento, rete interrotta e riprova senza corrompere installazioni valide.
- [ ] **Offline reale:** disattiva Wi-Fi, apri un gioco offline, scegli `Italiano`, fascia non sovrapposta, `Avvia`, chiudi QAM.
- [ ] **Visibilità `COMPOSITION`:** a pannello chiuso compaiono almeno due frasi diverse tradotte; il controller continua a controllare il gioco senza perdita di focus.
- [ ] Ritardo 5 s: nessuna lettura prima di 5 s; menu chiuso a 2 s → lettura da 5 s; menu chiuso a 8 s → lettura da 8 s; `Ferma` durante il conto alla rovescia annulla.
- [ ] Riapri QAM / menu Steam: overlay scompare subito; chiusura menu riprende senza risposte tardive.
- [ ] Premi `Ferma`: nessuna scritta residua, nessun processo `llama-server`, `gst-launch-1.0` o `tesseract` rimasto attivo. Ripeti 2 cicli, cambio gioco e sospensione del Deck.
- [ ] Cambia lingua di arrivo a sessione ferma (es. `ES` o `FR`) e verifica la nuova traduzione.
- [ ] **Glossario con controller:** aggiungi regola `Conserva originale` (es. `Guild`), regola `Traduzione fissa` e frase più lunga (`Guild Master` prima di `Guild`, `Guildhall` non alterato); riapri il pannello e verifica persistenza e isolamento per gioco/lingua.
- [ ] Verifica blocco su PoE2 (`2694490`) e assenza di acquisizione su Home / menu.

### C. Provider, consensi, analisi, grafica e profili (AC12–AC14, R19–R22)
- [ ] **Solo con chiavi fittizie:** inserisci una chiave fittizia in Gemini/Claude/OpenAI o un URL compatibile di prova, verifica che `Avvia` resti bloccato senza consenso, cambia provider/campo e verifica lo svuotamento della chiave e l'azzeramento del consenso. Ispeziona i log di Decky/Steam per verificare che la chiave fittizia non compaia.
- [ ] Verifica opzione `Solo OCR` quando nessun ruolo usa un modello locale.
- [ ] Verifica selezione di un secondo modello locale (`Qwen3` o `Gemma`) e (se disponibile memoria) combinazione con analisi narrativa o grafica, controllando che i pesi non richiesti non vengano scaricati.
- [ ] Verifica profilo `Senza profilo` (nessun salvataggio di regole/stili) e scelta di un profilo Steam salvato.
- [ ] Con `Overlay adattivo` / `Sostituzione se affidabile`: verifica consenso immagini separato (se esterno), pulsante `Analizza schermata adesso`, correzione stile, `Ripristina layout`, e pausa di 3,6 s nella sostituzione prudente senza rilettura dell'overlay.

---

## 8. Scheda misure hardware (in bianco — nessun contenuto privato)

Eseguire il confronto sulla **stessa scena offline** (senza plugin vs con plugin attivo, a caldo, almeno **30 battute** di 3–12 parole visibili per almeno 3 s ciascuna).

### Metadati prova
- **Data:** `____-__-__`
- **Steam Deck:** `LCD / OLED`
- **Versione SteamOS:** `________________`
- **Versione client Steam:** `________________`
- **Versione Decky Loader:** `________________`
- **Versione GStreamer:** `________________`
- **Gioco offline (solo titolo/AppID, nessun testo privato):** `________________`
- **Risoluzione gioco / schermo:** `________ x ________`
- **Lingua / Modello / Provider:** `________________`
- **Modalità visualizzazione / Analisi:** `________________`

### Tabella confronto (30 battute a caldo)

| Metrica | Senza plugin | Con plugin | Note |
|---|---|---|---|
| Tempo avvio a freddo (da `Avvia` a pronto) | n/d | `______ s` | |
| Latenza testo stabile → overlay `p50` | n/d | `______ ms` | |
| Latenza testo stabile → overlay `p95` | n/d | `______ ms` | |
| Battute totali / tradotte / perse o errate | n/d | `___ / ___ / ___` | |
| FPS medi / minimi | `____ / ____` | `____ / ____` | |
| RAM usata (sistema / processo modello) | `______ MB` | `______ MB` | |
| Consumo medio (Watt) | `______ W` | `______ W` | |
| Crash, processi orfani o anomalie Gamescope | `Sì / No` | `Sì / No` | |
