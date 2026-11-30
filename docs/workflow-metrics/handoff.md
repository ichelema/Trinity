# Handoff — osservabilità del workflow

Aggiornato il 2026-11-30. Questo file dice solo cosa fare nella prossima sessione. Il progetto, i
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
  dell'utente, prima della verifica del criterio «review vera» (servono i command nuovi, ora su
  `master`).
- Limite noto della fase 2: nelle catene `auto` (`2_work-issue … auto`, `issue-cycle`) la review gira
  nel tratto di `2_work-issue` o fuori da un command del workflow, e lo script scarta o non trova la
  riga. Con `issue-cycle` in modo `review` nessuna riga viene scritta.
- Fasi 3–4: da fare, in Backlog: ICH-617 (fase 3), ICH-618 (fase 4).
- L'ultima modifica ai command del workflow è il merge della PR #106 (`4a1ac29`).

## Prossimo passo

1. Avvia la fase 3 (ICH-617) con il workflow (`1_create-worktree ICH-617`). Il file dei record è
   `memory/metriche.jsonl` del progetto: decisione del 2026-11-30, in «Scelte di progetto» di
   [piano.md](piano.md).
2. Alla prima review lanciata con i command nuovi (anche quella della fase 3), controlla che il
   report mostri la riga e che `mise run workflow-metrics <progetto> --pr <N>` riempia
   `review.rounds`. ICH-616 è già chiusa: se la riga manca, apri una issue nuova. Al 2026-11-30
   nessuna review è ancora girata dopo il merge della PR #106.

## Decisioni che servono all'utente

Prima della fase 4:

- Se serve la colonna del costo stimato, e con quale listino.

Dopo la fase 4:

- Se fare i conteggi di comportamento e l'origine dei bug con `git blame`
  ([piano.md](piano.md), «Dopo la fase 4 — da decidere»).

## Come aggiornare questo file

- Alla fine di ogni sessione che lavora su una fase, riscrivi «Stato» e «Prossimo passo».
- Quando l'utente prende una decisione, toglila da qui e scrivi il risultato in «Scelte di
  progetto» di [piano.md](piano.md).
- Committa i due file insieme, con un messaggio `docs(metrics): …`.
