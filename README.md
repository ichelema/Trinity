# Trinity Plugin

Il **core dell'agente Trinity** come plugin Claude Code: memoria persistente Hindsight, comportamento 
condiviso, skill, comandi e hook di notifica. Installato a livello utente, è attivo in **ogni** 
progetto della macchina, che ne eredita comportamento e memoria.

> Repo unico: `D:\AI\Claude\Trinity` (dal 2026-06-12 include anche gli ex strumenti di laboratorio).

---

## 1. Architettura: repo unico

```
D:\AI\Claude\Trinity\   ← il core dell'agente: plugin distribuibile + strumenti di sviluppo
```

| Parte | Ruolo |
|---|---|
| **Runtime del plugin** | ciò che i progetti ereditano: hook, skill, comandi, `core-behavior.md`, `mise.toml` di servizio, `.mcp.json` |
| **Strumenti di sviluppo** | servono alla manutenzione di Trinity, non ai progetti: benchmark (`hooks/hindsight/benchmark/`), check aggiornamenti (`scheduler/`) |

La env var **`TRINITY_PLUGIN_DIR`** (definita nell'env utente, vedi §10) punta alla root di 
questo repo: la usano i comandi documentati nelle skill e, come override opzionale, gli script — 
che altrimenti risolvono i path relativamente a sé stessi.

### Cosa è plugin e cosa è ambiente

I **file** del plugin vivono tutti qui dentro. Le **risorse runtime** restano sulla macchina: il 
tunnel SSH verso il server Hindsight (che gira solo sulla VPS, vedi §9.1), i binari (`mise`, `node`, `ffplay`, `pwsh`), 
il CA bundle (`C:/certs/cacert.pem`), le chiavi API (env utente). 
Il plugin è il *cervello*; server, DB e runtime sono il *corpo* installato sul sistema.

---

## 2. Come viene caricato il plugin

Il plugin **non è legato a un progetto**: è abilitato a livello utente tramite **skills-dir** e si
carica in automatico ovunque apri Claude Code.

**Meccanismo (dal 2026-06-19):** junction NTFS che punta la directory skills di Claude Code al repo:

```
~/.claude/skills/trinity  →  D:\AI\Claude\Trinity
```

Claude Code scopre il plugin al SessionStart scansionando `~/.claude/skills/`. Non servono
`plugin install`, `plugin update`, bump di versione o `marketplace.json`: è sufficiente riavviare
Claude Code dopo ogni modifica al repo.

> **Requisito:** Claude Code riconosce un plugin da una cosa sola: la presenza di
> `.claude-plugin/plugin.json` nella root del repo. Senza questo file, la junction
> `~/.claude/skills/trinity` punta a una directory che Claude Code ignora
> silenziosamente — il plugin non si carica in nessun progetto.

Le skill di terze parti (§8) vivono dentro il repo e si caricano con la stessa junction,
nel namespace `trinity:*`.

**Ricreare la junction** (su un nuovo PC o dopo averla rimossa; su Linux è un symlink):

```bash
MSYS_NO_PATHCONV=1 cmd /c mklink /J \
  "%USERPROFILE%\.claude\skills\trinity" \
  "D:\AI\Claude\Trinity"
```

---

## 3. Hook: come vengono caricati

Gli hook non stanno in `settings.json`: vivono nel file dedicato **`hooks/hooks.json`**, che 
Claude Code cerca per convenzione in `<plugin>/hooks/hooks.json`. 
Il formato è identico alla sezione `"hooks"` di `settings.json`; cambia solo la variabile 
di path: **`${CLAUDE_PLUGIN_ROOT}`** al posto di `${CLAUDE_PROJECT_DIR}`.

```
All'avvio Claude Code:
  legge "hooks" del progetto (settings.json)
  + legge hooks/hooks.json di ogni plugin abilitato
  → UNISCE le liste per evento (è una somma, non una sostituzione)
  → risolve ${CLAUDE_PLUGIN_ROOT} al path reale del plugin
```

Eventi registrati dal plugin:

| Evento | Matcher | Comandi |
|---|---|---|
| `SessionStart` | — | attende il server Hindsight sulla VPS (apre il tunnel SSH se `HINDSIGHT_SSH_TUNNEL` è impostata) · **inietta `core-behavior.md`** · **inietta `CLAUDE_<MODELLO>.md`** (§4.1) · inietta mental model · **cattura il modello** (`capture-model.sh`, §3.1) |
| `UserPromptSubmit` | — | Hindsight **recall** (che prima consuma il consenso e valuta per il retain il turno precedente: gate → POST o domanda) · failcheck |
| `PostToolUse` | `mcp__plugin_trinity_excalidraw__export_scene` | esporta canvas Excalidraw → vault Obsidian (inattivo finché il server `excalidraw` è disattivato) |
| `Stop` | — | suono di fine |
| `MessageDisplay` | — | **riscrittura in italiano semplice** (`gate.sh` → `rewrite.sh`, §3.1) |
| `Notification` | `permission_prompt` | suono + toast Windows |

Esempio — un hook del plugin (da `hooks/hooks.json`):

```json
{
  "type": "command",
  "command": "\"${CLAUDE_PLUGIN_ROOT}/hooks/hindsight/hindsight-recall.sh\"",
  "timeout": 60
}
```

Gli script `.sh`/`.py`/`.rb` referenziati stanno in `hooks/` e `hooks/hindsight/`; risolvono i propri 
fratelli relativamente alla loro posizione, quindi il plugin è rilocabile.

### Caricamento skill via skill-eval (non attivo)

> **Stato:** dal 2026-10-05 (commit `e2d51de`) nessun hook avvia skill-eval: lo sostituisce la mod
> `jev-skill-suggestion`. Il motore e le regole restano in `hooks/skill-eval/`, ma
> `skill-rules.json` non è più allineato alle skill presenti. Il resto della sezione descrive il
> motore com'era quando `hooks/hooks.json` lo collegava.

A ogni prompt l'hook `UserPromptSubmit` eseguiva **`perl hooks/skill-eval/skill-eval.pl`**, un motore 
Perl con zero dipendenze (regex native + `JSON::PP` core). Il motore analizza il testo del prompt e, se trova corrispondenze 
sufficienti, inietta nel contesto del modello un blocco `Skills matched for this prompt` con le skill 
più rilevanti — così Claude sa quali skill caricare senza che l'utente debba invocarle a mano.

**Come funziona il punteggio**

Le regole stanno in `hooks/skill-eval/skill-rules.json`. Ogni skill ha una lista di trigger; ogni tipo di 
trigger vale un certo numero di punti:

| Tipo trigger | Punti | Esempio |
|---|---|---|
| `keywords` | 2 | la parola "hindsight" nel prompt |
| `keywordPatterns` | 3 | regex sul prompt (es. `"retain\|recall"`) |
| `intentPatterns` | 4 | pattern che esprimono un'azione (es. `"voglio ricordare"`) |
| `pathPatterns` | 4 | path con estensione riconosciuta menzionato nel prompt |
| `directoryMatch` | 5 | file in una cartella mappata (es. `data/` → skill `excel-data-analyst`) |
| `contentPatterns` | 3 | pattern nel corpo del prompt (case-sensitive) |
| `contextPatterns` | 2 | sottostringa di contesto generica |

Una skill viene proposta solo se raggiunge **almeno 3 punti** (`minConfidenceScore`). Vengono 
mostrate al massimo le **3 skill più rilevanti** (`maxSkillsToShow`), ordinate per score e poi 
per `priority`. Se una skill ha la sua cartella in `skills/` ma non contiene `SKILL.md` (es. 
rinominato in `SKILL.md.disabled`), viene ignorata anche se avrebbe raggiunto il punteggio.

**Output**

Se almeno una skill supera la soglia, `skill-eval.pl` scrive su stdout un blocco come:

```
Skills matched for this prompt

Matched skills (ranked by relevance):
1. hindsight (HIGH confidence)
   Matched: keyword "retain", intent detected
2. obsidian (LOW confidence)
   Matched: keyword "vault"

If a matched skill applies to this request, invoke it with the Skill tool before you start; skip the ones that don't apply.
```

Questo testo arriva al modello come `additionalContext` dell'hook `UserPromptSubmit`, 
visibile nel contesto della sessione prima che il modello risponda.

## 4. Iniezione di `core-behavior.md`

`core-behavior.md` (root del plugin) contiene il **comportamento universale** dell'agente: principi, 
"prima la semplicità", modifiche chirurgiche, esecuzione guidata dagli obiettivi, ambiente di lavoro, 
regole operative shell/path, struttura directory dei progetti, linguaggi. 
Non è un file di sistema speciale: viene iniettato come **contesto** a ogni sessione da un hook 
`SessionStart`, e il suo stdout entra nel contesto del modello.

L'hook non fa un semplice `cat`: passa per lo script `hooks/bin/inject-core-behavior.sh`, che tiene solo 
i blocchi dell'OS corrente e scarta i blocchi manuali `RECALL`/`RETAIN` dove `recall_enabled` / 
`retain_enabled` (in `hindsight.config.json`) sono `true`, o dove la mod `hindsight-mod` ha `recall_mode` /
`retain_mode` a `live`. Il resto del file resta letterale.

Lo script legge i due flag in puro bash, senza Python, con la stessa precedenza di
`hooks/hindsight/lib/hindsight_config.py`: plugin → progetto (`$CLAUDE_PROJECT_DIR`) → env `HS_CFG_*`.
Su Windows/MSYS ogni processo costa centinaia di ms e il timeout è di 5 s: con due avvii di Python
l'hook andava in timeout e la sessione partiva senza regole. Il test
`hooks/hindsight/test_inject_core_behavior.py` controlla che bash e Python diano lo stesso risultato.

I flag della mod li legge da `pluginConfigs["hindsight-mod@inline"].options` in `~/.claude/settings.json` (o in
`$CLAUDE_CONFIG_DIR`; su Windows `~` è `USERPROFILE`, come per Claude Code), poi da `hindsight-mod.json` alla
radice git del progetto, che può solo abbassarli. Contano solo se la mod è installata, cioè se la sua cartella si
trova tramite `CLAUDE_CODE_PLUGIN_DIRS` e `enabledPlugins` non la spegne. Con `off` e `shadow` decide solo il flag
di `hindsight.config.json`.

```json
// hooks/hooks.json → SessionStart
{
  "type": "command",
  "command": "\"${CLAUDE_PLUGIN_ROOT}/hooks/bin/inject-core-behavior.sh\"",
  "timeout": 5
}
```

Conseguenze pratiche:

- Vale in **ogni** progetto col plugin attivo, senza bisogno di un `CLAUDE.md`.
- Il `CLAUDE.md` locale di un progetto ha **precedenza** in caso di conflitto (è più specifico).
- Per modificare il comportamento dell'agente si edita **questo file**, non i singoli progetti.
- I path che cambiano per macchina **non** sono nel file: vengono da variabili d'ambiente (vedi §10).

**Subagenti.** L'output di `SessionStart` entra solo nella sessione principale: i subagenti non lo
vedono. Per gli agenti `trinity:*` e `litellm-bridge:*` un hook `SubagentStart` lancia lo stesso script
con l'argomento `subagent`. In questa modalità lo script scarta anche i blocchi
`<!-- MAIN:only -->` … `<!-- /MAIN:only -->`, cioè le regole della sola sessione principale
(domande esplorative, installazione di programmi di sistema e `sudo`, commit e push automatici,
Recall e Retain di Hindsight), e restituisce il
testo come JSON in `hookSpecificOutput.additionalContext`. Una regola nuova che non vale per i
subagenti va dentro un blocco `MAIN:only`. I file `CLAUDE_<MODELLO>.md` (§4.1) restano alla sola
sessione principale.

```json
// hooks/hooks.json → SubagentStart
{
  "matcher": "^(trinity|litellm-bridge):",
  "hooks": [{ "type": "command",
    "command": "\"${CLAUDE_PLUGIN_ROOT}/hooks/bin/inject-core-behavior.sh\" subagent", "timeout": 5 }]
}
```

### 4.1 Istruzioni per singolo modello (`CLAUDE_<MODELLO>.md`)

Claude Code carica i `CLAUDE.md` senza guardare quale modello sta girando: nativamente non
esiste un modo per dire "queste istruzioni solo con Fable". L'hook
`hooks/bin/inject-model-behavior.sh` colma quella lacuna.

**Un solo file per modello per tutti i progetti**: l'hook legge `CLAUDE_<FAMIGLIA>.md` dalla
root di Trinity e lo inietta solo quando la sessione gira con quel modello, in ogni progetto e
worktree. Le copie nella root dei progetti sono ignorate; le istruzioni di un singolo progetto
vanno nel suo `CLAUDE.md`.

| Modello | File letto dalla root di Trinity |
| --- | --- |
| `claude-fable-5-2` | `CLAUDE_FABLE.md` |
| `claude-opus-5-5` / `opus[1m]` | `CLAUDE_OPUS.md` |
| `claude-sonnet-5-5` | `CLAUDE_SONNET.md` |
| `claude-gpt-6-3-astra-high` (launcher GPT) | `CLAUDE_GPT.md` |
| `claude-haiku-5-5` | `CLAUDE_HAIKU.md` |

I file nella root di Trinity (`CLAUDE_OPUS.md`, `CLAUDE_FABLE.md`, `CLAUDE_SONNET.md`,
`CLAUDE_GPT.md`) sono versionati nel repository e valgono per tutti i progetti. Seguono le guide di prompting Anthropic per Opus 5.5, Fable 5.2 e Sonnet 5.5
e usano gli stessi nomi di agenti: `trinity:deep-reasoner` per le fasi ad alto ragionamento,
`trinity:implementer` per un piano approvato che lascia aperte scelte locali,
`trinity:fast-worker` per l'implementazione già definita (tranne Sonnet, che quel lavoro lo fa da
sé: `fast-worker` è lo stesso modello e `implementer` eredita il suo), `trinity:bulk-worker`
per il lavoro ripetitivo in volume con una regola esatta, `trinity:scoper` per l'esplorazione iniziale di codice non
familiare, `trinity:performance-optimizer` per l'analisi e l'ottimizzazione delle prestazioni chieste
dall'utente, DeepSeek (`claude-deepseek-flash-high` via LiteLLM)
come pari per le decisioni ad alto rischio.

