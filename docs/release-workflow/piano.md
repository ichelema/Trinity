# Rilascio con gli agenti — piano

Scritto il 2026-12-13. Stato: **approvato dall'utente il 2026-12-13; fasi A, B, C ed F chiuse; la
release `v0.2.0` di notcursesruby è pubblicata il 2026-12-14, con la CI verde; la nota Obsidian è
nel vault**. Resta una sola voce aperta: il retain nel bank di notcursesruby (D5), affidato alla
prossima sessione di quel progetto dal suo `handoff.md`. Quando è fatto si spuntano D5 ed E3. Con
l'approvazione valgono anche le scelte S1–S7. P1 è chiuso.

La fase C è partita il 2026-12-14, dopo la chiusura del lotto 42 di notcursesruby (PR #78).

Fase F (gli altri progetti), aggiunta il 2026-12-13 e chiusa il 2026-12-14: fatti lo script,
ratacharm, hindsight-mod, ethereal e wt.

## Come usare questo file

- Leggilo per intero prima di riprendere il lavoro.
- Spunta una voce (`- [x]`) solo dopo averla terminata e verificata con il suo «Controllo». Accanto
  alla voce scrivi la prova: commit, comando o esito, e la data.
- Se un fatto scritto qui non coincide con lo stato reale (git, GitHub, file), vale lo stato reale:
  correggi il piano e dillo all'utente in una riga.
- Una scelta nuova o un cambio di perimetro spetta all'utente: chiedi, poi aggiorna «Decisioni».
- Aggiorna la riga «Stato» in cima a ogni fase chiusa.

## Obiettivo

L'utente aveva un workflow personale con git-flow, SmartGit e lo script `git bumpversion` (nota
Obsidian `⚛️Atomic/Mio workflow con Git e SmartGit.md`). Il piano porta lo stesso sistema nel lavoro
con gli agenti: stesso modo di numerare le versioni, di tenere il changelog e di creare i tag, in
ogni progetto. Il progetto di prova è notcursesruby.

## Dal vecchio workflow al nuovo

<!-- prettier-ignore -->
| Prima (git-flow + SmartGit) | Adesso (workflow Trinity) |
|---|---|
| `master` + `develop` | solo `master`: ogni PR passa CI e review prima del merge |
| start feature | `1_create-worktree` (branch `bug/ICH-n` o `improvments/ICH-n`) |
| commit nel branch | `2_work-issue`, commit con il tipo (`fix(scope): …`, `feat(scope): …`) |
| messaggio di squash `Fixed: …` | voce scritta nella PR, in `[Unreleased]` di `CHANGELOG.md` |
| finish feature | review e merge della PR |
| start release + `git bumpversion` | «rilascia» all'agente (skill `github-pr-release`) o `git bumpversion` a mano |
| file `VERSION`, tag `vX.Y.Z`, push | file di versione del progetto, tag `vX.Y.Z`, push, GitHub Release |

Tre livelli distinti, che restano tutti:

- **Tipo della issue** (Linear: bug, improvement): decide solo il prefisso del branch.
- **Tipo del commit** (`fix`, `feat`, `perf`, `docs`…): resta nella storia di git e serve allo
  script per proporre il numero.
- **Sezione del changelog** (`Added`, `Changed`, `Removed`, `Fixed`): è il testo per chi usa il
  progetto.

## Decisioni dell'utente (2026-12-13)

<!-- prettier-ignore -->
| N. | Punto | Deciso |
|---|---|---|
| D1 | Script | `scripts/bin/git-bumpversion.mjs` in Trinity, eseguito con Bun |
| D2 | Changelog | voce scritta nella PR in `[Unreleased]`; non si genera dai commit |
| D3 | Commit | Conventional Commits con il tipo, come oggi: nessun cambio |
| D4 | Numero | lo propone lo script dai tipi di commit dall'ultimo tag; l'utente conferma |
| D5 | `1.0.0` | solo su decisione dell'utente; in `0.x` un cambio incompatibile porta al MINOR |
| D6 | Quando | il rilascio parte su richiesta dell'utente; a fine fase l'agente lo propone |
| D7 | Tag | nasce solo al rilascio, sul commit di bump; mai per commit, PR o lotto |
| D8 | GitHub Release | sempre, in ogni progetto |
| D9 | Titoli del changelog | inglesi in ogni progetto; in notcursesruby si rinominano, il testo delle voci resta italiano |
| D10 | Lancio | «rilascia» all'agente oppure `git bumpversion` a mano; a mano lo script chiede il numero e poi la conferma per pubblicare |
| D11 | Trinity | resta senza `CHANGELOG.md`: solo bump e tag |
| D12 | Progetto senza file di versione | usa un file `VERSION` |

