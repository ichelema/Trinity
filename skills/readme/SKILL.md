---
name: readme
description: Scrive o riscrive il README di un progetto in stile essenziale, alla antirez (kilo, linenoise, smallchat) — prosa diretta, poche sezioni, solo ciò che serve per capire e provare il progetto. Usala ogni volta che l'utente chiede di scrivere, creare, rifare, accorciare, semplificare o rivedere un README, o di "presentare il progetto su GitHub", anche se non nomina lo stile e anche se chiede solo "documenta questo repo" senza dire quale file.
---

# readme

Un README essenziale risponde a tre domande, in quest'ordine:

1. Che cos'è questo progetto?
2. Come lo provo adesso?
3. Che cosa devo sapere prima di fidarmi (limiti, stato, scelte di fondo)?

Tutto ciò che non risponde a una di queste domande resta fuori dal README. Il lettore tipo arriva
da un link, ha due minuti e decide se il progetto gli serve. Un README lungo non lo informa di più:
gli nasconde le tre risposte.

Il modello di riferimento sono i README di antirez per i progetti piccoli (kilo, linenoise,
smallchat): una persona spiega a un'altra che cosa ha costruito, come si usa, perché l'ha fatto
così e che cosa non fa. Niente vetrina.

## 1. Raccogli i fatti

Scrivi solo ciò che hai letto nel codice. Un comando sbagliato nel README costa al lettore più di
un comando mancante, perché il lettore lo copia e fallisce al primo passo.

Leggi, nell'ordine:

- manifest e lockfile (`Cargo.toml`, `package.json`, `pyproject.toml`, `go.mod`, `Makefile`,
  `mise.toml`): nome, versione, dipendenze reali, comandi di build e di test;
- entry point e interfaccia pubblica: binario, sottocomandi e flag, funzioni esportate;
- README esistente (salvo che l'utente chieda di ignorarlo), `docs/`, esempi, test (i test
  mostrano l'uso reale);
- `LICENSE` e campo autore del manifest: se il titolare del copyright non è l'utente, il progetto
  deriva da un altro e il report finale lo deve dire;
- `git log --oneline | head -30` e la data dell'ultimo commit, per capire lo stato del progetto
  (in un monorepo filtra sul path del progetto); `git remote -v` per l'URL del repo.

Non aprire `.env`, file di credenziali o chiavi: al README non servono i valori, basta il nome
delle variabili, che trovi nel codice o in un file `.env.example`.

Se il repo è grande o non lo conosci (più di una decina di file da aprire), delega la raccolta a un
subagente `trinity:scoper`: è in sola lettura e cita i path. Nel prompt chiedi questo formato di
output, al posto delle sue intestazioni standard: che cosa fa il progetto, come si installa, come
si avvia, interfaccia pubblica, dipendenze di runtime, limiti noti, ciascuno con `path:riga`.

Non usare `trinity:arch-scanner` né `trinity:documentation-writer` per questo lavoro. Il primo
produce un documento di architettura completo, il secondo punta alla completezza: tutti e due
tirano nella direzione opposta a questa skill. Se un documento di architettura esiste già in
`docs/`, il README lo cita con un link.

## 2. Chiedi solo ciò che il codice non dice

Il codice dice che cosa fa il progetto. Non dice perché esiste, per chi è, se l'autore lo considera
un giocattolo o uno strumento da produzione. Queste risposte sono la parte più utile del README.

Se l'utente è presente, fai al massimo tre domande in un solo messaggio (motivo, stato, limiti
noti). Se l'utente non risponde o ha chiesto di procedere da solo, deduci dal codice e dai commit,
scrivi una frase prudente, ed elenca le assunzioni nel report finale.

## 3. Scrivi

Lingua: quella del README esistente o quella chiesta dall'utente. Se mancano tutte e due, inglese
per un repo pubblico. Usa un inglese semplice: frasi brevi, parole comuni.

Regole di stile, con il motivo:

- **Apri con una o due frasi che dicono che cosa è il progetto, in termini concreti.** Un numero o
  un vincolo vale più di un aggettivo: "a text editor in less than 1K lines of C, no dependencies"
  dice più di "a lightweight, blazing-fast editor".
- **Scrivi in prosa, in prima persona, come parli a un collega.** Gli elenchi puntati vanno bene
  per tasti, flag e opzioni. Il ragionamento va in frasi: un elenco puntato taglia i "perché".
- **Mostra l'uso subito dopo l'apertura.** Comandi veri, nell'ordine in cui il lettore li esegue,
  in blocchi di codice. Un solo percorso: quello che funziona per la maggior parte dei lettori.
  Per un progetto senza un comando da avviare (plugin, dotfile, raccolta di script) l'uso è
  l'installazione, seguita da che cosa cambia per il lettore dopo averla fatta.
