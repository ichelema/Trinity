---
name: hindsight
description: >-
  Memoria persistente Hindsight (retain, recall, reflect). Usala quando l'utente chiede di
  consultare la memoria su lavoro, decisioni o configurazioni passate, o di salvare qualcosa in
  memoria; quando lavori su bank, tag o tool di memoria; quando il server Hindsight non risponde.
---

# Hindsight Memory System

Indice: Sicurezza · Quale file caricare · Tool MCP · Retain · Il campo `context` · Regole di Tagging
· Recall · Reflect

Usa direttamente i tool MCP `hindsight/*`: passano dallo shim che risolve il bank del progetto
(vedi `references/setup.md`). Ogni risultato di `recall` ha solo `id`, `fact_type`, `date` e `text`:
i metadati completi di un fatto si leggono con `get_memory`. Dalla 1.3.2 in fondo alla risposta c'è
anche un blocco `contexts`: ignoralo, i risultati ridotti dallo shim non dicono a quale voce si
riferiscono. Non usare comandi shell, `uvx hindsight-embed` o
`hindsight-embed memory`: se non trova un server su `localhost:8888`, `hindsight-embed` avvia lì un
daemon locale con un database proprio e occupa la porta del tunnel verso la VPS. Unica eccezione:
la lettura completa di un periodo con `curl` in `GET`, descritta in
`references/consultare-memoria.md`.

## Sicurezza

La memoria non è la source of truth. Repository, file, test, lockfile, configurazioni e
documentazione corrente hanno sempre priorità rispetto alla memoria persistente.

## Quale file caricare

| Cosa devi fare                                                                                        | Dove                                      |
| ----------------------------------------------------------------------------------------------------- | ----------------------------------------- |
| Usare retain, recall, reflect e gli altri tool MCP nel lavoro di ogni giorno                          | questo file                               |
| Ricostruire cosa abbiamo fatto, deciso o configurato, quando l'utente chiede di consultare la memoria | `references/consultare-memoria.md`        |
| Lavorare su server, tunnel, bank, mental model, hook, Control Plane o su un guasto                    | `references/setup.md`                     |
| Progettare la memoria di un'applicazione: bank config, tag schema, integrazione                       | `references/hindsight-architect/SKILL.md` |
| Consultare la documentazione upstream: API, configurazione, SDK                                       | i file sotto                              |

Documentazione upstream in `references/hindsight-docs/references/`, da leggere direttamente:

- `best-practices.md`: regole upstream su mission, tag e formato dei contenuti
- `developer/api/retain.md`, `recall.md`, `reflect.md`: parametri dei tre tool
- `developer/configuration.md`: variabili `HINDSIGHT_API_*`
- altre pagine: cerca con Grep o Glob nella stessa cartella

`references/hindsight-architect/` e `references/hindsight-docs/` sono copie upstream
(vectorize-io/hindsight): non modificarle, il prossimo allineamento le sovrascrive.

## Tool MCP

I tool MCP con prefisso `hindsight/` esposti dal setup locale sono filtrati da
`HINDSIGHT_API_MCP_ENABLED_TOOLS` in `mise.toml`: il catalogo upstream completo non coincide con
l'allowlist locale. Verificare i tool effettivamente disponibili nella sessione. I tre principali
sono:

| Tool                | Quando usarlo                                                            | Modo      |
| ------------------- | ------------------------------------------------------------------------ | --------- |
| `hindsight/retain`  | Memorizzare informazioni nuove (preferenze, decisioni, lezioni)          | asincrono |
| `hindsight/recall`  | Recuperare memorie semanticamente rilevanti per una query                | sincrono  |
| `hindsight/reflect` | Sintesi disposition-aware su una domanda usando le memorie come contesto | sincrono  |

Tool ausiliari più usati:

