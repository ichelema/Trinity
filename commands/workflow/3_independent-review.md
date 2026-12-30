---
description:
  Review avversaria indipendente e read-only dell'implementazione di una o più issue Linear, poi
  chiede se fixare i finding
argument-hint: <issue-id...> model=<modello> verify=<modello> [since=<sha>]
disable-model-invocation: true
---

Fai eseguire a un subagente una review avversaria indipendente dell'implementazione relativa alle
issue Linear elencate in `$ARGUMENTS` (uno o più ID separati da spazi, più `model=` e `verify=`,
e `since=` per la review mirata).
Poi mostra il report e chiedi se fixare i finding.

Non fare tu la review, nemmeno in una sessione headless (`claude -p`): la fa un subagente che parte
da un contesto pulito, senza la conversazione che lo ha lanciato. La procedura che il subagente
segue è `${CLAUDE_PLUGIN_ROOT}/commands/workflow/subagents/review.md`: tu non devi leggerla.

## Validazione degli argomenti

Risolvi argomenti e modelli con lo script, passandogli ogni token di `$ARGUMENTS` come argomento
separato:

```bash
bun "${CLAUDE_PLUGIN_ROOT}/commands/script/review-models.mjs" <token...>
```

I token sono:

- gli issue ID, almeno uno, nella forma `<TEAM>-<numero>` (es. `ICH-72`);
- `model=<modello>` e `verify=<modello>`, obbligatori: il modello del reviewer e quello del verify.
  Un modello Claude si scrive `<fable|opus|sonnet|haiku>-<effort>` (es. `sonnet-low`) e gira
  direttamente, senza LiteLLM. Gli altri sono alias del proxy LiteLLM, anche abbreviati (es.
  `gpt-sol-max`, `astra-ultra`, `deepseek`). Senza effort vale `high`; i modelli senza livelli di
  effort (Gemini Neon) ignorano quello indicato;
- `since=<sha>`, facoltativo: lo SHA recensito dalla review precedente della stessa PR. Con
  `since=` la review è mirata: legge solo i commit dei fix, `<sha>..HEAD`.

Se lo script esce con errore, mostra il suo messaggio e fermati: dice cosa correggere. Non tentare
di dedurre la issue dal branch corrente o dalla cronologia Git.

Altrimenti stampa un JSON su una riga: `issues` sono gli issue ID, `mode` va nella riga
`workflow-metrics`, `reviewer` e `verify` dicono come lanciare i due subagenti. `warnings`, se c'è,
dice cosa lo script ha ignorato (un effort su un modello senza livelli) o non ha potuto verificare
(il proxy LiteLLM non risponde). `since`, se c'è, è lo SHA della review mirata, e `mode` finisce
con `+fix`.

## Worktree di implementazione

Ricava il worktree di implementazione con la stessa regola di `/2_work-issue`
(`git worktree list --porcelain`, branch che termina esattamente con `/<base-name>`, con
`<base-name>` ricavato dagli issue ID): ne ottieni `<wt-path>` e `<branch>`.
`<wt-name>` è l'ultima parte di `<wt-path>`. Se il worktree non esiste, fermati.

Con `since`, esegui `git -C "<wt-path>" fetch origin` e controlla il perimetro della review
mirata: `git -C "<wt-path>" merge-base --is-ancestor <since> "origin/<branch>"` deve uscire con 0,
e `git -C "<wt-path>" rev-parse <since>` deve dare uno SHA diverso da
`git -C "<wt-path>" rev-parse "origin/<branch>"`. Se un controllo fallisce, mostra i due SHA e
fermati: lo SHA non è un commit della PR, oppure dopo quel commit non ci sono fix da recensire.

## Lancio del reviewer

Lancia il tool Agent come dice l'oggetto `reviewer` del JSON:

- `type` `trinity:reviewer`: `subagent_type: trinity:reviewer` con `model` ed `effort` del JSON;
- `type` `litellm-bridge:reviewer`: `subagent_type: litellm-bridge:reviewer`, senza `model` né
  `effort`, e come prima riga del prompt `[litellm-model: <model>]`. Il subagente gira via proxy
  LiteLLM e l'effort è nel nome dell'alias.

