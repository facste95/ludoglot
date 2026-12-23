# Ludoglot

Ludoglot 0.5.0 è uno strumento locale di prova. Traduce sul posto il testo inglese mostrato da un gioco offline o, su macOS, da una finestra qualsiasi. Un solo nucleo Python serve due interfacce.

- **Steam Deck (Decky Loader)** in Gaming Mode, con il pacchetto ZIP locale `out/Ludoglot.zip`.
- **macOS Apple Silicon (macOS 14+)**, con l'app nativa firmata ad hoc `out/Ludoglot.app` e l'archivio `out/Ludoglot-macOS-arm64.zip`.

> **Solo prova locale.** Questo repository non è pronto per la distribuzione pubblica né per il Decky Store. Per il codice di Ludoglot non è ancora stata scelta una licenza.

Le due interfacce sono in inglese. Queste guide riportano i nomi dei comandi come compaiono a schermo. La lingua di arrivo predefinita resta l'italiano.

## Consegna 0.5.0

La compilazione dal sorgente scrive sempre negli stessi percorsi di `out/`. Questa consegna è copiata anche in una cartella con la versione nel nome.

| File in `out/Ludoglot-0.5.0/` | Uso |
|---|---|
| `Ludoglot.app` | App macOS pronta da aprire |
| `Ludoglot-macOS-arm64.zip` | La stessa app in archivio |
| `Ludoglot.zip` | Plugin per Decky Loader |
| `SHA256SUMS` | Impronte SHA-256 dei due archivi ZIP |

Per controllare uno dei due ZIP calcola la sua impronta con `shasum -a 256 <file>` e confrontala con la riga corrispondente di `SHA256SUMS`.

Per sapere quale copia stai usando guarda il titolo. Su Mac la finestra principale si chiama **Ludoglot 0.5.0**. Su Deck il pannello mostra **Ludoglot 0.5.0** accanto al nome del gioco. Una copia senza numero di versione nel titolo è una build precedente.

## Novità della 0.5.0

- Nei dialoghi Ludoglot riconosce i nomi di chi parla e alcuni luoghi composti. In italiano il giocatore indicato come `YOU` diventa `TU`. Il glossario personale ha la precedenza.
- Hy-MT3 distribuisce le richieste locali in base alla lunghezza dei testi. In italiano alcune voci di salvataggio, caricamento e impostazioni vengono tradotte direttamente quando la schermata contiene più indizi concordanti.
- Su Mac i pannelli si dividono lo spazio tra i bordi. Quando una traduzione si allunga, la colonna riduce prima lo spazio fra i paragrafi e poi il corpo del testo.
- Le pagine lunghe restano visibili da 3,5 a 18 secondi secondo la quantità di testo. Su Deck le etichette scorrono per righe intere e una nuova lettura parte dall’inizio.
- Le traduzioni in cache delle versioni precedenti vengono ricalcolate al primo utilizzo. I glossari e le schermate salvate restano disponibili.

## Novità della 0.4.6