Regola dei numeri (D4, D5):

<!-- prettier-ignore -->
| Dall'ultimo tag è entrato | Numero | Esempio |
|---|---|---|
| un cambio incompatibile (`!` dopo il tipo, o `BREAKING CHANGE:` nel corpo) | MAJOR; in `0.x` MINOR | 1.4.2 → 2.0.0 |
| almeno un `feat` | MINOR | 0.2.0 → 0.3.0 |
| solo `fix`, `perf` o altro | PATCH | 0.2.0 → 0.2.1 |

## Scelte dell'assistente, da confermare con l'approvazione

- S1. Commit di bump uguale in ogni progetto: `chore(release): X.Y.Z`. Trinity oggi usa
  `chore(plugin): bump X.Y.Z`.
- S2. La task `mise run release` di Trinity (`mise.toml:381`) sparisce: la sostituisce lo script.
- S3. Senza `CHANGELOG.md` (Trinity) le note della GitHub Release le genera GitHub
  (`gh release create --generate-notes`).
- S4. Le voci restano nella lingua che il changelog ha già (notcursesruby: italiano, anche con i
  commit in inglese). La regola «lingua di Git» della skill vale per un changelog nuovo.
- S5. In Trinity il lavoro va con commit diretti su `master`, uno per fase, senza issue né PR.
- S6. In notcursesruby `### Limiti noti` diventa `### Known limitations`.
- S7. `README.md:53` di notcursesruby: `notcursesruby-*.gem` al posto del numero, così la versione
  resta scritta in un solo file.

## Punti aperti

Nessuno al 2026-12-13.

- **P1. Tag `v0.1.0` in notcursesruby: chiuso, sì dell'utente del 2026-12-13.** Il changelog ha in
  fondo il link `[Non rilasciato]: …/compare/v0.1.0...HEAD`, ma il tag `v0.1.0` non esisteva e il
  link era rotto. Il tag annotato `v0.1.0` sta sul commit `9ebad2f` (2026-10-27, «gemspec
  notcursesruby 0.1.0, README, LICENSE, NOTICE e CHANGELOG»), che introduce la sezione `[0.1.0]`.
  Con il tag il link funziona e lo script conta i commit dalla 0.1.0 e non da tutta la storia.
  L'utente ha chiesto il solo tag: la 0.1.0 non ha una GitHub Release.

## Fatti verificati il 2026-12-13

I fatti mutabili vanno ricontrollati prima di usarli.

Vecchio script (`/home/ichelema/.local/bin/git-bumpversion`, Ruby, 2023):

- Non è eseguibile; mancano le gemme `zlog` e `highline`; alla riga 88 chiama `git.exe`.
- Vuole un file `VERSION`, il branch `develop` e il tag della versione precedente.
- Riconosce solo messaggi `Tipo: testo` (regex `^\w*:`): non legge `fix(scope): …`.
- Fa una domanda interattiva, quindi un agente non può usarlo.
- Una copia è allegata alla nota Obsidian (`📂Files/git-bumpversion.bin`). chezmoi non lo gestisce.

Trinity (`/mnt/data/AI/Claude/Trinity`, repository pubblico `ichelema/Trinity`):

- Versione `0.12.1` in `.claude-plugin/plugin.json:4`; ultimo tag `v0.12.1`; esiste anche il tag
  `legacy-baseline`, che non è una versione.
