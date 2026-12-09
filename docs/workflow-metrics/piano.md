# Osservabilità del workflow — piano

Scritto il 2026-11-29. Questo file contiene il progetto e le fasi. Lo stato delle fasi, il prossimo
passo e le decisioni ancora aperte sono in [handoff.md](handoff.md).

## Obiettivo

Il sistema risponde a tre domande:

1. **Tracciabilità**: per ogni PR, quali passi del workflow sono girati, con quale modello e con
   quale esito.
2. **Avanzamento**: quante PR e quante issue chiude un progetto nel tempo.
3. **Impatto**: che cosa cambia nei numeri dopo una modifica a un command di Trinity, al
   `CLAUDE.md` di un progetto o alle regole del suo `handoff.md`.

## Scelte di progetto

- **L'unità è la PR.** Un lotto può contenere più issue, ma ha un solo branch, una sola PR e una
  sola review. Il record elenca le issue del lotto.
- **Lo script di raccolta sta in Trinity e riceve la cartella del progetto come argomento.** Vale
  per ogni progetto che usa il workflow di Trinity con GitHub e Linear. Per un dato che il progetto
  non ha (CI, `memory/`, `handoff.md`, titolo in Conventional Commits) lo script scrive `null` e
  continua.
- **Due modi di raccolta.** Lo script legge i dati che esistono già: transcript, GitHub, Git,
  Linear. I command scrivono una riga fissa solo per i dati che conosce la sola sessione: la stima
  dell'effort e i conteggi dei finding.
- **La riga fissa sta nel report del command**, visibile all'utente, senza chiamate a un tool: lo
  script la ritrova nel transcript. Scartata la chiamata allo script che la scrive in un file.
  Decisione dell'utente del 2026-11-30.
- **Ogni record annota la versione del workflow**: commit di Trinity, commit del `CLAUDE.md` del
  progetto, versione di Claude Code. Senza questi tre valori la domanda 3 non ha risposta.
- **Token, non costo.** I transcript hanno il costo solo per sessione intera (riga `cost-state`),
  non per fase né per PR. Il record tiene i token per modello e per fase. Il costo stimato è una
  colonna del report, calcolata dal listino di Pi (vedi sotto).
- **Un solo giudizio di difficoltà**: l'«Effort» che `1_create-worktree` produce già, più stima e
  priorità di Linear.
- **Il record si salva alla chiusura del lotto**, perché Claude Code cancella i transcript (vedi
  «Fatti controllati»).
- **Lo script è in Python 3.13, con la sola libreria standard**, in `scripts/workflow-metrics/`,
  con i test `test_*.py` accanto e un task in `mise.toml`. Per GitHub e Git lo script chiama `gh` e
  `git`. Per Linear lancia `skills/linear/scripts/linear.py` con `scripts/bin/run-python.sh`: lo
  script di Linear usa `httpx`, e sul PC il `python3` di sistema non lo ha. Decisione dell'utente
  del 2026-11-29.
- **La fase 1 gira in una sessione sulla VPS**, in `/mnt/data/AI/Claude/Trinity`: i transcript di
  notcursesruby stanno lì. Decisione dell'utente del 2026-11-29.
- **Le regole di assegnazione di «Record» sono confermate**, così come sono, sul record delle PR
  #13, #37 e #48 di notcursesruby. La fase di review comprende l'attesa della CI e il merge.
  Decisione dell'utente del 2026-11-30.
- **Un command con una parte delle issue del branch va a quella PR**, se nessuna PR ha esattamente
  le sue issue. Caso reale: la `4_review-fix-loop` della PR #23 di notcursesruby nomina 5 delle 6
  issue del branch. Decisione dell'utente del 2026-11-30, dopo la review della fase 1.
- **Il file dei record vive nel repository del progetto**, in `memory/metriche.jsonl`: Git lo porta
  tra PC e VPS e ne tiene la storia. Il prezzo è un commit su `master` del progetto a ogni chiusura
  di lotto. Scartata la cartella centrale per macchina, che divide i record tra PC e VPS e non ha
  backup. Decisione dell'utente del 2026-11-30.