**Modelli degli agenti.** `agents/deep-reasoner.md` usa l'alias `model: fable` e
`agents/fast-worker.md` l'alias `model: sonnet`, `agents/bulk-worker.md` e `agents/scoper.md`
l'alias `model: haiku`.
In una sessione normale gli alias diventano Fable 5.2, Sonnet 5.5 e Haiku 5.5; con i launcher
LiteLLM (§ sotto) ogni launcher li rimappa sui propri modelli tramite
`ANTHROPIC_DEFAULT_FABLE_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL` e `ANTHROPIC_DEFAULT_HAIKU_MODEL`. Non usare un
model id completo (es. `claude-fable-5-2`) nel frontmatter: i launcher non lo rimappano e
LiteLLM non lo conosce.

Anche `agents/reviewer.md` usa `model: opus`, con `effort: high`: Opus 5.5 in sessione
diretta, il modello Opus del launcher con LiteLLM (`ANTHROPIC_DEFAULT_OPUS_MODEL`).

`agents/implementer.md` usa invece `model: inherit`: gira sul modello della sessione, anche con i
launcher LiteLLM, così il codice che gli viene delegato lo scrive lo stesso modello che orchestra.
Su questo conta il controllo di `issue-cycle` sull'indipendenza della review Opus; per questo
`2_work-issue` lo lancia senza il parametro `model` del tool Agent, che avrebbe la precedenza.

