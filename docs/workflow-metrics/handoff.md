# Handoff — osservabilità del workflow

Aggiornato il 2026-11-29. Questo file dice solo cosa fare nella prossima sessione. Il progetto, i
fatti controllati e le fasi sono in [piano.md](piano.md).

## Stato

- Fatto: l'analisi di fattibilità e il piano. Nessuno script esiste, nessun command è cambiato.
- Fasi 1–4: da fare. Le issue sono nel progetto Linear `Trinity`, in Backlog: ICH-615 (fase 1),
  ICH-616 (fase 2), ICH-617 (fase 3), ICH-618 (fase 4). ICH-615 blocca le altre tre.
- L'ultima modifica ai command del workflow è il commit `790d15a` (2026-11-29): stime e blocchi
  usano i campi reali di Linear. Nessuna review vera ha ancora usato i file di review cambiati in
  `8541f7c`, `c4d1209` e `a8727f7`: la prima review vale anche come prova per la fase 2.
- Trinity usa il workflow con le PR: 99 PR mergiate, l'ultima è la #104 del 2026-10-10. I commit
  dopo quella data sono diretti su `master`.
- Gli script di prova del 2026-11-29 sono solo sul PC, in
  `~/.claude/tmp/workflow-metrics-prototipi/`. Per ripartire bastano i fatti di
  [piano.md](piano.md).

## Prossimo passo

1. Leggi [piano.md](piano.md) per intero.
2. Chiedi all'utente le decisioni «Prima della fase 1» della sezione sotto.
3. Proponi il comando della fase 1, con il modello che sceglie l'utente:

   ```text
   /trinity:workflow:1_create-worktree master ICH-615 <model>
   ```

4. La condizione della fase 1 sui transcript veri va provata sulla VPS: i transcript di
   notcursesruby sono lì.

## Decisioni che servono all'utente

Prima della fase 1:

- Linguaggio e posto dello script. Proposta: Python 3.13 con la sola libreria standard, in
  `scripts/workflow-metrics/`.
- Come leggere i transcript della VPS: una sessione sulla VPS, oppure SSH dal PC. Per SSH dal PC
  serve la chiave, che sblocca solo l'utente.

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
