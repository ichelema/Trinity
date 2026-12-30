---
description:
  Ciclo completo e senza presidio di una o più issue Linear, una dopo l'altra; per ogni issue
  worktree, implementazione fino alla PR, semplificazione, verifica, review singola o loop di review
  e fix, pulizia dei worktree di review, auto-merge se il repository lo prevede, rimozione del
  worktree se la PR è mergiata e commento su Linear; alla fine report.
argument-hint: <review|loop> <source-branch> <issue-id...>
disable-model-invocation: true
---

Porta le issue Linear indicate dal worktree fino alla PR recensita e corretta, eseguendo per ogni
issue gli step di `${CLAUDE_PLUGIN_ROOT}/commands/workflow/`. Gli step hanno
`disable-model-invocation: true`: non puoi invocarli come slash command. Per ogni step leggi il
file e seguilo con gli argomenti indicati qui al posto di `$ARGUMENTS`.

Questo command non fa mai il merge da sé. Al massimo attiva l'auto-merge di GitHub (step 6), che fa
il merge solo quando i check richiesti dal repository, review compresa, sono verdi. Senza auto-merge
il merge resta all'utente. Se GitHub fa il merge durante il ciclo, lo step 7 rimuove il worktree di
implementazione.

## Gestione della sessione e del worktree

Questo command è il **coordinatore**: i comandi degli step vengono letti e seguiti nella
stessa sessione, non invocati come nuove sessioni Claude Code. Le istruzioni di uscita
standalone presenti nei singoli step non si applicano mentre questo coordinatore è attivo.

- Per ogni issue, individua il worktree esistente con `git worktree list --porcelain` e la
  regola di localizzazione di `2_work-issue.md`. Non crearne un secondo per entrarci.
- Prima dello step 2, una volta concluse le verifiche preliminari, usa
  `EnterWorktree` con `path: "<wt-path>"` **solo se la sessione non è già entrata** in
  quel worktree. Se il ciclo è stato avviato da `2_work-issue auto`, riutilizza
  l'ingresso attivo. Non usare `cd` come sostituto dell'ingresso di sessione.
- Rimani nel worktree di implementazione per gli step 2, 2b e 2c e nei passaggi
  tra questi step. Prima dello step 3/4 esci con `ExitWorktree(action: "keep")`:
  una sessione entrata con `EnterWorktree` è isolata, anche per i suoi subagenti,
  e Claude Code rifiuterebbe la creazione, la review e la rimozione dei worktree
  di review, che stanno fuori. I reviewer lavorano nei propri worktree detached
  attraverso path assoluti; **la sessione principale non vi entra**.
- Le operazioni di pulizia dei worktree detached dello step 5 non devono
  rimuovere il worktree di implementazione.
- Alla fine di **ogni issue**, anche se interrotta, termina i processi avviati
  per quell'issue e usa `ExitWorktree` con `action: "keep"` **se la sessione ha
  un ingresso `EnterWorktree` attivo**. Conserva worktree, branch e modifiche.
  Verifica che la sessione sia tornata alla directory di partenza prima di
  iniziare l'issue successiva. Non usare `pwd` o `cd` come surrogato di
  `ExitWorktree`.
- Quando la sessione non è stata aperta con `EnterWorktree` (per esempio sessione
  già avviata dal terminale direttamente nel worktree), `ExitWorktree` non
  garantisce un cambio di directory. In questo caso non considerare l'uscita
  riuscita: segnala il limite, interrompi l'esecuzione multi-issue se non puoi
  ripristinare in modo verificabile il contesto corretto e non eliminare il
  worktree attivo.
- Se `EnterWorktree` o `ExitWorktree` non sono disponibili, non fingere che `cd`
  ne riproduca il comportamento. Annota `[interruzione]` e non passare a un'altra
  issue senza aver ripristinato un contesto sicuro.

Questa uscita è **solo una disattivazione del contesto di sessione**, non lo step
`5_remove-worktree`: il worktree di implementazione sarà rimosso soltanto dopo
il merge, dallo step 7 se la PR è già mergiata, altrimenti su richiesta dell'utente.


## Uso

```
/trinity:issue-cycle review master ICH-170              # una issue, review singola
/trinity:issue-cycle loop master ICH-97 ICH-98          # due issue in serie, loop review e fix
```

## Esecuzione senza presidio

L'utente lancia questo command e non è davanti al PC: nessuno può rispondere. Le regole di questa
sezione hanno la precedenza su ogni «chiedi» e «attendi» degli step, anche quando un «fermati» li
precede. Un «fermati» senza richiesta all'utente resta valido, con due precisazioni:

- interrompe solo il ciclo della issue corrente, come un caso grave;
- le condizioni di uscita del loop dello step 4 chiudono il loop, non il ciclo: prosegui con lo
  step 5.

- Non usare `AskUserQuestion` e non chiudere il turno per aspettare una risposta.
- Quando uno step dice di chiedere, scegli l'opzione più prudente e dentro lo scope della issue,
  annotala come `[decisione]` con il motivo e prosegui. Non sostituire mai un consenso
  esplicito a scartare lavoro o cancellare branch: senza quel consenso non procedere.
- Dubbi, specifiche ambigue, problemi non risolti e finding non fixati non fermano il ciclo:
  annotali come `[questione]`.

Oltre agli stop espliciti degli step, interrompi la issue in questi casi gravi:

1. il lavoro richiede modifiche fuori dal perimetro della issue (altri moduli, architettura,
   dipendenze nuove, dati esterni diversi dalla issue);
2. il passo successivo è distruttivo o irreversibile e gli step non lo prevedono: perdita di
   modifiche non committate, `--force`, `-D`, `reset --hard`, cancellazione di branch remoti;
3. la sicurezza è a rischio: segreti nel codice o nei log, permessi, credenziali;
4. lo stato Git non è quello atteso e proseguire può danneggiare lavoro altrui (worktree o branch
   già esistenti, working tree sporco, SHA della PR diverso);
5. la verifica dello step 2c dà `FAIL`: recensire codice che non funziona spreca la review.

Dopo un'interruzione non modificare più i file né lo stato Git del worktree di quella issue:
annota lo step raggiunto, il motivo e il comando del singolo step che permette di riprendere.
Esegui comunque la pulizia dei processi e l'uscita di sessione prevista in «Gestione della sessione
e del worktree». Passa alla issue seguente solo se l'uscita è riuscita e il contesto è sicuro.

## Validazione degli argomenti

Dividi `$ARGUMENTS` in token separati da spazi:

- il primo token è la modalità di review: `review` (step 3) oppure `loop` (step 4);
- il secondo token è il source branch;
- gli issue ID sono i token successivi nella forma `<TEAM>-<numero>` (es. `ICH-97`), almeno uno.

Se la modalità non è `review` o `loop`, se non c'è nessun issue ID o se resta un token non
classificato, fermati e mostra:

`/trinity:issue-cycle <review|loop> <source-branch> <issue-id...>`

## Registro

Il registro è un file che conserva decisioni, questioni aperte ed esiti anche quando Claude Code
compatta la conversazione. Crealo subito dopo la validazione degli argomenti:

```bash
log_dir="$HOME/.claude/tmp/issue-cycle"; mkdir -p "$log_dir"
log="$(mktemp "$log_dir/$(date +%Y%m%d-%H%M)-<issue-id...>-XXXXXX.md")" || exit 1
printf '# issue-cycle %s %s\n' "<review|loop>" "<source-branch>" > "$log"
```

Ogni «annota» di questo command significa: aggiungi subito una riga al registro, nel momento in cui
la decisione o il problema avviene, non alla fine. Una riga per voce, sotto l'intestazione della
issue corrente:

```
- [decisione] step <N>: <scelta> — <motivo>
- [questione] step <N>: <problema> (<file>:<riga> se disponibile)
- [interruzione] step <N>: <motivo> — riprendi con <comando>
- [fallito] step <N>: <operazione> — completa con <comando>
- [esito] PR <url>, semplificazione <n> fix, verifica <verdetto>, review <round> round, <n> fix,
  residui <severità e destinazione di ognuno>,
  auto-merge <eseguito|attivo|bloccato: motivo|non attivato: motivo|non verificato>
```

Il tag decide dove la voce finisce nel report finale:

- `[decisione]`: una scelta presa al posto dell'utente che non blocca il merge. Finisce in «Da
  sapere», solo se l'utente può volerla cambiare.
- `[questione]`: un problema che l'utente deve guardare prima del merge. Rende la issue ⚠ e
  finisce in «Cosa fai ora».
- `[interruzione]` e `[fallito]`: finiscono in «Cosa fai ora» con il loro comando.

Aggiungi sempre in append (`cat >> "$log" <<'EOF' … EOF`), mai riscrivendo il file. Dopo una
compattazione della conversazione, rileggi il registro per sapere a quale issue e a quale step sei
arrivato.

