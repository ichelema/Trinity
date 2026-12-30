---
description:
  Prende in carico una o più issue Linear e le implementa nel worktree creato allo step 1, fino alla
  PR (senza merge); con auto, dopo l'ok al piano prosegue da solo fino alla review, all'auto-merge
  se il repository lo prevede e alla rimozione del worktree se la PR è mergiata
argument-hint: <issue-id...> [auto [review|loop]]
disable-model-invocation: true
---

Prendi in carico le issue Linear indicate e implementale nel worktree già creato da
`/1_create-worktree`.

Il worktree e il branch esistono già: **non crearli, non ricrearli, non fare checkout nel repository
principale**.

## Validazione degli argomenti

Dividi `$ARGUMENTS` in token separati da spazi (maiuscole o minuscole non contano per le parole
chiave):

- se gli ultimi due token sono `auto` e poi `review` o `loop`, toglili: `<mode>` è `auto` e
  `<review-mode>` è l'ultimo dei due;
- altrimenti, se l'ultimo token è `auto`, toglilo: `<mode>` è `auto` e `<review-mode>` è `loop`;
- senza queste parole chiave `<mode>` è manuale.

I token restanti sono gli issue ID (almeno uno), nella forma `<TEAM>-<numero>` (es. `ICH-72`). Se
non resta nessun token o un token non ha quella forma, fermati e mostra:

`/trinity:workflow:2_work-issue <issue-id...> [auto [review|loop]]`

## Localizzazione del worktree

Non ricostruire il prefisso (`bug` / `improvments`) a partire dalla issue: è già stato deciso allo
step 1 e potrebbe essere stato scelto dall'utente. Ricava il worktree dallo stato reale di Git:

```bash
git worktree list --porcelain
```

Cerca l'entry il cui branch termina esattamente con `/<base-name>`, dove `<base-name>` segue la
regola dello step 1: una sola issue → `<issue-id>` (es. `improvments/ICH-72`); più issue →
prefisso team una sola volta, poi i numeri delle successive (es. `ICH-97` + `ICH-98` →
`improvments/ICH-97-98`). Il match sul branch esclude da solo
i worktree di review di `/4_review-fix-loop`: sono detached e non hanno una riga `branch`.

Da quella entry ricava:

- `<wt-path>`: la riga `worktree ...`, da usare poi ESATTAMENTE come stampata;
- `<branch>`: la riga `branch refs/heads/...`.

Se non esiste nessuna entry corrispondente, fermati e mostra:

`/trinity:workflow:1_create-worktree <source-branch> <issue-id...>`

Non cercare worktree simili, non riutilizzare un worktree di review, non lavorare nel repository
principale.

### Entrata persistente nel worktree esistente

Verifica **prima di entrare** nel worktree:

```bash
git -C "<wt-path>" rev-parse --abbrev-ref HEAD   # deve essere <branch>
git -C "<wt-path>" status --short                # deve essere vuoto
```

Se il working tree non è pulito, fermati ed elenca i file modificati. Le opzioni sono: committare,
mettere da parte con `git stash`, oppure annullare. Non decidere da solo e non eseguire mai
`git checkout .`, `git reset --hard` o `git stash` senza risposta: quel lavoro non versionato può
essere l'unica copia esistente.

Solo dopo questi controlli, e solo se la sessione non è già in `<wt-path>` (controllalo con
`pwd -P` in una chiamata Bash a sé), usa lo strumento **nativo** `EnterWorktree` con
`path: "<wt-path>"` (percorso esatto ricavato da `git worktree list --porcelain`). Passa `path`,
**mai `name`**: devi entrare nel worktree esistente, senza crearne uno nuovo e senza cambiare branch.
Se il percorso è fuori da `.claude/worktrees/`, Claude Code può chiedere l'autorizzazione a
entrare: richiedila prima di presentare il piano, anche in modo `auto`.

