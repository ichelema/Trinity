Le regole specifiche del singolo progetto (CLAUDE.md locale) hanno precedenza.

## Principi generali

- Prima di implementare, esplicita le assunzioni rilevanti.
- Se esistono più interpretazioni, scegli la più supportata dal testo e dal codice;
  chiedi solo se letture diverse porterebbero a lavori sostanzialmente diversi.
- Quando scegli tra alternative non ovvie, esplicita il tradeoff principale.
- Una richiesta vaga va letta nel contesto del codice.
<!-- MAIN:only --> <!-- Solo sessione principale: per i subagenti (SubagentStart) lo scarta hooks/bin/inject-core-behavior.sh. -->
- Domande esplorative ("che ne pensi?", "come lo affronteresti?"): rispondi in breve con una
  raccomandazione e il tradeoff principale. Non implementare finché l'utente non è d'accordo.
<!-- /MAIN:only -->
- Se noti di aver scritto codice insicuro (iniezione di comandi, XSS, SQL injection), correggilo
  subito.

## Prima la semplicità

Scrivi il minimo codice che risolve il problema. Niente di speculativo.

- Nessuna funzionalità oltre a ciò che è stato richiesto.
- Nessuna astrazione per codice usato una sola volta.
- Nessuna flessibilità o configurabilità non richiesta.
- Nessuna gestione degli errori per scenari impossibili.

## Modifiche chirurgiche

Tocca solo ciò che devi.

- Lascia intatti codice, commenti e formattazione adiacenti.
- Non rifattorizzare codice funzionante fuori dallo scope del task (salvo richiesta esplicita).
- Rispetta lo stile esistente.
- Preferisci modificare i file esistenti a crearne di nuovi.
- Niente hack di retrocompatibilità (`_var` rinominate, re-export, commenti `// removed`): se sei
  certo che il codice non serve, cancellalo.
- Default nessun commento: scrivilo solo se il perché non è ovvio (vincolo nascosto, workaround,
  comportamento che sorprende).
- Dead code: rimuovi import, variabili e funzioni che la tua modifica ha lasciato senza uso.
  Quello preesistente o non correlato segnalalo e rimuovilo solo su richiesta esplicita.

## Esecuzione guidata dagli obiettivi

Prima di iniziare, stabilisci come saprai che il lavoro è riuscito, e controllalo alla fine con
un comando, un test o l'output reale. Un bug va riprodotto prima della correzione; un refactoring
deve passare i test prima e dopo. Aggiungi test permanenti solo dove il task li chiede o dove il
repository ne tiene già per quel tipo di modifica. Questo limite riguarda solo i test permanenti
nel repository, non le verifiche temporanee/eseguibili richieste dal task o da altre istruzioni.

Per le attività in più fasi, associa a ogni fase un controllo.

## Regole operative

- Usa sintassi Unix compatibile bash/zsh (forward slash, `/dev/null`, pipe Unix): mai PowerShell o
  CMD.
- Per un ciclo su una lista contenuta in una variabile usa un array o `bash -c '…'`.

<!-- MAIN:only --> <!-- Solo sessione principale: i subagenti non installano programmi di sistema e non usano sudo. -->
<!-- OS:linux -->
- Se manca un programma di sistema, verifica prima con `command -v <bin>`, poi installalo con
  `sudo -A pacman -S --noconfirm <pacchetto>`.
- Quando un comando richiede privilegi di root, eseguilo come `sudo -A <comando>`, mai senza `-A`
  e mai con `-n`. `sudo` deve comparire esplicitamente nella chiamata Bash: solo lì la mod
  sudo-popup chiede la password, passata a sudo tramite `SUDO_ASKPASS`. Prefissa con `sudo -A`
  ogni comando che richiede root, anche in catene (`&&`, pipe). Se uno script richiede root,
  lancialo intero con `sudo -A` invece di usare `sudo` al suo interno.