Aggiungi al prompt la riga sul verify, dall'oggetto `verify`:

- `type` `litellm-bridge:reviewer`: «Per il verify usa `subagent_type: litellm-bridge:reviewer`
  con la riga `[litellm-model: <model>]`»;
- `type` `trinity:reviewer`: «Per il verify usa `subagent_type: trinity:reviewer` con
  `model: <model>` ed `effort: <effort>`».

Lo script rifiuta un verify sullo stesso modello del reviewer.

Nel prompt digli di leggere `${CLAUDE_PLUGIN_ROOT}/commands/workflow/subagents/review.md` e di
seguirlo con gli argomenti `<issue-id...>`. Non creare tu il worktree di review: lo crea il
subagente.

Se il repository ha una CI, seguila tu in parallelo alla review, inclusi eventuali rilanci, come
dice «Durante la review» di `${CLAUDE_PLUGIN_ROOT}/commands/ci.md`. Aggiungi al prompt
del reviewer:
«La CI la segue l’orchestratore. Non interrogare né attendere GitHub Actions.
Esegui i test locali previsti e passa lo stesso vincolo a chi fa il verify.»
Se un check fallisce, verifica che riguardi lo SHA recensito e analizza il log.
Se serve il reviewer, passagli solo il nome del check e l’estratto pertinente,
senza segreti.

Con `since`, aggiungi al prompt il perimetro della review mirata, come nel «Round di verifica» di
`4_review-fix-loop.md`: «Review mirata: recensisci solo `<since>..HEAD`, i commit dei fix. Per
ogni commit controlla se risolve il suo finding per tutta la classe, se introduce un difetto e se
le righe `Invariant:`, `Paths:`, `Outputs:` e `Protection:` del suo corpo sono vere e complete
nel codice e nei test. Fuori da quel diff leggi solo il codice che serve a questi controlli:
nessuna ricerca di finding nuovi nel resto della PR.» Se nella conversazione hai i finding della
review precedente, passali con il loro commit.

## Dopo il report

Il subagente restituisce il report e lascia il worktree di review `review+<base-name>`. La pulizia
è tua, perché cancellare `.review-tmp` può richiedere un'approvazione che un subagente non può
ottenere.

Se il subagente finisce senza report, cerca `usage_limit_reached` in fondo al suo `<output-file>`:
se c'è, non mandargli messaggi e riporta all'utente l'ora di `resets_at`.

1. Cerca il worktree `review+<base-name>` con `git worktree list --porcelain`: il suo path è
   `<rev-path>` e la sua riga `HEAD` è lo SHA recensito, che serve in «Fix dei finding». Se il
   worktree non esiste, salta il passo 2.
2. Rimuovi il worktree senza `--force`: leggi e segui
   solo le parti pertinenti di `${CLAUDE_PLUGIN_ROOT}/commands/workflow/5_remove-worktree.md` (ha
   `disable-model-invocation: true`, non puoi invocarlo come slash command) con `$worktree_name` =
   `review+<base-name>`. La sessione non è mai entrata in quel worktree: non serve `ExitWorktree`.
   Leggi dall’inizio fino al passo 2 di «Rimozione» incluso. Se l’ispezione conferma
   `detached`, salta i passi 3 e 4, «Chiusura del lavoro nel progetto» e «Metriche».
   Mantieni «Directory orfana» se serve, «Verifica finale» e «Report finale».
   Riusa le istruzioni già nel contesto, non gli esiti dei controlli.
   Se `.review-tmp/` è in `.gitignore`, `git worktree remove` la cancella da solo. Altrimenti
   (`git worktree remove` rifiuta il worktree per file non tracciati in `.review-tmp/`), cancella
   prima `<rev-path>/.review-tmp/` (solo se creata da questa review) e ripeti la rimozione. Scrivi `rm -rf` con il path
   assoluto per intero, senza variabili, cicli o `$(…)`: un hook di sicurezza come Blast Radius
   riconosce `.claude/worktrees/review+…/.review-tmp` solo nel testo del comando, e un path con
   `$` va in coda per la conferma dell'utente.

   ```bash
   rm -rf "/abs/path/.claude/worktrees/review+<base-name>/.review-tmp"
   ```