- GitHub Release presenti fino a `v0.11.2`, con note scritte a mano; da `v0.11.3` solo i tag.
- La skill `skills/github-pr-release/` copre già SemVer, changelog curato, bump, tag, push con
  conferma e GitHub Release. Il passo 5 usa `mise run release <X.Y.Z>`; il passo 7 estrae le note
  con `awk`.
- `mise run release` è citata in `mise.toml:380-401`, `skills/github-pr-release/SKILL.md:35` e
  `skills/github-pr-release/references/trinity.md:6`.
- `scripts/bin/` esiste (`run-node.sh`, `run-python.sh`) e non è nel PATH; `~/.local/bin` sì.
- Gli script con logica sono `.mjs` con test `bun:test` accanto (`commands/script/`). Bun 1.4.5
  viene da mise. Nessuna task mise lancia i test: si usa `bun test <cartella>`.
- Provato: un file `.mjs` con shebang `#!/usr/bin/env bun`, raggiunto da un link senza estensione
  nel PATH, gira come sottocomando `git <nome>`.
- `2_work-issue.md` non parla di changelog; `subagents/review.md:243` chiede già al reviewer
  «documentazione o changelog richiesti dal tipo di modifica».
- Nel repository ci sono due cose non di questo lavoro, da non toccare e non committare: la
  modifica a `commands/workflow/1_create-worktree.md` e il file `prova.md`.

notcursesruby (`/mnt/data/Sviluppo/Progetti/Personali/20261027_notcursesruby`, repository pubblico
`ichelema/notcursesruby`):

- Versione `0.1.0` in `lib/notcurses/version.rb:7` (`VERSION = "0.1.0"`); il gemspec la legge da
  lì con una regex. Il numero compare anche in `README.md:53`. `Gemfile.lock` non lo contiene.
- Un solo tag, `v0.1.0` su `9ebad2f`, creato il 2026-12-13 (P1); nessuna GitHub Release. La gem
  non è pubblicata su rubygems.org.
- `CHANGELOG.md`: `## [Non rilasciato]` alla riga 11, `## [0.1.0] - 2026-10-27` alla riga 914.
  Titoli: `Aggiunto` (2 volte), `Modificato`, `Rimosso`, `Corretto`, `Limiti noti` (2 volte). In
  fondo due link di riferimento: `[Non rilasciato]: …/compare/v0.1.0...HEAD` e
  `[0.1.0]: …/commits/master`.
- `spec/gemspec_spec.rb:31-35` controlla che la prima intestazione `## [x.y.z]` del changelog sia
  uguale a `Notcurses::VERSION`: versione e changelog devono cambiare nello stesso commit.
- Rimandi ai titoli italiani fuori dal changelog: `CLAUDE.md:27`, `memory/regole.md:46-47`,
  `memory/indice.md:47`, `memory/fase5-design.md:39`.
- Regole del progetto che contano qui (`memory/regole.md`): 11 (ogni fix ha una voce nel
  changelog), 13 (tag, release e push di codice su `master` chiedono la conferma dell'utente; il
  push di commit di sola documentazione è autorizzato), 15 (commit in inglese).
- Convenzioni dei commit: `[skip ci]` solo nei commit di sola documentazione; `handoff.md` si
  committa da solo con `docs(handoff): … [skip ci]`.
