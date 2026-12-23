# Guida di prova su macOS Apple Silicon

Ludoglot 0.2.0 per **Mac Apple Silicon (`arm64`) con macOS 14 o successivo** è un'app nativa locale firmata ad hoc. Usa lo stesso nucleo Python del plugin Steam Deck, collegato con pipe private. Cattura la sola finestra scelta con CoreGraphics e legge in memoria il testo inglese e le sue coordinate con Apple Vision.

L'interfaccia è in inglese. Questa guida riporta i nomi dei comandi come compaiono nell'app. La lingua di arrivo predefinita è l'italiano.

> **Stato delle verifiche.** Questa build è solo per uso locale e non è destinata a ridistribuzione. La lettura continua di giochi online e *Path of Exile 2* è esclusa. Le prove locali usano finestre sintetiche e `Hy-MT3 1.8B`. La traduzione è stata vista anche sul menu reale di *Disco Elysium* in primo piano, su **Entire window** e su **Custom**. Non è una copertura completa del gioco. Il dettaglio è nella sezione 7.

---

## Passaggio da TranslateGame a Ludoglot

`Ludoglot.app` sostituisce `TranslateGame.app`. Conserva la cartella dati `~/Library/Application Support/TranslateGame/` e il bundle ID `it.translategame.desktop`.

- Modelli scaricati, profili, glossari, opzioni, stili e nomi dei profili restano utilizzabili senza spostare file.
- Ludoglot non lavora insieme a un'altra copia sugli stessi dati. Se trova aperta `TranslateGame.app` o un'altra `Ludoglot.app`, la finestra mostra **Another copy is open** e il testo `Quit TranslateGame or Ludoglot and try again.` Chiudi l'altra copia e premi **Retry**.
- Ludoglot non chiude le altre app. All'avvio non sposta e non elimina file.
- Il permesso **Screen Recording** è legato alla build. Dopo aver sostituito l'app controlla che **Ludoglot** sia ancora abilitata.

---

## Prova con la versione pronta

La consegna si trova in `out/Ludoglot-0.2.0/`. Contiene `Ludoglot.app`, `Ludoglot-macOS-arm64.zip`, `Ludoglot.zip` per Decky e `SHA256SUMS`. Per controllare l'archivio calcola `shasum -a 256 Ludoglot-macOS-arm64.zip` e confronta il risultato con la riga di `SHA256SUMS`.

Per la prima prova usa una schermata ferma con una frase inglese semplice e resta offline.

1. Apri `Ludoglot.app`. Il titolo della finestra deve essere **Ludoglot 0.2.0**. Un titolo senza versione indica una copia precedente.
2. Se compare **Screen Recording permission required**, segui la sezione 2 e riapri l'app.
3. In **Window** scegli la finestra in **Game or video preview**. Se l'hai aperta dopo Ludoglot premi **Refresh list**.
4. In **Area to read** lascia **Entire window**.
5. In **Modes** controlla che **Translation** usi **On this Mac** con `Hy-MT3 1.8B`. Se manca, installalo da **Models on this Mac**.
6. Nella barra in basso spunta **Allow reading · Entire window · Offline game**.
7. Premi **Start** e riporta in primo piano la finestra scelta. Con **Wait 5 seconds** attivo hai cinque secondi per farlo.
8. Per fermare premi **Stop** oppure `⌃⌥T`.

Ludoglot non porta da sola la finestra in primo piano. Legge solo quando la finestra scelta è davanti alle altre. Se non lo è, lo stato diventa `Paused. Bring the selected window to the front.` e la lettura riprende quando la riporti davanti.

Questa versione usa `CGWindowListCreateImage`, una funzione CoreGraphics deprecata da Apple. L'acquisizione può fallire su versioni future di macOS o con finestre protette.

---

## 1. Compilazione locale e test automatico

### Prerequisiti

- Mac Apple Silicon (`arm64`) con **macOS 14+** e Xcode Command Line Tools (`clang`, `swiftc`, `codesign`).
- `uv` con Python **3.12** gestito disponibile in locale (`uv python find --offline --managed-python 3.12`).
- Archivio ufficiale macOS arm64 di `llama.cpp` **b13604**, `llama-b13604-bin-macos-arm64.tar.gz` ([Release b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604)). Lo script verifica sempre lo SHA-256 `6f1b5a131eb41899f116b56f26fb7d41853b9eafc8d960d6f9e5231b8c109b9a`.