3. Mostra il report. In una sessione headless mostralo senza cambiarlo. Nella sessione dell'utente
   riscrivilo nel formato breve, senza cambiare verdetto, finding ed esiti.
4. In tutti e due i casi chiudi il report con la riga `workflow-metrics`, prima della domanda sui
   fix: di `${CLAUDE_PLUGIN_ROOT}/commands/metrics-line.md` leggi e segui solo «Regole»,
   «Reviewer» e `3_independent-review`. Riusa le sezioni già nel contesto. I conteggi
   vengono dal report del subagente, non dal formato breve. In questa riga `triage` è `null`: i
   finding non sono ancora stati trattati.

Se la pulizia fallisce o resta in attesa di un'approvazione, non raccontare cosa è successo. Nel
formato breve metti i comandi che la completano in «Cosa fai ora»; in una sessione headless
aggiungi una riga con quei comandi sotto il report.

## Status `trinity/review`

Lo status è il semaforo che il ruleset del repository può richiedere per il merge:

```bash
bun "${CLAUDE_PLUGIN_ROOT}/commands/script/review-gate.mjs" status --branch "<branch>" --sha <sha> --blocking <n>
```

`<n>` è il numero di finding `BLOCKER` e `HIGH` aperti; aggiungi `--incomplete` se la review non è
avvenuta (verdetto `BLOCCATO`, report mancante). Con `since` la review mirata vede solo i fix: `<n>`
conta anche i `BLOCKER` e `HIGH` della review precedente che i fix non chiudono, e se quei finding
non sono nella conversazione aggiungi `--incomplete`, perché il verde coprirebbe finding mai
riverificati. Colore, testo e controllo che `<sha>` sia la HEAD della PR li fa lo script. Se nel
JSON `published` è `false`, o se esce con errore, non ripetere: metti `reason` o `error` e il
comando in «Cosa fai ora» (in una sessione headless, una riga sotto il report).

In questo command pubblicalo dopo il passo 2 di «Dopo il report» e prima di mostrare il report, così
un esito da segnalare entra in «Cosa fai ora». Usa lo SHA completo recensito letto al passo 1 (se
manca, il commit di «Perimetro analizzato» del report). Chi richiama questa sezione da un altro
command la pubblica nel momento e sullo SHA che indica quel command.

## Condizioni di merge

Suggerisci il passo dopo il merge solo quando valgono tre condizioni:

- nessun finding `BLOCKER` o `HIGH` aperto della review;
- i controlli verdi sull'ultimo commit della PR: la CI, se il repository ne ha una, seguita fino
  alla fine se è ancora in corso; senza CI, i test e i linter della riga «Prove»;
- nessun `FAIL` o `BLOCKED` aperto di `2_work-verify`, se il suo esito è nella sessione. Se un fix
  arrivato dopo il verify cambia quello che l'utente vede (schermo, messaggi, documentazione), il
  passo successivo è rilanciare `2_work-verify` sull'ultimo commit. Con fix arrivati dopo il verify
  scrivi sempre una riga: «**Verify: da rilanciare**», con cosa riprovare e il comando in un blocco
  `text`, oppure «**Verify: non serve rilanciarlo**», con il motivo concreto.

Queste condizioni cambiano solo il suggerimento all'utente. Lo status `trinity/review` resta l'esito
della review: una CI o un verify ancora da completare non lo cambiano.

## Formato breve

Resta entro circa 15 righe di testo: la tabella dei finding e i blocchi di codice non contano. In
quest'ordine:

1. Il verdetto in grassetto e una frase con il motivo principale.
2. **Cosa fai ora**: da 1 a 3 azioni numerate, ognuna aperta da un verbo all'imperativo. Metti
   ogni comando da lanciare in un blocco di codice non indentato (a colonna 0) con il tag del
   linguaggio, senza spazi iniziali nella riga del comando. Con `APPROVABILE`, nessun'altra azione
   e le «Condizioni di merge» soddisfatte, scrivi una sola azione: «Dopo il merge, rimuovi il
   worktree» con `/trinity:workflow:5_remove-worktree <wt-name>`; se una condizione manca, l'azione
   è soddisfarla. Non proporre comandi di merge. Non anticipare
   la domanda sui fix: se è l'unica azione, ometti «Cosa fai ora».
   Con `BLOCCATO`, scrivi cosa deve fornire l'utente.
