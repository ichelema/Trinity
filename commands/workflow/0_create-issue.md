---
description: Crea una issue Linear ben formata a partire da una descrizione libera del lavoro
argument-hint: <descrizione del lavoro da fare>
disable-model-invocation: false
---

Crea una nuova issue Linear a partire da questa descrizione:

$ARGUMENTS

## Validazione dell'argomento

Se la descrizione è vuota, fermati e mostra:

`/trinity:workflow:0_create-issue <descrizione del lavoro da fare>`

Non dedurre la issue dal branch corrente, dalla cronologia Git o dal contenuto del working tree.

## Perimetro

Questo step **crea soltanto la issue**. Non creare branch, worktree, commit o PR: quello è compito
di `/1_create-worktree` e `/2_work-issue`.

Fino alla conferma esplicita dell'utente lavora in sola lettura su Linear: nessuna mutation, nessun
commento.

## Raccolta dei dati

Determina, a partire dalla descrizione:

- titolo operativo;
- descrizione del problema;
- criteri di accettazione;
- estimate;
- team;
- progetto;
- stato;
- priorità;
- label;
- vincoli tecnici (se presenti);
- test richiesti (se presenti);
- dipendenze da altre issue (se presenti);
- eventuale parent issue.

Recupera i valori validi dal workspace via
`${CLAUDE_PLUGIN_ROOT}/skills/linear/scripts/linear.py query`, mai a memoria:

| Campo          | Query GraphQL                         |
| -------------- | ------------------------------------- |
| Progetti       | `projects`                            |
| Stati          | `workflowStates`                      |
| Label          | `issueLabels`                         |
| Team           | `teams`                               |
| Assegnatari    | `users`                               |
| Scala estimate | `teams` (campo `issueEstimationType`) |

Stati e label sono configurabili per workspace e per team: gli elenchi di un progetto non valgono
per un altro, e proporre un valore inesistente fa fallire la creazione o la fa passare con un campo
vuoto.

Se i team sono più di uno, chiedi quale usare prima di leggere stati, label e scala estimate:
dipendono dal team.

La priorità è un'enum fissa di Linear: `0` nessuna, `1` urgente, `2` alta, `3` media, `4` bassa.

Chiedi solo i campi mancanti. Se la descrizione contiene già un valore valido, non richiederlo di
nuovo.

## Issue type

Lo step 1 ricava il prefisso del branch dal tipo della issue (`bug` o `improvments`) e si ferma se
il tipo è assente o ambiguo. Imposta quindi un issue type esplicito, o in mancanza una label che lo
renda inequivocabile, così il passo successivo non si blocca.

## Titolo operativo

Il titolo descrive l'azione da compiere, non il sintomo. Chi lo legge nella board deve capire cosa
fare senza aprire la issue.

- Male: "Login bug"
- Bene: "Fix redirect after magic link login"

## Corpo della issue

`Problem` e `Acceptance criteria` sono obbligatori; le altre sezioni si includono solo quando hanno
contenuto utile — una sezione vuota o riempita per obbligo è rumore.

    ## Problem

    <what is broken or missing, with enough context that the reader
    understands the why without having to ask>

    ## Acceptance criteria

    - [ ] <testable condition — the reader should be able to answer yes/no>
    - [ ] <testable condition>

    ## Technical constraints

    <architectural limitations, system dependencies, compatibility requirements>

    ## Required tests

    - [ ] <specific test to write or verify>

Gli acceptance criteria diventano la checklist verificata da `/2_work-issue` e la base della review
di `/3_independent-review`: una condizione non verificabile con un sì/no lì a valle non è
controllabile da nessuno.

## Estimate

La scala è configurata per team in Linear — non è fissa come la priorità. Leggila con una query su
`teams`, campi `issueEstimationType`, `issueEstimationExtended` e `issueEstimationAllowZero`.
L'API dà il tipo della scala, non l'elenco dei valori:

- `notUsed`: il team non usa le stime. Salta il campo.
- `tShirt`: le taglie valgono XS 1, S 2, M 3, L 5, XL 8; con `issueEstimationExtended` anche
  XXL 13 e XXXL 21. Mostra la taglia all'utente e passa il numero.
- `exponential`, `fibonacci`, `linear`: chiedi all'utente i valori della scala.

Con `issueEstimationAllowZero` vale anche 0.

Passa il valore numerico a `issueCreate` nel campo `estimate`.

## Dipendenze

Una dipendenza è una relazione tra due issue, e si crea dopo la issue. Per ogni issue bloccante usa
la mutation `issueRelationCreate`: `type` è `blocks`, `issueId` è la issue bloccante,
`relatedIssueId` è la issue nuova. I due campi accettano l'identificativo (es. `ICH-42`).