## Controlli iniziali

Esegui questi controlli una volta sola, prima della prima issue.

### Scope delle issue

Leggi ogni issue con `${CLAUDE_PLUGIN_ROOT}/skills/linear/scripts/linear.py query`, in sola lettura.
Una issue che non richiede modifiche a un repository Git (configurazione di tool esterni, ricerca,
pulizia di Linear, note fuori dai repo) non entra nel ciclo: toglila dalla lista, non toccare il
suo stato e annotala sotto l'intestazione `## Escluse` con il motivo. Se non resta nessuna issue,
fermati.

### Modello di implementazione

L'implementazione la fa questa sessione, anche quando la delega a `trinity:implementer`: l'agente
eredita il modello della sessione. Se il `CLAUDE.md` del progetto dice chi implementa o con quale
modello, vale quella regola, e nel controllo qui sotto conta il modello che ha scritto il codice.

Se la review gira su `trinity:reviewer` e la sessione gira sullo stesso modello (Fable in `review`;
in `loop` Fable o il modello indicato dal `CLAUDE.md` del progetto), annota come `[decisione]` che
quella review gira sullo stesso modello che ha scritto il codice ed è meno indipendente. In `loop`
questo controllo sostituisce quello di `4_review-fix-loop.md`.

### Proxy LiteLLM

La parte non-Claude degli step 3 e 4 (il verify in `review`; in `loop` la review GPT e il verify
DeepSeek della review `opus`) usa il proxy LiteLLM:

```bash
curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:4000/health/liveliness   # deve essere 200
```

Se la risposta non è `200`, o se `litellm-bridge:reviewer` non è tra i subagent_type disponibili,
annotalo come `[decisione]`. In `review` lancia comunque il reviewer Fable dello step 3, con
`verify=sonnet-high` al posto di `verify=gpt-sol-high`: il verify gira su Sonnet. In `loop`
prosegui con la sola review `opus`:
crea e rimuovi solo il worktree della review `opus`, lancia solo quell'agente, senza la riga sul
verify DeepSeek (il verify gira su Sonnet), e usa solo il suo report, senza attendere GPT. Ripeti il controllo all'inizio della review di ogni issue: il proxy
può partire o fermarsi durante il ciclo.

## Ciclo per issue

Lavora le issue in serie, nell'ordine ricevuto, una alla volta. Inizia la issue seguente solo
quando il ciclo della issue corrente è finito o interrotto. Non lanciare in parallelo step di issue
diverse.

Ogni issue ha il suo worktree, il suo branch e la sua PR, e parte da `<source-branch>`. Nei passi
sotto, `<issue-id>` è la issue corrente. Se la issue è bloccata da un'altra issue della lista, il
suo codice non è nel branch finché la sua PR non è mergiata: applica la regola dello step 2 sulle
dipendenze.

All'inizio di ogni issue aggiungi al registro l'intestazione `## <issue-id>`. Alla fine del ciclo,
anche dopo un'interruzione, aggiungi la riga `[esito]`.

Alla fine del ciclo, anche dopo un'interruzione, applica la procedura di uscita di
«Gestione della sessione e del worktree» usando `ExitWorktree(action: "keep")` quando
l'ingresso è attivo. Prima della issue seguente verifica il ritorno al contesto di
partenza e la disponibilità del repository corretto; non usare `cd` o il solo
output di `pwd` come prova dell'uscita di sessione.

### Step 1 — worktree

Leggi e segui `${CLAUDE_PLUGIN_ROOT}/commands/workflow/1_create-worktree.md` con
`<source-branch> <issue-id>`. Se il prefisso è ambiguo, usa `improvments` e annotalo come
`[decisione]`.
Mostra la tabella finale senza il blocco «Prossimo passo».

Dopo la creazione verifica che il nuovo worktree sia registrato da Git; poi, dopo le
verifiche richieste dallo step 2, entra con `EnterWorktree(path: "<wt-path>")` come
indicato nella sezione di gestione della sessione. Non entrare durante la creazione
con un semplice `cd`.

### Step 2 — implementazione e PR

Leggi e segui `${CLAUDE_PLUGIN_ROOT}/commands/workflow/2_work-issue.md` con `<issue-id>`.
Con le regole senza presidio:

- mostra il piano e prosegui senza attendere l'ok;
- se la issue è bloccata da issue non completate, implementa solo la parte che non dipende dal
  blocco e annota il resto come `[questione]`;
- se le specifiche sono contrastanti, scegli l'interpretazione più conservativa e annotala come
  `[decisione]`;