- La CI parte sui push a `master` e sulle PR.
- Nella storia: 15 `feat`, 277 `fix`, 2 commit con `!`. Il lotto 41 è chiuso (PR #77); altre
  sessioni lavorano nel repository, quindi `master` si muove.

Altri progetti che usano il workflow, nessuno con un tag:

- ratacharm (`ichelema/ratacharm`, pubblico): `0.1.0` in `lib/ratacharm/version.rb`; commit in
  inglese; nessuna CI.
- wt (`ichelema/wt`, privato): `0.1.0` in `lib/wt/version.rb`.
- ethereal (`ichelema/Ethereal`, pubblico, branch `main`): `0.0.0` in `CMakeLists.txt:3`,
  `project(Ethereal VERSION 0.0.0 LANGUAGES C)`, compilata nei programmi. Il suo `CLAUDE.md` vieta
  all'agente il push su `main`, salvo `handoff.md` e `memory/`, e i documenti di governance
  passano da issue e PR con i gate CP01–CP06.
- hindsight-mod (`ichelema/hindsight-mod`, privato): `0.1.0` in
  `hindsight-mod/.claude-plugin/plugin.json`; commit in italiano; su `master` lavora anche il loop
  della VPS.

## Progetto dello script

File: `scripts/bin/git-bumpversion.mjs`, eseguibile, shebang `#!/usr/bin/env bun`, senza dipendenze.
Le funzioni pure sono esportate per i test; il programma parte solo se il file è il punto di
ingresso.

Forme:

<!-- prettier-ignore -->
| Comando | Cosa fa |
|---|---|
| `git bumpversion` | in un terminale: mostra la proposta, chiede il numero, fa il bump in locale, chiede se pubblicare |
| `git bumpversion X.Y.Z` | bump in locale con quel numero, senza domande; non pubblica |
| `git bumpversion --publish` | pubblica il tag che sta su HEAD |
| `git bumpversion --dry-run` | mostra proposta, commit per tipo e voci di `[Unreleased]`; non tocca niente |

Senza terminale (agente) e senza numero, `--dry-run` o `--publish`: errore con l'uso, exit 2.

Controlli iniziali. Lo script li prova tutti e li elenca insieme, poi esce con 1. Con `--dry-run`
mostra comunque la proposta prima dell'elenco:

- checkout principale, non un worktree collegato;
- branch di default di `origin`;
- nessuna modifica non committata nei file tracciati (un file non tracciato non ferma il rilascio
  e resta fuori dal commit);
- non indietro rispetto a `origin/<branch>`, dopo un `git fetch`;
- il tag `vX.Y.Z` non esiste; il numero nuovo è maggiore di quello attuale (uguale è ammesso solo
  se non esiste ancora nessun tag di versione: è il primo rilascio);
- se esiste un tag di versione, il file di versione dice lo stesso numero.

File di versione, nell'ordine: `VERSION` nella radice; `.claude-plugin/plugin.json` (campo
`version`); poi `lib/<nome>/version.rb` (riga `VERSION = "x.y.z"`) oppure
`<nome>/.claude-plugin/plugin.json`, uno solo fra tutti; infine `CMakeLists.txt` con
`project(<nome> VERSION x.y.z …)`. Nessuno, o più di uno al terzo passo: errore. Gli ultimi due
formati sono della fase F: ethereal e hindsight-mod avevano già la versione lì.

Proposta del numero: commit senza i merge dopo il tag `vX.Y.Z` più alto raggiungibile da HEAD,
contati per tipo, poi la regola dei numeri. Senza tag: tutta la storia. Dei commit `feat` e di
quelli incompatibili mostra i titoli, al massimo 10 per elenco. Con `--dry-run` e nel lancio a mano
mostra anche la prima riga di ogni voce di `[Unreleased]`.

Changelog (solo se `CHANGELOG.md` esiste):

- `## [Unreleased]` senza voci: si ferma, non c'è niente da rilasciare;
- il contenuto di `[Unreleased]` passa sotto `## [X.Y.Z] - AAAA-MM-GG` e resta un `[Unreleased]`
  vuoto in cima;
- se in fondo c'è il link `[Unreleased]: <base>/compare/<prec>...HEAD`, diventa
  `…/compare/vX.Y.Z...HEAD` e nasce la riga `[X.Y.Z]: <base>/compare/<prec>...vX.Y.Z`.

Senza `CHANGELOG.md`: si ferma se dall'ultimo tag non ci sono commit.

In locale: `git add` per nome del file di versione e di `CHANGELOG.md`; commit
`chore(release): X.Y.Z`; tag annotato `vX.Y.Z` con messaggio `Release vX.Y.Z`.