### Compilazione (`macos/build.sh`)

```bash
bash macos/build.sh /percorso/di/llama-b13604-bin-macos-arm64.tar.gz
```

Lo script compila l'app SwiftUI e AppKit, incorpora Python 3.12 standalone da `uv` e `llama-server` arm64 con le sue librerie `.dylib` e la `LICENSE`. Applica la firma **ad hoc** (`codesign --sign -`) senza aggirare le protezioni di macOS. I percorsi di uscita non sono cambiati.

- `out/Ludoglot.app`
- `out/Ludoglot-macOS-arm64.zip`

### Test automatico locale (`macos/test.sh`)

```bash
bash macos/test.sh
```

- Richiede `out/Ludoglot.app` già compilata e `Hy-MT3-1.8B-Q4_K_M.gguf` già installato in `~/Library/Application Support/TranslateGame/models/`. Non scarica pesi.
- Legge solo finestre sintetiche create dal test. Una appartiene a un secondo processo e prende il primo piano per qualche secondo.
- Verifica area e ritaglio, OCR a più blocchi, traduzione locale con `Hy-MT3`, pausa e ripresa, esito dell'ultima lettura, blocco di una seconda copia, **Modes**, glossario, stili salvati e arresto.
- Il test è riuscito solo se l'ultima riga è `STOP OK`.

---

## 2. Permessi di macOS e isolamento

Ludoglot non aggira le protezioni di macOS e non apre porte di rete in ascolto.

1. Apri `Ludoglot.app` dalla consegna oppure da `out` se l'hai compilata.
2. Senza il permesso, in **Window** compare **Screen Recording permission required** con il pulsante **Request permission**.
3. Premi **Request permission**. macOS apre **Impostazioni di Sistema → Privacy e sicurezza → Registrazione schermo e audio di sistema**.
4. Abilita **Ludoglot** e riapri l'app.

Garanzie di isolamento.

- Viene acquisita solo la finestra selezionata, mai il desktop intero né altre applicazioni.
- Quando cambi applicazione o porti davanti un'altra finestra della stessa app, la lettura va in pausa e l'overlay scompare.
- L'overlay non intercetta mouse né tastiera ed è escluso dalla cattura dello schermo (`sharingType = .none`).
- *Path of Exile 2* (`2694490`, `PoE2` e le finestre senza titolo `PathOfExile` e `Wine`) non compare nell'elenco.
- La chiusura della finestra scelta, la sospensione del Mac o la chiusura dell'app fermano la sessione e il processo del modello.

---

## 3. Uso dell'app

La barra laterale ha tre schede, **Window**, **Modes** e **Glossary**. La barra di sessione in basso è sempre visibile.

### Scheda Window

- **Game or video preview.** Scegli la finestra da leggere. **Refresh list** aggiorna l'elenco.
- **Area to read.** Le scelte sono solo **Entire window** e **Custom**.
  - **Entire window** è predefinita anche per i giochi riconosciuti.
  - **Custom** apre un pannello con l'immagine della finestra scelta. L'immagine resta sul Mac e non viene inviata ai modelli. Trascina per disegnare il rettangolo. `Enter` o **Confirm** applica l'area. `Esc` o **Cancel** la annulla e lascia l'area di prima.
  - Dopo la conferma vedi **Selected area** con larghezza e altezza in percentuale. **Edit area…** riapre il pannello per ridisegnare.
  - Scegliere l'area non avvia l'OCR e non invia nulla. Dopo ogni modifica dell'area devi spuntare di nuovo **Allow reading**.
  - **Entire window** riporta alla lettura completa.
- **Reading.** In **When to read** la scelta predefinita è **Automatic**. Con **Manual** compare **Shortcut**, dove scegli tra `⌃⌥R`, `⌃⌥G` e `⌃⌥Y`.
- **Wait 5 seconds.** È attivo all'inizio e ti dà il tempo di tornare alla finestra dopo **Start**.
- **Languages.** **Source language** è `English`. In **Translate to** scegli una delle dieci lingue di arrivo.
- **Glossary and styles.** In **Profile** scegli a chi appartengono glossario e stili.
  - `No profile` è adatto a finestre o pagine generiche. Glossario e stili restano temporanei e non vengono scritti su disco.
  - `Automatic · <App>` compare per i giochi riconoscibili.
  - `Choose by name` usa il nome che scrivi in **Profile name**. Usa lo stesso nome per riaprirlo, oppure sceglilo da **Saved profiles**.