- **Il report ha la colonna del costo stimato, con il listino di Pi Agent.** Decisione dell'utente
  del 2026-11-30. Il listino è `~/.pi/agent/models-store.json`, il catalogo che `pi update`
  scarica: un JSON per provider, con `cost` in USD per milione di token (`input`, `output`,
  `cacheRead`, `cacheWrite`). I modelli personalizzati, come `deepseek-flash`, stanno in
  `~/.pi/agent/models.json`. Controllato sulla VPS il 2026-11-30 (Pi 1.5.2, catalogo del
  2026-11-20): copre tutti i modelli dei transcript di notcursesruby e Trinity. I nomi LiteLLM
  vanno ricondotti all'ID di Pi: `claude-gpt-6-2-sol-high` è `gpt-6.2-sol`, e
  `claude-gemini-4-neon` è `gemini-4-neon`. Le fasce di prezzo per contesto lungo (`tiers`:
  `claude-haiku-5-5` sopra 100K token di input, i GPT sopra 272K) non si applicano, perché il
  record somma i token per fase e non per richiesta: il costo è una stima per difetto. Un modello
  senza prezzo, o una macchina senza Pi, dà costo `null`.
- **Il report è un file Markdown, con tabelle e grafici `mermaid`.** Nessuna GUI: si legge nel
  terminale o su GitHub. Decisione dell'utente del 2026-11-30.
- **Il report ha il filtro `--session`**, oltre a quelli per progetto, periodo e PR: tiene solo le
  fasi con quel `session`. Decisione dell'utente del 2026-11-30.
- **La durata di una PR è il tempo attivo**: la somma degli `active_minutes` delle sue fasi, dove
  una pausa tra due righe vale al massimo 5 minuti. Il tempo tra apertura e merge non compare nel
  report, perché contiene le interruzioni dell'utente. Decisione dell'utente del 2026-11-30.

## Fatti controllati il 2026-11-29

### Transcript

- Un transcript è il file dove Claude Code registra una sessione: una riga JSON per evento, in
  `~/.claude/projects/<cartella>/<session-id>.jsonl`. `<cartella>` è il percorso del progetto con i
  separatori cambiati in `-` (PC: `D--Sviluppo-Progetti-Personali-20261027-notcursesruby`; VPS:
  `-mnt-data-Sviluppo-Progetti-Personali-20261027-notcursesruby`).
- Ogni riga ha `timestamp`, `sessionId`, `cwd`, `gitBranch`, `version` (la versione di Claude
  Code), `isSidechain`, `requestId`. Nella stessa cartella le righe hanno `cwd` diversi: una
  sessione che entra in un worktree resta nello stesso file.
- Le righe dell'assistente hanno `message.model` e `message.usage` con `input_tokens`,
  `output_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`.
- **Più righe ripetono lo stesso `usage`.** Misura su 15 sessioni di Trinity: 911 righe con
  `usage`, 343 `requestId` distinti. La somma grezza di `output_tokens` è 3,71 volte la somma con
  un valore per `requestId`. Lo script conta un `usage` per `requestId`.
- Un command lanciato dall'utente è una riga utente con
  `<command-name>/trinity:workflow:…</command-name>` e `<command-args>…</command-args>`.
- Il lancio di un subagente è un blocco `tool_use` con `name` uguale a `Agent` (`Task` nelle
  versioni vecchie) e con `input.subagent_type`, `input.model`, `input.effort`,
  `input.description`.
- Il transcript di un subagente è in `<cartella>/<session-id>/subagents/agent-<id>.jsonl`. Il file
  `agent-<id>.meta.json` accanto ha `agentType`, `description`, `toolUseId`, `spawnDepth`, `model`,
  `effort`: `toolUseId` lega il file al lancio. I token di un subagente si leggono solo da lì: il
  risultato del tool Agent non li riporta. Due casi senza `toolUseId` (controllato sulla VPS il
  2026-11-29): una skill eseguita come subagente, e un subagente lanciato da un altro subagente,
  che ha invece `parentAgentId`.
- Una riga `type: cost-state` (69 sessioni di notcursesruby su 71, controllato sulla VPS il
  2026-11-29) ha `totalCostUSD` e `modelUsage` con token e `costUSD` per modello. Il valore è il
  totale della sessione, subagenti compresi: non separa fasi né PR.
- Claude Code cancella i transcript dopo `cleanupPeriodDays` giorni. Il template chezmoi
  `.chezmoitemplates/claude-settings.json` imposta 60.
- I transcript restano sulla macchina dove gira la sessione. Sul PC le sessioni con un command del
  workflow sono 24 per Trinity e 1 per una cartella di test. Le sessioni di notcursesruby sono
  sulla VPS.