Pubblicazione (`--publish`): HEAD deve avere il tag della versione scritta nel file; poi
`git push --atomic origin <branch> refs/tags/vX.Y.Z` (branch e tag insieme, o nessuno dei due) e
`gh release create vX.Y.Z --title vX.Y.Z --verify-tag` con le note della sezione `[X.Y.Z]`, passate
su stdin (senza changelog: `--generate-notes`). Prima del push controlla che le note stiano nei
125000 caratteri che GitHub accetta. Si può rilanciare: se il push è già arrivato crea solo la
release; se la release esiste già lo dice ed esce con 0.

Output: righe leggibili per ogni passo, esito finale e exit code; nessun segreto.

## Fase A — Script (Trinity)

- [x] A1. `scripts/bin/git-bumpversion.mjs`: funzioni pure (tipi dei commit, proposta del numero,
      confronto delle versioni, lettura e scrittura dei tre file di versione, taglio del changelog
      con i link di riferimento). Fatto il 2026-12-13.
- [x] A2. Stesso file: controlli iniziali, forme del comando, bump in locale, `--dry-run`,
      `--publish`, domande solo in un terminale. Fatto il 2026-12-13. Le domande in un terminale
      (numero e conferma per pubblicare) non hanno un test automatico: le prova l'utente al primo
      lancio a mano.
- [x] A3. `scripts/bin/git-bumpversion.test.mjs`: test delle funzioni pure e test su un repository
      temporaneo con un remote locale (bump, `--dry-run` senza modifiche, ogni controllo iniziale,
      `--publish` con un `gh` finto nel PATH).
      Controllo: `bun test scripts/bin` verde. Esito del 2026-12-13: 29 test, 0 falliti.
- [x] A4. Prova a mano su una copia di notcursesruby nello scratchpad, con i titoli già in inglese:
      `--dry-run`, poi bump `0.2.0`.
      Controllo: `spec/gemspec_spec.rb` verde nella copia; changelog e link corretti a vista.
      Esito del 2026-12-13: proposta `0.2.0` con e senza il tag `v0.1.0`; il commit di bump tocca
      `lib/notcurses/version.rb` (1 riga) e `CHANGELOG.md` (2 righe nuove e i 2 link); spec del
      gemspec 5 esempi, 0 falliti; note della `0.2.0` di 95579 caratteri su 125000 ammessi;
      `[Unreleased]` ha 131 voci (Added 8, Changed 9, Removed 1, Fixed 111, Known limitations 2).
- [x] A5. Backup del vecchio script in `/home/ichelema/.claude/tmp/git-bumpversion-backup/`, poi
      link `~/.local/bin/git-bumpversion` → `scripts/bin/git-bumpversion.mjs`.
      Controllo: `git bumpversion --dry-run` in Trinity stampa la proposta e `git status` non
      cambia. Esito del 2026-12-13: proposta `0.13.0` (741 commit dopo `v0.12.1`, 153 `feat`),
      `git status` invariato; il link punta a
      `/home/ichelema/.claude/skills/trinity/scripts/bin/git-bumpversion.mjs`.
- [x] A6. Commit e push su `master` di Trinity, con i soli file di questa fase. Commit `e49d030`
      del 2026-12-13. Il repository ha `core.fileMode=false`: il bit eseguibile dello script è
      registrato con `git update-index --chmod=+x`.

## Fase B — Skill e workflow (Trinity)

- [x] B1. `skills/github-pr-release/SKILL.md`: il passo 5 è `git bumpversion --dry-run` con la
      conferma del numero, il passo 6 `git bumpversion X.Y.Z`, il passo 7 la checklist e
      `git bumpversion --publish` dopo la conferma; `allowed-tools` ammette `git bumpversion` e
      `gh release view`, non più `gh release create` e `awk`. Versione della skill `3.0.0`.
      Fatto il 2026-12-13.
- [x] B2. `skills/github-pr-release/references/changelog.md`: il numero lo propone lo script e si
      confronta con le sezioni di `[Unreleased]`; S4 sulla lingua delle voci.
      `references/trinity.md`: `git bumpversion` al posto di `mise run release`; note generate da
      GitHub (S3). Fatto il 2026-12-13.
