# CHANGELOG.md — struttura, curatela e scelta della versione

Indice: Lingua · Struttura · Regole di curatela · Conversione da commit a voce di changelog ·
Scegliere la versione · Citare le issue Linear nel changelog

Il changelog è una lista **curata** dei cambiamenti rilevanti per utenti e
integratori del progetto. Non è una copia di `git log`: il lettore vuole
sapere cosa cambia per lui, non come è stato implementato.

## Lingua

Una sola regola vale per CHANGELOG, messaggi di commit (vedi
[commit-triage.md](commit-triage.md)) e titolo e descrizione delle Pull Request:

- **progetto tracciato con Linear** (esiste un progetto Linear per il repository;
  cercalo per nome con la skill `linear`): lingua di Git del progetto Linear, cioè
  la label di progetto `git:<xx>`; senza `git:` vale la lingua delle issue
  (`lang:<xx>`, italiano di default). Regola completa nella sezione "Lingua" della
  skill `linear`;
- **progetto non tracciato con Linear**: inglese.

Nel CHANGELOG la regola vale per le voci e per le note di migrazione; i titoli di
sezione standard (`Added`, `Changed`, `Fixed`…) restano in inglese. Se il progetto ha
già un CHANGELOG, le voci nuove seguono la lingua di quelle che ci sono, anche quando
è diversa dalla lingua di Git. La conversazione con l'utente resta invece nella sua
lingua. Gli esempi sotto sono di un progetto tracciato con Linear, in italiano.

## Struttura

```markdown
# Changelog

## [Unreleased]

## [1.2.0] - 2026-07-18

### Added
- ...

### Changed
- ...

### Deprecated
- ...

### Removed
- ...

### Fixed
- ...

### Security
- ...
```

## Regole di curatela

* Tenere `[Unreleased]` sempre in cima; a ogni release diventa la nuova
  sezione versionata e se ne ricrea uno vuoto. Lo fa `git bumpversion`, che
  aggiorna anche i link `[Unreleased]: …/compare/vX.Y.Z...HEAD` in fondo al
  file, se ci sono: non rinominare la sezione a mano.
* Date `YYYY-MM-DD`; versioni dalla più recente alla meno recente.
* Usare solo le categorie non vuote.
* Raggruppare più commit che producono lo stesso cambiamento in una voce sola.
* Descrivere l'**effetto per l'utente**, non i dettagli di implementazione.
* Rendere espliciti breaking change, migrazioni, deprecazioni e rimozioni.
* Omettere chore, refactor, test e modifiche interne senza effetto osservabile.

## Conversione da commit a voce di changelog

**Commit tecnico con effetto osservabile → riformulare per l'utente:**

```text
chore(eol): normalizza i fine-riga a LF
```

```markdown
### Changed
- Normalizzati i fine-riga a LF per rendere coerenti sviluppo e CI.
```

Se è solo una modifica interna senza conseguenze pratiche, ometterla.

**Documentazione nuova → Added:**

```text
docs: aggiunge la documentazione dei plugin e di Neovim utile per LLM
```

```markdown
### Added
- Aggiunta la documentazione sui plugin e sull'integrazione con Neovim.
```

**Fix con più dettagli tecnici → una voce sull'effetto:**

```text
fix(illuminate): evidenzia le occorrenze in azzurrino e riduce il delay
```

```markdown
### Fixed
- Migliorata l'evidenziazione delle occorrenze e ridotto il ritardo di aggiornamento.
```

**Refactor puro → omettere:**

```text
refactor(trouble): rimuove focus=false ridondante da <leader>kd
```

Omettere dal changelog, salvo che modifichi il comportamento osservabile.

## Scegliere la versione (Semantic Versioning)

`git bumpversion --dry-run` propone il numero dai tipi dei commit dopo l'ultimo
tag: `!` dopo il tipo o `BREAKING CHANGE:` nel corpo portano al `MAJOR`, un
`feat` al `MINOR`, il resto al `PATCH`. La proposta è un conteggio, non un
giudizio: controllala sulle voci accumulate in `[Unreleased]`, con questa
tabella.

| Contenuto di Unreleased | Bump |
|---|---|
| Breaking change, rimozioni, migrazioni obbligatorie | `MAJOR` (2.0.0) |
| Nuove funzionalità compatibili (`Added`, `Deprecated`) | `MINOR` (1.3.0) |
| Solo `Fixed`/`Changed`/`Security` compatibili | `PATCH` (1.2.1) |

In caso di dubbio tra MINOR e PATCH, chiedersi: "un utente deve cambiare
qualcosa o può fare qualcosa di nuovo?" Se sì → MINOR.

In caso di dubbio tra due livelli, proponi quello più alto e chiedi conferma:
una versione sovrastimata non rompe nulla, una sottostimata fa arrivare un
breaking change a chi si aspettava un fix.

### Prima della 1.0.0

In `0.y.z` il progetto è per convenzione "in sviluppo iniziale" e l'API non è
stabile. I breaking change si segnano bumpando il **MINOR** (`0.6.x` → `0.7.0`),
tenendo `1.0.0` per la prima release davvero stabile — altrimenti si arriverebbe
a `1.0.0` per un cambiamento qualsiasi, svuotando il significato della prima
major. Nel dubbio, breaking change in 0.x → bump MINOR. `git bumpversion` segue
la stessa regola e non propone mai la `1.0.0` da solo: la decide l'utente.

## Citare le issue Linear nel changelog

Gli ID issue rendono il changelog navigabile, ma vanno scritti **nudi**:

```markdown
### Fixed
- Corretto il parsing dei token scaduti (ICH-14).
```

Non anteporre `Fixes`, `Closes`, `Resolves`, `Refs` o le altre magic words:
Linear le riconosce nei commit e nelle PR, e su una release finirebbe per
ricollegare o richiudere issue già chiuse, attaccandole alla PR di release
invece che a quella che le ha davvero risolte.

Se un ID nel changelog viene comunque interpretato, `skip ICH-14` o
`ignore ICH-14` impedisce esplicitamente il collegamento automatico.