- Sulla VPS (controllato il 2026-11-29) `cleanupPeriodDays` vale 60. I transcript di notcursesruby
  sono in più cartelle: `-mnt-data-Sviluppo-Progetti-Personali-20261027-notcursesruby` (71
  sessioni, 40 con un command del workflow), `-mnt-data-Sviluppo-Progetti-notcursesruby` (7, un
  percorso vecchio del progetto) e una cartella per ogni sessione aperta dentro un worktree, con
  nome `<cartella>--claude-worktrees-<prefix>-<base-name>` (2 sessioni per `ICH-594-opus`). Lo
  script cerca quindi in tutte le cartelle del progetto e dei suoi worktree, non in una sola.

### GitHub

- `gh pr list -R <owner/repo> --state merged --json number,title,createdAt,mergedAt,headRefName`
  dà l'elenco delle PR mergiate.
- `gh pr view <n> -R <owner/repo> --json additions,deletions,changedFiles,commits,statusCheckRollup`
  dà le dimensioni della modifica e l'esito della CI.
- Valori di riferimento, PR #48 di `ichelema/notcursesruby`: branch `improvments/ICH-605-opus`,
  aperta il `2026-11-28T21:55:15Z`, mergiata il `2026-11-28T22:42:37Z` (47 minuti), 5 file, +216,
  −6, 3 commit, 12 check con esito `SUCCESS`.

### Command di Trinity

- `1_create-worktree` crea il branch `<prefix>/<base-name>` e il worktree
  `.claude/worktrees/<prefix>+<base-name>`. `<base-name>` è `<issue-id>`, oppure `ICH-97-98` per
  più issue. Fino al 2026-12-04 finiva con un'etichetta del modello scritta dall'utente
  (`ICH-605-opus`), che in 3 PR su 25 non corrispondeva al modello reale: lo script legge le issue
  da tutti e due i formati e non usa l'etichetta.
- `1_create-worktree` stima l'effort (`Low`, `Medium`, `High`, con il motivo) e lo stampa nella
  tabella finale. Il valore oggi esiste solo come testo nella sessione.
- `3_independent-review`, «Formato breve»: la tabella dei finding ha severità ed esito
  (`CONFIRMED` o `PLAUSIBLE`); la riga «Prove» riporta i requisiti soddisfatti `<n>/<tot>` e il
  numero di candidati confutati. Sono dati in prosa.
- `4_review-fix-loop`: il «Report finale» elenca i fix pubblicati e i finding rinviati; un commento
  sulla PR conserva i dettagli e i falsi positivi; ogni finding rinviato diventa una issue Linear.
- `5_remove-worktree`, sezione «Chiusura del lavoro nel progetto»: gira una volta per lotto, dopo
  il merge, ed esegue già la procedura di chiusura del progetto.
- I command propongono `gh pr merge "<branch>" --merge`: ogni PR è un commit di merge su `master`.
- `hooks/hooks.json` non registra hook alla fine della sessione.
- I test di Trinity sono file `test_*.py` accanto al codice (`hooks/hindsight/`). `mise.toml`
  fornisce Python 3.13.

### Numeri di notcursesruby

- 48 PR mergiate. Per settimana: W44 1, W45 3, W46 18, W47 10, W48 16.
- 42 titoli su 48 cominciano con un tipo Conventional Commits: `fix` 26, `docs` 4, `feat` 3,
  `test` 3, `chore` 2, `ci` 2, `perf` 2.
- La linea `--first-parent` di `master` ha 286 commit: 48 merge di PR, 237 commit diretti, 1 commit
  iniziale. Git è alla versione 2.56.0.

### Non controllato

- I token totali di una PR vera: servono i transcript della VPS.
- I campi `startedAt` e `completedAt` di Linear: sono campi standard dell'API, non letti il
  2026-11-29. `estimate`, `priority` e le label sono stati letti sulle issue ICH-615…ICH-618.
- Quali altri progetti usano il workflow sulla VPS.
- L'export OpenTelemetry di Claude Code. È scartato perché chiede un servizio in più e non conosce
  la issue. La documentazione non è stata riletta il 2026-11-29.

## Record

Un record per PR, una riga JSON in un file `.jsonl`. Questo è il record che lo script della fase 1
scrive per la PR #48 di notcursesruby, con le fasi ridotte a una e gli hash accorciati.