3. **Finding**, solo se ce ne sono: una tabella markdown con una riga per finding, ordinata per
   severità. Colonne: `#`, severità, esito (`CONFIRMED` o `PLAUSIBLE`), `file:riga`, problema →
   effetto in una frase, fix in una frase. Apri la severità con la sua pallina: 🔴 `BLOCKER`,
   🟠 `HIGH`, 🟡 `MEDIUM`, 🔵 `LOW`.
4. **Prove**: una riga con i test e i linter eseguiti e il loro esito (es. `rspec 1057/0`,
   `standardrb pulito`), i requisiti soddisfatti `<n>/<tot>` e il numero di candidati confutati.
   Sotto, un requisito per riga, solo quelli non soddisfatti o non verificabili.
5. **Fuori dall'uso normale**, solo se il report ha candidati `UNREALISTIC`: una riga per
   candidato, con `file:riga` e l'innesco che richiede.
6. **Non verificato**: una riga, solo con i limiti che possono cambiare la decisione. Senza
   limiti di questo tipo, ometti la riga.

Non scrivere nel formato breve:

- perimetro, branch, SHA, baseline, elenco dei comandi e dei file letti;
- i candidati `REFUTED` uno per uno e le aree senza anomalie;
- spiegazioni sul perché qualcosa non è un difetto;
- i passi che un altro command fa già: la chiusura del lavoro dopo il merge (note di ripresa, SHA
  nei file di memoria) e la rimozione dei worktree, che `5_remove-worktree` di «Cosa fai ora»
  esegue da solo, e la rigenerazione di file ignorati da Git.

## Fix dei finding

Vale solo nella sessione dell'utente, con almeno un finding e un verdetto diverso da `BLOCCATO`.
In una sessione headless non chiedere e non modificare nulla.

Chiedi solo dopo aver scritto nella risposta il formato breve, con la tabella dei finding: la
domanda non sostituisce il report. Chiedi all'utente, con il tool AskUserQuestion, se fixare i
finding. Nella domanda cita i finding solo con i numeri della tabella (`#1`, `#2`…), senza
descriverli. Le opzioni sono «Fixa tutti i finding» (raccomandata) e «Non fixare». Con «Other»
l'utente può indicare i numeri dei finding da fixare. Se rifiuta, scrivi la riga finale (sotto,
«Riga finale») e fermati.

Se accetta:

- verifica prima `git -C "<wt-path>" rev-parse --abbrev-ref HEAD` e
  `git -C "<wt-path>" status --short`. Se il branch non è `<branch>` o esistono
  modifiche non previste, fermati e segnala senza sovrascriverle;
- poi esegui `git -C "<wt-path>" fetch origin` e
  `git -C "<wt-path>" rev-parse HEAD "origin/<branch>"`: i due SHA devono coincidere con lo
  SHA recensito, letto in «Dopo il report»; se manca, è il commit di «Perimetro analizzato» nel
  report del subagente. Se differiscono (commit locali non pushati, push arrivati dopo la
  review), fermati e mostra i tre SHA: non modificare né pushare. Come riallineare lo decide
  l'utente;
- se la sessione **non** si trova già nel worktree di implementazione, usa
  `EnterWorktree` con `path: "<wt-path>"` (worktree esistente: non crearne uno nuovo).
  Verifica la directory effettiva prima di modificare file; se lo strumento non è
  disponibile o rifiuta il passaggio, fermati e segnala il problema, senza sostituirlo
  silenziosamente con `cd`;