- **Spazio per le traduzioni** — Prima di allargare un’etichetta, Ludoglot cerca bordi e icone ai lati del testo originale. Le etichette vicine si dividono lo spazio libero e rispettano anche prezzi e valori rimasti in lingua originale. Su Mac un paragrafo troppo lungo per il pannello prosegue a pagine.
- **Colori** — Il testo automatico punta a un [contrasto di almeno 4,5 a 1](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) sullo sfondo stimato. Quando possibile schiarisce o scurisce la tinta originale. Trasparenza e colori manuali possono ridurre il contrasto effettivo.
- **Qualità** — Pulizia delle letture OCR e protezione di tasti, combinazioni e segnaposto. Hy-MT3 controlla i numeri, ritenta le risposte ripetitive e usa termini italiani specifici quando riconosce le etichette dei comandi o della schermata Expansion. Il glossario personale ha la precedenza. Le traduzioni in cache precedenti alla 0.4.6 verranno ricalcolate.
- **Google** — In **Modes → Translation → Character limit per session** scegli il limite locale. Il valore iniziale è 10.000 caratteri. Si azzera con una nuova sessione. Controlla la [quota mensile](https://cloud.google.com/translate/pricing) a parte. Per evitare servizi a consumo usa Hy-MT3 e lascia disattivate le analisi esterne.
- **Prove** — Le [verifiche su Mac](docs/PROVA-MAC.md) includono *Disco Elysium* e *Writ of Flight*. Il [plugin Deck](docs/PROVA-DECK.md) è stato provato in simulazione.

## Novità della 0.4.5

- **Google Translate · Cloud API** in **Modes → Translation** su Mac e Deck. Usa [Cloud Translation Basic v2](https://docs.cloud.google.com/translate/docs/reference/rest/v2/translate) con una chiave personale e il consenso per la sessione. Può comportare [costi per carattere](https://cloud.google.com/translate/pricing). Il traduttore riceve solo testo inglese. L'OCR resta locale e Hy-MT3 resta la scelta iniziale.
- **Enhanced OCR sul Deck** in **Screen**. Aumenta il contrasto zona per zona e ingrandisce il testo per Tesseract. È facoltativo perché richiede più CPU. Le coordinate e i colori degli overlay seguono l'immagine originale.
- **Testo piccolo su Mac.** La cattura conserva i pixel Retina. Le immagini fino a 2,3 megapixel vengono ingrandite prima della lettura. Apple Vision riceve come suggerimenti le voci inglesi del glossario del gioco, utili per nomi propri e luoghi.
- **Comandi e dati variabili.** Google e Hy-MT3 lasciano intatti tasti come `[A]`, `[RB]` e segnaposto come `{count}`. Nel confronto delle schermate, un cambio di tasto, prezzo o negazione può rendere nuova una frase anche se il resto è identico.
- **Verifiche.** Su Mac, prova con finestre sintetiche e Hy-MT3, più una nuova lettura di 14 catture di *Disco Elysium* con i tre schemi già salvati. Il test di Google usa risposte simulate e verifica le dieci destinazioni, le richieste multiple, gli errori e i consensi.

## Novità della 0.4.0

- **Una colonna è un solo riquadro.** Battute, scelte e descrizioni di una colonna condividono uno sfondo e una dimensione. Le voci di menu e i pulsanti restano separati.
- **Riconosce la schermata.** **Deep analysis** dà un nome alla schermata (`Dialogue`, `Pause menu - Settings`) e alle sue zone, e ne misura posizioni e colori. Dalla volta dopo il riconoscimento avviene sul dispositivo in circa un millesimo di secondo, senza modello né richieste. Funziona con ogni modo di lettura.
- **Colori del gioco.** Ogni testo usa il colore e lo sfondo dell'originale, corretti solo se illeggibili. Su Mac in **Screens** puoi fissare i tuoi colori per ogni zona.
- **On input.** Ludoglot legge dopo ogni tasto, clic o pulsante del controller, senza un intervallo fisso. Durante un'azione prolungata nasconde le traduzioni.
- **Spegni e riaccendi.** Un pulsante e una scorciatoia fermano lettura e traduzioni in ogni modo, senza scaricare il modello.
- **Scorciatoie libere.** Registri le combinazioni che vuoi da tastiera o dal controller collegato, che compare con il suo nome.
- **Meno sfarfallio.** Su una schermata ferma le piccole differenze di lettura non cambiano più il testo tradotto.

## Passaggio da TranslateGame a Ludoglot

Il progetto si chiamava **TranslateGame**.

- **macOS.** `Ludoglot.app` usa ancora la cartella dati `~/Library/Application Support/TranslateGame/` e il bundle ID `it.translategame.desktop`. Modelli scaricati, profili, glossari e nomi dei profili restano disponibili senza spostare file. Ludoglot non lavora insieme a un'altra copia. Se trova aperta `TranslateGame.app` o un'altra `Ludoglot.app` mostra **Another copy is open** e aspetta. Chiudi l'altra copia e premi **Retry**. Ludoglot non chiude le altre app e all'avvio non sposta né elimina file.
- **Steam Deck.** Decky assegna le cartelle dati in base al nome del plugin, di solito `~/homebrew/settings/Ludoglot/` e `~/homebrew/data/Ludoglot/`. Ludoglot non legge le vecchie cartelle di `TranslateGame`. Prima di disinstallare il vecchio plugin ferma la sessione e copia a mano le sue cartelle in Desktop Mode. Non tenere attivi i due plugin insieme. I passi sono in [docs/PROVA-DECK.md](docs/PROVA-DECK.md).

## Prima prova

Usa una schermata semplice e ferma con una frase inglese ben leggibile. Resta offline e lascia il modello locale `Hy-MT3 1.8B`.

- **Su macOS.** Apri **Ludoglot.app** e controlla che il titolo riporti **0.5.0**. In **Window** scegli la finestra in **Game or video preview** e lascia **Entire window**. Controlla in **Modes** che la traduzione usi **Hy-MT3 1.8B**. Spunta **Allow reading** nella barra in basso, premi **Start** e riporta in primo piano la finestra scelta.
- **Su Steam Deck.** Installa `Ludoglot.zip` dalla modalità sviluppatore di Decky Loader e apri un gioco offline. In **Screen** lascia **Entire screen**. Attiva **Confirm offline play**, premi **Start** e chiudi subito il menu Quick Access (`...`).

Se dopo **Start** non compare nulla, controlla prima la versione nel titolo e poi il permesso **Screen Recording** sul Mac. La riga con l'esito dell'ultima lettura dice se il testo non è stato trovato, è stato scartato oppure è ancora in attesa. Le due guide spiegano ogni messaggio.

## Stato delle verifiche e limiti noti

- **Giochi online e *Path of Exile 2*.** La lettura continua di giochi online è fuori perimetro. *Path of Exile 2* è bloccato tramite l'AppID Steam `2694490` e, su macOS, tramite i filtri su `PathOfExile`, `PoE2` e sulle finestre `Wine` senza titolo.
- **macOS Apple Silicon.** La 0.4.0 è stata provata su *Disco Elysium* in lingua inglese con `Hy-MT3 1.8B` e Codex CLI per **Deep analysis**. Sono stati provati dialogo, menu di pausa e opzioni, **On input**, lettura a intervalli, spegnimento e ripresa. La prova completa delle funzioni con finestre sintetiche si è chiusa senza errori. Nessun controller fisico era collegato, quindi la registrazione dei suoi pulsanti è coperta solo da test simulati.
- **Servizi esterni.** **Deep analysis** è stata provata con richieste reali a Codex CLI (`gpt-6-luna`, sforzo `low`) con risposte in 5–10 s, e con la 0.3.0 a Claude Code (Sonnet). Le API dirette di Anthropic e OpenAI sono state provate solo con la 0.2.0. Google Translate, Google Gemini e i server compatibili remoti sono coperti solo da test automatici con dati simulati.
- **Steam Deck fisico.** Non ancora provato su hardware reale. Interfaccia e motore sono coperti da test con Steam simulato. Sul dispositivo restano da verificare gioco offline, codici dei pulsanti, permessi di `/dev/input`, contorno dell'area, overlay a menu chiusi, sfarfallio, latenza, RAM e consumo.
- **Console tramite scheda di acquisizione.** Il ritaglio del video è stato provato solo con una finestra sintetica. Non sono stati provati una scheda HDMI fisica né OBS.
- **Modelli locali aggiuntivi.** Per `Qwen3 1.7B` e `Qwen3 4B` sono stati verificati solo metadati ufficiali Hugging Face, licenza (`Apache-2.0`), dimensioni e SHA-256. I pesi non sono inclusi nel repository. Per i modelli locali diversi da `Hy-MT3 1.8B` non ci sono prove su giochi.
- **Windows e Linux desktop.** Le applicazioni desktop per Windows e Linux non sono ancora disponibili.

## Cosa fa oggi

- **Giochi offline e, su Mac, finestre generiche.** La sessione parte solo dopo una conferma esplicita. Ludoglot non legge la memoria o i file del gioco e non invia input.
- **Due sole aree.** Su Mac scegli **Entire window** oppure **Custom**. Su Deck scegli **Entire screen** oppure **Custom**. Su Mac **Custom** apre l'immagine della finestra scelta e trascini il rettangolo con il mouse. `Enter` o **Confirm** applica l'area, `Esc` o **Cancel** la annulla, **Edit area…** la ridisegna. Su Deck **Custom** mostra un contorno sul gioco e quattro cursori in percentuale (**Left**, **Top**, **Width**, **Height**), con **Confirm area** e **Cancel**. Scegliere l'area non avvia alcuna lettura e non invia nulla. OCR e immagini per i modelli restano dentro l'area confermata.
- **Traduzione sul posto di più blocchi.** L'OCR legge testo e coordinate con Apple Vision su Mac e con Tesseract `5.5.6` su Deck. Le righe di una stessa battuta diventano un blocco, fino a 96 blocchi per lettura. Ogni traduzione parte dalla posizione dell'originale, anche con **Custom**. Numeri isolati e contatori come `FPS`, `CPU`, `GPU`, `°C` e `ms` vengono scartati. Un numero che cambia non blocca le scritte ferme vicine. Se la traduzione è più lunga usa prima lo spazio libero sotto il blocco, poi riduce il carattere e infine scorre in più pagine.
- **Esito dell'ultima lettura.** Durante la sessione una riga dice che cosa è successo all'ultima lettura. Distingue nessun testo, righe scartate, testo che sta ancora cambiando, traduzione in corso, blocchi mostrati, attesa di un nuovo tentativo ed errore. Mostra solo conteggi e messaggi fissi, mai il testo letto. Resta visibile anche quando torni al pannello e la lettura va in pausa.
- **Aggiornamento automatico senza rileggere le proprie traduzioni.** Su Mac l'overlay è escluso dalla cattura e viene letta solo la finestra scelta. Su Deck il ciclo mostra le traduzioni per circa 3,6 s, poi le toglie e legge di nuovo. Su entrambe le piattaforme la lettura va in pausa quando la finestra o il gioco perde il primo piano o si apre un menu Steam. Si ferma al cambio di gioco, alla chiusura della finestra e alla sospensione.
- **Quattro modi di leggere.** In **Reading preset** trovi **Manual**, **On input** e i preset a intervalli **Fast**, **Balanced** (iniziale) e **Power saver**.
  - **Manual** legge una volta per ogni comando. La prima pressione traduce. La successiva traduce il testo nuovo oppure, se la pagina è la stessa, nasconde la traduzione.
  - **On input** legge dopo ogni tasto, clic, rotella o pulsante del controller e rilegge finché la pagina è ferma. Conta solo le pressioni, senza registrare quali tasti usi.
- **Spegnimento temporaneo.** **Turn reading off** su Mac e **Hide translation** su Deck tolgono le traduzioni e fermano l'OCR in ogni modo. La sessione e il modello restano pronti.
- **Scorciatoie.** Su Mac la scheda **Shortcuts** registra combinazioni di tastiera e di controller per avvio, traduzione e spegnimento. Le iniziali sono `⌃⌥T`, `⌃⌥R` e `⌃⌥H`. Su Deck **Record shortcut** registra da uno a quattro pulsanti. Le iniziali sono **L4 + R4** e **L5 + R5**. I comandi sono passivi e non inviano input al gioco, che però riceve gli stessi pulsanti.
- **Deep analysis.** Un modello collegato, locale o esterno, impara ogni schermata nuova una volta sola. Le dà un nome e indica le zone, le righe da unire e quelle da ignorare. Il programma misura posizioni e colori. Con **Manual** e **On input** l'apprendimento è automatico, con la lettura a intervalli parte da **Learn this screen**. Le schermate si salvano nel profilo senza testo né immagini. Puoi rinominarle, escluderle o dimenticarle.
- **Modes.** Una sola sezione riunisce traduzione, analisi del contesto, frequenza e tempi massimi. Il preset si sceglie in **Window** sul Mac e in **Screen** sul Deck. Le opzioni narrative compaiono con il contesto attivo o con il modello unico. In lettura manuale non c'è un intervallo OCR automatico.
- **Un modello o modelli distinti.** Puoi usare la sola traduzione, un unico modello compatibile per tutto oppure scelte separate. Il modello unico si attiva con **Use this model for every task** su Mac e **One model for everything** su Deck. È disponibile con i servizi esterni generativi, con le CLI e con `Gemma 4 E2B` locale.
- **Quante richieste partono.** Con **Combine with translation**, o con il modello unico, traduzione e analisi narrativa viaggiano nella stessa richiesta. Con CLI e servizi generativi esterni due o più blocchi nuovi viaggiano insieme, fino a 96 blocchi e 3.200 caratteri. Se una risposta non è valida, Ludoglot riprova i soli blocchi mancanti. Se scegli lo stesso servizio due volte in ruoli separati, le richieste di contesto restano separate dalla traduzione. **Deep analysis** fa una sola richiesta per ogni schermata nuova. Verso un servizio esterno o una CLI serve un consenso separato e possono esserci costi o consumo di quota. Con un modello locale restano richiesti solo **Allow reading** su Mac e **Confirm offline play** su Deck.
- **Catalogo locale.** Il motore è `llama.cpp` `b13604`. I pesi GGUF si scaricano solo su richiesta da Hugging Face, con verifica di dimensione e SHA-256.
  - `Hy-MT3 1.8B` (~1,35 GB, predefinito, solo traduzione)
  - `Qwen3 0.6B` (~639 MB)
  - `Qwen3 1.7B` (~1,83 GB, metadati verificati)
  - `Qwen3 4B` (~2,50 GB, metadati verificati)
  - `Gemma 4 E2B` (~3,35 GB, sperimentale) e il proiettore opzionale `Gemma 4 E2B + vision` (+~987 MB per **Deep analysis** in locale)
  - Su Deck è disponibile anche il solo OCR inglese (~17,4 MB) quando nessun ruolo è locale.

  La rimozione di un modello chiede conferma. È bloccata durante un download o una sessione attiva e rifiuta percorsi fuori catalogo e link simbolici.
- **Preset di lettura.** **Fast**, **Balanced** e **Power saver** cambiano intervalli e tempi massimi senza toccare modelli, glossario o area. Un preset cambia i tempi di tutti i ruoli, anche di quelli spenti. I singoli valori restano modificabili.
- **OCR su Mac.** Apple Vision parte in modalità rapida. **Accurate OCR for small text** è facoltativo e la prima lettura può richiedere più tempo. Se la lettura non risponde, disattivalo e riapri Ludoglot. Il riconoscimento accurato si prepara già all'avvio della sessione.
- **Glossario con tre elenchi.** **My rules** contiene le regole che hai scritto o confermato. **Added by the model** contiene i termini aggiunti dal modello quando è attivo **Add suggestions automatically**. **Suggestions** contiene le proposte non ancora accettate. Il modello non può sostituire una tua regola. Per fare tua una voce del modello usa **Pin** e poi **Save** su Mac, oppure **Save as my rule** su Deck. I termini salvati dalle versioni precedenti restano tra le tue regole. Ogni profilo e lingua ha fino a 100 regole da 160 caratteri per campo.
- **Base style.** Scegli carattere (**Sans serif**, **Serif**, **Monospace**), dimensione, colore del testo, sfondo e opacità. **Same as the game** segue la dimensione del testo originale. Una dimensione scelta vale per uno schermo alto 800 pixel e si adatta agli altri. Se una traduzione lunga non entra il carattere si riduce comunque. **Automatic** segue il colore di fondo del gioco. Con opacità ridotta può trasparire il testo originale. Avvia la traduzione per salvare lo stile nel profilo. Senza profilo la modifica è temporanea.
- **Paragrafi e menu con Hy-MT3.** Di norma ogni paragrafo e ogni scelta viaggiano interi. Per conservare tasti e segnaposto, le parti di testo attorno a questi simboli vengono tradotte separatamente. Su Mac fino a quattro richieste vanno in parallelo. Il testo compare mentre il modello lo scrive. Le etichette corte di un menu viaggiano in gruppi numerati di massimo 16.
- **Reasoning effort nelle API.** Con OpenAI `gpt-6-luna` e Claude `claude-haiku-5-5`, scegli `none` per disattivare il ragionamento. Per Haiku viene impostato anche lo sforzo minimo `low`. **Default** lascia la scelta al servizio. Usalo se il modello non supporta questo parametro.
- **Cache delle traduzioni su Mac.** Quando riapri un menu durante la sessione, Ludoglot riusa le righe già tradotte e legge di nuovo le posizioni. Con un profilo, in **Window → Translation cache** puoi scegliere se conservare 500, 5.000 o 20.000 righe tra sessioni. Il database SQLite locale contiene il testo tradotto e impronte delle righe, senza immagini né chiavi API. Le voci usate meno di recente vengono rimosse prima. Lingua, modello e glossario distinguono le traduzioni. A sessione ferma, **Clear cache** svuota tutte le lingue del profilo mantenendo il limite. **Session only** (predefinito) elimina le traduzioni salvate e disattiva il salvataggio. Glossario e schermate restano invariati.
- **Profili.** Il profilo è automatico per i giochi riconosciuti, scelto per nome su Mac oppure un profilo Steam salvato su Deck. Con **No profile** glossario e schermate restano in memoria e non vengono scritti su disco. I profili non salvano chiavi API, indirizzi né consensi.
- **CLI locali (`codex`, `claude`).** Vengono eseguite dai soli percorsi standard, in una cartella temporanea isolata, senza shell, strumenti, subagent o allegati automatici. **Stop** termina l'intero gruppo di processi.
- **Lingue.** La lingua di partenza è l'inglese. Le lingue di arrivo sono dieci (`it`, `es`, `fr`, `de`, `pt`, `nl`, `pl`, `tr`, `ja`, `ko`). Anche le istruzioni interne ai modelli sono in inglese.

## Console in una finestra di anteprima

Ludoglot non apre un ingresso HDMI e non usa la videocamera. Legge il video che un altro programma mostra già in una finestra.

1. Collega la console a una scheda di acquisizione.
2. Apri l'anteprima in OBS o nel visualizzatore della scheda e portala in primo piano.
3. Scegli quella finestra come sorgente. Su Mac la trovi in **Game or video preview**.
4. Con **Custom** ritaglia il solo video ed escludi bordi e comandi del player.

La traduzione compare solo sul dispositivo che esegue Ludoglot, non sul televisore. Su Deck il programma di anteprima deve girare in Gaming Mode ed essere riconosciuto da Steam e Gamescope come app attiva. Il percorso non è stato provato con una scheda fisica.

## Privacy, consensi e servizi esterni

- **Modalità locale predefinita.** Dopo l'installazione dei file locali la traduzione funziona offline. Per impostazione predefinita dialoghi e schermate non vengono salvati su disco né nei log.
- **Consensi separati per sessione.** Vicino a **Start** vedi l'area attiva e i servizi che riceveranno dati. L'invio di testo, glossario e contesto e l'invio di immagini hanno due consensi distinti. Il consenso per il testo serve solo se traduzione o contesto usano un servizio esterno o una CLI. Quello per le immagini serve solo se **Deep analysis** usa un servizio esterno o una CLI. Un modello locale non richiede consensi di invio all'esterno né costi esterni. Restano richiesti in locale **Allow reading** su Mac e **Confirm offline play** su Deck. I consensi valgono per una sola sessione e si azzerano quando cambi area, servizio, modello, collegamento o profilo, senza perdere le scelte fatte. API e CLI possono avere costi e seguono i termini del fornitore.
- **Chiavi solo in memoria.** Chiavi API e token restano in memoria fino alla chiusura dell'app, allo scaricamento del plugin o allo svuotamento del campo. Non finiscono su disco, nei profili o negli URL. Non c'è garanzia che Decky o Steam non scrivano log locali. Nelle prime prove usa solo chiavi fittizie.
- **`Load models`.** Contatta il servizio scelto anche prima di **Start**, senza inviare dialoghi. L'elenco può essere incompleto e puoi sempre scrivere l'ID del modello a mano.
- **Rete e HTTPS.** I servizi cloud usano endpoint fissi in HTTPS. Per i server compatibili OpenAI (`/v1`) HTTP è ammesso solo su `localhost` o su indirizzi privati di rete locale e senza token. In quel caso il testo viaggia in chiaro nella rete locale. Fuori dalla rete locale o con un token serve HTTPS.
- **CLI esterne.** Usano l'installazione locale già autenticata, senza campo token. Per le immagini Codex riceve un PNG temporaneo in una cartella privata, rimosso a fine chiamata. Claude Code riceve il PNG in memoria. Non c'è garanzia sulla copertura dell'abbonamento né sull'assenza di log presso i fornitori.

## Documentazione

- [Guida Steam Deck e scheda di collaudo](docs/PROVA-DECK.md). Installazione dello ZIP, passaggio da `TranslateGame`, catalogo, area con controller, **Modes**, **Deep analysis**, glossario, risoluzione dei problemi e scheda misure in bianco.
- [Guida macOS Apple Silicon](docs/PROVA-MAC.md). Versione pronta, compilazione, permessi, area, **Modes**, **Deep analysis**, glossario, anteprima video e collaudo locale.
- [Componenti di terze parti e licenze](THIRD_PARTY.md). Dipendenze dal lockfile, artefatti scaricati su richiesta con SHA-256 e avvisi LGPL-2.1 ([docs/LGPL-2.1.txt](docs/LGPL-2.1.txt)).

Riferimenti di contesto. [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) e [Gamescope #2641](https://github.com/ValveSoftware/gamescope/issues/2641).

## Sviluppo e verifiche locali

Per lo sviluppo servono **Node.js 26** e **uv**, che gestisce Python **3.12** isolato con `ruff` e `mypy`. Il plugin gira con **Python 3.11+**.

```bash
npm ci
npm run check
```

`npm run check` esegue questi passi.

1. Lint TypeScript e JS (`biome`) e Python (`ruff check`, `ruff format --check`).
2. Controllo dei tipi (`tsc --noEmit` e `mypy`).
3. Bundle del frontend (`rollup`) e creazione dello ZIP ripetibile `out/Ludoglot.zip` (`scripts/build_zip.py`).
4. Test automatici JS (`node --experimental-strip-types --test`) e Python (`unittest`), con server, OCR, catture ed eseguibili CLI simulati.

Per compilare e verificare l'app macOS vedi [docs/PROVA-MAC.md](docs/PROVA-MAC.md).