```yaml
schema: 1
repo: ichelema/notcursesruby
pr: 48
issues: [ICH-605]                # dal nome del branch
branch: improvments/ICH-605-opus
model: claude-opus-5-5           # più token di output in 2_work-issue; null senza quella fase
title_type: perf                 # dal titolo della PR; null senza Conventional Commits
title_scope: ui
linear:                          # una voce per issue; valori null se Linear non risponde
  - {id: ICH-605, estimate: null, priority: 4, labels: [Performance]}
effort_estimate: null            # riga workflow-metrics di 1_create-worktree; null prima della fase 2
workflow:
  trinity_commit: 4f51cfd        # commit di Trinity all'inizio dell'ultimo command della PR
  claude_md_commit: 34f6098      # ultimo commit del CLAUDE.md prima del merge
  claude_code_version: 2.1.332   # campo `version` dell'ultima riga della PR
timeline:
  first_command_at: 2026-11-28T21:06:53.573Z
  pr_opened_at: 2026-11-28T21:55:15Z
  merged_at: 2026-11-28T22:42:37Z
phases:                          # una voce per tratto, in ordine di tempo; command null per
  - command: 3_independent-review  # le righe fuori dai command sul branch della PR
    session: 484944b5-5ebc-467c-8884-cfa932b3fe8c
    started_at: 2026-11-28T22:02:38.520Z
    ended_at: 2026-11-28T22:50:01.330Z
    active_minutes: 40.6
    tokens:                      # per modello, un usage per requestId
      claude-opus-5-5: {input: 88, output: 23770, cache_read: 11779085, cache_write: 59590}
    subagents:                   # anche quelli annidati: depth 2 e oltre
      - type: trinity:reviewer
        model: sonnet            # dal file .meta.json; null se assente
        effort: high
        depth: 1
        tokens: {claude-sonnet-5-5: {input: 60, output: 26204, cache_read: 2429251, cache_write: 117069}}
review:
  rounds: null                   # righe workflow-metrics di 3 e 4, una per round; null prima della fase 2
  reviewers: [{type: trinity:reviewer, model: sonnet}]
change: {files_changed: 5, additions: 216, deletions: 6, commits: 3}
delivery:
  ci_success: 12                 # null senza check
  ci_failure: 0
  merged: true
  memory_updated: true           # null se l'albero del merge non ha memory/ o gh tronca i file
  handoff_updated: false         # null se l'albero del merge non ha handoff.md
```

Regole per assegnare le righe di un transcript a una PR, come le applica lo script della fase 1
(`scripts/workflow-metrics/workflow_metrics.py`):

- Ogni command del workflow apre un tratto, che dura fino al command successivo della stessa
  sessione o fino al primo messaggio dell'utente (`origin.kind` = `human`) dopo una riga
  `workflow-metrics` del command: quello che l'utente chiede dopo il report non è lavoro del
  command. Il tratto è una fase del record: lo stesso command può comparire più volte. Misura del
  2026-12-01: senza questa regola il lavoro fatto dopo `5_remove-worktree` valeva $112 contro i
  $64 del command.
- Gli ID delle issue si leggono dagli argomenti, nella forma estesa (`ICH-97 ICH-98`) e compatta
  (`ICH-97-98`).
- Il tratto va alla PR che ha le stesse issue nel branch; senza, alla PR il cui branch contiene
  tutte le issue del tratto. Se più PR vanno bene, va alla prima mergiata dopo l'inizio del tratto.
  Un tratto che nessuna PR accoglie compare nel riepilogo su stderr, con sessione, ora e command.
- `5_remove-worktree` riceve il nome del worktree `<prefix>+<base-name>`: il suo tratto va alla PR
  del branch `<prefix>/<base-name>`, all'ultima mergiata prima dell'inizio del tratto.
- Le righe fuori dai command, prima del primo o dopo la chiusura di uno, restano fuori dal record,
  tranne quelle con `gitBranch` uguale al branch di una PR: diventano una fase con `command: null`.