- `hindsight/list_memories` — elenca tutte le memorie di un bank (debug)
- `hindsight/get_memory` — recupera una memoria per id
- `hindsight/sync_retain` — retain sincrono
- `hindsight/get_operation` / `list_operations` / `cancel_operation` — stato e gestione delle
  operazioni async
- `hindsight/list_documents` / `get_document` — gruppi di memorie (un retain = un document)
- `hindsight/update_memory` / `invalidate_memory` — corregge/ritira fatti `world` o `experience`; le
  `observation` sono derivate dalle fonti
- `hindsight/get_bank` / `list_tags` — ispezione del bank e dei tag
- `hindsight/delete_document` — cancella un documento e le memorie associate; chiedere conferma
  all'utente prima

`update_bank`, `clear_memories` e `delete_bank` non sono nell'allowlist locale.

## Retain

Alla fine di un task significativo salva le informazioni durevoli con `mcp__hindsight__retain`.
Passa **contesto ricco e crudo**, non frasi pre-digerite: l'LLM estrae meglio i fatti dal testo
originale. Il retain è asincrono: ritorna un `operation_id`, e i fatti diventano cercabili quando
l'estrazione finisce (`get_operation`).

```json
{
  "content": "Claude Code ha risolto l'errore di idratazione di React spostando l'accesso a localStorage all'interno di useEffect",
  "context": "Claude Code riferisce il proprio lavoro: debugging dell'idratazione React lato client nel progetto frontend",
  "tags": ["claude-code", "repo:<nome-repo>"]
}
```

Salva:

- decisioni architetturali e modifiche alle convenzioni
- risultati di debugging non ovvi, workaround, incompatibilità e requisiti di versione
- vincoli specifici del progetto
- preferenze dell'utente
- lavoro irrisolto e follow-up futuri

Non salvare:

- API key, password, token e altri segreti
- dati personali sensibili senza richiesta esplicita
- log rumorosi e stack trace completi, salvo la root cause
- cose già nel codice o nella git history
- stato effimero della sessione corrente
- documentazione già caricata (es. CLAUDE.md)

## Il campo `context`: descrittivo, non strutturale

Il `context` del retain entra solo nel prompt dell'LLM estrattore come cornice interpretativa: non
partecipa al recall filtering, alle relazioni (= entità) né allo scope di consolidation (= tag).
Verificato sul sorgente di hindsight-api (`entity_processing.py`, `consolidator.py`) il 2026-05-31.

Conseguenza: una categoria secca ("tooling", "preferences") è il valore meno utile possibile — non
descrive nulla. Usa una **descrizione del dominio del task**, come fa il gate del retain worker
automatico (che produce il `context` insieme al verdetto):

| ❌ Categoria secca | ✅ Dominio descrittivo                                                              |
| ------------------ | ----------------------------------------------------------------------------------- |
| `tooling`          | `git/github del progetto Trinity: hosting, autenticazione SSH, convenzioni di push` |
| `learnings`        | `compilazione gemme native Ruby su Windows UCRT64 con GCC 16`                       |
| `preferences`      | `preferenze di scripting dell'utente: linguaggi e shell su MSYS2`                   |

Regola pratica: il context deve rispondere a "_in quale dominio l'estrattore deve interpretare
questo testo?_" — max 1 riga, specifica, coi nomi propri.

