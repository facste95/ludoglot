# Guida di prova su Steam Deck (Decky Loader)

> **Stato delle verifiche.** Nessuna prova fisica su Steam Deck è stata ancora eseguita. Il plugin 0.5.0 è stato provato con Steam simulato sul bundle compilato. La suite automatica copre chiamate RPC, OCR, catture e CLI simulati. Contorno dell'area, overlay a menu chiusi e controller vanno verificati sul dispositivo. Per `Qwen3 1.7B` e `Qwen3 4B` sono stati verificati solo metadati ufficiali, licenza (`Apache-2.0`), dimensioni e SHA-256.

Questa guida serve per installare e verificare in Gaming Mode lo ZIP di prova `Ludoglot.zip`, senza modificare SteamOS e senza privilegi di root.

Il pannello è in inglese. Questa guida riporta i nomi dei comandi come compaiono a schermo. La lingua di arrivo predefinita è l'italiano.

---

## 1. Requisiti, incertezze SteamOS e avvisi prima di iniziare

- **Decky Loader** deve essere già installato a parte ([SteamDeckHomebrew/decky-loader](https://github.com/SteamDeckHomebrew/decky-loader)). Il plugin non richiede il flag `root` (`"flags": []`).
- **Strumenti attesi su SteamOS.** Servono `pw-dump` (PipeWire con un'unica sorgente `Video/Source` di nome `gamescope`), `gst-launch-1.0` (GStreamer 1.24+ con `pipewiresrc`, `videorate`, `videoscale`, `videoconvert`, `videocrop`, `fdsink`), `/usr/bin/setpriv --pdeathsig KILL`, librerie di sistema compatibili con `llama-server` (`libgomp`, `libssl`, `glibc`) e certificati CA validi per i download HTTPS. La disponibilità esatta cambia tra versioni di SteamOS e va verificata sul dispositivo.
- **Visibilità dell'overlay.** Per mostrare le traduzioni a pannello chiuso senza togliere input al gioco, il plugin usa una funzione interna di composizione di Steam. Se un aggiornamento di SteamOS o di Steam la cambia o la rimuove, **Start** resta bloccato con `Steam overlay unavailable`.
- **Avviso [Gamescope #2641](https://github.com/ValveSoftware/gamescope/issues/2641).** La cattura tiene una sola connessione PipeWire per sessione. Esegui comunque le prime prove **senza progressi di gioco non salvati**. Su alcune versioni di SteamOS l'uso o la chiusura di client PipeWire verso Gamescope può dare instabilità.
- **Solo giochi offline.** La lettura continua di giochi online non è supportata e *Path of Exile 2* (AppID `2694490`) è bloccato.
- **Prima prova offline.** Per il primo collaudo non servono chiavi API né CLI.

---

## 2. Passaggio da TranslateGame a Ludoglot

Decky Loader assegna a ogni plugin le proprie cartelle (`DECKY_PLUGIN_SETTINGS_DIR` e `DECKY_PLUGIN_RUNTIME_DIR`), di solito con il nome del plugin indicato in `plugin.json`. Con il nuovo nome Decky fornisce cartelle nuove, di solito `~/homebrew/settings/Ludoglot/` e `~/homebrew/data/Ludoglot/`. Ludoglot non legge e non migra i file delle vecchie cartelle di `TranslateGame`.

Se avevi già installato `TranslateGame` segui questi passi.

1. Apri **TranslateGame** in Gaming Mode e ferma la sessione.
2. Passa in **Desktop Mode** e copia a mano le vecchie cartelle, di solito `~/homebrew/settings/TranslateGame/` per impostazioni, glossari e profili e `~/homebrew/data/TranslateGame/` per modelli, motore e OCR.
3. Disinstalla **TranslateGame** da Decky Loader. Non tenere i due plugin installati o attivi insieme.
4. Installa `Ludoglot.zip` come descritto sotto. Per riusare glossari, profili o file già scaricati copiali a mano nelle nuove cartelle di **Ludoglot**, a sessione ferma. Poi usa **Verify and repair** nel catalogo locale per ricontrollare gli SHA-256.

---

## 3. Installazione locale da ZIP

1. Prendi `Ludoglot.zip` dalla consegna `out/Ludoglot-0.5.0/` e copialo sullo Steam Deck, per esempio in `Downloads`. Puoi confrontare `shasum -a 256 Ludoglot.zip` con la riga di `SHA256SUMS`. Se parti dal sorgente, `npm ci && npm run check` genera lo stesso pacchetto in `out/Ludoglot.zip`.
2. Passa in **Gaming Mode** e premi il pulsante **Quick Access (`...`)**.
3. Apri **Decky**, poi le impostazioni con l'icona dell'ingranaggio, e attiva la modalità sviluppatore (**Developer**).
4. Nella scheda sviluppatore scegli **Install Plugin from ZIP** e seleziona `Ludoglot.zip`.
5. Apri **Ludoglot** dall'elenco dei plugin di Decky.

Con un gioco aperto il titolo del pannello riporta il nome del gioco seguito da **Ludoglot 0.5.0**. Se la versione non compare stai usando un plugin precedente.

---

## 4. Fonti, dimensioni, catalogo locale e rimozione

Lo ZIP non contiene binari né modelli. Nella sezione **Installation on this Deck** vedi i componenti richiesti dai ruoli scelti e il selettore **Local catalog**, che elenca anche i modelli già installati ma non selezionati. Per ogni voce vedi fonte, dimensione, spazio richiesto e spazio libero. Lo spazio richiesto comprende una riserva di 128 MiB (~134 MB) per estrarre `llama-server`. Motore e OCR condivisi sono salvati una volta sola.

| Scelta | File scaricati | Dimensione download | Origine ufficiale |
|---|---|---|---|
| **English OCR** (solo OCR) | `tesseract.x86_64` (13,3 MB) + `eng.traineddata` (4,1 MB) | ~17,4 MB | [DanielMYT/tesseract-static](https://github.com/DanielMYT/tesseract-static/releases/tag/tesseract-5.5.6) · [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) |
| **Motore CPU + OCR** (condivisi tra i modelli locali) | `llama-b13604-bin-ubuntu-x64.tar.gz` (24,8 MB, ~88 MB estratti) + OCR (17,4 MB) | ~42,2 MB | [ggml-org/llama.cpp b13604](https://github.com/ggml-org/llama.cpp/releases/tag/b13604) + OCR sopra |
| **Hy-MT3 1.8B** (predefinito, solo traduzione) | `Hy-MT3-1.8B-Q4_K_M.gguf` | ~1,35 GB (`1.348.432.160` byte) | [tencent/Hy-MT3-1.8B-GGUF](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF) |
| **Qwen3 0.6B** | `Qwen3-0.6B-Q8_0.gguf` | ~639 MB (`639.446.688` byte) | [Qwen/Qwen3-0.6B-GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) |
| **Qwen3 1.7B** *(metadati verificati)* | `Qwen3-1.7B-Q8_0.gguf` | ~1,83 GB (`1.834.426.016` byte) | [Qwen/Qwen3-1.7B-GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) |
| **Qwen3 4B** *(metadati verificati)* | `Qwen3-4B-Q4_K_M.gguf` | ~2,50 GB (`2.497.280.256` byte) | [Qwen/Qwen3-4B-GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF) |
| **Gemma 4 E2B · experimental** | `gemma-4-E2B_q4_0-it.gguf` | ~3,35 GB (`3.349.516.256` byte) | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |
| **Gemma 4 E2B + vision** (opzionale per **Deep analysis** in locale) | `gemma-4-E2B_q4_0-it.gguf` + `gemma-4-E2B-it-mmproj.gguf` (`986.833.664` byte) | ~4,34 GB (`4.336.349.920` byte) | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |

- **Download and install** scarica solo i file mancanti o danneggiati. Su un modello già installato il pulsante diventa **Verify and repair**.
- Ogni file è verificato con dimensione esatta e **SHA-256** prima dell'uso.
- Un download interrotto o annullato resta inutilizzabile e non sovrascrive una copia valida.
- **Rimozione confermata.** Per i modelli presenti compare **Remove model**. Per `Gemma 4 E2B + vision` compare **Remove vision component only**, che toglie solo il proiettore `gemma-4-E2B-it-mmproj.gguf` e lascia i pesi di testo. Seguono **Confirm removal** e **Cancel removal**. La rimozione è bloccata durante un download o una sessione attiva e rifiuta percorsi esterni e link simbolici.
- Dopo l'installazione puoi spegnere la rete e tradurre offline.

---

## 5. Uso con controller e impostazioni

Il pannello è pensato per il controller nel menu Quick Access (`...`). La prova fisica resta da eseguire. Le impostazioni si cambiano solo a sessione ferma.

Dall'alto il pannello mostra il titolo con la versione, i consensi e **Start**, poi **Screen**, **Deep analysis**, le schermate salvate, **Languages**, **Modes**, **Installation on this Deck** e **Glossary**.

### Avvio base (locale e offline)

Per la prima prova scegli una schermata ferma con una frase inglese semplice.

1. Avvia un **gioco offline**. *Path of Exile 2* (AppID `2694490`) è escluso.
2. Apri Quick Access (`...`) e poi **Ludoglot**.
3. In **Screen** lascia **Area to read** su **Entire screen**.
4. In **Languages** controlla **Translate to**. La scelta predefinita è `Italian`.
5. In **Installation on this Deck** installa `Hy-MT3 1.8B` con **Download and install**.
6. In alto attiva **Confirm offline play**. Sotto leggi `Read the entire screen` oppure `Read the selected area`.
7. Premi **Start** e chiudi subito il menu Quick Access.
8. Per fermare riapri Quick Access, poi **Ludoglot**, poi **Stop**. **Stop** chiude cattura, OCR e processo del modello, svuota l'overlay e lascia i file scaricati.

### Sezione Screen

- **Area to read.** Le scelte sono solo **Entire screen** e **Custom**.
  - **Entire screen** è predefinita. Legge e traduce sul posto i blocchi di tutta la schermata.
  - **Custom** mostra un contorno sul gioco e una miniatura nel pannello. Regola i quattro cursori in percentuale **Left**, **Top**, **Width** e **Height** con il controller. Il passo è 1% e la dimensione minima è 5%.
  - **Confirm area** applica il rettangolo. **Cancel** lo scarta. Finché non scegli, **Start** resta bloccato con `Confirm or cancel the selection.`
  - **Edit area** riapre i cursori su un'area già confermata.
  - Regolare l'area non avvia alcuna lettura e non invia nulla. OCR e immagini per **Deep analysis** restano dentro l'area confermata. Una selezione non confermata viene scartata se chiudi il pannello o cambi gioco.
- **Reading preset.** Scegli **Manual**, **On input** o una frequenza automatica tra **Fast**, **Balanced** (predefinita) e **Power saver**.
- **Scorciatoie.** **Shortcut** traduce in **Manual** e parte da **L4 + R4**. **Hide shortcut** spegne o riaccende la traduzione in ogni modo e parte da **L5 + R5**. Con **Record shortcut** registri da uno a quattro pulsanti. **Record on device** compare se il plugin può leggere `/dev/input` e accetta anche tastiera, mouse e pad che Steam non inoltra. I controller collegati compaiono con il loro nome.
- **Wait 5 seconds.** È attivo all'inizio. Il conteggio parte da **Start**. La lettura comincia solo quando il ritardo è passato e tutti i menu Steam sono chiusi.

### Traduzione in posizione e aggiornamento automatico

- **Enhanced OCR.** In **Screen** attivalo se il testo è piccolo o poco contrastato. Prima della lettura Tesseract riceve l'area con contrasto adattato per zone e dimensioni raddoppiate. Coordinate e colori restano quelli originali. Se la lettura rallenta o alcune parole scompaiono, prova **Custom** su una zona più piccola o disattiva il filtro. È spento inizialmente e si salva per gioco all'avvio della sessione con un profilo.
- **Più blocchi sul posto senza modello visivo.** Tesseract `5.5.6` estrae testo e coordinate. Le righe di una stessa battuta o scelta diventano un blocco, fino a 96 per lettura, nella posizione dell'originale. In lettura automatica compaiono insieme. In manuale ciascuna compare appena è pronta. Numeri isolati e contatori come `FPS`, `CPU`, `GPU` e temperature vengono scartati. Ogni blocco stabile compare nella sua zona, usa lo spazio libero sotto di sé, poi riduce il carattere e infine scorre se il testo non entra.
- **Ciclo senza rilettura.** Per non tradurre il proprio overlay, dopo aver mostrato i blocchi la cattura si ferma per circa 3,6 s. Poi l'overlay viene nascosto e la lettura riprende dopo due fotogrammi puliti. Il ciclo continua anche se la scena non cambia.
- **Esito dell'ultima lettura.** A sessione attiva, in cima al pannello una riga dice che cosa è successo all'ultima lettura. Resta visibile quando riapri il menu e la lettura va in pausa. Mostra solo conteggi e messaggi fissi, mai il testo letto.

### Lettura dopo ogni input e spegnimento

- **On input** legge dopo una pressione, quando i comandi si fermano per 0,35 s. Se il testo sembra incompleto ripete la lettura fino a tre volte.
- **Hide translation** nel pannello, o la sua scorciatoia, ferma OCR e traduzioni senza scaricare il modello. **Show translation** li riprende.
- Il plugin riceve i pulsanti da Steam. Se Steam non li inoltra durante la partita usa la lettura passiva di `/dev/input`, quando il sistema la permette. Conta le pressioni e ricorda solo i pulsanti delle tue scorciatoie.

### Lettura manuale e cache di sessione

- Dopo **Confirm offline play** e **Start** attendi il caricamento, l'eventuale ritardo e la chiusura dei menu Steam. Senza comando il plugin resta su `Waiting for the shortcut` e non acquisisce fotogrammi.
- La prima pressione in gioco legge una volta e traduce sul posto. Con una traduzione a schermo la pressione successiva la toglie e legge di nuovo. Il testo nuovo viene tradotto. Se la pagina è la stessa lo schermo resta libero.
- Se la lettura non trova blocchi o la richiesta fallisce, il comando successivo riprova. Un errore non chiude la sessione.
- L'apertura di un menu Steam o la perdita del primo piano nascondono subito l'overlay.
- La cache confronta il testo di ogni blocco nella sessione. Le scritte invariate vengono riusate subito, anche in un'altra posizione.
- I comandi del controller sono passivi e non inviano input al gioco. La combinazione può coincidere con tasti già usati dal gioco, oppure Steam può non inoltrarla durante la partita. Scegli tasti che il gioco non usa. In alternativa apri il pannello a sessione attiva, premi **Translate when the menu closes** e torna al gioco.
- Questa modalità non è stata provata su uno Steam Deck fisico.

### Deep analysis

**Deep analysis** richiede un modello e funziona con ogni **Reading preset**. Serve a riconoscere le schermate del gioco e a mostrare ogni testo nel modo giusto.

- **Che cosa fa.** Su una schermata nuova la traduzione parte subito con il raggruppamento generico. Intanto il modello riceve l'immagine e le righe lette. Dà un nome alla schermata e alle zone e indica quali righe formano una battuta, una scelta o un'etichetta. Quando risponde, la pagina ancora visibile viene ricomposta.
- **Quando impara.** Con **Manual** e **On input** ogni schermata nuova viene imparata da sola. Con la lettura a intervalli premi **Learn this screen** sulla schermata che vuoi.
- **Che cosa resta salvato.** Il profilo conserva fino a 24 schermate, con nome, posizioni in percentuale, spaziature, colori e tipo di zona. Non contiene testo né immagini. Dalla volta dopo la schermata viene riconosciuta sul dispositivo, senza richieste, anche con **Deep analysis** spenta.
- **Due pagine dello stesso menu.** Vengono riconosciute come schermate diverse, per esempio `Pause menu - Controls` e `Pause menu - Settings`.
- **Dove le modifichi.** A sessione ferma il pannello elenca le schermate salvate. Puoi spegnere **Translate this screen**, scegliere per ogni zona **One block**, **Separate labels** o **Do not translate** e usare **Forget this screen**. I colori per zona si scelgono solo sul Mac.
- **Chi traduce.** La traduzione resta al modello scelto in **Translation**, anche locale.
- **Quale modello scegliere.** Un servizio esterno o una CLI che legge le immagini. Se il modello accetta solo testo, un servizio esterno riceve le sole righe con le posizioni. In locale serve `Gemma 4 E2B + vision`. Se la traduzione usa già un servizio generativo esterno viene proposto quello.
- **Se il raggruppamento non va bene.** A sessione attiva premi **Learn again**, poi ripeti il comando sulla schermata da imparare. La schermata nuova sostituisce quella riconosciuta.
- **Consenso.** Con un servizio esterno o una CLI serve un consenso separato, valido per una sessione. Vengono inviati l'immagine dell'area scelta e il testo letto. Possono esserci costi o consumo di quota.
- **Se il modello sbaglia o non risponde.** La traduzione continua con il raggruppamento generico.

Gli stili grafici automatici delle versioni precedenti non ci sono più. I vecchi file `styles.json` restano nei profili ma non vengono letti.

#### Come verificare Enhanced OCR

Apri un menu fermo con caratteri piccoli, seleziona **Manual** e prova prima con il filtro spento. Ferma la sessione, attiva **Enhanced OCR** e leggi di nuovo la stessa area. Confronta nomi, numeri, parole mancanti e posizione dei riquadri. Controlla anche una scena priva di testo, dove il filtro può aumentare il tempo di lettura.

Nelle prove di Opus con Tesseract su 72 immagini sintetiche a 1280 × 800, la quota di parole corrette è passata dall'81% al 98%. Su altre 46 immagini con caratteri diversi è passata dall'83% al 99%. Sono prove in emulazione. Restano da misurare sul Deck la velocità, il consumo e la resa con i caratteri dei giochi reali. Il filtro riguarda le letture con coordinate, mentre i vecchi profili a banda singola continuano a usare la lettura originale.

### Sezione Modes

**Modes** riunisce traduzione, contesto, aspetto e tempi.

- **Base style.** Scegli carattere (**Sans serif**, **Serif**, **Monospace**), dimensione, colore del testo, sfondo e opacità. **Same as the game** segue la dimensione del testo originale. Una dimensione scelta vale per uno schermo alto 800 pixel e si adatta agli altri. Se una traduzione lunga non entra il carattere si riduce comunque. **Automatic** segue il colore di fondo del gioco. Con opacità ridotta può trasparire il testo originale. Avvia la traduzione per salvare lo stile nel profilo. Senza profilo la modifica è temporanea.
- **Paragrafi e menu con Hy-MT3.** Di norma ogni paragrafo e ogni scelta viaggiano interi. Per conservare tasti e segnaposto, le parti di testo attorno a questi simboli vengono tradotte separatamente. Sul Deck le richieste vanno una alla volta. Il testo compare mentre il modello lo scrive. Le etichette corte di un menu viaggiano in gruppi numerati di massimo 16.
- **Reasoning effort nelle API.** Con OpenAI `gpt-6-luna` e Claude `claude-haiku-5-5`, scegli `none` per disattivare il ragionamento. Per Haiku viene impostato anche lo sforzo minimo `low`. **Default** lascia la scelta al servizio. Usalo se il modello non supporta questo parametro.
- **Translation.** In **Provider** scegli **On this Deck**, **Google Translate · Cloud API**, **Google Gemini**, **Anthropic Claude**, **OpenAI**, **OpenAI-compatible** (Ollama incluso), **Codex CLI · OpenAI** oppure **Claude Code CLI · Anthropic**. I modelli locali sono `Hy-MT3 1.8B`, `Qwen3 0.6B`, `Qwen3 1.7B`, `Qwen3 4B` e `Gemma 4 E2B · experimental`.
- **One model for everything.** Compare quando la traduzione usa un servizio generativo esterno, una CLI oppure `Gemma 4 E2B` locale. Se lo attivi, lo stesso modello traduce, segue il contesto e, con **Deep analysis** attiva, impara i layout.
- **Context analysis.** Parte da **Off**. Accetta un modello locale diverso da `Hy-MT3 1.8B`, un servizio esterno, una CLI oppure **Combine with translation**. Con Google Translate o `Hy-MT3 1.8B` come traduttore quest'ultima scelta non è disponibile. Traduzione e contesto locali possono usare modelli diversi, per esempio `Hy-MT3 1.8B` per la traduzione e Qwen3 per il contesto. Due modelli locali diversi usano più memoria.
- **Narrative analysis.** Con il contesto attivo, apri **Narrative options** e scegli quali informazioni conservare durante la sessione. **Character names and aliases** segue nomi e alias espliciti, **Places and setting** i luoghi e **Current scene** gli eventi utili a capire le battute successive. **Glossary and translation checks** raccoglie suggerimenti, inserimento automatico, terminologia, tono e controlli su numeri e negazioni. Le regole del glossario hanno sempre la precedenza.
- **Timing.** Apri **Frequency and timeouts** per personalizzare il preset scelto in **Screen**.

Più modelli locali insieme usano più RAM. Se nessun ruolo è locale basta installare **English OCR**.

#### Quante richieste partono

- Con **Combine with translation**, o con **One model for everything**, traduzione e analisi narrativa viaggiano nella stessa richiesta. Con CLI e servizi generativi esterni due o più blocchi nuovi viaggiano insieme, nell'ordine di lettura, fino a 96 blocchi e 3.200 caratteri per richiesta. La richiesta porta le regole del glossario che servono e, a un modello diverso da `Hy-MT3 1.8B`, gli ultimi paragrafi già usciti dallo schermo. Se una risposta non è valida, Ludoglot riprova i soli blocchi mancanti. In questo caso l'analisi usa i tempi della traduzione.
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

- **Google Gemini**, **Anthropic Claude**, **OpenAI** e **OpenAI-compatible**.
  - La chiave API o il token facoltativo restano solo in memoria fino allo scaricamento del plugin o allo svuotamento del campo. Non finiscono su disco, nei profili o negli URL.
  - Per **OpenAI-compatible** l'indirizzo in **API endpoint** deve finire in `/v1`, per esempio `http://192.168.1.20:11434/v1`. HTTP è ammesso solo su `localhost` o su rete locale privata e senza token. In quel caso il testo viaggia in chiaro nella rete locale. Con un token o fuori dalla rete locale serve HTTPS.
  - **Load models** contatta il servizio anche prima di **Start**, senza inviare dialoghi. Puoi sempre scrivere l'ID in **Model ID**.
- **Codex CLI · OpenAI** e **Claude Code CLI · Anthropic**.
  - Richiedono `codex` o `claude` già installati in un percorso standard (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, `/usr/bin`) e già autenticati. Non c'è campo token. **Reasoning effort** offre `low`, `medium`, `high` e `xhigh`, oltre al valore predefinito.
  - Partono in una cartella isolata senza shell, strumenti, subagent o allegati automatici. Per le immagini Codex riceve un PNG temporaneo privato, rimosso subito dopo la chiamata. Non c'è garanzia su abbonamento, costi o log presso i fornitori.

#### Consensi per sessione

- Se traduzione o contesto usano un servizio esterno o una CLI devi attivare **Allow text sharing for this session**. La descrizione elenca i destinatari di traduzione e contesto.
- Se **Deep analysis** usa un servizio esterno o una CLI devi attivare anche **Allow image sharing**. Vengono inviati l'immagine dell'area scelta e il testo letto sulle schermate nuove. Con un modello locale non serve alcun consenso di invio.
- I due consensi si azzerano a ogni modifica di area, modello, servizio, collegamento o profilo e alla riapertura del pannello, senza perdere le scelte fatte. Non c'è passaggio automatico a un altro servizio.

#### Preset e tempi

Con **Reading preset** puoi passare a **Manual** senza perdere i tempi personalizzati. I tre preset automatici sono **Fast**, **Balanced** e **Power saver**. Un preset non tocca modelli, glossario o area, ma cambia i tempi di tutti i ruoli, anche di quelli spenti. Se i valori non corrispondono a un preset compare **Custom**.

| Preset | OCR | Translation locale | Translation esterna o CLI | Narrative |
|---|---|---|---|---|
| **Fast** | `250 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `3000 ms / 60 s` |
| **Balanced** | `500 ms / 8 s` | `0 ms / 30 s` | `1000 ms / 90 s` | `3000 ms / 60 s` |
| **Power saver** | `1000 ms / 8 s` | `1500 ms / 30 s` | `1500 ms / 90 s` | `15000 ms / 60 s` |

**Frequency and timeouts** apre i singoli valori, con `interval (ms)` e `timeout (s)` per ogni ruolo attivo. Con **Manual** e **On input** `OCR` ha solo il tempo massimo.


### Profilo e glossario

**Glossary profile** si trova in fondo a **Installation on this Deck**.

- `Automatic · <Gioco>` usa il gioco corrente.
- `No profile` non salva regole né layout.
- `Steam · <AppID>` usa il glossario salvato di un altro gioco. Passano solo i termini. Le schermate restano quelle del gioco corrente.

La sezione **Glossary** riporta la lingua di arrivo nel titolo. In **List** scegli uno dei tre elenchi.

- **My rules** contiene le regole che hai scritto o confermato.
- **Added by the model** contiene i termini aggiunti dal modello durante la sessione. Il modello li aggiunge solo se sono attivi **Suggest terms** e **Add suggestions automatically**.
- **Suggestions** contiene le proposte non ancora accettate.

In **Rule** scegli una voce oppure `New entry`. Scrivi **English text** e lascia **Keep original** oppure scrivi una **Fixed translation**. **Save rule** salva una tua regola. Su una voce del modello o su una proposta il pulsante diventa **Save as my rule** e la voce passa tra le tue regole, anche se non cambi il valore. **Delete rule** elimina la voce.

Il modello non può sostituire una tua regola. I termini salvati dalle versioni precedenti compaiono in **My rules**. Ogni profilo e lingua ha fino a 100 regole da 160 caratteri per campo. I profili non salvano chiavi, indirizzi o consensi.

---

### Prova dei dialoghi e dei menu nella 0.5.0

1. Scegli Hy-MT3, italiano e sostituzione sul posto. Entra in una conversazione e avanza di una battuta. Controlla che il prefisso `YOU` diventi `TU` e che i nomi ricorrenti rimangano riconoscibili. Prova anche con una voce del tuo glossario per il personaggio.
2. Passa dalla pausa alle impostazioni. Se entrambe mostrano `SAVE GAME` e `LOAD GAME`, la traduzione di `QUICK SAVE` deve essere sempre `SALVATAGGIO RAPIDO`. Le voci isolate fuori da questi menu vengono affidate al modello.
3. Prova un paragrafo che supera lo spazio disponibile. La durata delle pagine va da 3,5 a 18 secondi, calcolata a circa 17 caratteri al secondo. Ricontrolla dopo un cambio di schermata.

I nomi riconosciuti automaticamente restano in memoria per la sessione. Le traduzioni possono essere salvate nella cache se attivata. Un nome riconosciuto in seguito non modifica le traduzioni già memorizzate. Hy-MT3 riceve i nomi come suggerimenti e traduce una frase alla volta, quindi può sbagliare genere e registro. Google usa il glossario esplicito senza questi suggerimenti automatici.

## 6. Console in una finestra di anteprima

Ludoglot non apre un ingresso HDMI e non usa la videocamera. Su Deck legge solo l'app che Steam mostra tramite Gamescope.

- La console va collegata a una scheda di acquisizione.
- Il programma che mostra l'anteprima, per esempio OBS, deve girare in Gaming Mode ed essere riconosciuto da Steam come app attiva.
- Con **Custom** ritaglia il solo video ed escludi bordi e comandi del player.
- La traduzione compare sullo schermo del Deck e non sul televisore.

Questo percorso non è stato provato su un Deck né con una scheda fisica.

---

## 7. Risoluzione problemi

### Nessuna traduzione dopo Start

1. Controlla che il titolo del pannello riporti **Ludoglot 0.5.0**.
2. Chiudi sia Quick Access sia il menu Steam e aspetta gli eventuali cinque secondi.
3. Riapri il pannello e leggi l'esito dell'ultima lettura in cima.

| Messaggio | Significato e azione |
|---|---|
| `Starting…` / `Checking files…` / `Loading the model…` | La sessione si sta avviando. Attendi. |
| `Close the Steam menus` | Un menu Steam è aperto. La lettura parte quando lo chiudi. |
| `Waiting before reading…` | Sta passando il ritardo di **Wait 5 seconds**. |
| `Waiting for the shortcut` | Lettura manuale in attesa del comando. |
| `No text detected. Check the selected area.` | L'OCR non ha trovato righe. Controlla l'area o torna a **Entire screen**. |
| `3 lines detected · No translatable text.` | Sono state lette solo righe scartate, per esempio numeri e contatori. Il numero cambia secondo la lettura. |
| `Text was still changing when reading paused.` | Il testo stava cambiando quando hai aperto il menu. |
| `Reading paused while translating.` | La richiesta al modello era in corso quando hai aperto il menu. |
| `Translated blocks · 2 of 3` | Blocchi mostrati sul totale dei blocchi traducibili. |
| `Reading paused before retry.` | Dopo un errore temporaneo il plugin stava per riprovare. |
| `Translation failed. Check the service and model.` | Il modello o il servizio ha dato errore. |

### Altri messaggi

| Messaggio o sintomo | Causa probabile e azione |
|---|---|
| `Steam overlay unavailable` / `Could not detect the Steam menu` / `Could not detect game focus` / `Could not detect sleep mode` / `Game status unavailable` | Interfaccia interna di Steam cambiata o non accessibile. La sessione non può partire in sicurezza. Annota versione di SteamOS e di Decky nella scheda di collaudo. |
| `Reading interrupted. Check Gamescope, GStreamer and OCR.` | Manca `pw-dump`, il nodo PipeWire `gamescope`, un plugin GStreamer oppure `tesseract.x86_64` non parte. Verifica gli strumenti della checklist. |
| `Invalid file. Try downloading it again.` / `Not enough disk space` | Download corrotto o incompleto, oppure spazio libero inferiore a file più 128 MiB. Libera spazio e riprova. |
| `Download interrupted. Check the network, permissions and disk space.` | Lo scaricamento si è fermato. Riprova con **Download and install**. |
| `Program codex was not found. Install it and sign in` / `Unsupported CLI version. Update the program.` / `Sign in to the CLI from the terminal and try again.` | CLI assente dai percorsi standard, non aggiornata o non autenticata. Vale anche per `claude`. Verifica dal terminale in Desktop Mode. |
| `Check the model and your account permissions.` / `Usage limit reached. Try again later.` | Modello non abilitato per l'account oppure limite raggiunto. |
| `Request timed out. Increase the timeout.` / `Unreadable assistant response` | Risposta CLI scaduta o illeggibile. Aumenta il tempo massimo in **Frequency and timeouts** o riduci **Reasoning effort**. |
| `Analysis paused. Check the model and restart the session.` | Il modello di analisi narrativa ha dato errore o è scaduto. La traduzione continua senza analisi finché non riavvii. |
| `Connection to Decky lost` | Il pannello non ha risposto al servizio in tempo. Riapri il gioco e riavvia a mano. |
| `OCR is slow. Try again with a longer timeout.` | L'OCR ha superato il tempo massimo. Aumenta il valore di `OCR` in **Frequency and timeouts** o riduci l'area. |
| `Too much text in the selected area` | Troppo testo. Riduci l'area con **Custom**. |
| `Choose a model for Deep analysis.` | **Deep analysis** è attiva senza un modello. Sceglilo in **Layout model** o disattiva l'opzione. |
| `Screen analysis failed. Check its model.` | Il modello non ha dato un layout utilizzabile. La traduzione continua con il raggruppamento generico. |
| La combinazione non risponde in partita | Usa **Translate when the menu closes** oppure scegli un'altra voce in **Shortcut**. |
| Compare **Reload saved profile** | Il profilo del gioco non è stato caricato. Premi il pulsante per rileggerlo. |

---

## 8. Percorsi su disco, rimozione e rollback

Il plugin usa solo le cartelle fornite da Decky Loader.

- **Cartella del plugin.** Gestita da Decky, di solito `~/homebrew/plugins/Ludoglot`.
- **Impostazioni, profili e glossario (`DECKY_PLUGIN_SETTINGS_DIR`).** Di solito `~/homebrew/settings/Ludoglot/`. Contiene `<AppID>.json`, `glossary/<AppID>-<lingua>.json`, `profiles/<AppID>/options.json` e `profiles/<AppID>/layout.json`. La sottocartella `glossary/origins/` registra quali termini sono stati aggiunti dal modello.
- **Modelli, motore e OCR (`DECKY_PLUGIN_RUNTIME_DIR`).** Di solito `~/homebrew/data/Ludoglot/assets/`. Se la variabile non è impostata viene usata `assets/` dentro `DECKY_PLUGIN_SETTINGS_DIR`.

`layout.json` contiene solo nomi generici, posizioni, colori e tipi di zona, senza immagini e senza testo del gioco.

**Rollback sicuro, senza comandi distruttivi.**

1. Apri **Ludoglot** e premi **Stop**.
2. Disinstalla **Ludoglot** dal menu dei plugin di Decky Loader.
3. Per rimuovere anche modelli, layout e glossari passa in **Desktop Mode** ed elimina a mano le cartelle `Ludoglot` dentro `~/homebrew/settings/` e `~/homebrew/data/` dal gestore file.

---

## 9. Checklist di collaudo hardware

Esegui i passi in ordine su una sessione di gioco offline **senza progressi non salvati**. Non riportare dialoghi o contenuti privati del gioco nei verbali.

### A. Controlli preliminari di sistema (Desktop Mode, terminale utente, senza root)

- [ ] `which pw-dump gst-launch-1.0 setpriv` presenti.
- [ ] `for element in pipewiresrc videorate videoscale videoconvert videocrop fdsink; do gst-inspect-1.0 "$element" >/dev/null || echo "$element assente"; done` tutti presenti. Versione di GStreamer annotata.
- [ ] Con un gioco aperto in Gaming Mode, `pw-dump` mostra un solo nodo `Video/Source` con `node.name == "gamescope"` e `object.serial` positivo.
- [ ] Compatibilità di `llama-server` (`libgomp`, `libssl`, `glibc`) al primo avvio locale.

### B. Installazione, offline e traduzione sul posto

- [ ] Installazione di `Ludoglot.zip` riuscita. Titolo del pannello con **Ludoglot 0.5.0**. Vecchio `TranslateGame` rimosso dopo l'eventuale copia manuale.
- [ ] Download da zero di `Hy-MT3 1.8B`. Verifica annullamento, rete interrotta, nuovo tentativo e rimozione confermata di un modello di prova senza danneggiare installazioni valide.
- [ ] **Offline reale.** Spegni il Wi-Fi, apri un gioco offline, lascia **Entire screen** e `Italian`, premi **Start** e chiudi Quick Access.
- [ ] **Più blocchi e composizione.** A pannello chiuso compaiono più traduzioni nei rispettivi punti senza modello visivo. Il controller continua a comandare il gioco.
- [ ] **Aggiornamento senza rilettura.** Dopo circa 3,6 s le traduzioni si aggiornano senza rileggere l'overlay e senza fermarsi quando la scena resta identica. Annota l'eventuale sfarfallio.
- [ ] **Esito dell'ultima lettura.** Riapri il pannello su una schermata vuota, su soli contatori e su testo tradotto. Controlla che la riga in cima corrisponda.
- [ ] **On input.** Traduzione dopo ogni pressione, nessuna lettura a comandi fermi. Annota se i pulsanti arrivano da Steam o da `/dev/input`.
- [ ] **Hide translation** dal pannello e con **L5 + R5** in ogni modo di lettura.
- [ ] **Record shortcut** e, se compare, **Record on device**. Nome del controller corretto.
- [ ] **Manual.** Prova **L4 + R4** e **Translate when the menu closes**. La prima pressione legge una volta, la seconda traduce il testo nuovo oppure nasconde la stessa pagina, l'apertura dei menu pulisce lo schermo.
- [ ] **Custom con controller.** Il contorno è visibile sul gioco mentre regoli **Left**, **Top**, **Width** e **Height**. Prova **Cancel** e **Confirm area**. Vengono tradotte solo le scritte nell'area scelta. Nessuna lettura parte prima di **Start**. Poi torna a **Entire screen**.
- [ ] Ritardo di 5 s. Nessuna lettura prima di 5 s. Se chiudi il menu dopo 8 s la lettura parte da lì. **Stop** durante il conto alla rovescia annulla.
- [ ] Riapri Quick Access o il menu Steam. L'overlay scompare subito e alla chiusura la lettura riprende senza risposte tardive.
- [ ] Premi **Stop**. Nessuna scritta residua e nessun processo `llama-server`, `gst-launch-1.0` o `tesseract` attivo. Ripeti con cambio gioco e sospensione del Deck.
- [ ] **Glossary con controller.** Aggiungi una regola con **Keep original** e una con **Fixed translation**. Verifica che restino dopo la riapertura e che siano separate per gioco e lingua. Rendi tua una voce di **Added by the model** con **Save as my rule**.
- [ ] Blocco su *Path of Exile 2* (`2694490`) e nessuna acquisizione su Home e menu.

### C. Servizi, modello unico, preset, Deep analysis e consensi

- [ ] **Solo con chiavi fittizie.** **Start** resta bloccato senza **Allow text sharing for this session** e, con **Deep analysis** esterna, senza **Allow image sharing**. Cambia area, servizio o **One model for everything** e verifica che i consensi si azzerino senza perdere le scelte. Nessuna chiave nei log di Decky e Steam.
- [ ] **English OCR** installabile da solo quando nessun ruolo usa un modello locale.
- [ ] **Reading preset** (**Fast**, **Balanced**, **Power saver**) non cambia modelli, glossario o area.
- [ ] **Deep analysis.** Prima pressione su un dialogo, traduzione immediata, poi pagina ricomposta. Una seconda schermata simile viene riconosciuta senza richieste. Prova **Learn again**. Con `No profile` glossario e schermate non vengono scritti su disco.
- [ ] **Base style.** Carattere, dimensione, colori e opacità ritrovati alla riapertura.
- [ ] Con memoria sufficiente verifica a parte i modelli maggiori (`Qwen3 1.7B`, `Qwen3 4B`, `Gemma 4 E2B`) e annota RAM e tempi reali.
- [ ] Anteprima video di una console in Gaming Mode con **Custom** sul solo video, se hai una scheda di acquisizione.

---

## 10. Scheda misure hardware (in bianco, nessun contenuto privato)

Esegui il confronto sulla **stessa scena offline**, senza plugin e con plugin attivo, a caldo, su almeno **30 battute** di 3–12 parole visibili per almeno 3 s ciascuna.

### Metadati prova

- **Data.** `____-__-__`
- **Steam Deck.** `LCD / OLED`
- **Versione SteamOS.** `________________`
- **Versione client Steam.** `________________`
- **Versione Decky Loader.** `________________`
- **Versione GStreamer.** `________________`
- **Versione Ludoglot nel titolo del pannello.** `________________`
- **Gioco offline (solo titolo o AppID, nessun testo privato).** `________________`
- **Risoluzione gioco e schermo.** `________ x ________`
- **Area e Reading preset.** `________________`
- **Lingua, modello e servizio.** `________________`
- **Analisi narrativa e Deep analysis.** `________________`

### Tabella confronto (30 battute a caldo)

| Metrica | Senza plugin | Con plugin | Note |
|---|---|---|---|
| Tempo avvio a freddo (da **Start** a pronto) | n/d | `______ s` | |
| Latenza testo stabile → overlay `p50` | n/d | `______ ms` | |
| Latenza testo stabile → overlay `p95` | n/d | `______ ms` | |
| Battute totali / tradotte / perse o errate | n/d | `___ / ___ / ___` | |
| Sfarfallio al ciclo di aggiornamento (3,6 s) | n/d | `Assente / Lieve / Evidente` | |
| FPS medi / minimi | `____ / ____` | `____ / ____` | |
| RAM usata (sistema / processo modello) | `______ MB` | `______ MB` | |
| Consumo medio (Watt) | `______ W` | `______ W` | |
| Crash, processi orfani o anomalie Gamescope | `Sì / No` | `Sì / No` | |
