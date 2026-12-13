---
name: github-pr-release
version: "3.0.0"
# prettier-ignore
allowed-tools: Bash(git switch:*), Bash(git pull:*), Bash(git log:*), Bash(git add:*), Bash(git commit:*), Bash(git tag:*), Bash(git push:*), Bash(git status:*), Bash(git diff:*), Bash(git bumpversion:*), Bash(gh repo view:*), Bash(gh release view:*), Bash(mise run:*)
description: >-
  Release e versionamento di un progetto: versione SemVer, CHANGELOG.md curato, commit atomici, tag
  annotato e GitHub Release con gh. Usala quando l'utente chiede una release, un bump di versione,
  il changelog o il tag, anche in poche parole, e per rilasciare il plugin Trinity. Per lavorare su
  una issue o su una PR di feature usa la skill linear.
---

# Release e versionamento

Porta un progetto da "ci sono modifiche" a "esiste una versione pubblicata": commit atomici →
changelog curato → numero → bump e tag → GitHub Release.

La parte meccanica la fa lo script `git bumpversion` (`scripts/bin/git-bumpversion.mjs` di Trinity,
collegato nel PATH come `git-bumpversion`): file di versione, sezione del changelog, commit, tag,
push e GitHub Release. Tu controlli il contenuto e chiedi le due conferme, sul numero e sulla
pubblicazione. Non fare a mano quello che fa lo script.

## Flusso

1. **Working tree pulito.** Se ci sono modifiche pendenti, trasformale prima in commit atomici
   seguendo [references/commit-triage.md](references/commit-triage.md).
2. **Parti dal branch di default aggiornato**, nel checkout principale e non in un worktree.
   Rilevalo, non assumerlo:

   ```bash
   BASE=$(gh repo view --json defaultBranchRef -q .defaultBranchRef.name)
   git switch "$BASE"
   git pull --ff-only origin "$BASE"
   ```

3. **Verifica.** `mise run check`, o il comando di test del progetto. Se non esiste alcun check,
   dillo all'utente invece di saltarlo in silenzio.
4. **Changelog.** Segui [references/changelog.md](references/changelog.md) per struttura e
   curatela: `[Unreleased]` contiene i cambi rilevanti dall'ultima versione, senza rumore. La
   release non passa da Linear: nessuna issue né PR per il bump, e nel changelog gli ID delle issue
   restano nudi (`ICH-14`). Se correggi il changelog, committa la correzione prima del passo 5: lo
   script vuole l'albero pulito.
5. **Numero, con conferma.**

   ```bash
   git bumpversion --dry-run
   ```

   Lo script non tocca niente e mostra: la versione attuale, i commit dopo l'ultimo tag divisi per
   tipo, il numero che propone e le voci di `[Unreleased]`. Se elenca dei motivi per fermarsi,
   risolvili e rilancia. Confronta il numero proposto con le voci (tabella «Scegliere la versione»
   di [references/changelog.md](references/changelog.md)): se non coincidono, proponi il più alto.
   Mostra all'utente il numero e il motivo e aspetta la sua conferma. Per il plugin Trinity leggi
   [references/trinity.md](references/trinity.md).

6. **Bump in locale**, con il numero confermato:

   ```bash
   git bumpversion 1.2.0
   ```

   Lo script scrive la versione nel file del progetto, sposta le voci di `[Unreleased]` sotto
   `## [1.2.0] - data`, crea il commit `chore(release): 1.2.0` e il tag annotato `v1.2.0`. Niente è
   ancora pubblico. Se il progetto ha un controllo su versione e changelog (una spec, un lint),
   eseguilo adesso.

7. **Checklist, poi pubblicazione con conferma.** Copia questa lista nella risposta e spunta ogni
   voce:

   - [ ] working tree pulito
   - [ ] test passati
   - [ ] versione nel codice = versione nel changelog = tag su HEAD
   - [ ] changelog con i cambiamenti importanti, senza rumore

   Se una voce fallisce, il bump va rifatto: per annullare un bump non ancora pubblicato servono
   `git tag -d v1.2.0` e la rimozione del commit di bump. Sono azioni distruttive: chiedi prima
   conferma all'utente, poi torna al passo che corregge il problema.

   Fin qui tutto è locale e procede senza chiedere. La pubblicazione invece rende pubblico il
   rilascio, e un errore pubblicato si corregge solo con un'altra release: mostra cosa verrebbe
   pubblicato (commit, tag e note) e aspetta un OK esplicito, anche se di solito pushi senza
   chiedere. Poi:

   ```bash
   git bumpversion --publish
   ```

   Lo script fa il push di branch e tag insieme e crea la GitHub Release `v1.2.0`, con la sola
   sezione della versione come note (senza `CHANGELOG.md`, con le note generate da GitHub). Se si
   ferma a metà, rilancialo: riparte da dove serve. Alla fine controlla con
   `gh release view v1.2.0` e, se il progetto ha una CI, segui la run del commit di bump.