- se un finding scelto chiede una scelta dell'utente, chiedila prima del suo fix, con il tool
  AskUserQuestion: ogni opzione mostra il suo caso peggiore, cioè l'input o la sequenza di eventi
  in cui fa più danni (per un'opzione che toglie un blocco, il caso che il blocco fermava);
- applica sul worktree di implementazione `<wt-path>` solo i finding scelti, leggendo e seguendo la
  sezione «Fix minimi e chirurgici» di `${CLAUDE_PLUGIN_ROOT}/commands/workflow/4_review-fix-loop.md`,
  **esclusivamente per le regole sui fix, test, commit e push**, compresa «Causa prima del
  fix». Parti dal `file:riga` e dalla direzione di fix del finding per trovare il punto della
  causa, senza rifare la review;
- prima del push rilancia i test e i linter della riga «Prove»; se falliscono, non pushare e
  mostra l'errore;
- se un finding non si risolve con un fix minimo, non improvvisare una soluzione più ampia:
  lascialo aperto e scrivi il motivo in una riga;
- se cercando la causa trovi la prova che un finding non è reale (la riga che lo contraddice, la
  guard che lo gestisce o l'invariante che lo rende impossibile), non fixarlo: scrivi la prova in
  una riga.

Dopo il push riuscito di almeno un fix, ripubblica lo status con lo script di «Status
`trinity/review`»: `--sha` è lo SHA appena pushato (`git -C "<wt-path>" rev-parse HEAD`),
`--blocking` i finding `BLOCKER` e `HIGH` ancora aperti (sotto, «Riga finale»). Il nuovo commit
nasce senza status, e così la review mirata resta facoltativa. Se lo status non viene pubblicato,
scrivi il motivo e il comando nella chiusura dei fix.

Prima di chiudere i fix, ferma gli eventuali processi avviati. Se **questo comando**
ha usato `EnterWorktree`, esci con `ExitWorktree` e `action: "keep"` soltanto a
lavoro completato o se un errore blocca definitivamente l'esecuzione; conserva
worktree, branch e modifiche. Se la sessione era già nel worktree prima dei fix, **non
uscire**, né con `ExitWorktree` né con `cd`.
Durante le richieste di approvazione o le pause recuperabili resta nel worktree.
Non cancellare mai il worktree di implementazione.

Chiudi con il numero di finding corretti e pubblicati sulla PR, l'esito di
test e lint, lo stato della CI come dice «Dopo un push» di `ci.md` e il numero
di finding aperti. Se i controlli falliscono, apri con
**Push non eseguito** e mostra l'errore. Se il push fallisce, segnalalo:
un commit locale non è un fix pubblicato.

Se ci sono fix, usa una riga per finding corretto, con il numero originale:

| Finding | Cosa è cambiato | Commit |
| --- | --- | --- |
| #1 | Descrizione della correzione | SHA breve |

Per la colonna Commit segui solo la regola dei link del «Report finale» di
`2_work-simplify.md`: SHA breve collegato al diff su Linear per i fix
pubblicati; senza URL della review o senza push, SHA breve in testo semplice.
Elenca ogni finding aperto con numero originale e motivo, inclusi quelli non
selezionati, e ogni finding scartato perché non reale, con la prova.

Se nella sessione c'è un esito di `2_work-verify` e hai pushato almeno un fix, aggiungi la riga sul
verify della terza delle «Condizioni di merge». Se va rilanciato, scrivi che va dopo l'eventuale
review mirata: altri fix lo renderebbero vecchio.

Solo dopo il push riuscito di almeno un fix, prima della riga finale, mostra in un
blocco `text` il comando facoltativo per la review mirata, senza eseguirlo:
`/trinity:workflow:3_independent-review <issue-id...> model=<modello> verify=<modello> since=<sha>`.
Mantieni gli ID nello stesso ordine e i valori originali di `model=` e `verify=`.
Usa un solo `since=` con lo SHA completo recensito in questo giro, prima dei fix,
non il vecchio `since=` né lo SHA appena pushato. Non proporre il merge.

### Riga finale

Dopo la chiusura dei fix, o subito dopo il rifiuto dell'utente, riscrivi per intero la riga
`workflow-metrics` del report in un blocco `text`, con `triage` compilato come in
`${CLAUDE_PLUGIN_ROOT}/commands/metrics-line.md`:

- `fixed`: i finding corretti e pushati;
- `discarded`: i finding che la ricerca della causa ha mostrato non reali;
- `open`: tutti gli altri: quelli che l'utente non ha scelto, quelli senza fix minimo, e tutti
  quanti se l'utente rifiuta i fix o se test, linter o push falliscono.

Nel record resta questa riga, non quella del report: non cambiare gli altri campi.
