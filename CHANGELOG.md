# Novità

Le versioni più recenti sono in alto. Il testo di ogni sezione diventa la nota della release su GitHub.

## 0.5.0

- Nei dialoghi Ludoglot riconosce i nomi di chi parla e alcuni luoghi composti. In italiano il giocatore indicato come `YOU` diventa `TU`. Il glossario personale ha la precedenza.
- Hy-MT3 distribuisce le richieste locali in base alla lunghezza dei testi. In italiano alcune voci di salvataggio, caricamento e impostazioni vengono tradotte direttamente quando la schermata contiene più indizi concordanti.
- Su Mac i pannelli si dividono lo spazio tra i bordi. Quando una traduzione si allunga, la colonna riduce prima lo spazio fra i paragrafi e poi il corpo del testo.
- Le pagine lunghe restano visibili da 3,5 a 18 secondi secondo la quantità di testo. Su Deck le etichette scorrono per righe intere e una nuova lettura parte dall’inizio.
- Le traduzioni in cache delle versioni precedenti vengono ricalcolate al primo utilizzo. I glossari e le schermate salvate restano disponibili.
- L’app per Mac ha la sua icona.
- Il codice di Ludoglot ha la licenza MIT. I pacchetti contengono le licenze dei componenti inclusi.

## 0.4.6

- **Spazio per le traduzioni** — Prima di allargare un’etichetta, Ludoglot cerca bordi e icone ai lati del testo originale. Le etichette vicine si dividono lo spazio libero e rispettano anche prezzi e valori rimasti in lingua originale. Su Mac un paragrafo troppo lungo per il pannello prosegue a pagine.
- **Colori** — Il testo automatico punta a un [contrasto di almeno 4,5 a 1](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) sullo sfondo stimato. Quando possibile schiarisce o scurisce la tinta originale. Trasparenza e colori manuali possono ridurre il contrasto effettivo.
- **Qualità** — Pulizia delle letture OCR e protezione di tasti, combinazioni e segnaposto. Hy-MT3 controlla i numeri, ritenta le risposte ripetitive e usa termini italiani specifici quando riconosce le etichette dei comandi o della schermata Expansion. Il glossario personale ha la precedenza. Le traduzioni in cache precedenti alla 0.4.6 verranno ricalcolate.
- **Google** — In **Modes → Translation → Character limit per session** scegli il limite locale. Il valore iniziale è 10.000 caratteri. Si azzera con una nuova sessione. Controlla la [quota mensile](https://cloud.google.com/translate/pricing) a parte. Per evitare servizi a consumo usa Hy-MT3 e lascia disattivate le analisi esterne.
- **Prove** — Le [verifiche su Mac](docs/PROVA-MAC.md) includono *Disco Elysium* e *Writ of Flight*. Il [plugin Deck](docs/PROVA-DECK.md) è stato provato in simulazione.

## 0.4.5

- **Google Translate · Cloud API** in **Modes → Translation** su Mac e Deck. Usa [Cloud Translation Basic v2](https://docs.cloud.google.com/translate/docs/reference/rest/v2/translate) con una chiave personale e il consenso per la sessione. Può comportare [costi per carattere](https://cloud.google.com/translate/pricing). Il traduttore riceve solo testo inglese. L'OCR resta locale e Hy-MT3 resta la scelta iniziale.
- **Enhanced OCR sul Deck** in **Screen**. Aumenta il contrasto zona per zona e ingrandisce il testo per Tesseract. È facoltativo perché richiede più CPU. Le coordinate e i colori degli overlay seguono l'immagine originale.
- **Testo piccolo su Mac.** La cattura conserva i pixel Retina. Le immagini fino a 2,3 megapixel vengono ingrandite prima della lettura. Apple Vision riceve come suggerimenti le voci inglesi del glossario del gioco, utili per nomi propri e luoghi.
- **Comandi e dati variabili.** Google e Hy-MT3 lasciano intatti tasti come `[A]`, `[RB]` e segnaposto come `{count}`. Nel confronto delle schermate, un cambio di tasto, prezzo o negazione può rendere nuova una frase anche se il resto è identico.
- **Verifiche.** Su Mac, prova con finestre sintetiche e Hy-MT3, più una nuova lettura di 14 catture di *Disco Elysium* con i tre schemi già salvati. Il test di Google usa risposte simulate e verifica le dieci destinazioni, le richieste multiple, gli errori e i consensi.

## 0.4.0

- **Una colonna è un solo riquadro.** Battute, scelte e descrizioni di una colonna condividono uno sfondo e una dimensione. Le voci di menu e i pulsanti restano separati.
- **Riconosce la schermata.** **Deep analysis** dà un nome alla schermata (`Dialogue`, `Pause menu - Settings`) e alle sue zone, e ne misura posizioni e colori. Dalla volta dopo il riconoscimento avviene sul dispositivo in circa un millesimo di secondo, senza modello né richieste. Funziona con ogni modo di lettura.
- **Colori del gioco.** Ogni testo usa il colore e lo sfondo dell'originale, corretti solo se illeggibili. Su Mac in **Screens** puoi fissare i tuoi colori per ogni zona.
- **On input.** Ludoglot legge dopo ogni tasto, clic o pulsante del controller, senza un intervallo fisso. Durante un'azione prolungata nasconde le traduzioni.
- **Spegni e riaccendi.** Un pulsante e una scorciatoia fermano lettura e traduzioni in ogni modo, senza scaricare il modello.
- **Scorciatoie libere.** Registri le combinazioni che vuoi da tastiera o dal controller collegato, che compare con il suo nome.
- **Meno sfarfallio.** Su una schermata ferma le piccole differenze di lettura non cambiano più il testo tradotto.

## 0.3.0

- **Traduce paragrafi, non righe.** Le righe di una battuta o di una scelta vengono unite prima della traduzione. Le voci di menu restano separate.
- **Risponde prima.** Le richieste partono insieme, ogni blocco compare appena è pronto e il modello locale mostra il testo mentre lo scrive.
- **Deep analysis.** In lettura manuale un modello impara una volta la disposizione di ogni schermata. Poi il raggruppamento avviene sul dispositivo, senza altre richieste.
- **Un solo comando.** Con una traduzione a schermo la pressione successiva traduce il testo nuovo. Se la pagina è la stessa la nasconde.
- **Un errore non chiude la sessione.** In lettura manuale vedi il motivo e puoi ripetere il comando.
- **Niente analisi automatica degli stili.** Restano le tue scelte di carattere, dimensione, colori e opacità in **Base style**.

## 0.2.0

- Prima versione con il nome Ludoglot per macOS e Decky. Aree personalizzate, sezione **Modes** e glossario con regole proprie e del modello.
