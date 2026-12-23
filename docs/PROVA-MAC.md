# Guida di prova su macOS Apple Silicon

Ludoglot 0.5.0 per **Mac Apple Silicon (`arm64`) con macOS 14 o successivo** è un'app nativa locale firmata ad hoc. Usa lo stesso nucleo Python del plugin Steam Deck, collegato con pipe private. Cattura la sola finestra scelta con CoreGraphics e legge in memoria il testo inglese e le sue coordinate con Apple Vision.

L'interfaccia è in inglese. Questa guida riporta i nomi dei comandi come compaiono nell'app. La lingua di arrivo predefinita è l'italiano.

> **Stato delle verifiche.** Questa build è solo per uso locale e non è destinata a ridistribuzione. La lettura continua di giochi online e *Path of Exile 2* è esclusa. Il dettaglio di ciò che è stato provato è nella sezione 7.

---

## Passaggio da TranslateGame a Ludoglot

`Ludoglot.app` sostituisce `TranslateGame.app`. Conserva la cartella dati `~/Library/Application Support/TranslateGame/` e il bundle ID `it.translategame.desktop`.

- Modelli scaricati, profili, glossari, opzioni e nomi dei profili restano utilizzabili senza spostare file.
- Ludoglot non lavora insieme a un'altra copia sugli stessi dati. Se trova aperta `TranslateGame.app` o un'altra `Ludoglot.app`, la finestra mostra **Another copy is open** e il testo `Quit TranslateGame or Ludoglot and try again.` Chiudi l'altra copia e premi **Retry**.
- Ludoglot non chiude le altre app. All'avvio non sposta e non elimina file.
- Il permesso **Screen Recording** è legato alla build. Dopo aver sostituito l'app controlla che **Ludoglot** sia ancora abilitata.

---

## Prova con la versione pronta

La consegna si trova in `out/Ludoglot-0.5.0/`. Contiene `Ludoglot.app`, `Ludoglot-macOS-arm64.zip`, `Ludoglot.zip` per Decky e `SHA256SUMS`. Per controllare l'archivio calcola `shasum -a 256 Ludoglot-macOS-arm64.zip` e confronta il risultato con la riga di `SHA256SUMS`.

Per la prima prova usa una schermata ferma con una frase inglese semplice e resta offline.

1. Apri `Ludoglot.app`. Il titolo della finestra deve essere **Ludoglot 0.5.0**. Un titolo senza versione indica una copia precedente.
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
- Verifica area e ritaglio, OCR a più blocchi, traduzione locale con `Hy-MT3`, pausa e ripresa, esito dell'ultima lettura, blocco di una seconda copia, **Modes**, glossario, profili, **Deep analysis** e arresto.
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
- **Reading.** Il menu **Reading preset** offre **Manual**, **On input** e i profili a intervalli **Fast**, **Balanced** (predefinito) e **Power saver**. Sotto trovi la scorciatoia attiva e **Deep analysis**. Il profilo ricorda modo di lettura, area e lettura accurata. Le scorciatoie valgono per tutti i giochi.
- **Wait 5 seconds.** È attivo all'inizio e ti dà il tempo di tornare alla finestra dopo **Start**.
- **Languages.** **Source language** è `English`. In **Translate to** scegli una delle dieci lingue di arrivo.
- **Profile.** Scegli a chi appartengono glossario, opzioni e schermate.
  - `No profile` è adatto a finestre o pagine generiche. Glossario e schermate restano temporanei e non vengono scritti su disco.
  - `Automatic · <App>` compare per i giochi riconoscibili.
  - `Choose by name` usa il nome che scrivi in **Profile name**. Usa lo stesso nome per riaprirlo, oppure sceglilo da **Saved profiles**.

### Traduzione in posizione

