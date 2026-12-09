# Handoff — osservabilità del workflow

Aggiornato il 2026-12-09. Questo file dice solo cosa fare nella prossima sessione. Il progetto, i
fatti controllati e le fasi sono in [piano.md](piano.md).

## Stato

- Fase 1 (ICH-615): fatta, PR #105 mergiata il 2026-11-30, issue in Done. Lo script è
  `scripts/workflow-metrics/workflow_metrics.py`, con 10 test e il task `mise run
  workflow-metrics <cartella-progetto> [--pr N]`. Sulla VPS scrive 49 record per notcursesruby.
- La review di ICH-615 (`3_independent-review` soft) è la prima review vera con i file cambiati in
  `8541f7c`, `c4d1209` e `a8727f7`: ha prodotto il report nel formato atteso, con 6 finding tutti
  corretti. La regola «sottoinsieme» (commit `2393984`) è arrivata dopo la review e nessun
  reviewer l'ha letta.
- Fase 2 (ICH-616): PR #106 mergiata il 2026-11-30 (`4a1ac29`). Formato in
  `commands/workflow/metrics-line.md`, 11 test verdi. La review (`3_independent-review` soft) ha
  dato 2 finding, tutti corretti. Issue chiusa a mano in Done il 2026-11-30, su richiesta
  dell'utente. Il criterio «review vera» è verificato il 2026-11-30: il record della PR #107 ha in
  `review.rounds` la riga della sua `3_independent-review`, e `effort_estimate` è `Medium`.
- Limite noto della fase 2: nelle catene `auto` (`2_work-issue … auto`, `issue-cycle`) la review gira
  nel tratto di `2_work-issue` o fuori da un command del workflow, e lo script scarta o non trova la
  riga. Con `issue-cycle` in modo `review` nessuna riga viene scritta.
- Fase 3 (ICH-617): PR #107 mergiata il 2026-11-30 (`4061280`). `workflow_metrics.py --output`
  aggiunge o sostituisce il record della PR; `5_remove-worktree` ha la sezione «Metriche», con
  commit e push di `memory/metriche.jsonl`. 14 test verdi. La review (`3_independent-review` soft)
  ha dato 6 finding, tutti corretti.
- Primo salvataggio vero: il record della PR #107 in `memory/metriche.jsonl` di Trinity, commit
  `448f5d2`. La sessione aveva caricato `5_remove-worktree` prima del fast-forward, cioè il testo
  senza «Metriche»: la sezione è stata eseguita a mano leggendola da `master`, con lo stesso esito.
- Fase 4 (ICH-618): PR #108 mergiata il 2026-11-30 (`9a251e2`). Il report è
  `scripts/workflow-metrics/workflow_report.py` (`mise run workflow-report <cartella-progetto>…`),
  19 test verdi. Sui 49 record di notcursesruby, generati in un file temporaneo, le settimane
  W44…W48 danno 1, 3, 18, 10, 16 e il confronto su `a8727f7` dà 30 PR prima, 1 dopo, 18 senza
  versione. Per scelta dell'utente la PR è andata al merge senza `2_work-simplify` e senza review:
  il codice nuovo è coperto solo dai test e dalla prova sui record veri.
- Record della PR #108 in `memory/metriche.jsonl` di Trinity, commit `a515148`: `review.rounds` è
  `null`, perché nessuna review è girata.
- notcursesruby non ha ancora `memory/metriche.jsonl`. Il progetto è in
  `/mnt/data/Sviluppo/Progetti/Personali/20261027_notcursesruby`.
- Il primo report vero su notcursesruby (generato il 2026-11-30 in un file temporaneo, 50 PR) dà un
  costo stimato di $1185: `2_work-issue` 40%, `3_independent-review` 22%, `4_review-fix-loop`
  20%, `5_remove-worktree` 10%. Nessun dato di review, perché le righe esistono solo dal
  2026-11-30. 26 PR su 50 sono `fix`.
- La chiusura di notcursesruby del 2026-11-30 alle 03:34 UTC (sessione `68da68bf`) non ha scritto
  il record: la sessione era partita alle 00:23, prima del merge della PR #107, e aveva il testo
  vecchio di `5_remove-worktree`. Non è un difetto, quindi non serve una issue.
- 2026-12-01: un tratto finisce anche al primo messaggio dell'utente dopo una riga
  `workflow-metrics` del suo command, e `2_work-issue`, `2_work-simplify`, `2_work-verify` e
  `5_remove-worktree` scrivono una riga di chiusura con il solo `command`. I token di un gemello
  `litellm-bridge:*` con la riga `[litellm-model: …]` vanno all'alias della riga. Regole in
  [piano.md](piano.md), «Record»; 16 test verdi in `test_workflow_metrics.py`. I record già salvati
  restano con le regole vecchie.