`EnterWorktree` sposta la directory di lavoro **della sessione Claude Code**, non soltanto quella di
una singola chiamata Bash: gli strumenti di lettura/modifica e la configurazione del progetto
seguono il worktree. Non sostituirlo con un semplice `cd`: fuori dalle directory autorizzate il
cambio di directory Bash può essere annullato, e non garantisce lo stesso isolamento.

Dopo l'ingresso, verifica con una chiamata Bash separata che `pwd -P` e
`git rev-parse --show-toplevel` identifichino il worktree previsto, non il checkout principale.
Se non coincidono, non modificare file: segnala l'errore.

Se la sessione è già in `<wt-path>` (avviata lì, oppure spostata da un `cd` di una chiamata Bash
precedente), non chiamare `EnterWorktree`: rifiuta la directory in cui la sessione si trova già
(«is the current working directory»). Fai la stessa verifica e lavora lì. In questo caso non c'è
un ingresso da chiudere e `ExitWorktree` non fa nulla: per uscire, riporta la sessione alla radice
del repository con una chiamata Bash a sé, `cd "<repo-root>"`, e verifica con `pwd -P` nella
chiamata successiva. `<repo-root>` è il risultato di
`git -C "<wt-path>" rev-parse --path-format=absolute --git-common-dir` senza il suffisso `/.git`.
Se `pwd -P` mostra ancora `<wt-path>`, la sessione è stata avviata lì: resta nel worktree, e
`/5_remove-worktree` va lanciato da una sessione aperta nel repository principale.

Se `EnterWorktree`/`ExitWorktree` non sono disponibili (per esempio per
`permissions.blockWritesOutsideWorkingDirectories`) o l'ingresso viene negato, **fermati**:
non proseguire fingendo di essere nel worktree e non crearne un altro. Indica come alternativa
l'avvio di una nuova sessione Claude Code direttamente dalla directory `<wt-path>`; in quel caso
l'uscita automatica con `ExitWorktree` non è disponibile, perché la sessione non è entrata con
`EnterWorktree`.

### Permanenza e uscita

**Rimani nel worktree per tutta la lavorazione.** In particolare, NON eseguire `ExitWorktree` quando:

- mostri il piano e attendi l'ok, anche in modo `auto`;
- poni una domanda o attendi una decisione su specifiche o dipendenze;
- deleghi esplorazione, implementazione, test o review.

I subagent devono ricevere esplicitamente `<wt-path>` e operare sui file di quel worktree, senza
creare worktree alternativi per l'implementazione di queste issue. Per ogni comando Git usa
`git -C "<wt-path>"`; per letture e modifiche mantieni i path nel worktree. Il controllo del
percorso è una difesa aggiuntiva, non un sostituto di `EnterWorktree`.

**Esci una sola volta** quando la fase è davvero conclusa (o quando il lavoro viene
interrotto definitivamente), dopo aver fermato i processi in background avviati nel worktree e
completato i controlli previsti. Usa `ExitWorktree` con `action: "keep"`: torna alla directory
originaria conservando `<wt-path>`, branch e commit. **Mai `action: "remove"`**: l'eventuale
rimozione del worktree spetta solo allo step dedicato del workflow. Se la sessione è nel worktree
senza un ingresso `EnterWorktree`, esci invece con il `cd` descritto in «Entrata persistente nel
worktree esistente».

In modalità manuale esci dopo la verifica finale della PR. In modalità `auto` non uscire dopo
la sola PR: resta nel worktree durante gli step successivi che vi lavorano (2b e 2c), poi esci
**prima** della review, come dice «Modo auto». Se uno step successivo prevede già l'uscita, non
ripeterla.

Se sei entrato con `EnterWorktree`, non tentare di ripristinare la directory principale con `cd`
o con operazioni Git: l'uscita dalla sessione-worktree è responsabilità di `ExitWorktree`. Questo
evita anche di lasciare il worktree come cwd di una shell su Windows, che può impedirne la
rimozione. Il `cd` verso `<repo-root>` vale solo per la sessione già in `<wt-path>` senza
ingresso.

## Recupero delle issue