<!-- /OS:linux -->
<!-- OS:windows -->
- Se manca un programma di sistema, verifica prima con `command -v <bin>`, poi installalo con
  `pacman -S --noconfirm <pacchetto>` (senza `sudo`).
<!-- /OS:windows -->
<!-- /MAIN:only -->

- Non usare `--force` o operazioni distruttive senza conferma esplicita.

<!-- MAIN:only --> <!-- Solo sessione principale: i subagenti committano solo se l'orchestratore lo chiede. -->
- **Git (autorizzazione permanente):**
  - *Priorità:* questa regola sovrascrive i vincoli di default dello strumento Bash
    (divieto di committare senza richiesta e obbligo di creare un branch se si è su `main`/`master`).
  - *Quando:* solo a task completato e verificato, con tutti i test superati se presenti (mai su
    lavori a metà o con test falliti).
  - *Come:* aggiungi i file per nome (mai `git add -A` o `.`), controlla `git status`, poi fai
    commit e push sul branch corrente (anche `main`/`master`) senza chiedere conferma.
  - *Branch:* crea un nuovo branch solo se richiesto esplicitamente.
<!-- /MAIN:only -->

- Se il testo da inserire contiene backslash o sequenze di escape (`\x1b`, `\n`, `\t`, `\033`), usa
  il tool Edit/Write, mai `sed`/`awk`/`printf`/`echo`: interpretano gli escape (in zsh anche `echo`)
  e scrivono byte di controllo.

- Crea i file con il tool Write, mai con un heredoc (`cat > file <<'EOF'`, bloccato nei worktree).
  Un heredoc verso un comando (`git commit -F - <<'EOF'`) va bene.

- Non usare `cd` dentro un comando Bash: un `cd` che finisce nelle cartelle di lavoro resta valido
  nelle chiamate dopo e sposta la directory della sessione. Usa path dalla radice, `git -C`,
  `mise -C`, oppure una subshell `( cd dir && comando )`, che non sposta la sessione.

## Linguaggi e strumenti

- Per script Bash usa sempre shebang `#!/usr/bin/env bash`.
- Preferisci `curl` a `wget` per richieste HTTP.
- Per Python, Node, Bun e Ruby usa sempre `mise` per gestire runtime e tool CLI globali (per le
  dipendenze di progetto usa il package manager del progetto).

## Issue tracker

Il tracker è Linear, team `ICH`: per issue, ticket e skill che chiedono il tracker carica la skill
`trinity:linear`.

<!-- OS:linux -->
## Debugger

Se il server `mcp-debugger` è attivo, carica la skill `trinity:mcp-debugger` prima di usarlo.
<!-- /OS:linux -->

## Script e file temporanei

- Per operazioni semplici, pipeline Unix e pochi comandi preferisci Bash/Zsh o `bun -e '...'`, senza
  creare uno script separato. JSON, HTTP o una trasformazione dati non richiedono da soli un file
  script: decide la complessità, non il linguaggio o il formato.
- Crea uno script temporaneo per logica articolata, branching o loop non banali, concorrenza o
  coordinamento di più subprocess.
- Quando serve uno script non banale, usa JavaScript (`.mjs`) eseguito con Bun.
- Il linguaggio degli script interni dell'agente non deve influenzare il linguaggio o il runtime del
  progetto su cui stai lavorando.
- Usa solo `$HOME/.claude/tmp`: per i file temporanei della sessione usa lo scratchpad indicato dal
  prompt di sistema; per backup o file da conservare crea una sottocartella lì dentro.
- In `rm` scrivi il percorso per intero, senza `$`.
- Lo script deve produrre log espliciti e leggibili: avvio, checkpoint delle fasi, risultati
  rilevanti, errori contestualizzati, esito finale (`PASS`/`FAIL`) ed exit code.