- [x] B3. `mise.toml`: tolta la task `release` con il suo commento (S2).
      Controllo: `ugrep -rn 'mise run release'` in Trinity senza risultati, a parte questo piano.
      Esito del 2026-12-13: restano solo questo piano e `prova.md`, file non tracciato dell'utente;
      `mise tasks ls` esce con 0 e non elenca `release`.
- [x] B4. `commands/workflow/2_work-issue.md`, dopo la regola sulla lingua dei commit: se il
      progetto ha `CHANGELOG.md`, una modifica con un effetto visibile aggiunge la sua voce in
      `[Unreleased]`.
      Controllo: nessuna sezione rinominata o spostata; la regola non contraddice `CLAUDE.md` e
      `memory/` di notcursesruby, ratacharm, wt, hindsight-mod ed ethereal.
      Esito del 2026-12-13: un solo paragrafo aggiunto; ratacharm, wt, hindsight-mod ed ethereal
      non citano il changelog; per notcursesruby vale la sua regola 11, come dice il paragrafo.
- [x] B5. `README.md` di Trinity: la riga della skill cita lo script. Fatto il 2026-12-13. Il
      README non ha un elenco degli script di `scripts/bin/`: nessun'altra riga da aggiungere.
- [x] B6. Commit e push su `master` di Trinity: `863e731` (skill, task mise, README) e `0909a3f`
      (workflow), del 2026-12-13.

## Fase C — Preparazione di notcursesruby

Prima di iniziare: `git pull --ff-only origin master`, albero pulito, nessun lotto aperto (nessun
worktree di lotto, nessuna PR aperta). Altrimenti aspetta e dillo all'utente.

- [x] C1. `CHANGELOG.md`: `[Non rilasciato]` → `[Unreleased]`, anche nel link in fondo; `Aggiunto`
      → `Added`; `Modificato` → `Changed`; `Rimosso` → `Removed`; `Corretto` → `Fixed`;
      `Limiti noti` → `Known limitations` (S6). Il testo delle voci non cambia.
      Controllo: il diff tocca solo le righe dei titoli e il link; `spec/gemspec_spec.rb` verde.
      Esito del 2026-12-14: 9 righe cambiate (8 titoli e il link); spec 5 esempi, 0 falliti.
- [x] C2. Rimandi: `CLAUDE.md:27`, `memory/regole.md:46-47`, `memory/indice.md:47`,
      `memory/fase5-design.md:39`.
      Controllo: `git grep -n 'Non rilasciato'` senza risultati. Esito del 2026-12-14: 0 risultati;
      fatti i quattro controlli che `memory/regole.md` chiede quando cambia una regola (qui la 11).
- [x] C3. `CLAUDE.md`: sezione «Rilascio» (quando, comando, le due conferme della regola 13, cosa
      controllare dopo) e riga nella tabella dei comandi. Fatto il 2026-12-14.
- [x] C4. `.claude/skills/chiusura-lotto/SKILL.md`: `handoff.md` dice l'ultima versione rilasciata
      e se `[Unreleased]` ha voci non rilasciate; il passo 8 propone il rilascio a fine fase (D6).
      Fatto il 2026-12-14.
- [x] C5. `README.md:53`: `notcursesruby-*.gem` (S7). Fatto il 2026-12-14.
- [x] C6. Commit in inglese, di sola documentazione, con `[skip ci]`. Push su `master`. Commit del
      2026-12-14: `493b54e` (changelog, regola 11, indice), `3150914` (`CLAUDE.md` e skill di
      chiusura), `b6c921b` (README), tutti su `origin/master`. `handoff.md` si aggiorna in D5.

## Fase D — Prima release di notcursesruby

Prima di iniziare: CI di `master` verde; albero pulito; nessun lotto aperto.

- [x] D1. Tag `v0.1.0` su `9ebad2f` e push del tag. Fatto il 2026-12-13, prima della fase C, su
      richiesta dell'utente: tag annotato «Release v0.1.0», presente su `origin`; GitHub risponde
      al confronto `v0.1.0...master`; `git bumpversion --dry-run` nel progetto dice «ultimo tag
      v0.1.0», 941 commit dal tag (6 `feat`), proposta `0.2.0`.