- Una sessione ripresa in un file nuovo ricopia le righe della sessione di partenza con lo stesso
  `uuid` (PR #37 di notcursesruby: 712 righe su 716). Lo script legge le sessioni dalla più
  vecchia; una riga già vista decide solo il tratto, senza tempo né token. Un `usage` vale una volta
  per `requestId` in tutto il progetto.
- Una compattazione fatta da un hook (la mod vcc-compact) rimette nel transcript i command e i
  report che conserva, con `uuid` e ora nuovi: le righe utente hanno `rowSource` = `hook`, quelle
  dell'assistente il modello `<synthetic>`. Una riga utente scritta da un hook non apre un tratto,
  e un messaggio `<synthetic>` non porta righe `workflow-metrics`. Misura del 2026-12-09: senza
  questa regola 9 PR di tre progetti avevano fasi a durata zero, e due (hindsight-mod #58,
  ratacharm #41) due giri di review contati due volte.
- Un subagente va al tratto del suo `toolUseId`; senza, al tratto del padre (`parentAgentId`) o a
  quello in cui comincia.
- Un gemello `litellm-bridge:*` con la riga `[litellm-model: <alias>]` nel primo messaggio gira su quel
  modello: la mod litellm-bridge la legge, ma il transcript e il `.meta.json` registrano il
  `litellm-model` dell'agente. Lo script assegna token e `model` all'alias della riga (giri 2 e 3 di
  ratacharm #26: GPT-6.2 Sol `xhigh`, registrati come Gemini 4 Neon).
- `active_minutes` somma gli intervalli tra righe consecutive, ognuno limitato a 5 minuti: il tempo
  di attesa dell'utente resta fuori.
- `review.reviewers` elenca i subagenti di primo livello con `reviewer` nel tipo, lanciati nelle
  fasi `3_independent-review` e `4_review-fix-loop`.
- Le righe `workflow-metrics` (formato in `commands/workflow/metrics-line.md`) si leggono dal testo
  dell'assistente. Una riga vale solo nel tratto del command che nomina nel campo `command`: una
  riga d'esempio scritta in un altro tratto non conta. `effort_estimate` è l'ultima riga valida di
  `1_create-worktree`; `review.rounds` ha le righe di `3_independent-review` e
  `4_review-fix-loop` in ordine di tempo, con l'ultima riga per ogni round di un tratto.

## Fasi

Ogni fase è una issue Linear del progetto Trinity. Le condizioni «Fatto quando» sono copiate nella
issue come criteri di accettazione: cambia una condizione in tutti e due i posti.

### Fase 1 — Script di raccolta (ICH-615)

**Obiettivo.** Uno script di sola lettura crea il record di una PR, o di tutte le PR mergiate di un
progetto. Nessun command cambia.

**Tocca.** La cartella `scripts/workflow-metrics/` e `mise.toml`. Nomi proposti:
`workflow_metrics.py`, `test_workflow_metrics.py` e il task `workflow-metrics`.

**Passi.**

1. Leggi da GitHub le PR mergiate e, per ogni PR, dimensioni, commit ed esito della CI.
2. Ricava le issue dal nome del branch.
3. Leggi da Linear stima, priorità e label di ogni issue.
4. Trova le sessioni della PR nei transcript, con le regole di «Record».
5. Somma i token per fase e per modello, un `usage` per `requestId`, con i transcript dei
   subagenti. Il `model` del record è il modello della sessione con più token di output in
   `2_work-issue`.
6. Annota le tre versioni del workflow.
7. Scrivi un record per riga. Per i dati assenti scrivi `null`.

**Fatto quando** tutte queste condizioni sono vere:

- Il record della PR #48 di notcursesruby ha i valori di riferimento di «GitHub».
- Un test con un transcript di prova, dove 3 righe hanno lo stesso `requestId`, conta il `usage`
  una volta.
- Un test con un progetto senza CI, senza issue Linear e senza transcript produce un record con
  `null` ed esce con 0.
- Lo script, lanciato sulla macchina che ha i transcript di notcursesruby, scrive un record per
  ogni PR mergiata e stampa quante PR sono senza transcript.
- Lo script stampa conteggi e identificativi, mai il testo dei messaggi.
- L'utente ha letto il record di 3 PR vere e ha confermato le regole di «Record».

### Fase 2 — Riga fissa nei report (ICH-616)

**Obiettivo.** I dati che conosce la sola sessione arrivano nel record senza interpretare la prosa.

**Tocca.** `commands/workflow/1_create-worktree.md`, `3_independent-review.md`,
`4_review-fix-loop.md`, lo script della fase 1.

**Passi.**

1. Fissa il formato della riga in un solo posto: `commands/workflow/metrics-line.md`, una riga che
   comincia con `workflow-metrics:` seguita da un oggetto JSON.
2. `1_create-worktree` scrive la riga con l'effort stimato.
3. `3_independent-review` scrive la riga con: modello del reviewer, modo, verdetto, finding per
   severità, finding `CONFIRMED` e `PLAUSIBLE`, candidati confutati, requisiti `<n>/<tot>`.
4. `4_review-fix-loop` scrive una riga per round con gli stessi dati per ogni reviewer, più i
   finding corretti, rinviati e scartati.
5. Lo script legge le righe dai transcript e riempie `effort_estimate` e `review`.

**Fatto quando** tutte queste condizioni sono vere:

- Un test con un transcript di prova che contiene le tre righe riempie `effort_estimate` e `review`.
- Una review vera, lanciata con i command nuovi, mostra la riga, e lo script la legge.
- I tre command rimandano allo stesso testo per il formato della riga.

### Fase 3 — Salvataggio alla chiusura del lotto (ICH-617)

**Obiettivo.** Ogni lotto mergiato lascia il suo record senza che l'utente lo chieda.

**Tocca.** `commands/workflow/5_remove-worktree.md`, sezione «Chiusura del lavoro nel progetto»; il
file dei record `memory/metriche.jsonl` del progetto.

**Passi.**

1. Dopo la rimozione di un worktree con branch mergiato, `5_remove-worktree` avvia lo script per
   quella PR.
2. Lo script aggiunge il record al file dei record. Un secondo lancio per la stessa PR sostituisce
   il record.
3. Il «Report finale» di `5_remove-worktree` ha una riga `Metriche` con l'esito.

**Fatto quando** tutte queste condizioni sono vere:

- Un lotto vero, chiuso con `5_remove-worktree`, aggiunge un record al file.
- Due lanci per la stessa PR lasciano un solo record.
- Un errore dello script lascia rimosso il worktree e compare nella riga `Metriche`.
- Un worktree di review e un branch non mergiato non producono record.

### Fase 4 — Report (ICH-618)

**Obiettivo.** L'utente legge le risposte alle tre domande di «Obiettivo».

**Tocca.** Un secondo comando, `scripts/workflow-metrics/workflow_report.py` (task `mise run
workflow-report`), che legge i record e riusa le funzioni dello script della fase 1.

**Passi.**

1. Avanzamento: PR mergiate per settimana e minuti attivi, per progetto.
2. Costi: token per fase e per modello, round di review, finding per modello del reviewer.
3. Registro delle modifiche: i commit di Trinity che toccano `commands/`, `agents/`,
   `core-behavior.md` e `CLAUDE_*.md`, e i commit del `CLAUDE.md` del progetto, con la data.
4. Confronto: per un commit del registro, i numeri delle PR prima e dopo, con il numero di PR di
   ogni gruppo.
5. Filtri: progetto, periodo, PR e `--session`. L'uscita è Markdown con grafici `mermaid`.

**Fatto quando** tutte queste condizioni sono vere:

- Il report di notcursesruby mostra gli stessi numeri per settimana di «Numeri di notcursesruby»,
  per le settimane fino alla W48.
- Il confronto per il commit `a8727f7` di Trinity mostra due gruppi con il loro numero di PR.
- Ogni numero del confronto ha accanto il numero di PR da cui viene.

### Dopo la fase 4 — da decidere

Queste due parti non hanno ancora una issue. L'utente decide dopo aver letto il primo report.

- **Conteggi di comportamento.** Una modifica al testo di `CLAUDE.md` o di `handoff.md` non si vede
  nei numeri di una PR. Si vede in un conteggio sui transcript, uno per regola. Tre conteggi
  esistono come prova, fatti il 2026-11-29: quante sessioni di ripresa ripetono i passi 1–5,
  quanti piani di `2_work-issue` hanno le sezioni chieste, quante review dopo i fix sono mirate.
- **Origine dei bug.** Per ogni PR `fix`, `git blame` sulle righe che il fix cambia trova il commit
  di origine: il record annota la PR, oppure «commit diretto». È un metodo approssimato e
  automatico. `git bisect start --first-parent` dà la PR esatta, ma chiede un test che riproduce il
  bug e una build per passo: va usato durante il fix, in un worktree dedicato, quando il blame non
  basta. Un difetto presente dall'inizio non è una regressione: il record distingue i due casi.

## Limiti

- **Numero di PR.** notcursesruby chiude da 10 a 18 PR a settimana, e i lotti sono diversi tra
  loro. Il confronto prima e dopo mostra solo differenze grandi, per esempio il reviewer su Fable
  contro Sonnet.
- **Una macchina per volta.** Lo script vede i transcript della macchina dove gira.
- **Lavoro senza workflow.** Un commit diretto su `master` non ha una PR e non produce un record.
  Le modifiche a Trinity del 2026-11-29 sono di questo tipo.
- **Tempo.** `pr_opened_at` e `merged_at` misurano quanto la PR è rimasta aperta, non il lavoro.
  Il lavoro è `active_minutes`.
- **Domande senza risposta.** Il costo delle singole skill: i transcript non separano i token di
  una skill dal resto della sessione.