Non inventare identificativi: verifica che le issue bloccanti esistano con
`${CLAUDE_PLUGIN_ROOT}/skills/linear/scripts/linear.py query` (query `issue(id:)` o
`issues(filter:)`) prima di creare la relazione. Un identificativo sbagliato ma esistente crea in
silenzio un collegamento sbagliato.

## Presentare le opzioni

Quando serve una scelta, mostra i valori **letti da Linear in quel momento**, raggruppati per campo:

    Project:
    - <valori dalla query projects>
    - Nessuno

    Status:
    - <valori dalla query workflowStates>

    Labels:
    - <valori dalla query issueLabels>

    Estimate:
    - <valori dalla scala del team>

Questo è un formato di presentazione, non un elenco di valori: i nomi vanno sempre dalla risposta
delle query.

## Lingua

Titolo, descrizione ed eventuali commenti seguono la **lingua delle issue** del progetto Linear
scelto, data dalla label di progetto `lang:<xx>`: italiano per default, inglese con `lang:en` (vedi
la sezione "Lingua" della skill `linear`). La label `git:<xx>` decide solo commit e PR, non la
issue. Seleziona `labels { nodes { name } }` nella query `projects`.

Domande, riepiloghi e output a schermo restano **in italiano**. Fa eccezione la descrizione mostrata
in conferma, che va esibita nella sua forma definitiva nella lingua delle issue.

## Requisiti in conflitto

Prima della conferma metti ogni criterio di accettazione contro gli altri, contro i requisiti del
progetto che la issue tocca (la specifica del progetto, `CLAUDE.md`, le decisioni già prese) e
contro le protezioni degli strumenti che il lavoro usa (un blocco sulle cancellazioni grandi, un
lock, un limite, un controllo di integrità). Cerca un caso concreto in cui due regole chiedono cose
opposte: per esempio «propaga le cancellazioni» e un blocco che ferma la cancellazione di un file
di primo livello. Leggi i documenti che servono a questo controllo: è lettura, non lavoro sul
codice.

Per ogni conflitto chiedi all'utente quale regola vince, con il tool AskUserQuestion: ogni opzione
mostra il suo caso peggiore, cioè l'input o la sequenza di eventi in cui fa più danni. Scrivi la
risposta come criterio di accettazione, con il caso che la mette alla prova: così il piano di
`/2_work-issue` e la review la trovano nella issue. Senza conflitti non aggiungere niente.

## Conferma

Prima di creare la issue mostra:

- Title
- Estimate
- Team
- Project
- Status
- Priority
- Labels
- Parent
- Blocked by
- Lingua delle issue (italiano / inglese, dalla label `lang:` del progetto)
- Description (corpo completo, nella lingua delle issue)

Chiedi conferma esplicita. Solo dopo la conferma crea la issue con la mutation `issueCreate` via
`${CLAUDE_PLUGIN_ROOT}/skills/linear/scripts/linear.py mutation` (per aggiornare un'issue esistente
usa invece `issueUpdate` con l'`id`).

## Verifica finale

Rileggi la issue creata con `${CLAUDE_PLUGIN_ROOT}/skills/linear/scripts/linear.py query`
(`issue(id:)`) e verifica che i campi salvati corrispondano a quelli confermati. Un valore rifiutato
da Linear non produce sempre un errore: può semplicemente restare vuoto. Per le dipendenze seleziona
`inverseRelations`: ogni issue bloccante compare lì, nel campo `issue` di una relazione con `type`
`blocks`.

Alla fine stampa esclusivamente questa tabella, sostituendo i segnaposto con i valori effettivi,
seguita dal prossimo passo:

```
┌────────────────────────┬──────────────────────────────────────────────────────────┐
│         Campo          │                          Valore                          │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Issue ID               │ [<issue-id>](<url>)                                      │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Title                  │ <titolo>                                                 │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Type                   │ <bug / improvement / …>                                  │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Estimate               │ <valore> / non attivo                                    │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Team / Project         │ <team> / <progetto o "nessuno">                          │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Status                 │ <stato>                                                  │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Priority               │ <priorità>                                               │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Labels                 │ <label o "nessuna">                                      │
├────────────────────────┼──────────────────────────────────────────────────────────┤
│ Blocked by             │ <issue bloccanti o "nessuna">                            │
└────────────────────────┴──────────────────────────────────────────────────────────┘
```

Nell'output scrivila come tabella markdown a due colonne (`| Campo | Valore |`), non con i caratteri
di disegno del riquadro: fuori da un blocco di codice il renderer unisce le righe `│` in un
paragrafo e le manda a capo. Il riquadro sopra indica solo campi e ordine.

Dopo la tabella scrivi il prossimo passo in un blocco di codice `text` a sé, con gli argomenti
effettivi: solo un blocco di codice ha il pulsante per copiare il comando, una cella della tabella
no.

Prossimo passo:

```text
/trinity:workflow:1_create-worktree <default-branch> <issue-id...>
```