- L'app traduce più blocchi di testo nella posizione letta dall'OCR, anche senza un modello visivo.
- Le righe di una stessa battuta o scelta diventano un blocco, fino a 96 blocchi per lettura. Ogni blocco compare appena è pronto, nella posizione dell'originale, anche con **Custom**. Numeri isolati e indicatori come `FPS`, `CPU`, `GPU`, `°C` e `ms` vengono scartati. Un contatore che cambia non impedisce la traduzione delle altre scritte.
- I paragrafi di una stessa colonna condividono un solo riquadro e una sola dimensione. Le voci di menu restano separate e una traduzione più lunga usa lo spazio libero accanto.
- Il Mac misura il colore dello sfondo e delle lettere di ogni riga e li riusa, salvo i colori scelti in **Base style** o in **Screens**. Un colore illeggibile viene corretto. Per coprire i bordi delle lettere riserva fino a due pixel dentro l’area scelta, solo se le righe vicine lasciano spazio. Nelle colonne riconosce i margini comuni. Se il testo non entra usa lo spazio libero sotto il blocco, poi riduce il carattere e infine mostra più pagine. Ogni pagina rimane visibile da 3,5 a 18 secondi, in base alla quantità di testo.

### Scorciatoie

La scheda **Shortcuts** contiene tre azioni. Ognuna accetta una combinazione di tastiera, una di controller o entrambe.

| Azione | Iniziale | Effetto |
|---|---|---|
| **Start or stop** | `⌃⌥T` | Avvia o ferma la sessione. Se non può partire porta in primo piano Ludoglot. |
| **Translate now** | `⌃⌥R` | In **Manual** traduce o nasconde. In **On input** rilegge subito. |
| **Turn reading off or on** | `⌃⌥H` | Toglie le traduzioni e ferma l'OCR, poi li riprende. Il modello resta caricato. |

- Premi **Change** o **Record** e poi la combinazione. `Esc` annulla.
- Una combinazione di tastiera richiede Control, Option o Command, oppure un tasto funzione. Una combinazione già usata da macOS o da un'altra azione viene rifiutata.
- I controller collegati compaiono con il loro nome in **Connected controllers**. Una combinazione può avere fino a quattro pulsanti. Anche il gioco li riceve, quindi scegli pulsanti che non usa.
- Durante la sessione le stesse azioni sono nella barra in basso e nell'icona di Ludoglot nella barra dei menu.

### Lettura dopo ogni input

Con **Reading preset** su **On input** non c'è un intervallo fisso.

- La prima lettura parte da sola. Le successive partono dopo un tasto, un clic, la rotella o un pulsante del controller.
- Ludoglot aspetta 0,35 s, legge e ripete poche letture finché due sono uguali. Così segue anche i testi che appaiono poco a poco.
- Se la pagina non è cambiata la traduzione resta al suo posto.
- Se gli input continuano per più di 1,2 s, per esempio mentre cammini, le traduzioni scompaiono e tornano quando ti fermi.
- macOS fornisce solo quante volte sono stati usati tasti e mouse. Ludoglot non sa quali tasti premi e non chiede altri permessi.
- Un testo che cambia da solo, senza input, non viene letto. Premi **Translate now** oppure usa un preset a intervalli.

### Lettura manuale

Con **Reading preset** su **Manual** la lettura avviene solo su comando.

- Spunta i consensi, premi **Start** e torna alla finestra scelta. Lo stato diventa `Press ⌃⌥R to translate the window.`, con la combinazione che hai scelto.
- La prima pressione legge una volta e traduce i blocchi nella loro posizione.
- Con una traduzione a schermo la pressione successiva legge di nuovo. Il testo nuovo sostituisce quello vecchio. Se la pagina è la stessa la traduzione viene nascosta.
- Se la lettura non trova blocchi o la richiesta fallisce, la pressione successiva riprova. Un errore non chiude la sessione.
- La pausa o la perdita del primo piano nascondono subito l'overlay. Ludoglot non invia input alla finestra.
- Se la combinazione è già usata dal sistema compare un avviso con la combinazione scelta, per esempio `⌃⌥R is in use. Choose another combination in Shortcuts.`
- Nella sessione la cache confronta il testo blocco per blocco. Le scritte invariate riusano subito la traduzione, anche se si spostano.

### Deep analysis

**Deep analysis** richiede un modello e funziona con ogni **Reading preset**. Serve a riconoscere le schermate del gioco e a mostrare ogni testo nel modo giusto.