- [x] D2. `git bumpversion --dry-run`: mostra all'utente proposta (attesa `0.2.0`), commit per tipo
      e voci. **Stop: l'utente conferma il numero.** Confermato dall'utente il 2026-12-14: `0.2.0`.
      Prova del 2026-12-14 su `b6c921b`: proposta
      `0.2.0`; 951 commit dopo `v0.1.0`, 6 `feat`, nessun commit con `!`; `[Unreleased]` con 132
      voci (Added 8, Changed 9, Removed 1, Fixed 112, Known limitations 2), 96609 caratteri su
      125000. CI di `master` verde sull'ultimo commit con codice (`8f8e90b`, run `49185537565`).
- [x] D3. `git bumpversion <numero>`.
      Controllo: `bundle exec rspec spec/gemspec_spec.rb` verde; `git show --stat HEAD` tocca solo
      `lib/notcurses/version.rb` e `CHANGELOG.md`; il tag è su HEAD.
      Esito del 2026-12-14: commit locale `685480d` «chore(release): 0.2.0», 2 file (1 riga in
      `version.rb`; in `CHANGELOG.md` il titolo `[0.2.0] - 2026-12-14` e i due link); tag annotato
      `v0.2.0` su HEAD; spec del gemspec 5 esempi, 0 falliti. La suite completa non è stata
      rieseguita in locale dopo il bump: gira nella CI dopo il push. Niente è ancora pubblicato.
- [x] D4. **Stop: l'utente conferma la pubblicazione.** Poi `git bumpversion --publish`. Se il
      classificatore dei permessi blocca il push su `master`, lo lancia l'utente.
      Controllo: CI di `master` verde sul commit di bump; `gh release view v<numero>` mostra le
      note della sezione.
      Confermato dall'utente il 2026-12-14. `git bumpversion --publish` è uscito con 0 al primo
      lancio: `origin/master` è a `685480d`, il tag `v0.2.0` è su `origin`, la GitHub Release
      `v0.2.0` è pubblicata (non bozza) con 96601 caratteri di note:
      <https://github.com/ichelema/notcursesruby/releases/tag/v0.2.0>. CI di `master` sul commit di
      bump verde, 10 job su 10 (run `49187216903`).
- [ ] D5. `handoff.md` aggiornato (commit a parte) e retain in Hindsight nel bank di notcursesruby,
      con il formato della skill `hindsight-notcursesruby`.
      `handoff.md`: fatto il 2026-12-14, commit `d3ac691` su `origin/master`. Retain: non fatto da
      questa sessione, perché lo shim di Hindsight sceglie il bank dalla cartella della sessione
      (Trinity) e scriverebbe nel bank sbagliato. Il passo 2 del «Prossimo passo» di `handoff.md`
      lo affida alla prossima sessione di notcursesruby. Si spunta quando quella sessione lo ha
      fatto.

Push e `gh release create` veri si provano qui per la prima volta: prima c'è solo il `gh` finto dei
test.

## Fase E — Dopo

- [x] E1. Nota nuova in Obsidian sul workflow con gli agenti: corrispondenza con il vecchio, regola
      dei numeri, come si lancia il rilascio. Collegata a `Mio workflow con Git e SmartGit`. Con le
      convenzioni del vault (skill `obsidian`).
      Fatto il 2026-12-14: `⚛️Atomic/Mio workflow con Git e gli agenti AI.md`, dal template
      `Template-Atomic` (`note_id` `sLZUizC74M`). I suoi tre link puntano a note che esistono; la
      nota vecchia ha il link alla nuova sotto «⚛️ Note Atomic». Il servizio `obsidian` della VPS
      era fermo dal 2026-12-13 18:36: l'utente ha chiesto di avviarlo
      (`systemctl --user start obsidian`), e il server MCP è tornato a rispondere sulla porta 3002.
      La bozza resta in
      `/home/ichelema/.claude/tmp/release-workflow/Mio workflow con Git e gli agenti AI.md`.