### Traduzione in posizione

- L'app traduce più blocchi di testo nella posizione letta dall'OCR, anche senza un modello visivo.
- Le righe vicine diventano paragrafi, fino a 96 blocchi. Numeri isolati e indicatori come `FPS`, `CPU`, `GPU`, `°C` e `ms` vengono scartati. Un contatore che cambia non impedisce la traduzione delle altre scritte.
- Dimensione, ritorno a capo e contrasto si adattano al riquadro senza coprire i blocchi vicini. Se la traduzione resta più alta del riquadro scorre per pagine ogni 3,5 s circa.

### Scorciatoie e lettura manuale

`⌃⌥T` è la scorciatoia globale di sessione.

- Se la traduzione è attiva la ferma.
- Se è ferma e pronta la avvia.
- Altrimenti porta in primo piano la finestra di Ludoglot.

Con **When to read** su **Manual** la lettura avviene solo su comando.

- Spunta i consensi, premi **Start** e torna alla finestra scelta. Lo stato diventa `Press ⌃⌥R to translate the window.`, con la combinazione che hai scelto.
- La prima pressione legge una volta e traduce i blocchi nella loro posizione.
- La seconda pressione nasconde la traduzione e rimette la sessione in attesa.
- Se la lettura non trova blocchi, la pressione successiva riprova subito.
- La pausa o la perdita del primo piano nascondono subito l'overlay. Ludoglot non invia input alla finestra.
- Se la combinazione è già usata dal sistema compare un avviso con la combinazione scelta, per esempio `⌃⌥R is in use. Choose another shortcut in Window.`
- Nella sessione la cache confronta il testo blocco per blocco. Le scritte invariate riusano subito la traduzione, anche se si spostano.

### Scheda Modes

**Modes** riunisce traduzione, contesto, grafica, tempi e modelli installati. Le sezioni compaiono in questo ordine.

- **Translation.** In **Service** scegli **On this Mac**, **Google Gemini**, **Anthropic Claude**, **OpenAI**, **OpenAI-compatible** (Ollama incluso), **Codex CLI** oppure **Claude Code CLI**. I modelli locali sono `Hy-MT3 1.8B`, `Qwen3 0.6B`, `Qwen3 1.7B`, `Qwen3 4B` e `Gemma 4 E2B`.
- **Use this model for context and graphics too.** Compare quando il traduttore è un servizio esterno, una CLI oppure `Gemma 4 E2B` locale. Se lo attivi spariscono solo i selettori separati del modello per contesto e grafica e lo stesso modello fa tutto. **Narrative analysis** e **Style options** restano visibili e la sezione **Graphics analysis** rimane. In questo caso i nuovi layout vengono sempre analizzati, come su Deck.
- **Context analysis.** È facoltativa e parte da **Off**. Accetta un modello locale diverso da `Hy-MT3 1.8B`, un servizio esterno, una CLI oppure **Combine with translation**. Quest'ultima scelta non è disponibile con `Hy-MT3 1.8B`, che traduce soltanto. Due modelli locali diversi usano più memoria.
- **Narrative analysis.** Compare con il contesto attivo o con il modello unico. Le opzioni sono **Characters and relationships**, **Setting**, **Update scene context**, **Analyze glossary usage**, **Suggest new terms**, **Add suggestions automatically**, **Consistent terminology**, **Tone and register** e **Review translations**. Le note di scena restano solo in memoria. Le regole del glossario hanno sempre la precedenza.
- **Graphics analysis.** Scegli il servizio per la grafica oppure lascia **Off**. Con la grafica attiva o con il modello unico compare **Style options** con **Analyze new layouts automatically**, **Detect text regions**, **Text type**, **Match font family**, **Size**, **Text color**, **Alignment**, **Position**, **Background**, **Save styles to profile** e **Reuse styles**. Un errore del modello visivo non interrompe la traduzione.
- **Saved styles.** Compare a sessione ferma quando il profilo ha stili salvati. È descritta più sotto.
- **Frequency and timeouts.** Contiene **Reading preset**, **Accurate OCR for small text** e **Adjust timing**.
- **Models on this Mac.** Il motore `llama-server` è già nell'app. Per ogni modello vedi stato, dimensione, origine e ruoli che lo usano, con **Install** o **Verify** e **Remove**. Durante lo scaricamento la sezione si chiama **Installation on this Mac** e offre **Cancel download**. **Remove** chiede conferma con `Remove this model?`. Per `Gemma 4 E2B + vision` rimuove solo il componente visivo. La rimozione è bloccata a sessione attiva o durante un download.