- **Che cosa fa.** Su una schermata nuova la traduzione parte subito con il raggruppamento generico. Intanto il modello riceve l'immagine e le righe lette. Dà un nome alla schermata e alle zone e indica quali righe formano una battuta, una scelta o un'etichetta. Quando risponde, la pagina ancora visibile viene ricomposta.
- **Quando impara.** Con **Manual** e **On input** ogni schermata nuova viene imparata da sola. Con la lettura a intervalli premi **Learn this screen** sulla schermata che vuoi.
- **Che cosa resta salvato.** Il profilo conserva fino a 24 schermate, con nome, posizioni in percentuale, spaziature, colori e tipo di zona. Non contiene testo né immagini. Dalla volta dopo la schermata viene riconosciuta sul dispositivo, senza richieste, anche con **Deep analysis** spenta.
- **Due pagine dello stesso menu.** Vengono riconosciute come schermate diverse, per esempio `Pause menu - Controls` e `Pause menu - Settings`.
- **Dove le modifichi.** La scheda **Screens** mostra le schermate del profilo con una mappa delle zone. Puoi cambiare il nome, scegliere **Do not translate this screen**, dimenticarla e, per ogni zona, scegliere **One block**, **Separate labels** o **Do not translate** e fissare sfondo e colore del testo.
- **Chi traduce.** La traduzione resta al modello scelto in **Translation**, anche locale.
- **Quale modello scegliere.** Un servizio esterno o una CLI che legge le immagini. Se il modello accetta solo testo, un servizio esterno riceve le sole righe con le posizioni. In locale serve `Gemma 4 E2B + vision`. Il modello si sceglie in **Modes**.
- **Se il raggruppamento non va bene.** A sessione attiva premi **Learn again**, poi ripeti il comando sulla schermata da imparare. La schermata nuova sostituisce quella riconosciuta.
- **Consenso.** Con un servizio esterno o una CLI serve un consenso separato, valido per una sessione. Vengono inviati l'immagine dell'area scelta e il testo letto. Possono esserci costi o consumo di quota.
- **Se il modello sbaglia o non risponde.** La traduzione continua con il raggruppamento generico.

Gli stili grafici automatici delle versioni precedenti non ci sono più. I vecchi file `styles.json` restano nei profili ma non vengono letti.

### Scheda Modes

**Modes** riunisce traduzione, contesto, modello di **Deep analysis**, tempi e modelli installati.