Recupera ogni issue con `${CLAUDE_PLUGIN_ROOT}/skills/linear/scripts/linear.py query`, selezionando
i campi `relations` e `inverseRelations`.

Leggi:

- identificativo e titolo;
- descrizione e acceptance criteria;
- commenti rilevanti per l'implementazione (campo `comments`);
- relazioni e relazioni parent/sub-issue (campi `relations` e `inverseRelations`);
- lo stato corrente (campo `state { type }`).

### Dipendenze

Una issue è bloccata quando il suo campo `inverseRelations` contiene una relazione con `type`
`blocks`: il campo `issue` di quella relazione è la issue bloccante. Il campo `relations` elenca
invece le issue che questa issue blocca.

La query deve selezionare esplicitamente `inverseRelations`, con `type` e
`issue { identifier state { type } }`: senza, il campo non compare affatto, e una issue con dei
blocker è indistinguibile da una libera: è un falso negativo silenzioso, non un errore.

Se una delle issue è bloccata da una o più issue non completate:

1. NON iniziare l'implementazione.
2. Mostra quali issue la stanno bloccando e il loro stato.
3. Attendi una decisione esplicita dell'utente prima di procedere comunque.

Un blocco non è un divieto: l'utente può avere ragioni per procedere lo stesso — il lavoro bloccante
è quasi finito, o la parte da fare non dipende davvero da quella. Il compito qui è rendere quella
decisione informata, non prenderla.

## Segnalare l'inizio del lavoro

Il branch creato allo step 1 è `<prefix>/<base-name>`, **non** il `gitBranchName` fornito da Linear:
il collegamento automatico branch → issue non scatta. Per tutta l'implementazione la board non
mostra nulla, a meno che non lo segnali tu.

Una volta sola, prima di iniziare a modificare file:

- per ogni issue: se lo stato (`state { type }`) è `backlog` o `unstarted`, portala a **In
  Progress** con `issueUpdate`;
- se è già `started`, non toccarla: qualcuno ci sta già lavorando, oppure l'automazione è già
  intervenuta.

Da qui in poi non aggiornare più lo stato a mano. Dall'apertura della PR in poi subentra
l'automazione GitHub → Linear:

| Evento                                                 | Stato risultante |
| ------------------------------------------------------ | ---------------- |
| PR aperta                                              | In Progress      |
| PR pronta per il merge (check verdi, nessun conflitto) | In Review        |
| PR mergiata                                            | Done             |

Queste transizioni arrivano via webhook in pochi secondi. Una `issueUpdate` sugli stessi stati è nel
migliore dei casi ridondante, nel peggiore sovrascrive una transizione appena avvenuta.

## Piano prima dell'implementazione

Se il codice coinvolto non ti è familiare e prevedi di leggere più di 3 file che non hai già letto,
delega l'esplorazione a `trinity:scoper`. Nel prompt passagli titolo, descrizione, criteri di
accettazione e commenti rilevanti delle issue, e il percorso del worktree. Il suo report è un input,
non una decisione: verifica a campione i file che indica. Se il report segnala il task come
complesso, leggi tu i file chiave prima di scrivere il piano.

Prima di modificare qualsiasi file mostra:

- le issue: ID e titolo, una per riga;
- branch e percorso del worktree;
- requisiti estratti dalla issue, come checklist verificabile, con la fonte di ogni riga: `issue`
  quando la issue o un suo commento lo scrive, `assunzione` quando lo deduci tu. Una riga
  `assunzione` con effetto funzionale (comportamento visibile, API, errori, dati) è una scelta
  dell'utente: l'ok al piano la approva. Le scelte tecniche ordinarie restano nel piano;
- breve piano di implementazione (file coinvolti e modifiche previste);
- se il piano cambia un metodo con effetti collaterali chiamato da altri punti (override di un
  metodo di una libreria, hook o callback, lettura che scrive stato), la mappa dei chiamanti:
  una riga per chiamante, nel repository e nelle dipendenze, compresi quelli indiretti (lambda,
  `send`, reader generati), con il momento della chiamata, lo stato in quel momento e il test che
  lo percorre, oppure il motivo per cui la modifica non lo tocca;