- se i test falliscono e non riesci a correggerli dentro lo scope, apri comunque la PR, dichiaralo
  nella descrizione e annotalo come `[questione]`;
- se un subagente riporta una scelta aperta, interrompi la issue quando la scelta rientra in un
  caso grave; altrimenti scegli l'opzione più prudente dentro lo scope, annotala come
  `[decisione]` e fai completare il lavoro. Annota come `[decisione]` anche le deviazioni dal piano
  che l'utente può voler cambiare.

Della sezione «Non fare il merge» resta il divieto di merge, non lo stop standalone: si prosegue da qui
con gli step 2b e 2c, poi con la review eseguita da reviewer in contesti separati.
**Non eseguire l'uscita standalone di `2_work-issue`** alla fine di questo step.
Mostra la tabella finale senza il blocco «Prossimo passo».

### Step 2b — semplificazione

Leggi e segui `${CLAUDE_PLUGIN_ROOT}/commands/workflow/2_work-simplify.md` con
`<issue-id>`. Se i test sono rossi già prima di iniziare, salta lo step e annotalo come
`[questione]`: non è un'interruzione. Non uscire dal worktree al termine dello
step, anche se il file dello step prevede un'uscita standalone.

### Step 2c — verifica

Leggi e segui `${CLAUDE_PLUGIN_ROOT}/commands/workflow/2_work-verify.md` con `<issue-id>`.
Non salvare la ricetta: lasciala nel report e annotala come `[decisione]`. Con `BLOCKED` annota il
verdetto come `[questione]` e prosegui: l'app non è stata provata. Con `SKIP` il verdetto va solo
nella riga `[esito]`. Con `FAIL` interrompi il ciclo della issue (caso grave 5).
Non eseguire l'uscita standalone di `2_work-verify`: la sessione esce dal worktree
prima dello step 3/4, come in «Gestione della sessione e del worktree».

### Step 3 o 4 — review

Non fare tu la review: hai scritto il codice, e il reviewer deve partire da un contesto pulito.

Prima della review sospendi l'auto-merge che la PR avesse già, per esempio da un ciclo precedente:
con lo status verde della review GitHub farebbe il merge prima dei controlli dello step 6, che lo
riattiva se passano.

```bash
bun "${CLAUDE_PLUGIN_ROOT}/commands/script/review-gate.mjs" hold --branch "<branch>"
```

Se nel JSON `disabled` è `true`, annotalo come `[decisione]`. Se esce con errore, annota `error`
come `[questione]`: un auto-merge rimasto attivo può fare il merge senza i controlli dello step 6.

- `review`: lancia il reviewer come dicono le sezioni «Validazione degli argomenti» e «Lancio del
  reviewer» di `${CLAUDE_PLUGIN_ROOT}/commands/workflow/3_independent-review.md`, con gli
  argomenti `<issue-id> model=fable-xhigh verify=gpt-sol-high`: `trinity:reviewer` su Fable,
  verify su GPT. Il subagente crea il worktree di review e lo lascia: lo rimuovi tu allo step 5.
  Sui finding del report applica le sezioni «Triage dei finding» e «Fix minimi e chirurgici» di
  `${CLAUDE_PLUGIN_ROOT}/commands/workflow/4_review-fix-loop.md`. Un solo round:
  dopo i fix non lanciare una nuova review. Per i fix rientra nel worktree di
  implementazione con `EnterWorktree(path: "<wt-path>")` ed esci con
  `ExitWorktree(action: "keep")` dopo il push, prima dello step 5.
  Dopo il triage e gli eventuali fix pubblica lo status `trinity/review` sullo SHA di HEAD del
  worktree di implementazione (`git -C "<wt-path>" rev-parse HEAD`), cioè quello recensito o
  quello dell'ultimo push dei fix: non rileggerlo da `origin/<branch>`, che un push di altri può
  spostare su codice mai recensito. Usa lo script della sezione «Status `trinity/review`» di
  `3_independent-review.md` (leggi solo quella sezione): `--blocking` uguale ai `BLOCKER` e `HIGH`
  rimasti aperti, più `--incomplete` se la review non è avvenuta. Se lo status non viene
  pubblicato, annotalo come `[fallito]` con il motivo e il comando.
- `loop`: leggi e segui `${CLAUDE_PLUGIN_ROOT}/commands/workflow/4_review-fix-loop.md` con
  `<issue-id>`. Un finding che non si risolve con un fix minimo va annotato come
  `[questione]`, non in una domanda. Entrate e uscite dal worktree di implementazione
  le gestisce `4_review-fix-loop.md`: alla fine la sessione è fuori.