- [x] E2. Retain in Hindsight (bank di Trinity) delle decisioni D1–D12 e del perché. Inviato il
      2026-12-13, operazione `f5c678ec-0df5-450d-b07e-61d3fb79b88f`: completata, 13 fatti estratti,
      nessun errore (controllo del 2026-12-14).
      Su richiesta dell'utente, il 2026-12-14 altri due retain nel bank di Trinity: il seguito del
      lavoro (prima release, fase F, eccezione di ethereal, insidie operative), operazione
      `4d6b05c5-292f-492b-aa24-45ad10e07501`; le preferenze dell'utente su piano, domande e
      conferme, con il solo tag `claude-code`, operazione `a43606eb-e840-49ac-ab49-c6713c08ed25`.
- [ ] E3. Questo file: «Stato» a concluso.

## Fase F — Gli altri progetti

Chiesta dall'utente il 2026-12-13, dopo l'approvazione del piano. Senza `CHANGELOG.md` la regola
di `2_work-issue` non scatta, e le PR mergiate non lasciano nessuna voce: per questo i progetti si
preparano subito e non alla loro prima release. Ogni progetto riceve un `CHANGELOG.md` con
`[Unreleased]` vuoto e una sezione «Rilascio» nel suo `CLAUDE.md`. Nessun file `VERSION`: tutti e
quattro hanno già la versione in un file.

- [x] F1. Script: la versione si legge anche da `CMakeLists.txt` e da un `plugin.json` in una
      sottocartella. Commit `d486045` del 2026-12-13; `bun test scripts/bin`: 32 test, 0 falliti;
      la prova a secco legge `0.0.0` in ethereal e `0.1.0` in hindsight-mod.
- [x] F2. ratacharm: `CHANGELOG.md` in inglese, riga nella tabella delle cartelle e sezione
      «Rilascio» in `CLAUDE.md`. Commit `7a0cf7d` del 2026-12-13, su `origin/master`. Con il
      changelog vuoto lo script si ferma: «`[Unreleased]` è vuoto: niente da rilasciare».
- [x] F3. hindsight-mod: `CHANGELOG.md` in italiano, riga nella tabella e sezione «Rilascio» in
      `CLAUDE.md`. Commit `40443c2` del 2026-12-13, su `origin/master`. Stesso esito dello script.
- [x] F4. wt: `CHANGELOG.md` in inglese, riga nella tabella delle cartelle e sezione «Rilascio» in
      `CLAUDE.md`. Fatto il 2026-12-14, dopo il merge della PR #6 (lotto `improvments/ICH-727-728`):
      commit `bfca565`, su `origin/master`. Lo script legge `0.1.0` in `lib/wt/version.rb` e si
      ferma con «`[Unreleased]` è vuoto: niente da rilasciare».
- [x] F5. ethereal: la governance vieta all'agente i commit diretti su `main`, ma l'utente ha dato
      un'eccezione il 2026-12-13 («lavora direttamente su master»). `CHANGELOG.md` in inglese, riga
      nella tabella e sezione «Rilascio» in `CLAUDE.md`: commit `222fe0e`, con la forma
      `docs(claude): …` che il progetto usa per le istruzioni operative. Decisione registrata al
      punto 30 di `memory/decisioni.md`: commit `fe6c934`. Tutti e due su `origin/main`. Il testo
      di `docs/DEVELOPMENT_WORKFLOW.md` non cambia e la governance resta `2.20-draft`: la sezione
      segue la policy del suo §10 (release a una milestone approvata, pubblicata da un umano).
      Scelta dell'assistente, da confermare: in ethereal bump e pubblicazione li lancia l'utente
      dal terminale, perché la regola «l'agente non fa push su `main`» resta valida.

Alla prima release di ognuno il changelog parte vuoto: i cambi precedenti si ricavano dalla storia
di git con la skill, prima del bump.

## Fuori dal piano

- Ramo hotfix da un tag: con il solo `master` un rilascio contiene tutto quello che è già
  mergiato.
- Le altre macchine: il link in `~/.local/bin` si crea solo qui; chezmoi viene dopo.
- Pubblicazione su rubygems.org.
- Generazione del changelog dai commit.
