---
description:
  Formato della riga workflow-metrics che i command del workflow scrivono alla fine del report. Non
  è un command da lanciare
user-invocable: false
disable-model-invocation: true
---

# Riga `workflow-metrics`

Alcuni dati li conosce solo la sessione: la stima dell'effort, i conteggi dei finding e la fine
del command. Il command li scrive nel report in una riga fissa. Lo script
`scripts/workflow-metrics/workflow_metrics.py` la ritrova nel transcript e la copia nel record
della PR, senza interpretare la prosa. Il primo messaggio dell'utente dopo la riga chiude il
command: quello che chiede dopo non conta nel command.

## Regole

- La riga comincia con `workflow-metrics: ` (con lo spazio), seguito da un oggetto JSON su una
  sola riga: doppi apici, nessuna virgola finale, nessun a capo.
- Il campo `command` è il nome del command che scrive la riga, senza prefisso
  (`3_independent-review`). Lo script scarta una riga il cui `command` non è il command in corso.
- Un valore che non conosci è `null`. Non stimarlo e non omettere il campo.
- La riga chiude il report, in un blocco di codice `text`: dopo può venire solo la domanda finale,
  se il command ne prevede una. Con più righe (una per round), vanno tutte nello stesso blocco, una
  per riga.
- Scrivila sia nella sessione dell'utente sia in una sessione headless. Non scriverla nei commenti
  su Linear o sulla PR.

## `1_create-worktree`

| Campo | Valore |
| --- | --- |
| `effort` | `Low`, `Medium` o `High`: il valore della riga «Effort» della tabella |

```text
workflow-metrics: {"command":"1_create-worktree","effort":"Medium"}
```

## Riga di chiusura

`2_work-issue`, `2_work-simplify`, `2_work-verify` e `5_remove-worktree` non hanno dati da
riportare: la riga ha solo il campo `command` e segna la fine del command.

```text
workflow-metrics: {"command":"2_work-simplify"}
```

## Reviewer

`3_independent-review` e `4_review-fix-loop` descrivono ogni reviewer con lo stesso oggetto:

| Campo | Valore |
| --- | --- |
| `type` | il `subagent_type` lanciato: `trinity:reviewer` o `litellm-bridge:reviewer` |
| `model` | il `model` passato al tool Agent; per `litellm-bridge:reviewer` l'alias della riga `[litellm-model: …]` del prompt o, senza, il `litellm-model` di `agents/reviewer.md`; negli altri casi il modello della definizione dell'agente |
| `effort` | per `trinity:reviewer` l'`effort` passato al tool Agent; per `litellm-bridge:reviewer` `null`, perché l'effort è nel nome dell'alias |
| `verify` | il modello su cui ha girato il verify, scritto come il `label` del JSON dello script (es. `deepseek-flash-high`, `sonnet-high`): se un ripiego l'ha spostato, o il report dice che l'ha fatto il reviewer stesso, quello effettivo; `null` per il reviewer del round di verifica di `4_review-fix-loop`, che non ha verify |
| `verdict` | il verdetto del report: `APPROVABILE`, `APPROVABILE CON RISERVE`, `NON APPROVABILE` o `BLOCCATO: INFORMAZIONI INSUFFICIENTI` |
| `findings` | i finding del report per severità, con tutte e quattro le chiavi: `{"BLOCKER":0,"HIGH":0,"MEDIUM":1,"LOW":2}` |
| `confirmed`, `plausible` | i finding con esito `CONFIRMED` e `PLAUSIBLE` |
| `by_severity` | gli stessi finding divisi per severità ed esito, con tutte e quattro le severità: `{"BLOCKER":{"confirmed":0,"plausible":0},"HIGH":{"confirmed":0,"plausible":0},"MEDIUM":{"confirmed":1,"plausible":0},"LOW":{"confirmed":1,"plausible":1}}` |
| `unrealistic` | i candidati fuori dall'uso normale (`UNREALISTIC`) |
| `refuted` | i candidati confutati (`REFUTED`) |
| `requirements` | i requisiti soddisfatti sul totale: `{"met":5,"total":6}` |
| `triage` | che fine ha fatto ogni finding, per severità, con tutte e quattro le severità e i quattro esiti: `{"BLOCKER":{"fixed":0,"deferred":0,"discarded":0,"open":0},"HIGH":{"fixed":0,"deferred":0,"discarded":0,"open":0},"MEDIUM":{"fixed":1,"deferred":0,"discarded":0,"open":0},"LOW":{"fixed":1,"deferred":0,"discarded":0,"open":1}}`; `null` finché i finding non sono stati trattati |

I conteggi sono quelli del report del reviewer, prima del triage. Se il report manca, `verdict`, i
conteggi, `by_severity` e `triage` sono `null`. `effort` e `verify` mancano nei record fino al
2026-12-13.

`by_severity` dice quanti finding di ogni severità sono `CONFIRMED` e quanti `PLAUSIBLE`: leggi
severità ed esito di ogni finding dal report. Controlla i totali prima di scrivere la riga: per
ogni severità la somma dei due esiti è il valore di `findings`; la somma dei `confirmed` di tutte
le severità è `confirmed`, quella dei `plausible` è `plausible`.

`triage` dice che fine ha fatto ogni finding del reviewer, e si scrive quando il command ha finito
di trattarli. Ogni finding ha un solo esito:

- `fixed`: corretto con un commit pubblicato;
- `deferred`: diventato una issue Linear;
- `discarded`: scartato perché non reale: falso positivo, preferenza stilistica o fuori dall'uso
  normale;
- `open`: lasciato aperto: non scelto dall'utente, senza fix minimo, riportato solo nel commento
  sulla PR o ancora da risolvere.

Conta ogni finding sotto la severità che gli ha dato il reviewer, anche se il triage l'ha
corretta: per ogni severità la somma dei quattro esiti è il valore di `findings`. Un finding
trovato da due reviewer conta per tutti e due.

## `3_independent-review`

| Campo | Valore |
| --- | --- |
| `mode` | il `mode` del JSON di `commands/script/review-models.mjs`, `<reviewer>/<verify>` (es. `fable-xhigh/gpt-6-2-sol-high`), con `+fix` alla fine in una review mirata (`since=`); nei record fino al 2026-12-13 `hard` o `soft` |
| `reviewers` | una lista con il reviewer |

Il command scrive la riga due volte. La prima chiude il report, prima della domanda sui fix, con
`"triage":null`. La seconda chiude i fix, o il rifiuto dell'utente, ed è la stessa riga con
`triage` compilato: nel record resta l'ultima. In una sessione headless c'è solo la prima.

```text
workflow-metrics: {"command":"3_independent-review","mode":"fable-high/deepseek-flash-high","reviewers":[{"type":"trinity:reviewer","model":"fable","effort":"high","verify":"deepseek-flash-high","verdict":"APPROVABILE CON RISERVE","findings":{"BLOCKER":0,"HIGH":0,"MEDIUM":1,"LOW":2},"confirmed":2,"plausible":1,"by_severity":{"BLOCKER":{"confirmed":0,"plausible":0},"HIGH":{"confirmed":0,"plausible":0},"MEDIUM":{"confirmed":1,"plausible":0},"LOW":{"confirmed":1,"plausible":1}},"unrealistic":1,"refuted":4,"requirements":{"met":5,"total":6},"triage":{"BLOCKER":{"fixed":0,"deferred":0,"discarded":0,"open":0},"HIGH":{"fixed":0,"deferred":0,"discarded":0,"open":0},"MEDIUM":{"fixed":1,"deferred":0,"discarded":0,"open":0},"LOW":{"fixed":1,"deferred":0,"discarded":0,"open":1}}}]}
```

## `4_review-fix-loop`

Una riga per round, in ordine:

| Campo | Valore |
| --- | --- |
| `round` | il numero del round, da 1 a `rounds` del JSON dello script (default 3) |
| `reviewers` | i reviewer del round: `opus` e `gpt`, oppure il solo reviewer del round di verifica |
| `fixed` | i finding corretti in questo round, compresi i `LOW` residui corretti senza nuova review |
| `deferred` | i finding di questo round diventati una issue Linear |
| `discarded` | i finding scartati nel triage di questo round: falsi positivi, preferenze stilistiche e finding fuori dall'uso normale |

`fixed`, `deferred` e `discarded` contano i finding dopo il triage: un finding trovato da tutti e
due i reviewer conta una volta. Il `triage` di ogni reviewer conta invece i suoi finding: quello
trovato da tutti e due compare in entrambi, con lo stesso esito. Un `LOW` `PLAUSIBLE` riportato
solo nel commento sulla PR e un `BLOCKER` o `HIGH` rimasto aperto sono `open`.

```text
workflow-metrics: {"command":"4_review-fix-loop","round":1,"reviewers":[{"type":"trinity:reviewer","model":"fable","effort":"xhigh","verify":"deepseek-flash-high","verdict":"NON APPROVABILE","findings":{"BLOCKER":0,"HIGH":1,"MEDIUM":1,"LOW":0},"confirmed":2,"plausible":0,"by_severity":{"BLOCKER":{"confirmed":0,"plausible":0},"HIGH":{"confirmed":1,"plausible":0},"MEDIUM":{"confirmed":1,"plausible":0},"LOW":{"confirmed":0,"plausible":0}},"unrealistic":0,"refuted":3,"requirements":{"met":4,"total":5},"triage":{"BLOCKER":{"fixed":0,"deferred":0,"discarded":0,"open":0},"HIGH":{"fixed":1,"deferred":0,"discarded":0,"open":0},"MEDIUM":{"fixed":1,"deferred":0,"discarded":0,"open":0},"LOW":{"fixed":0,"deferred":0,"discarded":0,"open":0}}},{"type":"litellm-bridge:reviewer","model":"claude-gpt-6-2-sol-high","effort":null,"verify":"sonnet-high","verdict":"APPROVABILE CON RISERVE","findings":{"BLOCKER":0,"HIGH":0,"MEDIUM":1,"LOW":1},"confirmed":1,"plausible":1,"by_severity":{"BLOCKER":{"confirmed":0,"plausible":0},"HIGH":{"confirmed":0,"plausible":0},"MEDIUM":{"confirmed":1,"plausible":0},"LOW":{"confirmed":0,"plausible":1}},"unrealistic":2,"refuted":2,"requirements":{"met":5,"total":5},"triage":{"BLOCKER":{"fixed":0,"deferred":0,"discarded":0,"open":0},"HIGH":{"fixed":0,"deferred":0,"discarded":0,"open":0},"MEDIUM":{"fixed":1,"deferred":0,"discarded":0,"open":0},"LOW":{"fixed":0,"deferred":0,"discarded":1,"open":0}}}],"fixed":2,"deferred":0,"discarded":1}
```
