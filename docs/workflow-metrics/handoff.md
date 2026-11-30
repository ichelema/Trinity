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
- Fasi 2–4: da fare, in Backlog: ICH-616 (fase 2), ICH-617 (fase 3), ICH-618 (fase 4). Non sono
  più bloccate.
- L'ultima modifica ai command del workflow è il commit `790d15a` (2026-11-29).

## Prossimo passo

1. Chiedi all'utente la decisione «Dove va la riga fissa» (sotto): la fase 2 ne dipende.
2. Proponi il comando della fase 2, sulla VPS in `/mnt/data/AI/Claude/Trinity`. Il modello lo
   sceglie l'utente; per la fase 1 era `opus`:

   ```text
   /trinity:workflow:1_create-worktree master ICH-616 <model>
   ```

## Decisioni che servono all'utente

Prima della fase 2:

- Dove va la riga fissa. Proposta: visibile nel report del command, senza chiamate a un tool.
  Alternativa: una chiamata allo script, che la scrive in un file.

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