**Gemelli LiteLLM (`litellm-model`).** `agents/reviewer.md` e `agents/deep-reasoner.md` hanno una seconda
chiave, `litellm-model` (`claude-gpt-6-2-sol-high` per il reviewer, `claude-gpt-6-2-sol-xhigh` per
deep-reasoner), che Claude Code ignora. La legge la mod
`litellm-bridge` (`~/.claude/mods/litellm-bridge`, fuori da questo repo, distribuita via chezmoi): a inizio
sessione registra `litellm-bridge:<nome>` con lo stesso prompt, descrizione e tool dell'agente, ma con
quel modello via proxy LiteLLM. Il subagente compare nel pannello agenti ed esegue tool e permessi
nativi; la sessione principale resta in OAuth Anthropic, senza launcher. Il valore è un alias
LiteLLM qualsiasi (`claude-gpt-6-2-sol-high`, `-xhigh`, `-max`…): l'effort viene dal suffisso.
Il parametro `model` del tool Agent accetta solo gli alias Claude: il file fissa il modello
predefinito e la riga `[litellm-model: <alias>]` nel prompt del subagente lo cambia per quella sola
chiamata (es. `[litellm-model: claude-gpt-6-3-astra-max]`, anche solo per cambiare effort; per Gemini
4 Neon `[litellm-model: claude-gemini-4-neon]` e per DeepSeek Flash `[litellm-model: claude-deepseek-flash-high]`,
che senza livello nell'alias non mandano `thinking`). La mod legge gli alias validi a inizio sessione
da `GET /v1/models` del proxy, tolti gli alias Claude (`claude-opus`, `claude-sonnet`, `claude-haiku`,
`claude-fable` e varianti) che i launcher usano per rimappare i modelli: un modello aggiunto a
LiteLLM vale per l'override senza toccare la mod. Un alias non valido ferma il passo con un errore
`[litellm-bridge]` che elenca gli alias disponibili, senza chiamare LiteLLM. Se il proxy non risponde a
inizio sessione vale ogni alias `claude-*` non Claude, e un alias assente dal proxy dà un errore
LiteLLM visibile. La riga e la chiave si chiamavano `gpt-model` fino al 2026-12-04: una riga
`[gpt-model: …]` ferma il passo con un errore che indica il nuovo nome. La mod unisce
i messaggi assistant consecutivi del transcript: DeepSeek, con il reasoning sempre attivo, risponde
400 (`content[].thinking … must be passed back`) se testo e `tool_use` dello stesso passo arrivano separati. Se la mod non è caricata, i gemelli non esistono e i
command che li usano si fermano.

Il nome è **derivato dall'id** del modello, non confrontato con una lista: per aggiungere un
modello basta creare il file, senza toccare l'hook.

L'hook legge il campo `model` dallo stdin JSON di `SessionStart`. Due limiti da conoscere:

- Il campo arriva **solo in sessione interattiva**: i call site headless (`claude -p`) lo
  omettono, quindi lì l'hook non inietta nulla.
- `/model` a metà sessione **non** rilancia `SessionStart`: il file iniettato resta quello
  del modello di partenza fino al riavvio.

Se il campo manca o il file non esiste, l'hook esce senza output: nessun token speso, e su
Linux o con modelli senza file è un no-op.

---

## 5. Skill incluse

In `skills/` (12 attive; `excalidraw-skill` è disattivata, file `SKILL.md.disabled`), attivate per
rilevanza (dalla mod `jev-skill-suggestion`, che ha sostituito l'hook skill-eval) o a richiesta:

| Skill | Uso |
|---|---|
| `hindsight` | memoria persistente (retain/recall/reflect), banchi |
| `obsidian` | vault Obsidian: note, Dataview, canvas, daily note |
| `mise` | gestione runtime, env e task |
| `excalidraw-skill` | **disattivata** — diagrammi su canvas live; richiede il server MCP `excalidraw` (§7) |
| `github-pr-release` | release e versionamento: SemVer, CHANGELOG curato, commit atomici, poi bump, tag e GitHub Release con lo script `git bumpversion` (`scripts/bin/git-bumpversion.mjs`, da collegare nel PATH come `git-bumpversion`); copre anche il rilascio del plugin Trinity |
| `chezmoi` | gestione dei dotfile con chezmoi (template, script, cifratura, multi-macchina) |
| `linear` | API GraphQL di Linear tramite la CLI `scripts/linear.py` |
| `readme` | scrive o riscrive il README di un progetto in stile essenziale (antirez): poche sezioni, comandi controllati sul codice |
| `adhd` | ideazione divergente in parallelo: più rami isolati con cornici cognitive diverse, poi punteggio, raggruppamento e approfondimento dei migliori; parte solo su invocazione dell'utente |
| `deep-research` | ricerca approfondita su più fonti con report finale citato (revisioni della letteratura, confronti tra tecnologie, analisi di mercato o di dati) |
| `mcp-builder` | guida alla creazione di server MCP in TypeScript o Python: progettazione dei tool, implementazione, test e valutazione (§8) |
| `mcp-debugger` | debug passo-passo (breakpoint, stack trace, variabili, espressioni) tramite il server MCP `debugger` (§7) |
| `terminal-browser` | browser reale nel terminale: apre una pagina in uno split accanto alla conversazione e pilota la tab aperta (snapshot, click, fill, eval) |

---

## 6. Comandi inclusi

In `commands/`, invocabili come slash command **namespaced** (`/trinity:<nome>`), così non 
collidono con i comandi locali del progetto:

| Comando | Funzione |
|---|---|
| `/trinity:reflect` | riflessione strategica sulla memoria Hindsight del progetto |
| `/trinity:promote` | promozione curata dei fatti dai bank di progetto al bank core |
| `/trinity:nota_del_giorno` | crea/aggiorna la nota del giorno col lavoro della sessione |
| `/trinity:dream` | audit della memoria (file-based + Hindsight) contro le daily note Obsidian, con report ad approvazione manuale |
| `/trinity:explain [cosa non è chiaro]` | rispiega l'ultima risposta o un punto non chiaro: problema in breve, esempio concreto, diagramma, soluzioni a confronto, domanda finale; sola lettura |
| `/trinity:issue-cycle` | ciclo senza presidio, una issue dopo l'altra: worktree → PR → semplificazione → verifica → review o loop di fix → pulizia → auto-merge se il repo lo prevede (`commands/script/review-gate.mjs`, che aspetta fino a circa mezz'ora i check richiesti come la CI) → rimozione del worktree con `5_remove-worktree` se la PR è mergiata → commento Linear |
| `/trinity:workflow:0_create-issue` … `5_remove-worktree` | flusso issue → worktree → PR → semplificazione → verifica → review → pulizia (vedi sotto) |

### Workflow issue → PR

| Step | Comando | Cosa fa |
|---|---|---|
| 0 | `0_create-issue <descrizione>` | crea la issue Linear |
| 1 | `1_create-worktree <source-branch> <issue-id...>` | branch `<prefix>/<base-name>` (es. `bug/ICH-72`, `improvments/ICH-97-98`) + worktree in `.claude/worktrees/` |
| 2 | `2_work-issue <issue-id...> [auto [review\|loop]]` | piano, implementazione, push e PR (senza merge); con `auto`, dopo l'ok al piano prosegue da solo con 2b, 2c, review o loop (default), pulizia dei worktree di review, auto-merge se il repo lo prevede e rimozione del worktree se la PR è mergiata (step 6 e 7 di `issue-cycle`) |
| 2b | `2_work-simplify <issue-id...>` | facoltativo: semplifica il codice della PR senza cambiarne il comportamento (riuso, semplificazione, efficienza, profondità) |
| 2c | `2_work-verify <issue-id...>` | facoltativo: esegue l'app e verifica end-to-end che la modifica funzioni, senza test né typecheck; verdetto PASS/FAIL/BLOCKED/SKIP. `2_work-simplify` lo propone solo se la PR cambia qualcosa che si vede eseguendo l'app, altrimenti scrive perché non serve |
| 3 | `3_independent-review <issue-id...> model=<modello> verify=<modello> [since=<sha>]` | review avversaria in sola lettura del codice della PR, con verify su un secondo modello; `model=` e `verify=` scelgono modello ed effort (es. `model=fable-xhigh verify=gpt-sol-high`, `model=gpt-sol-max verify=sonnet-low`; un modello senza livelli come Gemini Neon ignora l'effort), risolti da `commands/script/review-models.mjs`; con `since=<sha>` la review è mirata e legge solo i commit dei fix dopo quello SHA; poi chiede se fixare i finding. Pubblica sulla PR lo status `trinity/review` (verde senza `BLOCKER` o `HIGH` aperti) con `commands/script/review-gate.mjs` |
| 4 | `4_review-fix-loop <issue-id...> [round=N] [model=…] [model2=…] [lastcheck=…]` | due review in parallelo su worktree detached, fix in loop e round di verifica finale sul diff dei fix; di default `trinity:reviewer` su Fable effort xhigh con verify su DeepSeek Flash effort high, `litellm-bridge:reviewer` su GPT con verify su Sonnet e al massimo 3 round. Gli argomenti cambiano round (1-5), reviewer e verify delle due review e il modello del round di verifica, es. `round=3 model=fable-max,deepseek model2=gpt-sol-high,sonnet-max lastcheck=gpt-astra-max`, risolti da `commands/script/review-loop-models.mjs`. A fine loop pubblica lo status `trinity/review` con `commands/script/review-gate.mjs` |
| 5 | `5_remove-worktree <worktree-name>` | rimuove worktree e branch dopo il merge |

La procedura che il subagente reviewer segue negli step 3 e 4 sta in
`commands/workflow/subagents/review.md`: non è un comando da lanciare.

### `/trinity:dream` — audit della memoria

Command in due fasi che verifica se le memorie persistenti sono ancora valide,
usando le daily note Obsidian come fonte di verità (a loro volta verificate
sullo stato reale: config, file, comandi) e le trascrizioni delle sessioni
come fonte ausiliaria. Copre TUTTI i progetti: ogni directory
`~/.claude/projects/*/memory/` e ogni bank Hindsight (via REST, mai tool MCP).
Gira in modalità multi-agente: subagent Opus (alias `opus`, oggi Opus 5.5) per i task, Fable orchestratore
e controllore finale.

Uso:

1. `/trinity:dream` — genera `logs/dream/report-YYYY-MM-DD.md` con le azioni
   proposte (obsolete / da aggiornare / nuove da salvare / violazioni policy /
   mental model), ciascuna con checkbox, fonte e verifica sul campo.
2. Flagga `[x]` nel report le azioni che approvi (le non flaggate = respinte).
3. `/trinity:dream apply` — esegue SOLO le flaggate, marca gli esiti nel
   report (`→ FATTO` / `→ ERRORE`, rilanciabile senza duplicati), rigenera i
   mental model se ha toccato Hindsight e avanza la finestra in
   `logs/dream/state.json` (la finestra parte dall'ultimo audit applicato;
   primo giro: ultimi 14 giorni).

Guardrail eseguibili: `hooks/dream/dream-report-lint.sh` (wrapper che usa il Python
degli hook via `hs-python.sh`, logica in `dream_report_lint.py`) valida il report a fine
audit (ID, contatori, campi obbligatori per tipo) e in `apply` rifiuta le azioni
flaggate che alterano o ritirano una memoria senza verifica sul campo; ogni tipo
di azione ha una post-condizione riletta dopo l'esecuzione, e `→ FATTO` si
scrive solo se passa. Test: `python -m unittest discover -s hooks/dream -p 'test_*.py'`.

> **TODO**: creare un job schedulato (§11, System Scheduler su Windows) che
> lanci l'audit tutte le notti in headless (`claude -p "/trinity:dream"`),
> così al mattino il report è pronto da rivedere e flaggare.

---

## 7. Server MCP del plugin

Il `.mcp.json` nella root del plugin registra i server MCP che Trinity porta in **ogni**
progetto (sono file del plugin, non del singolo progetto):

| Server | Tipo | Cosa fornisce |
|---|---|---|
| `playwright` | stdio (node) | automazione browser headless (Playwright) |
| `ticktick` | http (remoto, `mcp.ticktick.com`) | task, liste, abitudini, focus record e countdown di TickTick |
| `excalidraw` | stdio (node) | canvas Excalidraw live — **disattivato**: entry tolta da `.mcp.json` (sotto come riattivarlo) |
| `obsidian_semantic_notes_vault` | http (`localhost:3002`) | accesso semantico al vault Obsidian — attivo, richiede l'app Obsidian in ascolto su :3002 |
| `debugger` | stdio (node, exe-free) | debug **autonomo** di Claude (mcp-debugger): breakpoint, step, variabili su Python/Ruby/JavaScript, 21 tool |
| `neovim` | stdio (node, exe-free) | pair-debugging sulla sessione **nvim-dap dell'utente** (fork `ichelema/mcp-neovim-server`): 21 tool `dap_*` + 18 `vim_*` |
| `linear` | http (remoto, `mcp.linear.app/mcp`) | issue, progetti e cicli di Linear: 53 tool `mcp__linear__*` sul workspace `Ichelema` |

`playwright` gira dal pacchetto `@playwright/mcp` installato da mise
(`"npm:@playwright/mcp" = "latest"` in `~/.config/mise/config.toml`, gestito da
chezmoi): `scripts/bin/run-node.sh` lo trova con `mise where` e, se manca, ripiega sui
pacchetti globali del node. Un `mise upgrade` può richiedere una revisione di Chromium
nuova, che si scarica con:

```bash
mise x node -- node "$(mise where npm:@playwright/mcp)/node_modules/.mise/node_modules/playwright/cli.js" install chromium
```

Il server `hindsight` (memoria persistente, vedi §9) dal 2026-07-10 **non** sta più nel
`.mcp.json`: è registrato a **scope user** (`claude mcp add-json hindsight --scope user`)
come shim stdio `hooks/hindsight/mcp/hindsight-mcp-shim.sh`, che risolve il **bank
per-progetto** con la stessa `resolve_bank` degli hook (slug dal remote origin via
`CLAUDE_PROJECT_DIR`; repo Trinity o fuori git → core `trinity-project`), attende la
readiness del server e fa da ponte verso `http://127.0.0.1:8888/mcp/<bank>/` via
`mcp-remote` (node di mise, `npm install -g mcp-remote`), dietro
`hooks/hindsight/mcp/hindsight-mcp-filter.mjs`, che riduce le risposte di `recall` a
`id`, `fact_type`, `date` e `text` per risultato. Non aggiungere una seconda
definizione `hindsight` a scope project: due scope con lo stesso nome generano il warning
"Conflicting scopes" a ogni sessione.

`ticktick` e `linear` sono i due server **remoti**: nessuno dei due ha runtime
locale o processo da avviare, ma si autenticano in modo diverso.

`ticktick` è gestito da TickTick
(`https://mcp.ticktick.com/`, Streamable HTTP). Si autentica con un Bearer token letto a runtime da
`${TICKTICK_API_KEY}` — l'espansione delle variabili vale anche nei campi `url` e
`headers`, così il segreto **non** entra nel repo: va definito per-macchina (§10). Il
token si crea dal web di TickTick: avatar in alto a sinistra → *Settings > Account >
API Token*; se un giorno viene revocato o scade, si rigenera da lì (il Bearer non ha
refresh automatico). Copre task, liste, abitudini, focus record e countdown; le funzioni
avanzate di TickTick non sono esposte.

`linear` (dal 2026-08-08) usa invece **OAuth**, non un token nel file: alla prima
sessione lo stato è *Needs authentication* e va completato a mano con `/mcp`, che
apre il browser — l'agente non può farlo al posto tuo. Fatto una volta, espone 53
tool `mcp__linear__*` sul workspace `Ichelema`. L'endpoint corretto è
`https://mcp.linear.app/mcp` (Streamable HTTP); `/sse` è deprecato.

**`excalidraw` è disattivato**, insieme alla skill `excalidraw-skill`. L'entry non è in
`.mcp.json` perché lì non esiste un flag `disabled` (Claude Code lo ignora) e i server di
un plugin non hanno un interruttore globale, solo per progetto da `/mcp`. Per riattivarlo:
rimetti questa entry in `mcpServers` di `.mcp.json` e rinomina
`skills/excalidraw-skill/SKILL.md.disabled` in `SKILL.md`.

```json
"excalidraw": {
  "type": "stdio",
  "command": "${TRINITY_PLUGIN_DIR}/scripts/bin/run-node.sh",
  "args": ["${MCP_EXCALIDRAW_DIR}/dist/index.js"],
  "env": {
    "EXPRESS_SERVER_URL": "http://127.0.0.1:3000",
    "ENABLE_CANVAS_SYNC": "true",
    "LOG_FILE_PATH": "${TRINITY_PLUGIN_DIR}/logs/excalidraw.log"
  }
}
```

Oltre a questi, Claude Code
espone i propri MCP **built-in** (es. `claude-in-chrome`), non gestiti da Trinity.

### I due server di debug (dal 2026-07-28)

Sono **complementari**, con ruoli precisi:

- **`debugger`** — [mcp-debugger](https://github.com/debugmcp/mcp-debugger) 0.23.0,
  runtime exe-free in `${MCP_DEBUGGER_DIR}` (tarball npm estratto **escludendo**
  `dist/vendor/codelldb` che contiene .exe; debugpy in `pylib/` senza i binari di
  injection — si perde solo l'attach-per-PID Python). Claude debugga **in autonomia**:
  "trovami il bug in questo script" senza che l'utente abbia nulla di aperto. Ruby usa
  la gem `debug`/rdbg del ruby mise del progetto (primo avvio a freddo: può servire un
  retry su `ECONNREFUSED`). Dettagli e procedura di aggiornamento nel
  `README.md` dentro `${MCP_DEBUGGER_DIR}`.
- **`neovim`** — fork [`ichelema/mcp-neovim-server`](https://github.com/ichelema/mcp-neovim-server)
  dell'upstream [`bigcodegen/mcp-neovim-server`](https://github.com/bigcodegen/mcp-neovim-server)
  (dev in `D:/Sviluppo/Progetti`, runtime in `${MCP_NEOVIM_DIR}`): **pair-debugging** sulla
  sessione nvim-dap che guida l'utente — Claude ispeziona variabili, muove step e
  breakpoint attraverso l'RPC di Neovim, nvim-dap resta l'unico client DAP (zero
  conflitti). Si collega alla named pipe per-progetto
  `\\.\pipe\claude-debug-<basename cwd>` che la config nvim dell'utente crea con un
  autocmd (`VimEnter`+`DirChanged`); nel `.mcp.json` la pipe usa la forma `//./pipe/...`
  (i backslash si perdono al confine MSYS). Gotcha Windows: cwd di nvim, buffer e file
  debuggati devono stare **sullo stesso drive**, altrimenti i breakpoint restano
  pending; se rdbg muore con exit 1 controllare che `HOME` non punti a un drive
  assente (override WezTerm→chiavetta).

**Per esempio di utilizzo vedere il videp youtube**
https://youtu.be/cEPzAwb1ldU?si=YX44a7rfZnbnXM7q



---

## 8. Skill di terze parti (dentro `skills/`)

Dal 2026-07-31 i plugin Claude Code di **terze parti** non passano più dal marketplace
(`enabledPlugins` è vuoto). Dal 2026-10-01 non sono più nemmeno plugin separati in
`vendor/` con junction dedicate: le loro skill vivono **dentro il repo** in una
sottocartella di `skills/`, dichiarata in `.claude-plugin/plugin.json` (campo `skills`),
e si caricano nel namespace `trinity:*` con la stessa junction di Trinity (§2). Così
viaggiano con `git push/pull` e ogni macchina è allineata senza install per-macchina.

| Upstream | Versione | Dove | Cosa fa |
|---|---|---|---|
| [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) | 1.3.2 | `skills/mattpocock-skills/<skill>/` → `trinity:<skill>` (es. `trinity:tdd`) | 14 delle 27 skill di ingegneria (grilling, TDD, code review, domain modelling, spec/ticket flow): le sei che la skill `linear` cita, le sei che queste chiamano, `grill-me` e `setup-matt-pocock-skills`; 7 hanno `disable-model-invocation: true` e si usano solo come `/trinity:<nome>` |
| [zenbu-labs/terminal-browser](https://github.com/zenbu-labs/terminal-browser) (MIT) | 0.16.7 | `skills/terminal-browser/` → `trinity:terminal-browser` | browser Electron nel terminale: apre pagine in uno split accanto alla conversazione e le pilota con `terminal-browser action`; richiede il binario `terminal-browser` sulla macchina. Copia della variante `default` di `app/skills/`, perché `terminal-browser setup` collegherebbe la skill con symlink fuori dal repo |
| [anthropics/skills](https://github.com/anthropics/skills/tree/main/skills/mcp-builder) (Apache 2.0) | commit `719bc4d` | `skills/mcp-builder/` → `trinity:mcp-builder` | guida alla creazione di server MCP. La guida TypeScript copre l'SDK v2; la guida Python e `scripts/evaluation.py` usano l'API dell'SDK Python v1 (`mcp.server.fastmcp`, `streamablehttp_client`), rimossa nella v2: con quei file serve `mcp<2` |

Regole della copia:

- **copia manuale** dal tarball GitHub di `main`, solo le dir utili (`skills/`, `commands/`,
  `agents/`) più `README.md` e `LICENSE` upstream nella sottocartella; niente CLI, e2e, asset,
  metadati Codex (`agents/openai.yaml`), né `.mcp.json`.

---

## 9. Memoria Hindsight (server sulla VPS, multi-bank: core + bank per progetto)

### 9.1 Dove gira: server sulla VPS, PC solo client

Dal 2026-10-16 il server Hindsight (API, MCP, worker, Postgres `pg0`, Control Plane) gira **solo**
sulla VPS `infomaniak`. I PC (Windows e Linux) sono solo client: niente server né database delle
memorie in locale, raggiungono la VPS con un **tunnel SSH** (collegamento cifrato che fa comparire
sul PC le porte del server). Le memorie stanno in un posto solo: non si dividono tra macchine e non
servono dump/restore tra PC. **Nessun fallback**: se la VPS non risponde la sessione parte senza
memorie e l'hook lo dice.

```text
PC Windows / Linux                    VPS infomaniak (systemd --user)
Claude Code + hook Trinity
127.0.0.1:8888 ═══ tunnel SSH ══════► hindsight.service       API + MCP 127.0.0.1:8888
127.0.0.1:9999 ═══ (porta 22) ══════► hindsight-cp.service    Control Plane localhost:9999
niente server, niente Postgres        Postgres pg0 127.0.0.1:5432 (dentro hindsight.service)
                                      hindsight-backup.timer  dump giornaliero, ultimi 5
```

**Servizi sulla VPS.** Unit `systemd --user` in `~/.config/systemd/user/`, con linger attivo
(girano anche senza login). Non sono versionate: il loro testo è qui sotto.

| Unit | Cosa fa |
|---|---|
| `hindsight.service` | API + MCP (`hindsight-local-mcp`) su `127.0.0.1:8888`, **senza auth**: ascolta solo in locale. `Restart=always`; prima di partire verifica che `OPENAI_API_KEY` e `GEMINI_API_KEY` siano in `~/.zshenv` |
| `hindsight-cp.service` | Control Plane (`mise run control-plane`) su `localhost:9999` |
| `hindsight-backup.timer` | ogni giorno `mise run db-dump` in `~/backups/hindsight`; restano gli ultimi 5 dump (`HS_BACKUP_KEEP`) |

<details><summary>Testo delle unit</summary>

```ini
# ~/.config/systemd/user/hindsight.service
[Unit]
Description=Hindsight memory server (Trinity)
After=network-online.target

[Service]
# zsh legge ~/.zshenv, dove stanno le chiavi API: niente secondo file di segreti
# Fail-fast: senza chiavi il server partirebbe lo stesso e l'errore uscirebbe solo al primo retain
ExecStartPre=/usr/bin/zsh -c ': $${OPENAI_API_KEY:?manca OPENAI_API_KEY in ~/.zshenv} $${GEMINI_API_KEY:?manca GEMINI_API_KEY in ~/.zshenv}'
ExecStart=/usr/bin/zsh -c 'exec mise -C /Dati/AI/Claude/Trinity exec -- hindsight-local-mcp --host 127.0.0.1 --port 8888 --log-level info'
Restart=always
RestartSec=10
TimeoutStopSec=60

[Install]
WantedBy=default.target

# ~/.config/systemd/user/hindsight-cp.service
[Unit]
Description=Hindsight Control Plane (Trinity)
After=hindsight.service

[Service]
ExecStart=/usr/bin/zsh -c 'exec mise -C /Dati/AI/Claude/Trinity run control-plane'
Restart=always
RestartSec=10

[Install]
WantedBy=default.target

# ~/.config/systemd/user/hindsight-backup.service
[Unit]
Description=Dump giornaliero del DB Hindsight

[Service]
Type=oneshot
Environment=HS_BACKUP_DIR=%h/backups/hindsight
ExecStart=/usr/bin/zsh -c 'exec mise -C /Dati/AI/Claude/Trinity run db-dump'

# ~/.config/systemd/user/hindsight-backup.timer
[Unit]
Description=Dump giornaliero del DB Hindsight

[Timer]
OnCalendar=daily
Persistent=true
RandomizedDelaySec=30m

[Install]
WantedBy=timers.target
```

Attivazione: `systemctl --user daemon-reload && systemctl --user enable --now hindsight.service
hindsight-cp.service hindsight-backup.timer` (linger: `loginctl enable-linger`, una volta).

</details>

Gestione sulla VPS:

```bash
systemctl --user status hindsight hindsight-cp hindsight-backup.timer
systemctl --user restart hindsight
journalctl --user -u hindsight -f
```

- **Restore**: `mise run db-restore` (oppure `mise run db-restore -- file.dump`) ferma da solo
  `hindsight-cp` e `hindsight`, fa un dump di sicurezza e rifiuta se il DB ha scritture più recenti
  del dump (`--force` per procedere). Non riavvia nulla: poi `systemctl --user start hindsight hindsight-cp`.
- **Upgrade Python**: dopo `mise upgrade python` serve `mise run install-hindsight` e poi
  `systemctl --user restart hindsight`.

La configurazione del servizio (provider LLM/embedding/reranker, `control-plane`, `install-hindsight`,
`db-dump`/`db-restore`) è in **`mise.toml`**: è la fonte di verità del runtime Hindsight. Le chiavi del
server (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `VOYAGE_API_KEY`) stanno sulla VPS in `~/.zshenv`.

**Tunnel dai PC.** chezmoi mette `HINDSIGHT_SSH_TUNNEL=hindsight-vps` nell'env di
`~/.claude/settings.json` su ogni macchina tranne la VPS (template `.chezmoitemplates/claude-settings.json`
del repo dotfiles, blocco `{{ if not (index . "vps") }}`, cioè `vps = true` nel `[data]` di
`~/.config/chezmoi/chezmoi.toml` della VPS): sulla VPS gli hook parlano
direttamente col server. A ogni `SessionStart` `hindsight-ensure-up.sh`:

1. se l'MCP su `127.0.0.1:8888` risponde già, esce subito;
2. altrimenti, se la variabile c'è, apre in background
   `ssh -N -L 127.0.0.1:8888:127.0.0.1:8888 -L 127.0.0.1:9999:localhost:9999 hindsight-vps`
   (bind solo su `127.0.0.1`, così le porte non finiscono in LAN; con `ExitOnForwardFailure`
   ssh esce se la porta 8888 è già occupata);
3. attende l'MCP al massimo 40 s; se non arriva stampa *"Hindsight non raggiungibile …"* e i tool
   `hindsight/*` mancano nella sessione.

Il tunnel resta aperto anche dopo la chiusura di Claude: è innocuo, `ServerAliveInterval` lo chiude
se la connessione cade e la sessione successiva lo riapre. Il Control Plane si apre dal PC su
`http://localhost:9999`.

**Aggiungere un PC.** Ogni PC ha una chiave SSH sua, senza passphrase e ristretta al solo tunnel: se
rubata non apre una shell e non raggiunge Postgres, e si revoca togliendo la sua riga.

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/hindsight_tunnel -C "hindsight-tunnel@<host>"
```

Sulla VPS, in `~/.ssh/authorized_keys` (una riga per PC):

```text
restrict,port-forwarding,permitopen="127.0.0.1:8888",permitopen="localhost:9999",command="/bin/false" ssh-ed25519 AAAA... hindsight-tunnel@<host>
```

Sul PC, in `~/.ssh/config`:

```text
Host hindsight-vps
    HostName <IP della VPS>
    User ichelema
    IdentityFile ~/.ssh/hindsight_tunnel
    IdentitiesOnly yes
```

Poi `chezmoi update` (porta `HINDSIGHT_SSH_TUNNEL`). Verifica: `ssh hindsight-vps` si chiude subito
senza shell, e una nuova sessione Claude parte senza l'avviso.

**Copia dei backup fuori dalla VPS.** Il PC Linux, quando è acceso, scarica ogni giorno una copia
speculare dei dump: timer `--user` `hindsight-backup-pull.timer` (`OnCalendar=daily`, `Persistent=true`:
recupera i giri persi a PC spento) che lancia `rsync -a --delete hindsight-backup: ~/backups/hindsight-vps/`.
La chiave dedicata `~/.ssh/hindsight_backup` (voce `Host hindsight-backup` in `~/.ssh/config`) può
solo leggere la cartella dei dump:

```text
restrict,command="/usr/bin/rrsync -ro /home/ichelema/backups/hindsight" ssh-ed25519 AAAA... hindsight-backup@<host>
```

Se il PC Linux resta spento a lungo, la copia esterna invecchia.

**Chiavi API sui PC.** Filtro del recall, gate del retain e rerank multi-bank girano negli hook sul
PC: se riattivi recall/retain automatici, sul PC servono ancora `OPENAI_API_KEY`, `TYPESAFE_API_KEY`
e `VOYAGE_API_KEY`.

### 9.2 Bank, recall e retain

La memoria è organizzata a **due livelli** (dal 2026-06-12): un bank **CORE** condiviso
(`trinity-project`, le informazioni trasversali — preferenze utente, vincoli d'ambiente,
procedure di toolchain) e un **bank per progetto** isolato (le informazioni che hanno senso
solo lì e non devono inquinare gli altri progetti). Hindsight non ha ereditarietà nativa tra
bank: l'aggregazione la fanno gli hook client-side.

Il blocco `bank` di `hindsight.config.json` governa tutto:

```json
"bank": {
  "api_base": "http://127.0.0.1:8888/v1/default",
  "core_bank": "trinity-project",
  "retain_bank": "auto",
  "recall_banks": ["auto", "core"],
  "promote_exclude_banks": ["obsidian"]
}
```

- **`retain_bank`** (scalare, la scrittura ha un bersaglio): `auto` = slug del repo corrente
  (nome dal remote `origin`, fallback basename; fuori da git — o dentro il repo del plugin
  stesso — ricade sul core); `core` = il core; altro valore = nome bank letterale. Il bank si
  **auto-crea al primo retain**, zero provisioning.
- **`recall_banks`** (array, la lettura aggrega): fan-out **parallelo** sui bank risolti, fino
  a `recall_per_bank_candidates` candidati per bank (plugin: 6), poi dedup e rerank globale
  **voyage/rerank-2.5** via API Voyage (gli score di bank diversi non sono confrontabili tra loro),
  filtro sotto `recall_min_rerank_score` (**0.6** nel plugin, solo percorso multi-bank) e
  taglio a `recall_max_results_multibank` candidati (5 nel plugin). Se Voyage non risponde,
  il multi-bank segue la failover chain configurata; un marker (poi notificato dal failcheck) segnala i risultati senza
  `scores.reranker`. Il core entra **solo se listato**: `["auto"]` da solo = progetto totalmente
  isolato. Con un solo bank risolto il percorso è la singola POST di sempre; la soglia globale
  client non si applica, ma i floor `min_scores` server-side sì (bullet successivo).
- **Floor per-stadio `min_scores`** (hindsight-api ≥ 0.8.4): le chiavi
  `recall_min_semantic` / `recall_min_keyword` (cutoff retrieval-level, dentro i bracci SQL:
  un risultato tagliato da un braccio può rientrare dall'altro) e `recall_min_reranker` /
  `recall_min_final` (filtri post-rerank applicati dal server) viaggiano nel payload di
  recall e valgono per **entrambi** i percorsi, single- e multi-bank. Tutte `null` = nessun
  filtro; il plugin attiva `recall_min_reranker: 0.45`. Il debug log riporta per ogni
  memoria i punteggi per-stadio del server (`scores.{final,reranker,semantic,keyword}`)
  accanto allo `score` del rerank client multi-bank.
- **Filtro semantico post-recall**: ogni prompt normale esegue un recall **fresco**; non esiste
  una cache dei risultati né delle classificazioni. Dopo il cap dei candidati, i risultati con
  `scores.reranker >= recall_result_filter_threshold` (plugin: **0.8**) bypassano il classificatore.
  Gli altri vengono valutati insieme, in una sola chiamata a `gpt-5.6-luna`, come `high`, `medium`
  o `low`: gli `high` vengono iniettati automaticamente, i `low` scartati. Se ci sono sia `high`
  sia `medium`, entrano solo gli `high` e non viene fatta alcuna domanda.
- **Consenso per i `medium`**: quando non esistono `high`, i `medium` vengono salvati temporaneamente
  in un file isolato per hash di `session_id + cwd` (`recall_pending_ttl`: **900s**, directory
  per-utente protetta). Claude chiede: “Ho delle memorie che potrebbero essere utili, le vuoi usare?”.
  Un consenso naturale nel turno successivo le consuma e inietta una sola volta; una negazione o un
  nuovo prompt non consensuale elimina il pending. Il prompt breve di consenso viene gestito prima
  di `recall_min_prompt_chars` e non avvia un secondo recall.
- **Fail-open e debug**: se il classificatore non è disponibile (chiave mancante, timeout, errore HTTP
  o JSON/schema invalido), i candidati originali vengono iniettati con route `fail_open`, così un
  guasto del filtro non causa perdita silenziosa di memoria. Con `recall_debug_in_context: true`, il
  normale blocco memoria è sostituito da una diagnostica visibile nella conversazione con modello,
  conteggi, route e testo completo delle **sole memorie effettivamente iniettate**; `low` e `medium`
  non autorizzati non vengono mostrati. `debug_log_enabled` resta invece il log JSONL su disco.
- **Freshness del ranking**: il server applica una curva di recency exponential con emivita
  60 giorni (`HINDSIGHT_API_RECENCY_DECAY_*` in `mise.toml`, config server-globale): boost
  cappato a ±10%, fatti a 60 giorni neutri — i near-duplicate superati perdono contro la
  versione fresca a parità di rilevanza.
- **Retrocompat**: un `api_url` esplicito in un override (file o env) vince sul blocco bank e
  ripristina il comportamento single-bank. I tag (`claude-code`, `repo:`, `branch:`) restano
  invariati.

Per vedere su quali bank si risolve il progetto corrente (debug):

```bash
python hooks/hindsight/lib/hindsight_config.py --banks   # URL retain + recall risolti
```

**Ricette rapide** (override nel `hindsight.config.json` del progetto):

> **Nota:** la config del plugin ha `retain_enabled: false` — il retain automatico è
> **opt-in per progetto**: ogni progetto che vuole la memoria automatica deve abilitarlo
> esplicitamente con `{ "retain_enabled": true }`.

| Voglio… | Override |
|---|---|
| default (solo recall): legge progetto+core, retain disabilitato | nessuno (eredita il plugin) |
| abilitare il retain automatico (scrive sul bank del progetto, filtrato dal gate semantico) | `{ "retain_enabled": true }` |
| vedere in conversazione l'esito del gate a ogni retain | `{ "retain_debug_in_context": true }` |
| progetto totalmente isolato (non legge nemmeno il core) | `{ "bank": { "recall_banks": ["auto"] } }` |
| progetto che scrive direttamente sul core (niente bank proprio) | `{ "bank": { "retain_bank": "core" } }` |
| leggere anche il bank di un altro progetto | `{ "bank": { "recall_banks": ["auto", "NomeAltroBank", "core"] } }` |
| disattivare temporaneamente il filtro post-recall | `{ "recall_result_filter_enabled": false }` |
| mostrare in conversazione route e memorie iniettate | `{ "recall_debug_in_context": true }` |

Parametri principali del filtro: `recall_result_filter_model`,
`recall_result_filter_threshold`, `recall_result_filter_timeout`, `recall_pending_ttl`.
`recall_pending_dir` è un path trust-sensitive e non può essere sovrascritto dalla config di un
progetto; si configura solo nella base fidata del plugin o tramite env amministrata dall'utente.

**Gate semantico pre-retain (ICH-67).** Quando `retain_enabled` è `true`, il worker valuta
OGNI finestra prima della POST con una chiamata LLM a schema strict
(`lib/hindsight_retain_gate.py`), tre esiti: **`retain`** → salvataggio diretto e silenzioso;
**`skip`** → nessun salvataggio; **`uncertain`** → la POST pronta va in un pending (stessa
meccanica dei `medium` del recall: file per sessione, TTL 900s, consumo singolo) e l'istruzione
per Claude viaggia in `additionalContext` (canale nascosto di `UserPromptSubmit`): Claude
risponde al prompt corrente e, come ULTIMA cosa della risposta, chiede *"Vuoi che salvi questa
memoria? — …"*; la stessa domanda esce anche come `systemMessage` (visibile nel terminale, non
affidata al modello), così un sì al prompt successivo funziona anche se Claude la omette. Il sì
esegue la POST dall'hook recall, un no o un prompt qualsiasi la scartano (se la domanda non
compare nell'ultimo testo di Claude la notifica di scarto lo dice: *"domanda non posta da
Claude"*). Anti-duplicati: `document_id` derivato dal contenuto
della finestra (replay identici fanno upsert) e candidati semantici dai bank di lettura
passati al gate. Un errore tecnico del gate (timeout, chiave assente, output fuori schema) è
**fail-closed** (ICH-73): nessun salvataggio, un `systemMessage` non bloccante una sola volta
per sessione, e rollback del contatore `stop_count` così la prossima valutazione riprova su una
finestra che scivola di un solo turno. Secondo filtro (ICH-163): un `retain` di luna si salva
solo se TypeSafe Jev (`jev-latest`, chiave `$TYPESAFE_API_KEY`) conferma con F1 ≥
`retain_jev_threshold` (default 0,47), altrimenti `skip` con reason `jev_rejected`; Jev non viene
chiamato su `skip`/`uncertain`, e Jev irraggiungibile, in timeout o senza chiave è fail-closed
come il gate. Con `retain_debug_in_context: true` ogni valutazione
produce un blocco "## Hindsight retain debug" visibile in conversazione, speculare a
`recall_debug_in_context`. Il gate produce anche il **`context` descrittivo** del retain (una
riga di dominio invece della categoria secca `claude-code/<slug>`): non esiste più
un'estrazione di fallback via LLM — se il context manca, con esito `retain` o `uncertain`, la
POST va comunque in pending e Claude propone una riga di dominio nella domanda (*"Salvo questa
memoria con context «…»? (sì / no / context: …)"*); al prompt successivo `sì` salva col
context risolto in catena (gate → proposta di Claude nel transcript → riga repo/branch), `no`
scarta, `context: <testo>` salva col context indicato. Lo scarto per prompt nuovo è visibile
(*"Hindsight: memoria in attesa scartata — …"*); se la POST del sì fallisce (bank giù) il
pending viene rimesso in attesa e l'avviso invita a rispondere di nuovo sì. Il content della fetta non porta più
l'header Timestamp/CWD/Session — quei valori vivono nei metadata. Parametri:
`retain_gate_model`, `retain_gate_timeout`, `retain_jev_enabled`, `retain_jev_threshold`,
`retain_jev_timeout`. Il lato agente (retain MCP proattivo): il formato
di `mcp__hindsight__retain` (content/context/tags) in `core-behavior.md` è iniettato a ogni
sessione, mentre le regole "Retain a fine task" sono iniettate solo dove `retain_enabled` è
`false` (col gate attivo produrrebbero salvataggi doppi). Stesso criterio per il recall: le regole
"Recall a inizio task" (marker `RECALL:manual`) sono iniettate solo dove `recall_enabled` è `false`,
perché con l'hook attivo le memorie arrivano già a ogni prompt.

**Retain differito: al prompt successivo, senza coda (ICH-86).**
Nessun hook `Stop`: il turno si valuta al prompt successivo, coi dati del payload di quel prompt
(`session_id`, `cwd`, `transcript_path`). `hindsight-recall.sh` delega tutto il lato retain al
worker (`hindsight-retain-worker.py:retain_at_prompt`, l'hook ha solo poche righe di colla):
prima il *pickup* dell'esito del gate del prompt precedente, se non era arrivato in tempo
(outbox `hs-retain-outbox/<session_id>.out.json`; se porta la domanda del pending, mai mostrata,
il consenso di questo prompt si salta e la domanda esce ora); poi il consenso del pending
(`handle_retain_consent`, che risponde alla domanda precedente), in modo sincrono; poi il gate
differito in un **processo detached** (`hindsight-retain-worker.py --deferred <session_id>` →
`evaluate_deferred`) **parallelo al recall** — eredita l'`HOOK_INPUT` del prompt, scarta i
messaggi utente in coda al transcript (il prompt appena inviato) e valuta la finestra del turno
completato: `retain` → POST silenziosa, `uncertain`/context mancante → pending + istruzione in
`additionalContext` (la domanda chiude la risposta successiva); l'outbox si scrive **solo se c'è
qualcosa da mostrare** (domanda, avviso, debug). L'hook intanto fa il recall e al momento
dell'emit aspetta l'outbox solo fino a **3 s** dal suo avvio (`gate_output`, che smette subito se
il processo è uscito senza outbox; gate tipico ≈ 3-5 s, quindi la domanda di solito esce nello
stesso prompt): se il processo non ha finito l'hook esce comunque, nulla viene ucciso né perso, e
l'esito viene raccolto al prompt successivo (eventi debug `retain_deferred` `carried_over` /
`picked_up`) — niente stallo del prompt in attesa di gate + POST. L'ultimo turno di una sessione
non ha un prompt dopo e non viene valutato, senza lasciare file. Un turno non finito (prompt
accodato mentre Claude lavora, o turno interrotto con Esc) si salta senza far avanzare il
contatore e rientra nella finestra successiva (`retain_skip` `turn_incomplete`). Il throttling: `stop_count`
(nome storico) avanza di uno per prompt valutato, cadenza `retain_every_n_turns`; con
`HS_RETAIN_FORCE` (force) non avanza. Con `retain_enabled: false` non parte nessun processo:
nessun transcript letto, nessun LLM, nessuna POST.

**Promozione progetto → core (curata, mai automatica).** Il funnel è scan → triage LLM
(`promote_model`, gpt-5.6-luna: *"resterebbe utile su un progetto completamente diverso?"*) → review umana →
move: comando **`/trinity:promote`**, meccanica in `hooks/hindsight/ops/hindsight-promote.py`.
Il move ritiene l'`original_text` sul core (con strip dei tag `repo:`/`branch:`, che nello
scope all_strict impedirebbero la fusione cross-repo) e cancella il documento dal bank
progetto. Lo stato (revisionati, anche respinti, + cache dei verdetti triage) è in
`logs/promote-state.json`. Lo scan+triage si lancia a mano:
`python hooks/hindsight/ops/hindsight-promote.py --triage` (nessun job schedulato).

**Override della config per-progetto.** I parametri runtime degli hook (budget, tag, 
`recall/retain_enabled`, timeout, …) stanno in **`hindsight.config.json` nella root del plugin**. 
Un progetto può personalizzarli mettendo un proprio `hindsight.config.json` **nella sua root**: 
il loader fa un **merge a strati** — DEFAULTS → config del plugin → config del progetto → env — 
quindi il file del progetto sovrascrive **solo** le chiavi che contiene (anche una sola riga), 
ereditando il resto dal plugin. I valori **dict** (come `bank`) fanno merge a un livello: un 
override parziale non cancella le chiavi non menzionate. Esempio (`<progetto>/hindsight.config.json`):

```json
{ "retain_enabled": true, "bank": { "recall_banks": ["auto"] } }
```

**Failcheck dei retain falliti.** Il retain non aspetta il risultato: la valutazione è
differita al prompt successivo (vedi sopra) e la POST è comunque asincrona lato server.
Se l'estrazione LLM fallisce (es. credito OpenAI esaurito), la
memoria **non viene salvata** senza che nessuno se ne accorga. L'hook `hindsight-failcheck.sh`
(terzo hook di `UserPromptSubmit`) interroga l'endpoint `/operations?status=failed` su tutti
i bank (retain + recall) a ogni prompt, deduplicando le notifiche via state file `$XDG_CACHE_HOME/trinity/hs-failcheck-seen.json`
con finestra di 24h. Le failed vengono classificate in due categorie: **retain falliti**
(perdita di memoria — critici) e **task di mantenimento falliti** (consolidation,
refresh_mental_model — si auto-recuperano al ciclo successivo). L'avviso arriva come
`additionalContext` nel contesto del modello. Controllato dal flag `failcheck_enabled` (di
default `true`, indipendente da `recall_enabled`/`retain_enabled`).

**Mental model — iniezione a SessionStart.** Dal 2026-12-24 le pagine di inizio sessione le dà la mod
`hindsight-mod` (repo `ichelema/hindsight-mod`, opzione `knowledge_page_mode: live`) e
`hindsight-mm-inject.sh` è **spento** con `mental_models_inject_on_start: false`. I due non vanno mai
accesi insieme: il modello riceverebbe due blocchi. Per tornare indietro: prima `knowledge_page_mode: off`
in `/config` e nel template chezmoi di `settings.json`, poi `mental_models_inject_on_start: true`. Dove la mod non è installata le sessioni non
ricevono pagine. Il resto di questa sezione descrive l'hook spento.

Oltre al recall real-time per prompt, Hindsight
inietta all'avvio di una sessione nuova (`startup`) i **mental model** del bank del progetto via `hindsight-mm-inject.sh`:
riassunti tematici generati interrogando il bank con query predefinite, che danno al modello
un profilo costante dell'utente e del progetto senza aspettare che il recall lo ricostruisca
dal flusso dei prompt. Il plugin ne definisce tre in `hindsight.config.json` → `mental_models`:

| id | Cosa sintetizza |
|---|---|
| `user-profile` | ruolo, preferenze strumenti/linguaggi, stile comunicazione, ambiente di lavoro |
| `project-conventions` | shell/path, gestione pacchetti, regole git, sicurezza, posizione file test |
| `recurring-learnings` | bug ricorrenti, workaround, lezioni apprese sul campo, criticità toolchain |

`mental_models_inject_on_start` e `mental_models_inject_ids` nel config del plugin
controllano quali vengono caricati: `recurring-learnings` resta nel bank ma non è nella lista.
Il token budget è `mental_model_max_tokens` (plugin: 1024): vale solo alla creazione (`seed`),
un mental model esistente tiene il valore impostato sul server.

Ogni sessione inietta i mental model del bank del **proprio** progetto, mai quelli del core: la
sorgente è `mental_model_inject_banks` (default `["auto"]`), e `auto` ricade sul core solo dentro
Trinity e fuori da git. Con più bank nella lista, ogni id arriva dal primo bank che lo ha. La
chiave è regolabile solo da config plugin/utente/env (trust boundary, non dal config di progetto).

Un progetto definisce i suoi mental model nel blocco `mental_models` del proprio
`hindsight.config.json` e li crea nel suo bank con `seed`, lanciato dalla directory del progetto.
Se il progetto non imposta anche `mental_models_inject_ids`, l'hook li inietta tutti: gli id
scelti dal plugin si riferiscono ai modelli del plugin e nel bank del progetto possono mancare.

Verifica: `bash hooks/hindsight/tools/hindsight-check.sh` (sezione 16), lanciato **dal repo del
plugin** — valida forma di `mental_model_inject_banks` e seed/show sul bank core. Il check è la
diagnostica live (server, endpoint, hook end-to-end: sezioni 1-9, 11, 16, 17); i test unit puri
vivono in `hooks/hindsight/test_*.py` (`python -m unittest`, senza server — ICH-99).

---

## 10. Setup per-macchina (valori machine-specific)

Il plugin non contiene path hardcoded: i valori che cambiano da macchina a macchina vengono 
da **variabili d'ambiente** nell'env utente di `~/.claude/settings.json`.

Quel file **non si edita a mano** e **non è più in questo repo**: dal 2026-10-01 lo genera
chezmoi dal repo dotfiles (`ichelema/dotfiles`), con due file (dal 2026-10-03):

- **`.chezmoitemplates/claude-settings.json`** — il template con tutto il contenuto. Le parti che
  cambiano per OS (env, path, `statusLine`, `model`) stanno in blocchi `{{ if eq .chezmoi.os "windows" }}`;
  quelle che cambiano per singola macchina in blocchi condizionali (es. `HINDSIGHT_SSH_TUNNEL`,
  assente solo sulla VPS: `{{ if not (index . "vps") }}`, flag `vps = true` nel config chezmoi della VPS).
- **`dot_claude/modify_settings.json`** — un *modify-template* (chezmoi gli passa il file attuale e
  scrive ciò che restituisce): parte dal template e ci rimette `model`, `modelSettings` e `fastMode`
  del file attuale, così modello, effort e fast mode scelti in sessione sopravvivono ad `apply`. Se
  il risultato coincide col file attuale, lo lascia com'è.

Flusso: modifica il template → push/pull → `chezmoi apply` (o `chezmoi update`) su ogni macchina.
Tutte le altre chiavi si cambiano **nel template**: `apply` riscrive il file a partire da lì.
`TRINITY_PLUGIN_DIR` sta nel blocco env di ogni OS.

Le variabili qui sotto vanno quindi nel **blocco env dell'OS** di
`.chezmoitemplates/claude-settings.json` (estratto):

```text
  "env": {
{{- if eq .chezmoi.os "windows" }}
    "OBSIDIAN_VAULT": "d:/obsidian/sinapsi",
    "OBSIDIAN_VAULT_NAME": "sinapsi",
    "MCP_EXCALIDRAW_DIR": "d:/msys64/home/sphynx/.local/opt/mcp_excalidraw",
    "MCP_DEBUGGER_DIR": "d:/ai/tools/mcp-debugger",
    "MCP_NEOVIM_DIR": "d:/ai/tools/mcp-neovim-server",
    "TRINITY_PLUGIN_DIR": "D:/AI/Claude/Trinity"
{{- else }}
    "OBSIDIAN_VAULT": "/Dati/Obsidian/Sinapsi",
    "OBSIDIAN_VAULT_NAME": "sinapsi",
    "MCP_EXCALIDRAW_DIR": "/home/ichelema/.local/opt/mcp_excalidraw",
    "MCP_DEBUGGER_DIR": "/Dati/AI/tools/mcp-debugger",
    "MCP_NEOVIM_DIR": "/Dati/AI/tools/mcp-neovim-server",
    "TRINITY_PLUGIN_DIR": "/Dati/AI/Claude/Trinity"
{{- end }}
  },
```

`MCP_EXCALIDRAW_DIR` serve al server MCP `excalidraw`: punta a uno
strumento esterno installato **fuori dal repo**: definiscila col path locale
dell'installazione. Su un'altra macchina (o su Linux) il path cambia. Senza questa variabile il server non parte (warning
in avvio, resto invariato); serve solo se riattivi `excalidraw`, disattivato di default.

Su un'altra macchina con lo stesso vault sincronizzato in un path diverso, basta cambiare il 
valore (es. su Linux `"/Dati/Obsidian/Sinapsi"`). La variabile la leggono l'hook 
`excalidraw-to-obsidian.rb` e la skill `obsidian` (con `echo "$OBSIDIAN_VAULT"`). La versione MSYS 
del path si ricava con `cygpath -u`, non serve una variabile separata.

| Cosa | Come è risolto |
|---|---|
| root del progetto | `${CLAUDE_PROJECT_DIR}` (gli hook la ricevono da Claude Code) — già automatico |
| root del plugin | `${CLAUDE_PLUGIN_ROOT}` — già automatico |
| vault Obsidian | `${OBSIDIAN_VAULT}` / `${OBSIDIAN_VAULT_NAME}` — **da definire per-macchina** |
| root di questo repo | `${TRINITY_PLUGIN_DIR}` (per i comandi delle skill) — **per-macchina**, nel blocco env dell'OS di `.chezmoitemplates/claude-settings.json` (repo dotfiles) |
| tunnel Hindsight (§9.1) | `${HINDSIGHT_SSH_TUNNEL}` — host SSH della VPS (`hindsight-vps`), **solo sui PC**; sulla VPS non va impostata (nel repo dotfiles: `.chezmoitemplates/claude-settings.json`, blocco `{{ if not (index . "vps") }}`) |
| token TickTick (§7) | `${TICKTICK_API_KEY}` — **da definire per-macchina**, ma nell'**env utente**, non qui: è un segreto (Windows: `SetEnvironmentVariable(…, "User")`; Linux: `~/.profile`) |
| server MCP excalidraw | `${MCP_EXCALIDRAW_DIR}` — **da definire per-macchina** (path dello strumento esterno; serve solo se riattivi il server, disattivato di default) |
| server MCP debugger (§7) | `${MCP_DEBUGGER_DIR}` — **da definire per-macchina** (installazione exe-free di mcp-debugger, fuori dal repo) |
| server MCP neovim (§7) | `${MCP_NEOVIM_DIR}` — **da definire per-macchina** (deploy del fork mcp-neovim-server, fuori dal repo; il sorgente sta in `D:/Sviluppo/Progetti`) |


---

## 11. Job schedulati

I job girano su Windows via **System Scheduler (Splinterware)**.

### 11.1 Windows — System Scheduler

Tre job girano in background via **System Scheduler (Splinterware)**, lo scheduler a
icona nella tray di Windows. Non sono hook Claude Code: girano indipendentemente dalla
sessione, secondo una cadenza configurata nella GUI del programma. Ogni job segue la stessa
struttura a tre livelli:

```
System Scheduler (orario programmato)
  └─ <nome>-scheduled.cmd     ponte Windows → MSYS2 (imposta MSYSTEM, HOME, PATH)
       └─ <nome>-scheduled.sh  wrapper: log, gestione alert, exit code
            └─ mise run <task>  dà Ruby/Python giusti + env TLS proxy aziendale
```

Il `.cmd` è necessario perché System Scheduler è un eseguibile Windows puro: non può lanciare
direttamente uno script MSYS2 senza che qualcuno prima imposti l'ambiente UCRT64. Il `.sh`
gestisce log (una riga JSON per run), alert via Notepad e codici d'uscita standard (`0` = OK,
`10` = novità).

| Job | Cartella | Cadenza | Cosa fa |
|---|---|---|---|
| `nb-auth-refresh` | `scheduler/notebooklm/` | ogni 15–20 min | Rinnova i cookie di sessione di `notebooklm-py` (`__Secure-1PSIDTS`) prima che scadano. Dopo 3 fallimenti consecutivi apre un alert con le istruzioni per rigenerare i cookie SID di base |
| `nb-check` | `scheduler/check_update_notebooklm/` | settimanale | Controlla PyPI: nuova versione di `notebooklm-py` rispetto a quella installata in `D:/AI/tools/notebooklm`. Baseline = versione installata (dal dist-info locale). Nota: la versione corrente viene da GitHub (`main`, exe-free); l'alert si attiverà quando PyPI raggiungerà la stessa versione |
| `yt-check` | `scheduler/check_update_yt_extract/` | settimanale | Controlla GitHub (`/releases/latest`, fallback `/tags`): nuova versione del plugin `yt-extract` rispetto al clone locale `D:/AI/tools/claude-code-youtube-extract`. Baseline = prima riga `## [X.Y.Z]` del `CHANGELOG.md`. Ricorda: dopo ogni `git pull` va riapplicata la patch `run_ytdlp()` (exe-free) |

**Alert**: quando un job trova qualcosa da segnalare, scrive `*-ALERT.txt` nella sua cartella
e lo apre in Notepad. Quando non c'è più nulla, **rimuove** l'alert: la sola presenza del
file è un segnale affidabile. La variabile `*_NO_OPEN=1` evita l'apertura del Notepad nei
test manuali (es. `NB_NO_OPEN=1 bash scheduler/check_update_notebooklm/nb-check-scheduled.sh`).

**Configurazione comune in System Scheduler:**

| Campo | Valore |
|---|---|
| Event Type | `Run Application` |
| Application | path assoluto al `.cmd` della cartella del job |
| Parameters | *(vuoto)* |
| Working Dir | `D:\AI\Claude\Trinity` |
| State | `Minimized` o `Hidden` |

I dettagli di ogni job (campi esatti, note TLS/proxy, variabili override, test manuali) stanno
nel `README.md` della rispettiva cartella.

---

## 12. External Tools

Strumenti di **terze parti** usati accanto a Trinity ma che **non** fanno parte del plugin: vivono
fuori dal repo, si installano per-macchina e — a differenza dei plugin (§8) — non si caricano in
Claude Code, sono processi/proxy esterni.

### 12.1 Context Window Dashboard (analisi dei token del contesto)

Web app **locale** che analizza la **context window** di Claude Code: cosa entra in contesto e quanti
token costa, leggendo i **transcript reali** in `.claude/projects` (nessun dato finto). Una sola vista
"ciclo di vita" — la composizione pre-prompt più la timeline di ogni interazione — che si aggiorna
**live** mentre lavori. Non riduce i token, li _analizza_ soltanto;
gira come processo esterno e non fa parte del plugin.

| Voce | Valore |
|---|---|
| Cartella | `D:/AI/Claude/Dashboard Context Window` |
| Stack | Ruby + Roda + Puma (backend) · Mithril + Vite (frontend) · mise |
| Dati | transcript JSONL in `.claude/projects` (`CLAUDE_DIR`, default `D:/msys64/home/Sphynx/.claude`) |
| Runtime | Ruby 4.0.7 (mise) · Node lts · Mithril 2.3.6 |
| Porte | Puma `:9292` (API + build) · Vite dev `:5173` (proxy `/api` → `:9292`) |

#### Cosa mostra

- **Before you type anything**: composizione del contesto pre-prompt (system prompt, memoria
  `MEMORY.md`, descrizioni skill, tool MCP, `CLAUDE.md`, output hook) — token **misurati** da disco e
  dal transcript, **stimati** ed etichettati dove interni a Claude Code.
- **Per ogni prompt**: timeline reale degli eventi (tool call, file read, output, risposte di Claude,
  subagent, hook), con totali per categoria You/Files/Output/Claude/Hooks/Subagent.
- **Contesto vs limite del modello** (Opus/Sonnet 4.x → 1M, letto da `message.model`), **sparkline**
  dell'andamento, **pannello Inspect** (input/output di ogni elemento) e un **player** che ripercorre la
  sessione dall'avvio con scrub.
- Aggiornamento **live** via polling 2s finché la sessione è viva.

#### Installazione (prima volta)

```bash
cd "D:/AI/Claude/Dashboard Context Window"
mise run setup     # bundle install (gem: roda, puma, rackup, json) + npm --prefix web install (mithril, vite)
```

I task `mise` (in `mise.toml`): `setup` · `dev` · `api` · `web` · `build` · `serve`. Lanciali **dalla
shell con `mise activate`** (lì `ruby` → 4.0.7, `node` → lts).

#### Sviluppo (hot reload)

Due processi: Puma serve le API su `:9292`, Vite serve il frontend su `:5173` con HMR e fa **proxy** di
`/api` verso Puma.

```bash
mise run dev       # avvia Puma :9292 e Vite :5173 insieme → apri http://localhost:5173
# oppure, in due terminali separati:
mise run api       # solo backend  → http://localhost:9292
mise run web       # solo frontend → http://localhost:5173
```

In sviluppo apri sempre **:5173** (non :9292): è Vite che serve i sorgenti non buildati e inoltra le API.

#### Build di produzione (bundle del frontend)

```bash
mise run build     # = npm --prefix web run build  →  vite build
```

Emette il **bundle statico** in `web/dist/`: `index.html` + `assets/index-*.js` e `assets/index-*.css`
(con content-hash, minificati). È ciò che va in produzione; `web/dist/` è git-ignored e si rigenera a ogni
build. Roda lo serve da questa cartella (costante `App::DIST` in `app/app.rb`).

#### Produzione (porta singola)

In produzione **un solo processo** Roda/Puma serve sia la SPA buildata sia le API, sulla stessa origine
`:9292` (niente Vite, niente proxy):

```bash
mise run serve     # = build del frontend + Puma :9292 che serve web/dist + le API
# se web/dist è già buildato, basta avviare Puma:
bundle exec puma -p 9292        # legge config.ru → run App
```

Apri **http://localhost:9292**. Ferma con `Ctrl-C`. Se apri la root **senza** aver fatto la build, Roda
risponde con un avviso _"Frontend non buildato"_ (fallback in `app/app.rb`) invece della pagina.

| | Sviluppo | Produzione |
|---|---|---|
| Comando | `mise run dev` | `mise run serve` |
| Frontend | Vite `:5173` (HMR, sorgenti) | Roda serve `web/dist` |
| API | Puma `:9292` (via proxy) | Puma `:9292` (stessa origine) |
| URL da aprire | `http://localhost:5173` | `http://localhost:9292` |

API esposte: `/api/projects`, `/api/projects/:id/sessions`, `/api/context/:pid/:sid`,
`/api/timeline/:pid/:sid?after=N`, `/api/event/:pid/:sid/:index`.

> **Configurazione:** `CLAUDE_DIR` (in `mise.toml`, sezione `[env]`) decide quale cartella `.claude`
> analizzare. Porta diversa: `bundle exec puma -p 8080` (e in sviluppo aggiorna il `proxy` in
> `web/vite.config.js`).

> ⚠️ **Windows/MSYS2:** i task `web`/`build` usano `npm` e funzionano nella shell con `mise activate`
> (`npm` è quello di Node gestito da mise). Se invece `npm` crasha fuori da mise (il wrapper MSYS2 dà
> `std::bad_weak_ptr` sotto bash), bypassalo lanciando Vite con `node` diretto:
> `node web/node_modules/vite/bin/vite.js build` (dev: senza `build`, con `--root web`). L'anteprima nel
> pannello usa `.claude/launch.json` (config `dashboard`, Roda su `:9292`).

---

## 13. Modelli alternativi: LiteLLM

Claude Code punta di default all'API Anthropic. Per usare altri provider (GPT, DeepSeek, Gemini)
esiste un approccio attivo su questa macchina:

| Approccio | Quando usarlo |
|---|---|
| **LiteLLM proxy** | approccio corrente; GPT (ChatGPT Max OAuth) e DeepSeek; più semplice da mantenere |

---

### 13.1 LiteLLM proxy (porta 4000)

LiteLLM espone un endpoint OpenAI-compatible a `http://127.0.0.1:4000`. Claude Code ci punta
tramite launcher shell che impostano le variabili d'ambiente corrette prima di lanciare `claude`.

**File coinvolti** (fuori dal repo Trinity: dal 2026-10-01 li gestisce chezmoi nel repo dotfiles
`ichelema/dotfiles` — `dot_litellm/` per config e moduli, `dot_local/bin/` per i launcher; si
modifica il source chezmoi, poi `chezmoi apply`. `master-key.txt` è nel repo cifrata con age, `logs/` resta locale):

| File | Ruolo |
|---|---|
| `~/.litellm/litellm_config.yaml` | modelli, routing, `reasoning_effort` per tier |
| `~/.litellm/callbacks.py` | hook LiteLLM (pre-call, post-call) |
| `~/.local/bin/litellm-start-proxy.sh` | avvia il proxy via `litellm-proxy-run.py` |
| `~/.local/bin/litellm-claude.sh` | launcher Claude Code → modelli Anthropic via Claude Max (OAuth) |
| `~/.local/bin/litellm-gpt.sh` | launcher Claude Code → GPT/ChatGPT Max (OAuth) |
| `~/.local/bin/litellm-deepseek.sh` | launcher Claude Code → DeepSeek (dal 2026-06-19) |
| `~/.local/bin/litellm-kimi.sh` | launcher Claude Code → Kimi |

Gli alias Anthropic in `litellm_config.yaml` puntano agli ultimi modelli: `claude-opus` →
Opus 5.5, `claude-sonnet` → Sonnet 5.5, `claude-fable` → Fable 5.2, `claude-haiku` → Haiku 5.5;
`claude-opus-4-6` resta disponibile come voce separata.

Nel setup Windows descritto qui il DB di LiteLLM (database `litellm`) sta nel cluster Postgres
embedded `pg0` locale, che `litellm-start-proxy.sh` avvia da sé. Fino al 2026-10-16 lo stesso
cluster ospitava anche Hindsight; ora Hindsight gira sulla VPS (§9.1) e il suo vecchio DB resta lì
solo come copia di riserva, non aggiornata. Il cluster non va cancellato: serve a LiteLLM.

#### Il proxy su Linux (dal 2026-08-14)

Stessi file e stessi nomi, ma tre differenze da conoscere prima di mettere mano al
proxy su una macchina Linux. Config, moduli e launcher Claude arrivano con `chezmoi update`;
`litellm-proxy-run.py`, `litellm-start-proxy.sh` e `litellm-pg-ensure.py` invece sono
Windows-specifici e il `.chezmoiignore` dei dotfiles li esclude su Linux: lì restano le
versioni locali, da rifare per macchina.

**Il launcher Windows non gira su Linux.** `litellm-proxy-run.py` esiste per aggirare un
problema di console group di Windows: installa un guard sui CTRL_C e patcha
`subprocess.Popen` con `creationflags`, che su Linux solleva `ValueError: creationflags
is only supported on Windows platforms`. La versione Linux tiene **solo** la ragione per
cui quel launcher esiste — installare il ponte `/v1/responses` di TypingMind nell'app
FastAPI prima di servirla — e lascia cadere le contromisure Windows:

```python
from litellm.proxy.proxy_server import app
import responses_bridge
responses_bridge.install(app)
uvicorn.run(app, host=host, port=port)
```

Lanciare la CLI `litellm --config ...` **non** è equivalente: il proxy parte e i
`callbacks.py` funzionano, ma senza le rotte `/v1/responses` e `/img` TypingMind riceve
un flusso SSE che non sa parsare. Nella CLI non c'è modo di agganciare middleware: o il
launcher, o niente ponte.

> Contropartita: le migrazioni del DB, che la CLI applica allo startup, con uvicorn
> diretto non partono. Dopo un upgrade di `litellm` serve un singolo avvio con
> `litellm --config "$CONFIG_FILE"` per applicarle.

**Prisma non trova il suo query engine.** Prisma sceglie il binario dall'OpenSSL di
sistema: su Arch (3.6) cerca un `query-engine-debian-openssl-3.6.x` che per prisma 5.17
non esiste, e il proxy muore allo startup con `NotConnectedError: Not connected to the
query engine` — messaggio che non lascia intuire la causa. L'engine 3.0.x già scaricato
funziona, basta imporlo:

```bash
PRISMA_ENGINE="$(ls -1 "$HOME"/.cache/prisma-python/binaries/*/*/node_modules/@prisma/engines/query-engine-debian-openssl-3.0.x 2>/dev/null | head -1)"
[ -n "$PRISMA_ENGINE" ] && export PRISMA_QUERY_ENGINE_BINARY="$PRISMA_ENGINE"
```

**Cluster Postgres separato nel setup Linux qui descritto, non una garanzia universale.**
LiteLLM è configurato con un cluster utente in `~/.litellm/pgdata` sulla porta **5433**,
distinto dal pg0 (5432) che ospitava Hindsight prima del passaggio alla VPS (§9.1). Non è un servizio: lo avvia
`litellm-start-proxy.sh` se non risponde già, con `-k /tmp` perché la socket dir di
default `/run/postgresql` la crea solo il servizio systemd di sistema.
Verificare la configurazione effettiva per macchina: database distinti nello stesso
cluster non isolano lo shutdown.

Con questi tre pezzi a posto l'avvio è un comando solo:

```bash
~/.local/bin/litellm-start-proxy.sh    # Postgres + proxy + ponte TypingMind
```

**`callbacks.py` — perché è necessario per il recall Hindsight.**

Quando un hook `UserPromptSubmit` (hindsight-recall) ha qualcosa da dire al modello,
stampa un JSON con `additionalContext`. Claude Code prende quel testo e lo inserisce nella
request come messaggio **`role:system` inline**, mescolato tra i messaggi `user`/`assistant`:

```
request.messages = [
  { role: "user",   content: "domanda utente" },
  { role: "system", content: "## Hindsight persistent memory..." },  ← additionalContext
  { role: "user",   content: "..." },
  ...
]
```

Con **Anthropic diretto** questo funziona: l'API Anthropic accetta `role:system` inline senza
problemi e il modello vede il recall.

Con **ChatGPT via LiteLLM** il problema è a due livelli:

1. La catena interna LiteLLM `anthropic_messages → completion → responses` trasforma il
   formato Anthropic in quello OpenAI, conservando solo ruoli `user` e `assistant` e scartando
   i messaggi `role:system` inline.
2. Anche se passassero, i modelli ChatGPT rifiutano `role:system` inline con **HTTP 400**.

Risultato senza fix: recall Hindsight e skill-eval **sparivano silenziosamente** ogni volta
che si usava un modello ChatGPT.

**Soluzione:** la callback `SystemToInstructions.async_pre_call_hook` in `~/.litellm/callbacks.py`
si attiva prima che la request parta verso ChatGPT e fa questa trasformazione:

```
PRIMA                                    DOPO
─────────────────────────────────────    ────────────────────────────────────
request.system  (top-level)         ┐    request.instructions = <tutto il
request.messages[role:system] ...   ┘ →    contesto system unificato>
request.messages = [user, system,        request.messages = [user, assistant,
                    assistant, ...]                          ...]  ← solo questi
```

ChatGPT accetta `instructions` come campo nativo per il contesto di sistema. Con questo fix
recall Hindsight e qualsiasi altro `additionalContext` degli hook arrivano
correttamente al modello.

> **Dettaglio:** nel pre-call hook il campo `model` è ancora l'**alias** LiteLLM
> (es. `claude-gpt-5-5`), non il nome reale (`chatgpt/gpt-5.5`), perché il routing avviene
> dopo. Il match nella callback copre entrambi i prefissi: `claude-gpt-` e `chatgpt/`.

**Versioning di `callbacks.py` e del resto di `~/.litellm/`.** Config (`litellm_config.yaml`),
moduli Python (`callbacks.py`, `responses_bridge.py`) e relativi test non stanno più in questo
repo: dal 2026-10-01 sono gestiti da chezmoi nel repo dotfiles (`ichelema/dotfiles`,
`dot_litellm/`). Si modifica il source chezmoi, poi `chezmoi apply` e riavvio del proxy.
`master-key.txt`, `pgdata/` e `logs/` restano solo locali.

**Variabili d'ambiente comuni nei launcher:**

```bash
ANTHROPIC_BASE_URL="http://127.0.0.1:4000"
ANTHROPIC_AUTH_TOKEN="$LITELLM_MASTER_KEY"          # Bearer richiesto dalla discovery /v1/models
CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY=1        # attiva il picker /model per i modelli gateway
```

> **Gotcha:** Claude Code filtra la discovery mostrando solo modelli il cui id inizia con `claude`
> o `anthropic`. Gli alias LiteLLM devono rispettare questo prefisso (es.
> `claude-deepseek-flash-high`, `claude-gpt-5-5-high`) altrimenti non compaiono nel picker
> `/model`. Il nome upstream nel backend può essere qualsiasi (es. `deepseek/deepseek-flash`).

**Gestione dell'effort.** Claude Code invia l'effort via `/effort` nel campo
`request.output_config.effort`, che LiteLLM diretto non mappa automaticamente. Soluzione: un
alias per tier di reasoning per ciascun provider, ognuno con `reasoning_effort` fisso nel
`litellm_config.yaml`, e le variabili `ANTHROPIC_DEFAULT_SONNET/OPUS/HAIKU/FABLE_MODEL` nel
launcher per mappare i tier di Claude Code ai modelli giusti (`switchModelsOnFlag: true`).

`ANTHROPIC_DEFAULT_FABLE_MODEL` decide anche il modello del subagente `deep-reasoner`
(`model: fable`):

| Launcher | `deep-reasoner` usa |
|---|---|
| `litellm-claude.sh` | `claude-fable` (Fable 5.2) |
| `litellm-gpt.sh` | `claude-gpt-6-2-sol-xhigh` |
| `litellm-deepseek.sh` | `claude-deepseek-flash-max` |
| `litellm-kimi.sh` | `claude-kimi-k3-1-pro-max` |

I launcher rimappano l'intera sessione. Per un solo subagente su GPT dentro una sessione
Anthropic nativa c'è la mod `litellm-bridge` (chiave `litellm-model` nel frontmatter degli agenti, § 4):
manda al proxy `litellm_session_id` per l'affinità di cache del backend ChatGPT, lo stesso
meccanismo che il proxy applica da solo alle sessioni dei launcher leggendo `metadata.user_id`.

DeepSeek Flash (V4.1, build 1214) ha il reasoning sempre attivo e tre livelli di effort:
`claude-deepseek-flash-low`, `-high` e `-max`. Con DeepSeek LiteLLM scarta `output_config` e usa il
`reasoning_effort` dell'alias, quindi l'effort lo decide il suffisso, non `/effort`.

---


## Struttura del repo

```
Trinity/
├── core-behavior.md         comportamento iniettato al SessionStart
├── .mcp.json                server MCP (playwright, ticktick, obsidian; excalidraw disattivato — hindsight a scope user, §7)
├── mise.toml                env + task (servizio Hindsight della VPS, Control Plane, backup, benchmark, check)
├── commands/                slash command (/trinity:*)
├── skills/                  12 skill attive, più le 14 di mattpocock-skills/
├── hooks/
│   ├── hooks.json           registrazione hook (sostituisce "hooks" di settings.json)
│   ├── skill-eval/          suggerimento skill (skill-eval.pl + skill-rules.json/schema), non collegato a hooks.json
│   ├── bin/                  script helper: inject-*.sh, play-sound.sh, windows-toast.*
│   └── hindsight/           recall, retain, ensure-up (tunnel verso la VPS), failcheck, mental model, lib, mcp (shim per-progetto), ops, tools
│       └── benchmark/       benchmark embedding/reranker/recall (sviluppo)
├── scripts/                 script di servizio: bin/
├── scheduler/               3 job Windows schedulati: nb-auth-refresh · nb-check · yt-check
└── sound/                   notifiche audio
```