Se un reviewer restituisce il verdetto `BLOCCATO: INFORMAZIONI INSUFFICIENTI`, quella review non
è avvenuta: non applicare fix sul suo report e annota come `[questione]` cosa manca.
Lo stesso vale se un agente atteso non consegna il report: la review resta incompleta.

### Step 5 — pulizia dei worktree di review

Non fare il merge e non rimuovere qui il worktree di implementazione: `5_remove-worktree` rifiuta un
branch non mergiato, e il merge lo fa l'utente o l'auto-merge dello step 6, dopo il quale lo rimuove
lo step 7.

Controlla con `git worktree list --porcelain` i path esatti dei worktree detached creati per
questa review. Non rimuovere residui preesistenti o di provenienza incerta: segnalali.
Per ciascun worktree residuo di questa esecuzione, leggi e segui
`${CLAUDE_PLUGIN_ROOT}/commands/workflow/5_remove-worktree.md` con `$worktree_name` = quel nome.
Cancella `<review-path>/.review-tmp/` solo se creata da questa review. Scrivi `rm -rf` con
il path assoluto per intero, senza variabili, cicli o `$(…)`: un hook di sicurezza come Blast
Radius riconosce `.claude/worktrees/review+…/.review-tmp` solo nel testo del comando, e un path
con `$` va in coda per una conferma che in modo `auto` non arriva. Se restano file
di provenienza incerta, ignorati, non tracciati o modificati, non
rimuovere nulla e annotalo come `[fallito]`; mai `--force`.

Non chiamare `ExitWorktree` per cancellare un worktree di review: non è stato
attivato dalla sessione principale. Usa la rimozione Git prevista dallo step 5,
passando il path esatto, con la sessione fuori dal worktree di implementazione.
Terminata la pulizia dei review worktree, prosegui con gli step 6 e 7, poi completa il
commento Linear e il registro. Il worktree di implementazione lo rimuove solo lo step 7.

### Step 6 — auto-merge

```bash
bun "${CLAUDE_PLUGIN_ROOT}/commands/script/review-gate.mjs" automerge --branch "<branch>" --registry "<path del registro>" --issue <issue-id> --wait 540
```