#### Quante richieste partono

- Con **Combine with translation**, o con **Use this model for context and graphics too**, traduzione e analisi narrativa viaggiano nella stessa richiesta per ogni blocco di testo non già in cache. In questo caso l'analisi usa i tempi della traduzione.
- Puoi scegliere lo stesso servizio o la stessa CLI in **Translation** e in **Context analysis** come scelte separate. In quel caso le richieste di contesto restano separate dalla traduzione. Partono solo quando l'analisi è attiva e prevista dai tempi scelti. Non c'è un numero fisso di richieste per riga.
- L'analisi grafica, quando serve, è una richiesta immagine a parte, anche con il modello unico. Se l'immagine va a un servizio esterno o a una CLI serve un consenso separato e possono esserci costi o consumo di quota. Con un modello locale non servono consensi di invio all'esterno e non ci sono costi esterni. Resta richiesto in locale **Allow reading**.

#### Servizi esterni e CLI

- Per i servizi con API la chiave resta solo in memoria. Svuota il campo per rimuoverla. **Load models** contatta il servizio anche prima di **Start**, senza inviare dialoghi. Puoi sempre scrivere l'ID in **Model ID**. HTTP è ammesso solo su `localhost` o su indirizzi privati senza token. Negli altri casi serve HTTPS.
- **Codex CLI** e **Claude Code CLI** usano l'eseguibile già installato e autenticato in un percorso standard (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, `/usr/bin`). Non hanno campo token. **Reasoning effort** offre `Default`, `low`, `medium`, `high` e `xhigh`. Le CLI partono in una cartella temporanea isolata, senza shell, strumenti, subagent o allegati automatici.
- Cambiare lingua, scheda, opzioni o elenco dei modelli non cancella le scelte in corso. I profili ripristinano le scelte funzionali senza salvare chiavi o consensi.

#### Preset e tempi

**Reading preset** offre **Fast**, **Balanced** e **Power saver**. Un preset non tocca modelli, glossario o area, ma cambia i tempi di tutti i ruoli, anche di quelli spenti. Se i valori non corrispondono a un preset compare **Custom**.