- gli invarianti, cioè le regole che devono valere sempre, ognuno con il suo test, e i casi che li
  mettono alla prova:
  - due requisiti, o un requisito e una protezione di uno strumento esterno, che si
    contraddicono su un caso che la issue non decide (per esempio «propaga le cancellazioni» e
    un blocco sulle cancellazioni grandi, quando si cancella un file di primo livello);
  - un controllo del codice che deve dare lo stesso esito dello strumento esterno (per esempio
    un confronto di file che lo strumento fa anche sui permessi);
  - ogni uscita di un passo che scrive stato (rifiuto prima dello strumento, errore, conflitto,
    interruzione fra due scritture), con lo stato che lascia;
  - un ordine di eventi che rende vecchio un controllo prima dell'azione che protegge;
  - un caso che le issue non decidono è una scelta dell'utente: scrivi le opzioni, ognuna con il
    suo caso peggiore, cioè l'input o la sequenza di eventi in cui fa più danni;
- comandi di test che intendi eseguire.

Prima di mostrare il piano, lancia `trinity:deep-reasoner` con le issue, le parti della specifica
che il piano cita e la bozza del piano, senza le tue conclusioni sui casi: il suo compito è trovare
i casi che rompono gli invarianti, come nell'elenco sopra, non proporre un'implementazione.
Nel prompt scrivi:

- al massimo tre domande. La prima è sempre: che cosa rompe i passi nuovi del piano, cioè il codice
  che oggi non c'è? Le altre vengono dall'elenco sopra, solo sui punti che il piano tocca;
- i casi da non cercare: quelli già scritti nella bozza, quelli che un test del piano prova già e i
  valori estremi fuori dall'uso normale, salvo che possano corrompere memoria o dati;
- di provare presto: appena un sospetto si può eseguire, uno script breve viene prima della lettura
  del resto del codice. Indica i file e i metodi da cui partire e gli script di prova che hai già.

Passagli `effort` secondo l'effort che `1_create-worktree` ha stimato in questa sessione (riga
«Effort» della tabella o riga `workflow-metrics`): `Low` → `medium`, `Medium` e `High` → `high`.
Se la stima non c'è, falla tu dalla bozza del piano
con i criteri di «Stima dell'effort» in `1_create-worktree.md`.
Aggiungi al piano i casi che trova, oppure scrivi in una riga perché il piano li copre già.

Mostra il piano **in italiano**, anche quando la issue è scritta in inglese: il piano è output a
schermo per l'utente, non contenuto destinato a Linear o al repository. Messaggi di commit, titolo
e descrizione della PR seguono la lingua di Git del progetto Linear (label `git:<xx>`, sezione
"Lingua" della skill `linear`). Cita pure i termini tecnici e le stringhe della issue nella loro forma originale.

Se le specifiche si contraddicono o ammettono letture che porterebbero a lavori sostanzialmente
diversi, chiedi all'utente prima di presentare il piano. Gli altri dubbi diventano righe
`assunzione` del piano: l'ok al piano le approva.

Mostra il piano ben definito, ordinato e chiaro. Non usare tecnicismi: spiega cosa cambia e perché
con parole semplici, comprensibili anche senza aver visto il codice. Fanno eccezione solo i nomi
di file, i comandi e le stringhe della issue, che ti servono per controllare il piano. Se utile,
usa elenchi puntati, sottosezioni e tabelle. Quando un diagramma Mermaid (un flusso, una sequenza
di passi) o un esempio concreto (un input e il risultato atteso, un prima e un dopo) rende il
piano più facile da capire, aggiungilo.

Attendi l'ok dell'utente sul piano prima di scrivere codice.