- **Base style.** Scegli carattere (**Sans serif**, **Serif**, **Monospace**), dimensione, colore del testo, sfondo e opacità. **Same as the game** segue la dimensione del testo originale. Una dimensione scelta vale per uno schermo alto 800 pixel e si adatta agli altri. Se una traduzione lunga non entra il carattere si riduce comunque. **Automatic** segue il colore di fondo del gioco. Con opacità ridotta può trasparire il testo originale. Avvia la traduzione per salvare lo stile nel profilo. Senza profilo la modifica è temporanea.
- **Paragrafi e menu con Hy-MT3.** Di norma ogni paragrafo e ogni scelta viaggiano interi. Per conservare tasti e segnaposto, le parti di testo attorno a questi simboli vengono tradotte separatamente. Fino a quattro richieste vanno in parallelo. Il testo compare mentre il modello lo scrive. Le etichette corte di un menu viaggiano in gruppi numerati di massimo 16.
- **Reasoning effort nelle API.** Con OpenAI `gpt-6-luna` e Claude `claude-haiku-5-5`, scegli **None · no reasoning** per disattivare il ragionamento. Per Haiku viene impostato anche lo sforzo minimo `low`. **Default** lascia la scelta al servizio. Usalo se il modello non supporta questo parametro.
- **Translation.** In **Service** scegli **On this Mac**, **Google Translate · Cloud API**, **Google Gemini**, **Anthropic Claude**, **OpenAI**, **OpenAI-compatible** (Ollama incluso), **Codex CLI** oppure **Claude Code CLI**. I modelli locali sono `Hy-MT3 1.8B`, `Qwen3 0.6B`, `Qwen3 1.7B`, `Qwen3 4B` e `Gemma 4 E2B`.
- **Use this model for every task.** Compare quando il traduttore è un servizio generativo esterno, una CLI oppure `Gemma 4 E2B` locale. Lo stesso modello traduce, segue il contesto e, con **Deep analysis** attiva, impara i layout.
- **Context analysis.** È facoltativa e parte da **Off**. Accetta un modello locale diverso da `Hy-MT3 1.8B`, un servizio esterno, una CLI oppure **Combine with translation**. Quest'ultima scelta non è disponibile con Google Translate o `Hy-MT3 1.8B`. Due modelli locali diversi usano più memoria.
- **Narrative analysis.** Con il contesto attivo, scegli quali informazioni conservare durante la sessione. **Character names and aliases** segue nomi e alias espliciti, **Places and setting** i luoghi e **Current scene** gli eventi utili a capire le battute successive. **Glossary and translation checks** raccoglie suggerimenti, inserimento automatico, terminologia, tono e controlli su numeri e negazioni. Le regole del glossario hanno sempre la precedenza.
- **Deep analysis.** Compare quando l'opzione è attiva in **Window**. Scegli il servizio e il modello che imparano i layout. Se la traduzione usa già un servizio generativo esterno viene proposto quello.
- **Testo piccolo e vocabolario OCR.** La cattura conserva i pixel Retina e le immagini fino a 2,3 megapixel vengono ingrandite prima della lettura. Apple Vision riceve come suggerimenti le voci inglesi del glossario corrente. Per un nome letto male prova a salvare la grafia originale nel glossario e attiva **Accurate OCR for small text**.
- **Frequency and timeouts.** Contiene **Accurate OCR for small text** e **Adjust timing**. Con **Manual** e **On input** si chiama **Request limits**. I limiti tra richieste non avviano nuove letture.
- **Models on this Mac.** Il motore `llama-server` è già nell'app. Per ogni modello vedi stato, dimensione, origine e ruoli che lo usano, con **Install** o **Verify** e **Remove**. Durante lo scaricamento la sezione si chiama **Installation on this Mac** e offre **Cancel download**. **Remove** chiede conferma con `Remove this model?`. Per `Gemma 4 E2B + vision` rimuove solo il componente visivo. La rimozione è bloccata a sessione attiva o durante un download.

#### Quante richieste partono

- **Cache delle traduzioni su Mac.** Quando riapri un menu durante la sessione, Ludoglot riusa le righe già tradotte e legge di nuovo le posizioni. Con un profilo, in **Window → Translation cache** puoi scegliere se conservare 500, 5.000 o 20.000 righe tra sessioni. Il database SQLite locale contiene il testo tradotto e impronte delle righe, senza immagini né chiavi API. Le voci usate meno di recente vengono rimosse prima. Lingua, modello e glossario distinguono le traduzioni. A sessione ferma, **Clear cache** svuota tutte le lingue del profilo mantenendo il limite. **Session only** (predefinito) elimina le traduzioni salvate e disattiva il salvataggio. Glossario e schermate restano invariati.
- Con **Combine with translation**, o con **Use this model for every task**, traduzione e analisi narrativa viaggiano nella stessa richiesta. Con CLI e servizi generativi esterni due o più blocchi nuovi viaggiano insieme, nell'ordine di lettura, fino a 96 blocchi e 3.200 caratteri per richiesta. La richiesta porta le regole del glossario che servono e, a un modello diverso da `Hy-MT3 1.8B`, gli ultimi paragrafi già usciti dallo schermo. Se una risposta non è valida, Ludoglot riprova i soli blocchi mancanti. In questo caso l'analisi usa i tempi della traduzione.
- Puoi scegliere lo stesso servizio o la stessa CLI in **Translation** e in **Context analysis** come scelte separate. In quel caso le richieste di contesto restano separate dalla traduzione. Partono solo quando l'analisi è attiva e prevista dai tempi scelti. Non c'è un numero fisso di richieste per riga.
- **Deep analysis** usa una sola richiesta per ogni schermata nuova. Le letture successive riusano la schermata salvata senza richieste. Dopo tre errori di fila smette di provare finché non premi **Learn again**.

#### Google Translate · Cloud API