Lo script attiva l'auto-merge solo se repository, regole del branch di default, PR, status
`trinity/review` sulla sua HEAD e registro della issue (nessuna riga `[questione]` o
`[interruzione]`) lo consentono. Se GitHub non fa subito il merge, perché un altro check richiesto
come la CI è ancora in corso, lo script lo aspetta per 9 minuti. Lancialo con il `timeout` della
chiamata Bash a `600000`; se nel JSON `pending` è `true`, rilancia lo stesso comando, al massimo 3
lanci in tutto (circa mezz'ora).

Nella riga `[esito]` scrivi, nell'ordine: `auto-merge eseguito` se `merged` è `true`;
`auto-merge bloccato: <reason>` se `blocked` è `true` (check richiesto fallito, conflitti, PR
chiusa o auto-merge disattivato), annotando anche `reason` come `[questione]`: la PR non arriverà
al merge da sola; `auto-merge attivo` se `enabled` è `true`; altrimenti
`auto-merge non attivato: <reason>`. Se esce con errore, scrivi `auto-merge non verificato` e
annota `error` come `[questione]`.

### Step 7 — rimozione del worktree di implementazione

Solo se lo step 6 ha restituito `merged: true`. Altrimenti salta lo step: il worktree resta, e il
report propone `5_remove-worktree` da lanciare dopo il merge.

Con la sessione fuori dal worktree di implementazione, leggi e segui
`${CLAUDE_PLUGIN_ROOT}/commands/workflow/5_remove-worktree.md` con `$worktree_name` =
`<prefix>+<base-name>`, comprese le sezioni «Chiusura del lavoro nel progetto» e «Metriche».
Mostra la tabella finale senza la riga `workflow-metrics`: il command in corso è questo.

Il lancio di questo command autorizza, senza altre domande, la rimozione del worktree, il
`git branch -d` del branch mergiato e il commit con push del record delle metriche. Non autorizza
la cancellazione del branch remoto, che lo step riserva al lancio manuale: se il remoto esiste
ancora, lascialo e annotalo come `[decisione]`. Dove lo step si fermerebbe a chiedere conferma
(modifiche non committate, commit non mergiati, file ignorati non rigenerabili), non rimuovere
nulla e annota
`[fallito] step 7: rimozione del worktree (<motivo>) — completa con /trinity:workflow:5_remove-worktree <prefix>+<base-name>`.

Dopo la rimozione, per ogni anomalia della tabella finale dello step annota `[fallito]` con
l'azione che la completa, non con `5_remove-worktree`: il worktree non c'è più. Per esempio branch
locale mantenuto (`git branch -d <branch>` dopo l'allineamento del default branch), default branch
non allineato (con il checkout principale sul default branch,
`git -C "<repo-root>" merge --ff-only --no-overwrite-ignore <default>` dopo aver risolto l'errore
mostrato; con il checkout su un altro branch,
`git -C "<repo-root>" fetch origin <default senza origin/>:<default senza origin/>`, che non cambia
branch), record delle metriche non committato o non pushato, chiusura del lavoro da fare.

### Commento su Linear

A fine ciclo, anche dopo un'interruzione, pubblica sulla issue un commento breve, nella lingua delle
issue del progetto Linear, con
`linear.py`, costruito dalle righe del registro sotto `## <issue-id>`: link della PR (se esiste),
esito di semplificazione, verifica e review, decisioni prese in autonomia, questioni aperte e, se
il ciclo è interrotto, lo step raggiunto e il motivo. Chiudi con `PR mergiata.` oppure
`PR merged.` se la riga `[esito]` dice `auto-merge eseguito`, con
`Auto-merge attivo: GitHub fa il merge quando i check richiesti sono verdi.` oppure
`Auto-merge enabled: GitHub merges once the required checks pass.` se dice `auto-merge attivo`,
altrimenti con `Non mergiato: il merge resta all'utente.` oppure
`Not merged: merge is left to the user.` Se la pubblicazione fallisce, annotala come `[fallito]` con
il comando che la ripete.

Regole Linear valide per tutto il ciclo:

- non spostare la issue in Done: senza merge il lavoro non è finito, e dopo il merge lo stato lo
  aggiorna l'automazione GitHub → Linear;
- non modificare titolo, parent, label o project della issue.

## Report finale

Stampalo dopo l'ultima issue. Costruiscilo rileggendo il registro, non dalla memoria della
conversazione. Il report lo legge una persona, che deve capire in pochi secondi cosa fare: mostra
solo esiti e azioni, il resto resta nel registro. In quest'ordine:

1. **Una riga per issue**, con simbolo, issue, esito e PR:
   - `✓ ICH-325 pronta per il merge — PR #12 (2 fix dalla review)`
   - `⚠ ICH-326 da guardare prima del merge — PR #13 — <la questione in una frase>`
   - `✗ ICH-327 interrotta allo step 2c — <motivo in una frase>`

   `✗` ha precedenza se il ciclo è interrotto; altrimenti usa `⚠` se ci sono `[questione]`
   e `✓` se non ce ne sono. Al posto di «pronta per il merge» scrivi «mergiata» con
   `auto-merge eseguito` nella riga `[esito]` e «auto-merge attivo» con `auto-merge attivo`. Le
   issue escluse dallo scope vanno in una sola riga:
   `Escluse: <issue-id> (<motivo>)`.
2. **Cosa fai ora**: le azioni numerate, nell'ordine in cui farle:
   - per ogni issue `⚠`, prima le sue righe `[questione]`, come decisione o azione, con
     `file:riga` quando disponibili;
   - solo a review completata e senza `BLOCKER` o `HIGH` aperti (riga `[esito]`), per le PR `✓`
     o `⚠` non mergiate (per queste ultime, dopo aver risolto le questioni), con o senza
     auto-merge, `/trinity:workflow:5_remove-worktree <prefix>+<base-name>`, da lanciare dopo il
     merge: per le PR mergiate se ne occupa lo step 7, che se non riesce lascia una riga
     `[fallito]`. Non proporre comandi di merge;
   - per ogni issue `✗`, il comando della riga `[interruzione]`;
   - per ogni riga `[fallito]`, il comando che completa l'operazione.
3. **Da sapere**: solo le righe `[decisione]` che l'utente può voler cambiare (per esempio
   un'interpretazione della specifica o la review su un solo modello). Una riga ciascuna. Ometti
   la sezione se è vuota.
4. In fondo, una riga con il path del registro: `Dettagli: <path>`.

Non scrivere branch, numero di round, worktree rimossi, esito della semplificazione o commenti
Linear pubblicati: sono nel registro e nel commento sulla issue.