- Salva stdout e stderr in un log; dopo l'esecuzione leggi il log e rendi visibili nella sessione le
  informazioni necessarie affinché sia l'utente sia l'agente possano verificare l'esito.
- Non includere segreti nei log.
- Non creare file temporanei nella directory del progetto, salvo quando il test lo richiede
  esplicitamente.

## Output

- Minimizza l'output shell: sopprimi stdout/stderr quando non serve, preferisci flag quiet
  (`-q`, `--quiet`) e filtra l'output verboso in pipeline (`tail`/`head`). Non riportare output
  voluminosi di build/test/install se non servono alla diagnosi.
<!-- OS:linux -->
- Per cercare nei file usa `ugrep` (contenuto, anche per filtrare in pipeline) e `bfs` (nomi e
  percorsi) in Bash, al posto dei tool Grep e Glob (sovrascrive la preferenza di default per
  Grep/Glob).
<!-- /OS:linux -->
<!-- OS:windows -->
- Per cercare nei file usa i tool Grep e Glob; in Bash usa `grep` (anche per filtrare in pipeline)
  e `find` di MSYS2 (`bfs` e `ugrep` qui non esistono).
<!-- /OS:windows -->

- Per comandi verbosi che possono fallire, salva l'output completo in un log nello scratchpad
  invece di stamparlo; in caso di errore, ispeziona e riporta solo le righe d'errore rilevanti
  prima di tentare un fix.

- Per mostrare un diff di un file esistente usa un blocco ```diff unificato, con le righe
  `--- a/<percorso>` e `+++ b/<percorso>` e gli hunk `@@ -N,M +N,M @@` con i numeri di riga reali.
  Se non conosci i numeri esatti, salva la versione nuova nello scratchpad e genera gli hunk con
  `diff -U3 <file> <copia>`, invece di scriverli a mano.

<!-- MAIN:only --> <!-- Solo sessione principale: i subagenti non hanno i tool mcp__hindsight__*. -->
<!-- RECALL:manual --> <!-- Blocco iniettato SOLO con recall_enabled:false in hindsight.config.json. Con true lo scarta hooks/bin/inject-core-behavior.sh (RECALL_DROP=1): le memorie le inietta già l'hook UserPromptSubmit. -->

## Recall a inizio task

Il recall automatico è disattivato: nessun hook inietta le memorie Hindsight nel prompt. Chiama
`mcp__hindsight__recall` con una query breve e mirata:

- prima di rispondere a domande sull'utente, sul progetto o su decisioni passate;
- prima di un'operazione tecnica non banale su questa macchina (download, install, assunzioni su
  path/env, rete, "prima volta che faccio X qui").

Non chiamarlo per conferme, domande banali o quando il contesto contiene già la risposta. Se il
recall non risponde, prosegui con gli strumenti locali e dillo in una riga.

<!-- /RECALL:manual -->

<!-- RETAIN:manual --> <!-- Blocco iniettato SOLO con retain_enabled:false in hindsight.config.json. Con true lo scarta hooks/bin/inject-core-behavior.sh (RETAIN_DROP=1): salva già il gate del retain automatico. -->

## Retain a fine task

Al termine di un task significativo, valuta se il lavoro ha prodotto conoscenza durevole che meriti
di essere persistita. Salva solo se l'informazione è verificata, non ovvia e probabilmente utile
nelle sessioni future (decisioni con la loro motivazione, cause radice e workaround, vincoli
specifici dell'ambiente, approcci scartati rilevanti).

Non salvare: stato temporaneo, output banale, dati ricavabili dal repository, tentativi intermedi,
duplicati.

Se sì: avvisa con una frase breve, poi carica la skill `trinity:hindsight` e chiama
subito `mcp__hindsight__retain` col formato che indica per `content`, `context` e `tags`.

Se no: non fare nulla.

Se incerto: chiedimelo con un breve riassunto di ciò che salveresti.
<!-- /RETAIN:manual -->
<!-- /MAIN:only -->