| Preset | OCR | Translation locale | Translation esterna o CLI | Narrative | Graphics |
|---|---|---|---|---|---|
| **Fast** | `150 ms / 8 s` | `0 ms / 30 s` | `0 ms / 90 s` | `1500 ms / 60 s` | `15000 ms / 90 s` |
| **Balanced** | `350 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `4000 ms / 60 s` | `30000 ms / 90 s` |
| **Power saver** | `1000 ms / 8 s` | `1500 ms / 30 s` | `1500 ms / 90 s` | `15000 ms / 60 s` | `90000 ms / 90 s` |

**Adjust timing** apre una tabella con **Task**, **Interval (ms)** da `0` a `300000` e **Timeout (s)** da `1` a `180`. Mostra solo i ruoli attivi. In lettura manuale la riga `OCR` non ha intervallo e mostra `Manual`. Il testo invariato viene tradotto una volta sola.

**Accurate OCR for small text** è spento all'inizio. Apple Vision usa la lettura rapida. Attivalo solo se le scritte piccole non vengono lette. La prima lettura può richiedere più tempo. Se la lettura non risponde, disattivalo e riapri Ludoglot.

### Stili salvati

Con l'analisi grafica attiva e un profilo scelto, **Save styles to profile** è attivo e gli stili riconosciuti vengono salvati nel profilo. Con `No profile` gli stili restano in memoria e l'opzione non è disponibile. Nei profili nuovi il salvataggio parte attivo. Se avevi già disattivato **Save styles to profile** o **Reuse styles**, la scelta salvata viene rispettata.

- **A sessione ferma.** In **Modes** compare **Saved styles** con il numero di disposizioni. Scegli una disposizione in **Layout** e una regione in **Region**. Ogni regione ha un tipo, per esempio `Dialogue`, `Menu`, `Name`, `Description` o `Choice`, e un'anteprima con un testo di esempio diverso per tipo.
- **Modifica.** Puoi cambiare **Text type**, **Font** (`Sans serif`, `Serif`, `Monospace`), **Alignment**, **Size** da 8 a 160, **Text · #RRGGBB**, **Background · #RRGGBB** e **Region bounds** (**Left**, **Top**, **Width**, **Height** in percentuale). **Apply changes** salva la regione.
- **Rimozione.** **Remove style** elimina la regione scelta. **Reset layout** compare quando la disposizione ha più regioni ed elimina tutti i suoi stili. Entrambi chiedono conferma.
- **A sessione attiva.** Con la grafica attiva trovi **Analyze screen now**. Dopo averlo premuto torna alla finestra scelta. Quando ci sono regioni riconosciute compare **Edit styles** con gli stessi campi.
- **Riuso senza modello.** Se la grafica è **Off** e il profilo ha stili salvati compare **Reuse saved styles**.

Una correzione manuale vale solo per la regione modificata. Le altre regioni restano stime del modello. Lo stile imita in modo approssimato famiglia di carattere, dimensione e colori, con posizione relativa all'area. Se i colori scelti rendono il testo poco leggibile prevale il contrasto. Per gli stili non vengono salvate immagini né dialoghi.

### Scheda Glossary

È disponibile quando hai scelto una finestra e un profilo. L'intestazione mostra profilo e lingua.

- **My rules** contiene le regole che hai scritto o confermato.
- **Added by the model** contiene i termini aggiunti dal modello durante la sessione. Il modello li aggiunge solo se in **Narrative analysis** sono attivi **Suggest new terms** e **Add suggestions automatically**.
- **Suggestions** è un menu in alto con le proposte non ancora accettate. Scegline una per aggiungerla alle tue regole, poi salva.

Per ogni riga scrivi il testo inglese e scegli **Keep original** oppure una **Fixed translation**. **Add** (`⇧⌘N`) crea una riga. Il cestino la elimina. Le modifiche valgono dopo **Save** (`⌘S`), a sessione ferma. Salva prima di avviare o di cambiare gioco o lingua.

Per fare tua una voce del modello modificala oppure premi **Pin**, poi **Save**. Il modello non può sostituire una tua regola. I termini salvati dalle versioni precedenti compaiono in **My rules**.

Ogni profilo e lingua ha fino a 100 regole da 160 caratteri per campo. Se il file del glossario non è leggibile compare `Cannot read the glossary. You can replace it in Glossary.` Il pulsante **Replace…** chiede conferma con `Replace the unreadable glossary?` e sostituisce tutte le voci di quel profilo e di quella lingua con quelle a schermo. Senza la tua conferma il file non viene toccato.

### Barra di sessione

- **Allow reading** riporta l'area attiva, `Entire window` oppure `Selected area`, e la dicitura `Offline game`.
- Se traduzione o contesto usano un servizio esterno o una CLI compare `Send text, glossary and context to <servizi> · This session only. Charges may apply.`
- Con la grafica su un servizio esterno compare `Send images to <servizio> · This session only. Charges may apply.` Con un modello locale non compare alcun consenso di invio all'esterno e non ci sono costi esterni. Resta richiesto in locale **Allow reading**.
- I consensi valgono per una sessione. Si azzerano all'avvio e a ogni cambio di area, profilo, modello, collegamento o opzioni, senza perdere le scelte fatte.
- **Start** e **Stop** rispondono anche a `⌘↩`. Accanto vedi `Shortcut ⌃⌥T` e, in manuale, la combinazione di lettura.
- A sessione attiva la barra mostra l'esito dell'ultima lettura. Resta visibile anche quando torni a Ludoglot e la lettura va in pausa.

---

## 4. Console in una finestra di anteprima

Ludoglot non apre un ingresso HDMI e non chiede il permesso per la videocamera. Legge il video che un altro programma mostra in una finestra.

1. Collega la console a una scheda di acquisizione.
2. Apri l'anteprima in OBS o nel visualizzatore della scheda.
3. In **Game or video preview** scegli la finestra dell'anteprima.
4. Scegli **Custom** e disegna il rettangolo sul solo video. Bordi e comandi del player restano fuori.
5. Premi **Start** e riporta l'anteprima in primo piano.

La traduzione compare sul Mac, sopra la finestra dell'anteprima, e non sul televisore. Il ritaglio è stato provato con una finestra video sintetica con margini. Scheda HDMI fisica e OBS non sono stati provati.

---

## 5. Risoluzione problemi

### Nessuna traduzione dopo Start

1. Controlla che il titolo della finestra sia **Ludoglot 0.2.0**.
2. Controlla che **Ludoglot** sia abilitata in **Registrazione schermo e audio di sistema**, poi riapri l'app.
3. Porta in primo piano la finestra scelta e aspetta gli eventuali cinque secondi.
4. Leggi lo stato e l'esito dell'ultima lettura nella barra in basso.

| Messaggio | Significato e azione |
|---|---|
| `Starting…` / `Loading the model…` | Il motore si sta avviando. Attendi. |
| `Waiting before reading the window…` | Sta passando il ritardo di **Wait 5 seconds**. |
| `Paused. Bring the selected window to the front.` | La finestra scelta non è davanti alle altre. |
| `Press ⌃⌥R to translate the window.` | Lettura manuale in attesa del comando. |
| `Recognizing text…` | Apple Vision sta leggendo. La prima lettura può essere lenta. |
| `No text detected. Check the selected area.` | L'OCR non ha trovato righe. Controlla l'area o torna a **Entire window**. |
| `3 lines detected · No translatable text.` | Sono state lette solo righe scartate, per esempio numeri e contatori. Il numero cambia secondo la lettura. |
| `Waiting for stable text.` | Il testo sta cambiando. La traduzione parte quando si ferma. |
| `Translating…` | La richiesta al modello è in corso. |
| `Translated blocks · 2 of 3` | Blocchi mostrati sul totale dei blocchi traducibili. |
| `Waiting to retry.` | Un errore temporaneo, Ludoglot riprova. |
| `Translation failed. Check the service and model.` | Il modello o il servizio ha dato errore. |
| `Window closed or hidden.` | La finestra non è più disponibile e la sessione si è fermata. |

### Altri messaggi

| Messaggio o sintomo | Causa probabile e azione |
|---|---|
| `Another copy is open` | È aperta `TranslateGame.app` o un'altra `Ludoglot.app`. Chiudila e premi **Retry**. |
| `Could not read the window. Check Screen Recording permission.` | Permesso non attivo per **Ludoglot**, finestra protetta o limite di CoreGraphics. Concedi il permesso e riapri l'app. |
| `Window unavailable. Refresh the list.` | La finestra è stata chiusa o è cambiata. Premi **Refresh list**. |
| `Slow OCR. Increase the timeout.` | Apple Vision ha superato il tempo massimo. Aumenta **Timeout (s)** di `OCR` in **Adjust timing** o riduci l'area con **Custom**. |
| `Accurate OCR timed out.` oppure `Turn off accurate OCR and reopen Ludoglot.` | La lettura accurata non ha risposto. Disattiva **Accurate OCR for small text** e riapri l'app. |
| `Too much text. Select a smaller area.` | Troppo testo nell'area. Riduci l'area con **Custom**. |
| `Finish setup in Modes.` / `Install in Modes · <modello>` | Manca una scelta o un modello. Completa **Modes**. |
| `Hy-MT3 only translates. Choose another model for context.` | `Hy-MT3 1.8B` non può fare l'analisi del contesto. |
| `Program codex was not found. Install it and sign in` | Eseguibile assente dai percorsi standard. Vale anche per `claude`. |
| `Unsupported CLI version. Update the program.` | La CLI non accetta le opzioni di isolamento richieste. Aggiornala. |
| `Sign in to the CLI from the terminal and try again.` | Sessione CLI non autenticata o scaduta. |
| `Check the model and your account permissions.` / `Usage limit reached. Try again later.` | Modello non disponibile per l'account oppure limite raggiunto. |
| `Request timed out. Increase the timeout.` / `Unreadable assistant response` | Risposta CLI lenta o illeggibile. Aumenta il tempo massimo in **Adjust timing** o riduci **Reasoning effort**. |
| `Engine unavailable. Reopen Ludoglot.` | Il ponte Python interno si è chiuso. Chiudi e riapri l'app. |

---

## 6. Percorsi su macOS e rimozione

Ludoglot mantiene i percorsi e il bundle ID della versione precedente.

- **App.** `out/Ludoglot.app`, `out/Ludoglot-0.2.0/Ludoglot.app` o la posizione in cui l'hai spostata.
- **Modelli locali.** `~/Library/Application Support/TranslateGame/models/`
- **Profili.** `~/Library/Application Support/TranslateGame/profiles/<sha256-del-profilo>/` con `1-<lingua>.json` per il glossario, `options.json` per le preferenze e `styles.json` per gli stili. La sottocartella `origins` registra quali termini sono stati aggiunti dal modello.
- **Nomi dei profili.** `UserDefaults` del bundle `it.translategame.desktop`, chiave `namedProfiles`.

I profili non salvano chiavi API, token, indirizzi né consensi. `styles.json` contiene solo valori grafici, senza immagini e senza testo del gioco. Per rimuovere l'app e i dati chiudi Ludoglot e sposta nel Cestino `Ludoglot.app` e la cartella `~/Library/Application Support/TranslateGame/`.

---

## 7. Che cosa è stato verificato

- **Finestre sintetiche.** Area e ritaglio, scritta fissa accanto a un contatore animato, finestra video con i margini del player, assenza di testo, pausa e ripresa con una finestra di un altro processo, arresto.
- **Modello locale.** Traduzione con `Hy-MT3 1.8B` già installato.
- **Gioco reale.** Menu di *Disco Elysium* in primo piano, con overlay visibile su **Entire window** e su **Custom**. Non sono stati inviati comandi al gioco.
- **CLI.** Dallo stesso menu sono stati provati a parte la richiesta unita di testo e contesto e l'analisi di un'immagine, con Claude Code (Haiku e Sonnet) e Codex CLI (GPT-6.3 Astra). Tutti hanno dato risultati utilizzabili.
- **API dirette.** Anthropic e OpenAI sono state provate solo con testo e immagine sintetici e hanno risposto.

Restano fuori da queste prove.

- Una sessione completa con un servizio esterno dall'avvio all'arresto.
- Altri giochi e altre schermate di *Disco Elysium*.
- Scheda HDMI fisica e OBS.
- Google Gemini e server compatibili remoti, coperti solo da test automatici con dati simulati.
- `Qwen3 1.7B` e `Qwen3 4B`, per cui sono stati verificati solo metadati, licenza, dimensione e SHA-256.

---

## 8. Checklist rapida di collaudo locale

- [ ] Titolo **Ludoglot 0.2.0** e nessun'altra copia aperta. Con una seconda copia compare **Another copy is open**.
- [ ] Permesso **Screen Recording** attivo per **Ludoglot**. Modelli e profili precedenti visibili.
- [ ] Se compili, build riuscita con archivio `b13604` verificato e `bash macos/test.sh` chiuso da `STOP OK`.
- [ ] Prova offline con `Hy-MT3 1.8B` su una frase ferma. **Entire window**, più scritte tradotte in posizione, pausa al cambio finestra, ripresa, **Stop** e `⌃⌥T`.
- [ ] **Custom**. Trascinamento, `Enter`, `Esc`, **Edit area…**, ritorno a **Entire window** e nuova spunta di **Allow reading**.
- [ ] Esito dell'ultima lettura. Schermata vuota, soli contatori, testo fermo, ritorno a Ludoglot con la lettura in pausa.
- [ ] **Manual** con `⌃⌥R`, `⌃⌥G` o `⌃⌥Y`. Una lettura alla prima pressione, traduzione nascosta alla seconda, nessuna lettura senza comando.
- [ ] **Modes**. **Use this model for context and graphics too**, comparsa delle opzioni narrative e grafiche con i ruoli attivi o con il modello unico, cambio di lingua e scheda senza perdere le scelte.
- [ ] **Reading preset**. **Fast**, **Balanced** e **Power saver** non cambiano modelli, glossario o area.
- [ ] Consensi. **Start** resta bloccato senza il consenso per testo o immagini, usando solo chiavi fittizie. I consensi si azzerano al cambio di area o servizio.
- [ ] **Glossary**. Regola in **My rules**, voce in **Added by the model** resa tua con **Pin** e **Save**, valori ritrovati dopo chiusura e riapertura.
- [ ] **Saved styles**. Anteprime diverse per tipo, **Apply changes**, **Remove style**, riuso alla riapertura, nessun salvataggio con `No profile`.
- [ ] Anteprima video in finestra con **Custom** sul solo video, se hai una scheda di acquisizione.
