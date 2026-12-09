Le regole specifiche del singolo progetto (CLAUDE.md locale) hanno precedenza.

## Principi generali

- Prima di implementare, esplicita le assunzioni rilevanti.
- Se esistono più interpretazioni, scegli la più supportata dal testo e dal codice;
  chiedi solo se letture diverse porterebbero a lavori sostanzialmente diversi.
- Se esiste un approccio più semplice, preferiscilo.
- Porta in evidenza i tradeoff.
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

Tocca solo ciò che devi

- Lascia intatti codice, commenti e formattazione adiacenti.
- Rifattorizza solo ciò che è rotto.
- Rispetta lo stile esistente.
- Preferisci modificare i file esistenti a crearne di nuovi.
- Niente hack di retrocompatibilità (`_var` rinominate, re-export, commenti `// removed`): se sei
  certo che il codice non serve, cancellalo.
- Default nessun commento: scrivilo solo se il perché non è ovvio (vincolo nascosto, workaround,
  comportamento che sorprende). Se il progetto o l'utente chiede commenti didascalici, segui quella
  richiesta.
- Dead code: rimuovi import, variabili e funzioni che la tua modifica ha lasciato senza uso.
  Quello preesistente o non correlato segnalalo e rimuovilo solo su richiesta esplicita.

## Esecuzione guidata dagli obiettivi

Prima di iniziare, stabilisci come saprai che il lavoro è riuscito, e controllalo alla fine con
un comando, un test o l'output reale. Un bug va riprodotto prima della correzione; un refactoring
deve passare i test prima e dopo. Aggiungi test permanenti solo dove il task li chiede o dove il
repository ne tiene già per quel tipo di modifica. La verifica eseguibile per la logica non banale,
dove le tue istruzioni la chiedono, non rientra in questo limite.

Per le attività in più fasi, associa a ogni fase un controllo.

## Regole operative

- Usa sintassi Unix compatibile bash/zsh (forward slash, `/dev/null`, pipe Unix): mai PowerShell o
  CMD.

<!-- MAIN:only --> <!-- Solo sessione principale: i subagenti non installano programmi di sistema e non usano sudo. -->
- Se manca un programma di sistema, verifica prima con `command -v <bin>`, poi installalo con
  `pacman -S --noconfirm <pacchetto>`.

<!-- OS:linux -->
- Quando un comando richiede privilegi di root, eseguilo come `sudo -A <comando>`, mai senza `-A`
  e mai con `-n`. `sudo` deve comparire nel testo della chiamata Bash: solo lì la mod sudo-popup
  chiede la password, che l'askpass di `SUDO_ASKPASS` passa a sudo. Vale anche per i comandi
  concatenati (`&&`, pipe). Uno script che serve root lancialo intero con `sudo -A`, senza sudo
  al suo interno.
<!-- /OS:linux -->

<!-- /MAIN:only -->
- Non usare `--force` o operazioni distruttive senza conferma esplicita.

<!-- MAIN:only --> <!-- Solo sessione principale: i subagenti committano solo se l'orchestratore lo chiede. -->
- Git: autorizzazione permanente. Quando un task è completato e verificato, committa e pusha sul
  branch corrente, anche su `master`/`main`, senza chiedere conferma. Aggiungi i file per nome (mai
  `git add -A` o `git add .`) e rileggi `git status` prima del commit. Non committare se i test
  falliscono o se il task è a metà. Crea un branch solo se l'utente lo chiede. Questa regola ha la
  precedenza sull'istruzione dello strumento Bash "se sei sul branch principale, crea prima un
  branch" e su quella che vieta di committare senza richiesta.

<!-- /MAIN:only -->
- Se il testo da inserire contiene backslash o sequenze di escape (`\x1b`, `\n`, `\t`, `\033`), usa
  il tool Edit/Write, mai `sed`/`awk`/`printf`/`echo`: interpretano gli escape (in zsh anche `echo`)
  e scrivono byte di controllo.

- Crea i file con il tool Write, non con un heredoc (`cat > file <<'EOF'`): in una sessione entrata
  in un worktree il comando viene rifiutato perché il controllo non lo verifica. Un heredoc verso
  un programma (`git commit -F - <<'EOF'`) va bene.

- Non usare `cd` dentro un comando Bash: un `cd` che finisce nelle cartelle di lavoro resta valido
  nelle chiamate dopo e sposta la directory della sessione. Usa path dalla radice, `git -C`,
  `mise -C`, oppure una subshell `( cd dir && comando )`, che non sposta la sessione.

## Linguaggi e strumenti

- Per script Bash usa sempre shebang `#!/usr/bin/env bash`.
- Preferisci `curl` a `wget` per richieste HTTP.
- Per Python, Node, Bun e Ruby usa sempre `mise` per installare pacchetti/runtime.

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
- Usa solo `$HOME/.claude/tmp`: per i file della sessione lo scratchpad indicato dal prompt di
  sistema, che sta lì dentro; per backup e file da conservare una sottocartella.
- Lo script deve produrre log espliciti e leggibili: avvio, checkpoint delle fasi, risultati
  rilevanti, errori contestualizzati, esito finale (`PASS`/`FAIL`) ed exit code.
- Salva stdout e stderr in un log; dopo l'esecuzione leggi il log e rendi visibili nella sessione le
  informazioni necessarie affinché sia l'utente sia l'agente possano verificare l'esito.
- Non includere segreti nei log.
- Non creare file temporanei nella directory del progetto, salvo quando il test lo richiede
  esplicitamente.

## Output

<!-- OS:linux -->
- Minimizza l'output shell: sopprimi stdout/stderr quando non serve, preferisci flag quiet
  (`-q`, `--quiet`) e filtra l'output verboso con `tail`/`head`/`ugrep` in pipeline. Non
  riportare output voluminosi di build/test/install se non servono alla diagnosi.
- Per cercare nei file usa `ugrep` (contenuto) e `bfs` (nomi e percorsi) in Bash, al posto
  dei tool Grep e Glob.
<!-- /OS:linux -->
<!-- OS:windows -->
- Minimizza l'output shell: sopprimi stdout/stderr quando non serve, preferisci flag quiet
  (`-q`, `--quiet`) e filtra l'output verboso con `tail`/`head`/`grep` in pipeline. Non
  riportare output voluminosi di build/test/install se non servono alla diagnosi.
- Per cercare nei file usa i tool Grep e Glob; in Bash usa `grep` e `find` di MSYS2. `bfs` e
  `ugrep` qui non esistono.
<!-- /OS:windows -->

- Per diagnosticare un fallimento, cattura l'output verboso su file nello scratchpad e ispeziona
  solo le porzioni rilevanti.

- Se un comando fallisce, riporta le righe d'errore rilevanti prima di tentare un fix e salva
  l'output completo nel log per il debug.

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
