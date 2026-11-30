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
- Fase 2 (ICH-616): implementata nel branch `improvments/ICH-616-opus`, PR #106 aperta, issue In
  Progress. Formato in `commands/workflow/metrics-line.md`, 11 test verdi. La PR usa `Refs`, non
  `Fixes`: il criterio «review vera» si verifica solo dopo il merge, perché il plugin gira dal
  checkout di `master`.
- Limite noto della fase 2: nel modo `auto` di `2_work-issue` la riga di `4_review-fix-loop` sta nel
  tratto di `2_work-issue` e lo script la scarta.
- Fasi 3–4: da fare, in Backlog: ICH-617 (fase 3), ICH-618 (fase 4).
- L'ultima modifica ai command del workflow è il branch della PR #106.

## Prossimo passo

1. Continua la catena della PR #106, sulla VPS in `/mnt/data/AI/Claude/Trinity`:

   ```text
   /trinity:workflow:2_work-simplify ICH-616 opus
   ```

2. Dopo il merge, alla prima review lanciata con i command nuovi, controlla che il report mostri la
   riga e che `mise run workflow-metrics <progetto> --pr <N>` riempia `review.rounds`. Poi chiudi
   ICH-616 a mano.

## Decisioni che servono all'utente

Prima della fase 3:

- Dove vive il file dei record: nel repository del progetto (per esempio `memory/metriche.jsonl`,
  che Git porta tra PC e VPS) oppure in una cartella centrale per macchina.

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