- **Spiega in poche frasi perché il progetto è fatto così.** Una o due scelte di fondo e il loro
  costo. È la parte che distingue un README scritto da una persona da uno generato.
- **Dichiara limiti e stato senza giri di parole.** "This is a toy", "alpha, the API will change",
  "Linux only". Il lettore si fida di più di un progetto che dice che cosa non fa.
- **Poche intestazioni: da tre a sei oltre al titolo.** Un progetto piccolo può avere solo il
  titolo.
- **Niente decorazione:** badge, emoji, indice, GIF e screenshot che non mostrano l'uso, loghi,
  frasi promozionali, righe di separazione.
- **Niente sezioni rituali:** Contributing, Code of Conduct, Acknowledgements, Roadmap, FAQ,
  Features come lista di spunte. Tieni una di queste sezioni solo se ha un contenuto che il lettore
  usa. La licenza è una riga in fondo; se il repo non ha un file di licenza, non inventarla e
  segnalalo nel report.
- **Non duplicare ciò che il lettore trova meglio altrove:** l'elenco completo delle opzioni
  (`--help`), il riferimento API (docs o sorgente), la struttura delle cartelle (`ls`).

Lunghezza: da 30 a 120 righe per la maggior parte dei progetti. Se il materiale utile supera questa
misura, il README tiene la via principale e rimanda a `docs/` con un link per il resto.

Prova del taglio, frase per frase: se il lettore salta questa frase, perde qualcosa che gli serve
per capire, provare o valutare il progetto? Se no, rimuovi la frase.

### Ordine tipico

Non è un template: togli le parti senza contenuto reale, unisci quelle brevi.

```markdown
# nome

Una o due frasi: che cosa è, per chi, il vincolo che lo caratterizza.

## Usage            (o Quick start / Build: i comandi per provarlo)

## How it works     (le scelte di fondo e il loro costo, in prosa)

## Limits           (che cosa non fa, stato del progetto)

License: MIT
```

### Esempio del tono

```markdown
# tinyq

tinyq is a job queue in a single Go file, backed by SQLite. I wrote it because
every queue I tried needed a broker, and my projects run on one small VPS.

## Usage

    go install github.com/example/tinyq@latest
    tinyq serve --db jobs.db

Push a job, then start a worker:

    tinyq push email '{"to":"a@b.c"}'
    tinyq work email -- ./send-mail.sh

The worker gets the payload on stdin. A non-zero exit puts the job back in
the queue, up to 5 times.

## How it works

Jobs are rows in one SQLite table. A worker claims a job with a single
`UPDATE ... RETURNING`, so two workers never get the same job and there is
no lock server. The price is throughput: a few hundred jobs per second on
my VPS. If you need more, you need a real broker, not this.

## Limits

One machine only. No priorities, no scheduled jobs. The schema may change
before 1.0.

License: BSD-2-Clause
```

## 4. Controlla

Prima di consegnare:

- ogni comando, path, flag e nome di file nel README esiste nel repo (cerca, non ricordare);
- i comandi di installazione e di avvio corrispondono al manifest;
- il README non contiene una frase che il codice non sostiene.

Puoi eseguire un comando per provarlo solo se è locale e non lascia tracce: `--help`, `--version`.
Un comando che scrive file (installazione, build, test) lo provi su una copia del progetto in una
cartella temporanea, senza copiare `.env`. Non eseguire comandi che chiamano un servizio esterno o
che usano le credenziali dell'utente, neanche in sola lettura: l'utente ha chiesto un README, non
una chiamata al suo account. Elenca nel report i comandi che non hai provato.

Se un valore non esiste ancora (URL del repo non pubblicato, nome del pacchetto), usa un segnaposto
evidente come `<repo-url>` e segnalalo nel report.

Per un README con molte affermazioni tecniche puoi chiedere il controllo a un subagente
`trinity:reviewer`: passagli il path del README e del repo e chiedi l'elenco delle affermazioni
false, con evidenza. Per un README corto il controllo lo fai tu.

## 5. README che esiste già

Leggi il README attuale prima di scrivere: contiene fatti e motivazioni che il codice non mostra.
Quando lo riscrivi, il contenuto tagliato non deve sparire in silenzio. Nel report elenca le
sezioni rimosse. Se una sezione rimossa ha valore di riferimento (configurazione completa,
troubleshooting, architettura), proponi all'utente di spostarla in `docs/` e di citarla nel README
con un link. Sposta solo dopo il sì dell'utente, e fino ad allora il README cita solo documenti
che esistono già.

Se il README attuale contraddice il codice, segui il codice ed elenca le differenze nel report: il
vecchio testo descrive spesso uno stato passato del progetto.

## Report finale

In chat, in poche righe: path del file, numero di righe (prima e dopo, se era una riscrittura),
lingua scelta, sezioni tagliate, differenze trovate tra vecchio README e codice, comandi non
provati, assunzioni fatte dove il codice non rispondeva.
