# Handoff — osservabilità del workflow

Aggiornato il 2026-11-29. Questo file dice solo cosa fare nella prossima sessione. Il progetto, i
fatti controllati e le fasi sono in [piano.md](piano.md).

## Stato

- Fase 1 (ICH-615, In Progress): lo script `scripts/workflow-metrics/workflow_metrics.py` esiste,
  con 7 test, nel branch `improvments/ICH-615-opus`, PR #105 aperta e non mergiata. Sulla VPS ha
  scritto 48 record per notcursesruby; la PR #48 ha i valori di riferimento.
- Resta un criterio della fase 1: l'utente conferma le regole di «Record» di [piano.md](piano.md)
  sul record di 3 PR vere (#13, #37, #48 di notcursesruby).
- Fasi 2–4: da fare, in Backlog: ICH-616 (fase 2), ICH-617 (fase 3), ICH-618 (fase 4). ICH-615
  blocca le altre tre.
- L'ultima modifica ai command del workflow è il commit `790d15a` (2026-11-29): stime e blocchi
  usano i campi reali di Linear. Nessuna review vera ha ancora usato i file di review cambiati in
  `8541f7c`, `c4d1209` e `a8727f7`: la prima review vale anche come prova per la fase 2.

## Prossimo passo

1. Se l'utente non ha ancora confermato le regole sui 3 record, chiediglielo: senza conferma la
   fase 1 non è chiusa.
2. Continua la catena del workflow sulla VPS, in `/mnt/data/AI/Claude/Trinity`:

   ```text
   /trinity:workflow:2_work-simplify ICH-615 opus
   ```

## Decisioni che servono all'utente

Prima della fase 1: nessuna. Linguaggio, posto dello script e macchina sono decisi e scritti in
«Scelte di progetto» di [piano.md](piano.md).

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