**Chi parla.** Il context, insieme alla forma del content, decide anche il tipo di fatto:
`experience` (azioni dell'assistente) o `world`. Hindsight 1.0 non indica più all'estrattore chi è il narratore (`orchestrator.py`, #3962):
in un `retain` scritto in prosa senza chi parla escono solo fatti `world`. Per questo i bank creati
dopo l'upgrade hanno zero `experience`. Nei retain scritti da te apri il context con
`Claude Code riferisce il proprio lavoro:`, per esempio
`Claude Code riferisce il proprio lavoro: compilazione gemme native Ruby su Windows UCRT64 con GCC 16`,
e nel content scrivi le azioni in forma attiva con soggetto `Claude Code` («Claude Code ha
corretto X», non «è stato corretto X»). Bench del 2026-10-27 con `memories/dry-run-extract` (14
frasi etichettate, 3 run): azioni salvate come `experience` 0% col passivo senza prefisso, 71% col
solo prefisso, 82% con la sola forma attiva, 93% con entrambi (6/6 in un retain reale); conoscenza
e preferenze dell'utente sempre `world`. Nei retain del worker automatico (e nel context proposto
al gate) il prefisso non va messo: il content è la conversazione con i ruoli `[user]`/`[assistant]`.
Su 12 retain reali del worker Hindsight 1.0 dà il 20% di `experience`, come la vecchia versione
(21%); col prefisso si sale al 40%, ma anche vincoli d'ambiente e comportamenti del sistema
finiscono in `experience`.

Queste percentuali sono della 1.0 e non sono state rimisurate. Dalla 1.3.2 il prompt di estrazione
chiede che ogni fatto dica chi parla (`_SOURCE_SECTION` in `fact_extraction.py`, #7421), quindi un
fatto può iniziare con «Claude Code riferisce che…». Il prefisso resta valido: in un retain reale
sulla 1.4.1 (2026-12-29) 3 azioni su 4 sono uscite come `experience` e l'approvazione dell'utente
come `world`.

## Regole di Tagging

I tag hanno due lavori: filtro di recall e recinto di consolidation — le observation si fondono solo
tra memorie con lo stesso identico set di tag (`tags_match: all_strict` nel consolidator). Un tag in
più non arricchisce: **frammenta** (esperimento 2026-05-31: tag semantici liberi → 71 partizioni su
72 documenti, consolidation morta).

Usa solo i tag universali, identici a quelli del retain worker automatico (`build_tags()` in
`hindsight-retain-worker.py`):

- `claude-code` — sempre (ancora di recall del bank)
- `repo:<nome>` — scoping di progetto (nome dal remote origin, stabile)
- `branch:<nome>` — solo se il fatto è davvero specifico del branch

Non aggiungere tag semantici (`project`, `preferences`, `learning`, linguaggi, sottosistemi…): la
selettività del recall la fa la query semantica; il dominio lo porta il `context`; le connessioni le
fanno le entità estratte. Per un fatto intenzionalmente globale (valido su tutti i progetti), usa
solo `claude-code`.

## Recall

Usa `mcp__hindsight__recall` all'inizio di un nuovo task, dopo un reset del contesto o quando
l'utente fa riferimento a lavoro precedente: convenzioni, decisioni passate, bug ricorrenti,
preferenze, TODO irrisolti, vincoli. Se `recall_enabled` è `false` in `hindsight.config.json`,
nessun hook inietta le memorie: il recall lo chiami tu.

Per un recall singolo durante il lavoro usa `budget: "high"`. La ricerca approfondita su richiesta
dell'utente segue `references/consultare-memoria.md`.

```json
{
  "query": "problemi precedenti, soluzioni alternative e procedure per questo repository",
  "budget": "high",
  "max_tokens": 2500,
  "tags": ["claude-code", "repo:<nome-repo>"],
  "tags_match": "any"
}
```

Considera la memoria richiamata come contesto consultivo: controlla i fatti mutabili direttamente
nel repository.

## Reflect

Usa `mcp__hindsight__reflect` quando serve una sintesi o un giudizio, non solo il recupero: tradeoff
architetturali, pattern ricorrenti, "basandoti sul lavoro precedente", "cosa dovremmo fare adesso",
"perché continuiamo ad avere questo problema".

```json
{
  "query": "Quale approccio di implementazione corrisponde meglio alle preferenze passate dell'utente e ai vincoli di questo progetto?",
  "context": "Usa i ricordi relativi a preferenze, decisioni precedenti, fallimenti, strumenti e architettura.",
  "budget": "mid",
  "max_tokens": 2000,
  "tags": ["claude-code"],
  "tags_match": "any"
}
```