1. Abilita la [Cloud Translation API](https://console.cloud.google.com/apis/library/translate.googleapis.com) nel tuo progetto Google Cloud. Controlla fatturazione, quote e [tariffe per carattere](https://cloud.google.com/translate/pricing). Crea una chiave limitata a questa API.
2. In **Modes → Translation** scegli **Google Translate · Cloud API**. Inserisci la chiave in **Cloud Translation API key**. Rimane in memoria e viene trasmessa nell'intestazione HTTPS. Il profilo può ricordare il servizio, il modello fisso `nmt` e il limite scelto.
3. Scegli **Character limit per session**. Il limite predefinito è 10.000 caratteri. Puoi scegliere anche 1.000, 50.000, 100.000 o **Unlimited**. La sessione mostra il conteggio e segnala le richieste bloccate. Se il gruppo di testi supera il residuo, Ludoglot lo ferma prima dell’invio. Il contatore include anche i tentativi falliti. Una nuova sessione riparte da zero.
4. Scegli la lingua di arrivo e autorizza l'invio del testo per la sessione. Prova **Manual** su una pagina ferma prima di usare la lettura automatica. Per tornare offline scegli un modello locale anche per le eventuali analisi.

Google richiede la [fatturazione attiva](https://docs.cloud.google.com/translate/docs/setup). Per il testo NMT, [i primi 500.000 caratteri al mese](https://cloud.google.com/translate/pricing) sono coperti da un credito mensile. Superata la soglia si paga a consumo. Ludoglot non conosce il credito residuo né il traffico di altre sessioni o applicazioni. Il limite locale non garantisce una fattura a zero.

Ludoglot usa [Cloud Translation Basic v2](https://docs.cloud.google.com/translate/docs/reference/rest/v2/translate). Accorpa i frammenti uguali nella stessa richiesta e inserisce localmente i termini del glossario. Dividere una frase attorno a un termine fisso può influire sulla grammatica. Le voci composte soltanto da termini fissi non richiedono traduzione. Se la richiesta viene rifiutata, verifica chiave, API, quota e connessione.

Google Translate non riceve immagini o cronologia. Per **Context analysis** o **Deep analysis** scegli un altro modello. Il modello di contesto può suggerire termini, ma il traduttore Google non usa il riassunto della scena. Un servizio di analisi esterno può ricevere dati aggiuntivi secondo i consensi indicati vicino a **Start**.

#### Servizi esterni e CLI

- Per i servizi con API la chiave resta solo in memoria. Svuota il campo per rimuoverla. **Load models** contatta il servizio anche prima di **Start**, senza inviare dialoghi. Puoi sempre scrivere l'ID in **Model ID**. HTTP è ammesso solo su `localhost` o su indirizzi privati senza token. Negli altri casi serve HTTPS.
- **Codex CLI** e **Claude Code CLI** usano l'eseguibile già installato e autenticato in un percorso standard (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, `/usr/bin`). Non hanno campo token. **Reasoning effort** offre `Default`, `low`, `medium`, `high` e `xhigh`. Le CLI partono in una cartella temporanea isolata, senza shell, strumenti, subagent o allegati automatici.
- Cambiare lingua, scheda, opzioni o elenco dei modelli non cancella le scelte in corso. I profili ripristinano le scelte funzionali senza salvare chiavi o consensi.

#### Preset e tempi

Con **Reading preset** puoi passare a **Manual** senza perdere i tempi personalizzati. I tre preset automatici sono **Fast**, **Balanced** e **Power saver**. Un preset non tocca modelli, glossario o area, ma cambia i tempi di tutti i ruoli, anche di quelli spenti. Se i valori non corrispondono a un preset compare **Custom**.

| Preset | OCR | Translation locale | Translation esterna o CLI | Narrative |
|---|---|---|---|---|
| **Fast** | `150 ms / 8 s` | `0 ms / 30 s` | `0 ms / 90 s` | `1500 ms / 60 s` |
| **Balanced** | `350 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `4000 ms / 60 s` |
| **Power saver** | `1000 ms / 8 s` | `1500 ms / 30 s` | `1500 ms / 90 s` | `15000 ms / 60 s` |

**Adjust timing** apre una tabella con **Task**, **Interval (ms)** da `0` a `300000` e **Timeout (s)** da `1` a `180`. Mostra solo i ruoli attivi. Con **Manual** e **On input** la riga `OCR` non ha intervallo. Il testo invariato viene tradotto una volta sola.

**Accurate OCR for small text** è spento all'inizio. Apple Vision usa la lettura rapida. Attivalo se le scritte piccole vengono lette male. Si prepara all'avvio della sessione, con lo stato `Preparing accurate OCR…`. La prima volta su un Mac può richiedere molti secondi. Se la lettura non risponde, disattivalo e riapri Ludoglot.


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
- Con **Deep analysis** su un servizio esterno o una CLI compare `Send pictures and text of new screens to <servizio> · This session only. Charges may apply.` Con un modello locale non serve alcun consenso di invio.
- A sessione attiva la barra mostra il nome della schermata riconosciuta, per esempio `Screen · Dialogue`, e il pulsante **Learn this screen** o **Learn again**.
- I consensi valgono per una sessione. Si azzerano all'avvio e a ogni cambio di area, profilo, modello, collegamento o opzioni, senza perdere le scelte fatte.
- **Start** e **Stop** rispondono anche a `⌘↩`. A sessione attiva c'è anche **Turn reading off**.
- A sessione attiva la barra mostra l'esito dell'ultima lettura. Resta visibile anche quando torni a Ludoglot e la lettura va in pausa.

---

### Prova dei dialoghi e dei menu nella 0.5.0

1. Scegli Hy-MT3, italiano e sostituzione sul posto. Entra in una conversazione e avanza di una battuta. Controlla che il prefisso `YOU` diventi `TU` e che i nomi ricorrenti rimangano riconoscibili. Prova anche con una voce del tuo glossario per il personaggio.
2. Passa dalla pausa alle impostazioni. Se entrambe mostrano `SAVE GAME` e `LOAD GAME`, la traduzione di `QUICK SAVE` deve essere sempre `SALVATAGGIO RAPIDO`. Le voci isolate fuori da questi menu vengono affidate al modello.
3. Prova un paragrafo che supera lo spazio disponibile. La durata delle pagine va da 3,5 a 18 secondi, calcolata a circa 17 caratteri al secondo. Ricontrolla dopo un cambio di schermata.

I nomi riconosciuti automaticamente restano in memoria per la sessione. Le traduzioni possono essere salvate nella cache se attivata. Un nome riconosciuto in seguito non modifica le traduzioni già memorizzate. Hy-MT3 riceve i nomi come suggerimenti e traduce una frase alla volta, quindi può sbagliare genere e registro. Google usa il glossario esplicito senza questi suggerimenti automatici.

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

1. Controlla che il titolo della finestra sia **Ludoglot 0.5.0**.
2. Controlla che **Ludoglot** sia abilitata in **Registrazione schermo e audio di sistema**, poi riapri l'app.
3. Porta in primo piano la finestra scelta e aspetta gli eventuali cinque secondi.
4. Leggi lo stato e l'esito dell'ultima lettura nella barra in basso.

| Messaggio | Significato e azione |
|---|---|
| `Starting…` / `Loading the model…` | Il motore si sta avviando. Attendi. |
| `Waiting before reading the window…` | Sta passando il ritardo di **Wait 5 seconds**. |
| `Paused. Bring the selected window to the front.` | La finestra scelta non è davanti alle altre. |
| `Press ⌃⌥R to translate the window.` | Lettura manuale in attesa del comando. |
| `Reading after each key, click or controller button.` | **On input** è in attesa del prossimo comando. |
| `Reading is off. Press ⌃⌥H to turn it on.` | Hai spento lettura e traduzioni. La sessione è ancora aperta. |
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
| `Choose the Deep analysis model in Modes.` | **Deep analysis** è attiva senza un modello. Sceglilo in **Modes** o disattiva l'opzione. |
| `Screen analysis failed. Check its model.` | Il modello non ha dato un layout utilizzabile. La traduzione continua con il raggruppamento generico. |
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

- **App.** `out/Ludoglot.app`, `out/Ludoglot-0.5.0/Ludoglot.app` o la posizione in cui l'hai spostata.
- **Modelli locali.** `~/Library/Application Support/TranslateGame/models/`
- **Profili.** `~/Library/Application Support/TranslateGame/profiles/<sha256-del-profilo>/` con `1-<lingua>.json` per il glossario, `options.json` per le preferenze e `layout.json` per le schermate. La sottocartella `origins` registra quali termini sono stati aggiunti dal modello.
- **Nomi dei profili.** `UserDefaults` del bundle `it.translategame.desktop`, chiave `namedProfiles`.

I profili non salvano chiavi API, token, indirizzi né consensi. `layout.json` contiene solo nomi generici, posizioni, colori e tipi di zona, senza immagini e senza testo del gioco. Per rimuovere l'app e i dati chiudi Ludoglot e sposta nel Cestino `Ludoglot.app` e la cartella `~/Library/Application Support/TranslateGame/`.

---

## 7. Che cosa è stato verificato

Per le scritte molto piccole prova **Accurate OCR for small text**. Su un’immagine sintetica 1280 × 800 con Helvetica a 14 punti, la modalità rapida ha confuso più volte “rn” con “m” in “Return”. La modalità accurata ha letto correttamente tutte le 20 ripetizioni della frase. La resa dipende dal carattere e dallo sfondo.

Con la 0.5.0 ho eseguito `macos/test.sh` fino a `STOP OK`. Ho acquisito nuovamente la pausa di *Disco Elysium* e la schermata Expansion di *Writ of Flight* dalle finestre dei giochi. La prova ha usato Apple Vision, Hy-MT3 in italiano e il disegno AppKit su una superficie di 1.470 × 923 punti. Ha mostrato tutti i blocchi selezionati, rispettivamente 34 e 17. Ho controllato separatamente un dialogo salvato di 7 blocchi.

Ho ripetuto le letture di 16 schermate con gli stessi dati OCR per ogni versione. Ho misurato i rettangoli disegnati da AppKit, inclusi i margini. La 0.4.6 aveva un’intersezione tra i margini di due pannelli nella pausa. La 0.5.0 ha mostrato i 377 blocchi selezionati senza intersezioni fra gli sfondi. In cinque schermate di dialogo in sequenza il prefisso del giocatore è diventato `TU` in tutte le 14 occorrenze. Il nome `Whirling-in-Rags` è rimasto invariato nelle tre schermate in cui compariva. Alcune frasi si ripetono e il modello può ancora sbagliare il senso di una parola, ad esempio “Brief” nella risposta a Kim.

Per la 0.4.6 ho acquisito la pausa di *Disco Elysium* e la schermata Expansion di *Writ of Flight* dalle due finestre aperte. Ho applicato Apple Vision, Hy-MT3 in italiano e il renderer dell’app alle catture, senza analisi esterna. Sono stati mostrati tutti i blocchi selezionati, 34 nella pausa e 17 in Expansion. Ho controllato anche 7 blocchi di un dialogo salvato, con 6 battute nello stesso pannello e il pulsante separato. Per la versione locale di *Writ of Flight* il profilo automatico riconosce l’app dal suo identificativo.

Il controllo geometrico sulle due letture nuove e sulle 14 letture OCR archiviate non ha trovato intersezioni fra le aree massime assegnate ai pannelli e alle etichette esterne. La prova misura gli spazi assegnati. Restano possibili errori di lettura, ombre attorno ai caratteri, nomi tradotti alla lettera e righe parzialmente visibili nel gioco. Per Google ho simulato il servizio senza una chiave reale.

Con la 0.4.5 ho ripetuto la prova con finestre sintetiche e Hy-MT3 e ho riletto con Apple Vision le 14 catture salvate di *Disco Elysium*. Il confronto locale ha distinto dialogo, pausa e opzioni con i tre schemi appresi in precedenza. Non è una misura della precisione di ogni parola.

Con la 0.4.0, su un Mac con *Disco Elysium* in inglese a finestra intera, `Hy-MT3 1.8B` e lettura accurata.

- **Schermate.** Dialogo, menu di pausa e opzioni imparati da zero con Codex CLI (`gpt-6-luna`, sforzo `low`), in 5–10 s ciascuno. Quattordici catture reali riconosciute correttamente con le schermate salvate, in circa 1 ms.
- **On input.** Avanzamento di un dialogo da tastiera, apertura del menu, clic su una voce, ritorno al gioco.
- **Spegnimento e ripresa.** Nessuna lettura da spento e pagina nuova tradotta alla ripresa.
- **Lettura a intervalli.** Preset **Fast** su un'area personalizzata, con **Learn this screen** a sessione attiva.
- **Prova completa con finestre sintetiche.** Chiusa da `STOP OK`.

Solo con la 0.3.0. Una richiesta reale di **Deep analysis** a Claude Code (Sonnet).

Solo con la 0.2.0.

- Finestre sintetiche di un altro processo e API dirette di Anthropic e OpenAI.

Restano fuori da queste prove.

- Un controller fisico. La registrazione dei pulsanti è coperta solo da test simulati.
- La finestra delle impostazioni usata a mano da avvio ad arresto con la 0.5.0.
- Una sessione con traduzione affidata a un servizio esterno, dall'avvio all'arresto.
- Altri giochi e altre schermate di *Disco Elysium*.
- Scheda HDMI fisica e OBS.
- Google Translate, Google Gemini e server compatibili remoti, coperti solo da test automatici con dati simulati.
- `Qwen3 1.7B` e `Qwen3 4B`, per cui sono stati verificati solo metadati, licenza, dimensione e SHA-256.

---

## 8. Checklist rapida di collaudo locale

- [ ] Titolo **Ludoglot 0.5.0** e nessun'altra copia aperta. Con una seconda copia compare **Another copy is open**.
- [ ] Permesso **Screen Recording** attivo per **Ludoglot**. Modelli e profili precedenti visibili.
- [ ] Se compili, build riuscita con archivio `b13604` verificato e `bash macos/test.sh` chiuso da `STOP OK`.
- [ ] Prova offline con `Hy-MT3 1.8B` su una frase ferma. **Entire window**, più scritte tradotte in posizione, pausa al cambio finestra, ripresa, **Stop** e `⌃⌥T`.
- [ ] **Custom**. Trascinamento, `Enter`, `Esc`, **Edit area…**, ritorno a **Entire window** e nuova spunta di **Allow reading**.
- [ ] Esito dell'ultima lettura. Schermata vuota, soli contatori, testo fermo, ritorno a Ludoglot con la lettura in pausa.
- [ ] **Shortcuts**. Cambio di una combinazione da tastiera e, con un controller collegato, nome e pulsanti registrati.
- [ ] **On input**. Traduzione dopo un clic, nessuno sfarfallio a schermo fermo, traduzioni nascoste mentre cammini.
- [ ] **Turn reading off** con pulsante e `⌃⌥H` in **Manual**, **On input** e **Balanced**.
- [ ] **Screens**. Nome cambiato, zona esclusa e colore fissato visibili alla sessione successiva.
- [ ] **Manual** con `⌃⌥R`. Una lettura alla prima pressione, testo nuovo tradotto con una sola pressione, stessa pagina nascosta, nessuna lettura senza comando.
- [ ] **Modes**. **Use this model for every task**, comparsa delle opzioni narrative con il contesto attivo o con il modello unico, cambio di lingua e scheda senza perdere le scelte.
- [ ] **Reading preset**. **Fast**, **Balanced** e **Power saver** non cambiano modelli, glossario o area.
- [ ] Consensi. **Start** resta bloccato senza il consenso per testo o immagini, usando solo chiavi fittizie. I consensi si azzerano al cambio di area o servizio.
- [ ] **Glossary**. Regola in **My rules**, voce in **Added by the model** resa tua con **Pin** e **Save**, valori ritrovati dopo chiusura e riapertura.
- [ ] **Deep analysis**. Prima pressione su un dialogo, stato `Learning this screen…`, pagina ricomposta, seconda schermata simile riconosciuta senza richieste, **Learn again**.
- [ ] **Base style**. Carattere, dimensione, colori e opacità ritrovati alla riapertura.
- [ ] Anteprima video in finestra con **Custom** sul solo video, se hai una scheda di acquisizione.