Dopo l'ok, se il piano contiene righe `assunzione` o decisioni dell'utente che la issue non scrive,
pubblicale in un solo commento su ogni issue che toccano: mutation `commentCreate` via
`${CLAUDE_PLUGIN_ROOT}/skills/linear/scripts/linear.py mutation`, nella lingua delle issue. La
review ricostruisce il contratto da Linear: una decisione che resta solo nel piano o nella PR non
la vede. Senza righe di questo tipo non pubblicare nulla. Vale anche in modo `auto`: è un commento
diverso da quello di `issue-cycle`, che resta escluso.

Se un acceptance criterion si rivela sbagliato o impossibile, prima o durante l'implementazione,
non cambiarlo da solo: proponi all'utente il testo nuovo e, dopo la conferma, aggiorna la sezione
`Acceptance criteria` della issue con la mutation `issueUpdate` dello stesso script. In modo `auto`
non chiedere: annota il criterio come `[questione]` nel registro e non contarlo tra i requisiti
coperti.

In modo `auto` aggiungi al piano la catena che seguirà dopo la PR (sezione «Modo auto») e la
modalità di review: dopo l'ok non farai altre domande.

## Implementazione

Obiettivo: implementare tutte le issue indicate.

Sei il lead.

Le analisi lunghe che conviene tenere fuori dal tuo contesto vanno a trinity:deep-reasoner; le
decisioni del piano restano tue. L'implementazione del piano che lascia aperte scelte locali va a
trinity:implementer, lanciato senza il parametro `model`: deve ereditare il modello della sessione.
Se il `CLAUDE.md` del progetto dice chi implementa o con quale modello, vale quella regola.
Quella già decisa, senza scelte aperte, va a trinity:fast-worker, salvo le modifiche piccole e già
note, che fai tu: scrivere l'handoff e controllarlo costa quanto farle. Se la sessione è già
Sonnet, fallo tu: fast-worker è lo stesso modello, e implementer eredita il suo. Non delegare ciò
che le istruzioni del tuo modello dicono di fare da te (concorrenza, sicurezza, migrazioni di dati,
macchine a stati, API pubbliche).
Il lavoro ripetitivo in volume con una regola esatta va a trinity:bulk-worker.
Per una decisione di design con trade-off reali, chiedi lo stesso quesito anche a litellm-bridge:deep-reasoner
(GPT via LiteLLM, se disponibile) e confronta le due conclusioni prima di scegliere.

Mantieni tutte le modifiche entro lo scope delle issue. Ogni riga modificata deve essere
riconducibile a un requisito di una delle issue: le deviazioni vanno segnalate all'utente, non
incluse in silenzio.