- 2026-12-09: la riga dei reviewer ha il campo `by_severity`, i finding divisi per severità ed
  esito (`commands/workflow/metrics-line.md`, commit `58bebde`). Lo script non è cambiato: copia
  l'oggetto del reviewer così com'è. I record già salvati dei 6 progetti hanno ricevuto il campo
  dove si poteva ricostruire senza dubbi, dai totali o dalla tabella dei finding nel transcript: 99
  reviewer su 130. Restano senza i 15 senza conteggi, 2 con totali incoerenti nella riga
  originale e 14 con due reviewer nella stessa riga o senza tabella.
- 2026-12-09: dashboard HTML, `scripts/workflow-metrics/workflow_dashboard.py` con il modello
  `workflow_dashboard.html` (`mise run workflow-dashboard <cartella-progetto>…`). Una pagina sola
  senza server, 15 test verdi. Confronta orchestratori, reviewer e review hard e soft a parità di
  effort, e mostra i finding nel tempo con le modifiche di Trinity e il prima e dopo di ognuna.
  Scelte: gli errori dell'orchestratore sono i finding del primo giro di review; il modello
  dell'orchestratore viene dai token di `2_work-issue`; il prima e dopo usa la versione di
  Trinity all'inizio della review o della PR, calcolata dalla storia Git, perché
  `workflow.trinity_commit` del record è la versione alla chiusura della PR. I ritocchi passano
  dal workflow (issue, worktree, PR).
- 2026-12-09: `workflow_metrics.py` non conta più due volte i command e i report che una
  compattazione rimette nel transcript (regola in [piano.md](piano.md), «Record»; 18 test verdi in
  `test_workflow_metrics.py`). I record delle 9 PR toccate sono stati rigenerati: hindsight-mod
  #58, #61, #63, #64; notcursesruby #60, #65, #66; ratacharm #37, #41.
- 2026-12-09: la riga dei reviewer ha il campo `triage`, l'esito finale di ogni finding per
  severità: `fixed`, `deferred`, `discarded`, `open` (`commands/workflow/metrics-line.md`).
  `3_independent-review` scrive la riga due volte: alla fine del report con `triage` `null`, e
  dopo i fix o il rifiuto dell'utente con `triage` compilato; nel record resta l'ultima, perché la
  risposta alla domanda sui fix è il risultato di un tool e non chiude il command.
  `4_review-fix-loop` lo compila per ogni reviewer di ogni round. Durante i fix di
  `3_independent-review` un finding con la prova che non è reale non si fixa e conta come
  `discarded`. La dashboard mostra la colonna «Accettati» (corretti o rimandati sui valutati) e la
  tabella «Gravità ed esito finale». Lo storico non ha il campo: in hindsight-mod i commit citano i
  numeri dei finding, e un'analisi a mano del 2026-12-09 dà per GPT-6.2 Sol high 12 HIGH corretti
  su 12 e 14 MEDIUM su 17 (7 review, 3 PR).

## Prossimo passo

1. Leggi il primo report vero e decidi le parti di «Dopo la fase 4» (sotto). Per notcursesruby,
   finché il progetto non ha `memory/metriche.jsonl`, genera prima i record con `mise run
   workflow-metrics <cartella> --output <file>` e passali con `--records <file>`.
2. Al primo `5_remove-worktree` di un lotto in un altro progetto (per esempio notcursesruby),
   controlla che il report abbia la riga `Metriche` e che `memory/metriche.jsonl` del progetto
   riceva il record: sarà la prima chiusura con il command nuovo già caricato. Se manca, apri una
   issue nuova.
3. Nelle prossime ~5 review controlla che ogni review lanciata abbia la sua riga nel record: le 3
   righe perse dal 30/11 avevano il report dentro `AskUserQuestion`, corretto da `057b00f`. Se le
   perdite continuano, valuta la riga scritta dal reviewer nel proprio report.
4. Nelle prossime review con finding controlla che la riga abbia `by_severity` e che i suoi
   totali tornino con `findings`, `confirmed` e `plausible`: la dashboard scarta un `by_severity`
   che non torna.
5. Alla prima `3_independent-review` con fix, controlla che il command scriva la seconda riga con
   `triage` e che il record della PR la contenga; lo stesso per il primo `4_review-fix-loop`. Se
   `triage` manca o non torna con `findings`, la dashboard lascia vuota la colonna «Accettati».

## Decisioni che servono all'utente

Dopo la fase 4:

- Se fare i conteggi di comportamento e l'origine dei bug con `git blame`
  ([piano.md](piano.md), «Dopo la fase 4 — da decidere»).
## Come aggiornare questo file

- Alla fine di ogni sessione che lavora su una fase, riscrivi «Stato» e «Prossimo passo».
- Quando l'utente prende una decisione, toglila da qui e scrivi il risultato in «Scelte di
  progetto» di [piano.md](piano.md).
- Committa i due file insieme, con un messaggio `docs(metrics): …`.