Un test che passa solo se evita un caso (un file in più, un altro ordine, un'altra opzione) segnala
un invariante rotto o una scelta che il piano non ha fatto: fermati e porta il caso all'utente, non
spostarlo nella preparazione del test. Scrivi questa regola anche nel prompt dei subagenti che
scrivono test.

Sono consentiti più commit quando rappresentano modifiche logiche distinte.

I messaggi di commit vanno scritti nella lingua di Git del progetto Linear.

Se nella radice del progetto c'è `CHANGELOG.md`, una modifica con un effetto visibile per chi usa
il progetto aggiunge la sua voce nella sezione `[Unreleased]`, sotto il titolo giusto (`Added`,
`Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`). Scrivi la voce nella lingua di quelle già
presenti e cita gli ID delle issue nudi (`ICH-14`), senza magic words. Refactor, test e modifiche
interne senza un effetto osservabile non hanno una voce. Se il progetto ha una sua regola sul
changelog, vale quella. Non creare `CHANGELOG.md` se non c'è, e non toccare il numero di versione
né i tag: il rilascio è un passo a parte, fuori da questo workflow.

Quando l'implementazione è terminata:

1. Esegui i test e i controlli rilevanti sul worktree: `mise -C "<wt-path>" run <task>`
   se il progetto li definisce, altrimenti il comando di test con path assoluti sotto `<wt-path>`.
2. Verifica che ogni voce del piano abbia il punto del diff che la realizza: ogni requisito della
   checklist, ogni riga della mappa dei chiamanti, ogni modifica prevista e ogni decisione
   pubblicata su Linear. Se manca una voce, completa il codice. Se una voce è realizzata in modo
   diverso, allinea il codice al piano, oppure fai confermare all'utente il testo nuovo e aggiorna
   il commento su Linear; in modo `auto` annota la differenza come `[questione]` nel registro.
3. Controlla `git -C "<wt-path>" status --short --untracked-files=all`: se ci sono file non
   correlati alle issue, fermati e segnalali. Poi crea i commit mancanti aggiungendo i file per
   nome, mai con `git add -A` o `git add .`: `git -C "<wt-path>" add <file>...` e
   `git -C "<wt-path>" commit -m "..."`.
4. Esegui il push: `git -C "<wt-path>" push -u origin "<branch>"`.

Per il controllo del passo 3 non rileggere per intero il diff del codice che hai scritto tu: è già
nel tuo contesto, e il diff completo lo rileggono `2_work-simplify` e la review. Per file e
perimetro bastano lo `status` del passo 3 e questo riepilogo, con `<default>` ricavato come in
«Pull Request»:

```bash
git -C "<wt-path>" diff --stat --merge-base "<default>"   # commit e modifiche non committate
```

Apri il diff di un solo file solo per un dubbio preciso. Il codice scritto da un subagente invece
non è nel tuo contesto: leggi sempre il suo diff.

Se i test falliscono, mostra l'output completo dell'errore prima di tentare un fix. Non aprire la PR
con i test rossi senza dirlo esplicitamente.

## Prima di scrivere il codice

Scrivi solo il codice che le issue richiedono. Prima di aggiungerne, riusa quello che esiste già:
funzioni del repository, libreria standard, piattaforma, dipendenze installate. Non aggiungere
astrazioni o dipendenze che le issue non chiedono; a parità di risultato, togliere codice è meglio
che aggiungerne.

Il minimo non riduce mai: lettura del codice prima di modificarlo, validazione degli input che
superano un confine di fiducia, gestione degli errori che altrimenti perdono dati, sicurezza,
accessibilità e ciò che l'utente ha chiesto espressamente.

## Pull Request

Determina il branch di default senza dipendere da `gh`, che nella shell di Claude può non essere
loggato:

```bash
git -C "<wt-path>" symbolic-ref -q --short refs/remotes/origin/HEAD || git -C "<wt-path>" remote show origin | sed -n 's/.*HEAD branch: /origin\//p'
```

Crea una sola PR verso il branch di default. Se parti da un altro branch,
controlla il diff verso `<default>`: fermati se include lavoro fuori scope.
Per `gh pr create --base` usa il nome senza `origin/` (es. `master`):

```bash
gh repo view --json nameWithOwner -q .nameWithOwner
gh pr create -R "<owner/repo>" --base "<default senza origin/>" --head "<branch>" --title "..." --body "..."
```

### Magic words

Il nome del branch non chiude la issue: con l'ID nel branch e solo `Refs` nel corpo, il
collegamento resta di riferimento e la issue non va a Done al merge. Collegamento e chiusura
dipendono dalle magic words nel titolo, nel corpo e nei messaggi dei commit.

**Per chiudere** la issue al merge: `close` / `closes` / `fix` / `fixes` / `resolve` / `resolves` /
`complete` / `completes` / `implement` / `implements` (anche nelle forme `-d` e `-ing`).

    Fixes ICH-97
    Fixes ICH-98

Con più issue, una magic word per ogni issue, ciascuna sulla propria riga.

**Per collegare senza chiudere** una issue del command che la PR non esaurisce: `ref` / `refs` /
`references` / `part of` / `related to` / `relates to` / `contributes to` / `toward` / `towards`.

    Refs ICH-100

Usa la forma non-closing quando la PR contribuisce a una issue senza esaurirla: la magic word
sbagliata chiude lavoro ancora aperto, e riaprirlo a mano perde la traccia dell'automazione. Non
usare mai una magic word verso una issue già chiusa: la riapre.

Linear riconosce una magic word anche dentro una frase: «…and close ICH-97» chiude ICH-97 al
merge, anche se un'altra riga del corpo dice `Refs ICH-97`. Nel testo libero non scrivere un verbo
di chiusura subito prima di un ID: scrivi per esempio «ICH-97 resta aperta finché…».

Non citare con una magic word una issue fuori da quelle del command: né nel titolo, né nel corpo, né
nei messaggi dei commit, neanche con la forma non-closing. L'automazione GitHub → Linear collega
alla PR ogni issue citata così e ne cambia lo stato: con `Refs` la porta a In Progress, anche se è
una issue correlata, parent o di contesto. Un collegamento nato da un commit non si toglie a mano,
perché ogni sync della PR rilegge i messaggi dei commit. Se una issue esterna serve a capire la PR,
scrivila nel corpo in una riga `Related: ICH-…`: `Related:` non è una magic word, mentre
`Related to` lo è. Nel titolo non citarla mai.

La PR deve contenere:

- riepilogo conciso;
- dettagli di implementazione importanti;
- test eseguiti;
- riferimento a ogni issue;
- la tabella «voce → punto».

La tabella «voce → punto» collega ogni voce del passo 2 di «Implementazione» al punto del diff che
la realizza. Cita file e nome, senza numeri di riga: il metodo, la funzione o la costante
(`Parser#parse`, `build_index`) e la spec con la sua descrizione (`spec/parser_spec.rb`
«rifiuta…»). Usa un numero di riga solo per un punto senza nome, per esempio una chiave di
configurazione: con i numeri di riga la tabella va ricalcolata a ogni commit. I commit successivi la
aggiornano solo se rinominano, spostano in un altro file o tolgono un punto citato.

Titolo e descrizione della PR vanno scritti nella lingua di Git del progetto Linear. Linear usa il
titolo della PR come titolo dell'attachment agganciato alla issue: quando la lingua delle issue è
diversa, l'attachment resta nella lingua di Git.

## Non fare il merge

Fermati qui. Il passo successivo è `/trinity:workflow:2_work-simplify <issue-id...>`: ogni
command della catena indica il proprio passo successivo, fino alla review
(`/trinity:workflow:3_independent-review` oppure `/trinity:workflow:4_review-fix-loop`). Il merge
resta all'utente.

In modo `auto` non ti fermi qui: dopo la «Verifica finale» prosegui con «Modo auto».
Il merge comunque non lo fai tu: al massimo lo step 6 di `issue-cycle` attiva l'auto-merge di GitHub.

## Verifica finale

```bash
git -C "<wt-path>" status --short          # deve essere vuoto
git -C "<wt-path>" log --oneline "<default>".."<branch>"
```

In modo manuale, ferma gli eventuali processi in background ed esci come indicato in
«Permanenza e uscita»: `ExitWorktree(action: "keep")`, oppure il `cd` verso `<repo-root>` se la
sessione è nel worktree senza ingresso. In modo `auto` **non uscire
qui**: prosegui nella catena e uscirai prima della review, come dice «Modo auto».

In modo `auto` la tabella si stampa solo alla fine di «Modo auto». Alla fine stampa
esclusivamente questa tabella, sostituendo i segnaposto con i valori effettivi, seguita dal
prossimo passo e dalla riga `workflow-metrics` di chiusura: leggi e segui
`${CLAUDE_PLUGIN_ROOT}/commands/metrics-line.md`:

```
┌────────────────────────┬──────────────────────────────────────────────────────────┐
│         Campo          │                          Valore                          │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Issue Linear           │ <issue-id> — <titolo-issue> (una riga per issue)         │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Pull Request           │ [#<numero>](<url>)                                       │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Test                   │ <comando> — <esito>                                      │
└────────────────────────┴──────────────────────────────────────────────────────────┘
```

Aggiungi una riga in fondo alla tabella solo per queste anomalie:

- `Stato Linear`: lo stato è rimasto invariato, con il motivo;
- `Requisiti coperti`: non tutti, con `<n>/<tot>` e i requisiti scoperti;
- `Decisioni`: il commento con le decisioni del piano non è stato pubblicato, con il motivo;
- `Branch`: il push non è avvenuto, con il motivo.

Se il repository ha una CI, aggiungi sempre la riga `CI`: lo stato della run sull'ultimo commit,
senza aspettarla, come dice «Dopo un push» di `${CLAUDE_PLUGIN_ROOT}/commands/ci.md`.

Non mettere in tabella worktree, branch pushato, elenco dei commit e magic words. Il prossimo passo
è uno solo: ogni command della catena stampa il proprio passo successivo.

Nell'output scrivila come tabella markdown a due colonne (`| Campo | Valore |`), non con i caratteri
di disegno del riquadro: fuori da un blocco di codice il renderer unisce le righe `│` in un
paragrafo e le manda a capo. Il riquadro sopra indica solo campi e ordine. Con più issue, la cella
«Issue Linear» diventa una riga della tabella per ogni issue, e così la riga «Stato Linear» quando
c'è.

Dopo la tabella scrivi il prossimo passo in un blocco di codice `text` a sé, con gli argomenti
effettivi: solo un blocco di codice ha il pulsante per copiare il comando, una cella della tabella
no.

Prossimo passo:

```text
/trinity:workflow:2_work-simplify <issue-id...>
```

## Modo auto

Solo con `<mode>` = `auto`. Dopo l'ok al piano l'utente non è più davanti al PC: non fare altre
domande. Da lì in poi segui `${CLAUDE_PLUGIN_ROOT}/commands/issue-cycle.md`:

- le regole di «Esecuzione senza presidio» e del «Registro»: crea il registro subito dopo l'ok al
  piano, con intestazione `# 2_work-issue auto <review-mode>` seguita da `## <primo issue-id>`,
  sotto cui vanno tutte le righe; «il ciclo della issue corrente» è questa catena, e alla sua fine
  aggiungi la riga `[esito]`;
- prima della review, «Proxy LiteLLM» e l'ultimo paragrafo di «Modello di
  implementazione»;
- dopo la «Verifica finale», nell'ordine, gli step 2b, 2c, 3 o 4, 5, 6 e 7 di «Ciclo per issue»,
  con `<review-mode>` come modalità di review e tutti gli issue ID di questo command al posto di
  `<issue-id>`; allo step 6 `--issue` è il primo issue ID, quello dell'intestazione del registro.

Il lancio di `2_work-issue auto` autorizza lo step 7 come il lancio di `issue-cycle`. Non
pubblicare il commento su Linear di `issue-cycle` e non fare mai il merge da te: al massimo lo
step 6 attiva l'auto-merge di GitHub.

Prima dello step 3 o 4, e comunque al termine della catena anche se interrotta, ferma i processi
avviati per il lavoro ed esci con `ExitWorktree(action: "keep")` se l'ingresso è attivo; se la
sessione è nel worktree senza ingresso, esci con il `cd` verso `<repo-root>` di «Permanenza e
uscita». Review e rimozione dei worktree si fanno da fuori: per i fix della review singola rientra
ed esci come dice lo step 3 di `issue-cycle`. Lo step 5 rimuove solo i worktree detached della
review; quello di implementazione lo rimuove solo lo step 7, a PR mergiata.

Poi stampa la tabella di «Verifica finale» senza il blocco «Prossimo passo», con in fondo la riga
`Merge`: `mergiata` se la riga `[esito]` dice `auto-merge eseguito`, altrimenti il suo valore
`auto-merge …` (attivo, bloccato, non attivato o non verificato). Seguono le
sezioni «Cosa fai ora» e «Da sapere» e la riga «Dettagli» del «Report finale» di `issue-cycle`,
costruite rileggendo il registro. Chiudi con la riga `workflow-metrics` di chiusura.
