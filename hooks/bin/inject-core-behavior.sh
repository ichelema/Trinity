#!/usr/bin/env bash
# SessionStart: inietta core-behavior.md come contesto, tenendo solo i blocchi
# dell'OS corrente e scartando i blocchi manuali RECALL/RETAIN dove l'hook
# automatico o la mod hindsight-mod li rende superflui. Il resto del file resta
# letterale.
#
# Con l'argomento `subagent` (hook SubagentStart) scarta anche i blocchi
# MAIN:only, le regole della sola sessione principale, e stampa il testo come
# JSON in hookSpecificOutput.additionalContext, il campo che SubagentStart
# passa al contesto del subagente.
#
# Zero fork: su MSYS ogni processo costa 200-450ms e l'hook ha 5s di timeout,
# condivisi all'avvio con gli altri SessionStart. Con due python, cygpath, uname
# e dirname girava in ~1,8s (fino a 6s all'avvio) ed e' andato in timeout 5 volte
# a ottobre 2026: sessioni partite senza le regole base.
set -uo pipefail

MODE="${1:-session}"

# Root del plugin (bin/ -> hooks/ -> plugin) per parameter expansion, come in
# lib/hs-python.sh: niente subshell ne' dirname.
ROOT="${BASH_SOURCE[0]%/*}"
[ "$ROOT" = "${BASH_SOURCE[0]}" ] && ROOT="."
ROOT="$ROOT/../.."
FILE="$ROOT/core-behavior.md"

# retain_enabled / recall_enabled con la precedenza di lib/hindsight_config.py:
# default true -> config del plugin -> config di progetto -> env HS_CFG_*
# (HS_CONFIG_FILE forza un solo file). Scarta il blocco solo il valore `true`,
# come il vecchio confronto con l'output "True" di --get. La parita' con Python
# la controlla hooks/hindsight/test_inject_core_behavior.py.
# parser per riga, non JSON: chiave e valore sulla stessa riga, un file JSON rotto non viene ignorato in blocco come fa Python, env senza trim degli spazi. Se servono altre chiavi, tornare a hindsight_config.py.
RETAIN_ON=true
RECALL_ON=true
RE_RETAIN='"retain_enabled"[[:space:]]*:[[:space:]]*([^,}[:space:]]+)'
RE_RECALL='"recall_enabled"[[:space:]]*:[[:space:]]*([^,}[:space:]]+)'
read_flags() {
    local line
    [ -f "$1" ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        [[ $line =~ $RE_RETAIN ]] && [ "${BASH_REMATCH[1]}" != null ] && RETAIN_ON=${BASH_REMATCH[1]}
        [[ $line =~ $RE_RECALL ]] && [ "${BASH_REMATCH[1]}" != null ] && RECALL_ON=${BASH_REMATCH[1]}
    done < "$1"
}
if [ -n "${HS_CONFIG_FILE:-}" ]; then
    read_flags "$HS_CONFIG_FILE"
else
    read_flags "$ROOT/hindsight.config.json"
    [ -n "${CLAUDE_PROJECT_DIR:-}" ] && read_flags "$CLAUDE_PROJECT_DIR/hindsight.config.json"
fi
v="${HS_CFG_RETAIN_ENABLED:-}"
case "${v,,}" in 1 | true | yes) RETAIN_ON=true ;; 0 | false | no) RETAIN_ON=false ;; esac
v="${HS_CFG_RECALL_ENABLED:-}"
case "${v,,}" in 1 | true | yes) RECALL_ON=true ;; 0 | false | no) RECALL_ON=false ;; esac

# Un flag a live nella mod hindsight-mod vale come il flag del legacy a true
# (ICH-504). Le regole sono quelle di resolveConfig nella mod: options in
# settings.json, poi hindsight-mod.json del progetto, che può solo abbassare.
# HS_CFG_* e HS_CONFIG_FILE non valgono per la mod.
# Lettura testuale, non JSON: un hindsight-mod.json malformato, che la mod
# ignora, qui conta lo stesso. Non si vedono i flag passati con --settings né
# una mod caricata con --plugin-dir.
# TEXT contiene settings.json, che può avere chiavi segrete: non va mai stampato.

# $OSTYPE e' una variabile di bash (zero fork), come in lib/hs-python.sh.
WIN=0
case "$OSTYPE" in msys* | cygwin*) WIN=1 ;; esac
# Home come la vede Claude Code: su Windows è USERPROFILE, che può essere diversa
# dalla HOME di bash.
CLAUDE_HOME="${HOME:-}"
if [ "$WIN" = 1 ]; then
    CLAUDE_HOME="${USERPROFILE:-$CLAUDE_HOME}"
    CLAUDE_HOME="${CLAUDE_HOME//\\//}"
fi

slurp() {
    TEXT=
    [ -f "$1" ] && [ -r "$1" ] && IFS= read -r -d '' TEXT < "$1"
}

# La mod è installata se sta in una cartella di CLAUDE_CODE_PLUGIN_DIRS: la voce
# è la cartella della mod oppure quella che la contiene. La tilde arriva
# letterale; come Claude Code, salta i percorsi relativi.
mod_installed() {
    local sep=: list="${CLAUDE_CODE_PLUGIN_DIRS:-}" dirs dir
    [ "$WIN" = 1 ] && sep=';' list="${list//\\//}"
    IFS="$sep" read -ra dirs <<< "$list"
    for dir in "${dirs[@]}"; do
        [ "${dir:0:1}" = '~' ] && dir="$CLAUDE_HOME${dir:1}"
        [[ $dir == /* || $dir == [A-Za-z]:* ]] || continue
        dir="${dir%/}"
        [ -f "$dir/hindsight-mod/.claude-plugin/plugin.json" ] && return 0
        [ "${dir##*/}" = hindsight-mod ] && [ -f "$dir/.claude-plugin/plugin.json" ] && return 0
    done
    return 1
}

# Radice di hindsight-mod.json, come $.session.repo() nella mod: la radice git,
# in un worktree quella del working tree principale, fuori da git la cartella
# della sessione. Si ferma quando il percorso non ha più slash: "E:" non diventa
# mai vuoto e il ciclo girerebbe fino al timeout.
# È un worktree solo se dopo worktrees/ c'è il nome e basta: un submodule dentro
# un worktree ha worktrees/<nome>/modules/... e resta la radice di sé stesso.
# Se la cartella git non si chiama .git (repo bare, --separate-git-dir, worktree
# di un submodule) il file non dice dov'è il working tree principale: vale la
# cartella del worktree.
find_project_root() {
    local dir="$1" main
    [ "$WIN" = 1 ] && dir="${dir//\\//}"
    PROJECT_ROOT="$dir"
    until [ -e "$dir/.git" ]; do
        [[ $dir == */* ]] || return 0
        dir="${dir%/*}"
    done
    PROJECT_ROOT="$dir"
    slurp "$dir/.git"
    [[ $TEXT == 'gitdir: '*/.git/worktrees/* && ${TEXT##*/.git/worktrees/} != */* ]] || return 0
    main="${TEXT#gitdir: }"
    main="${main%/.git/worktrees/*}"
    [[ $main == /* || $main == [A-Za-z]:* ]] || main="$dir/$main"
    PROJECT_ROOT="$main"
}

MOD_PROJECT=
mod_live() {
    local key="\"$1\"[[:space:]]*:[[:space:]]*"
    local live="$key\"live\"" lowered="$key\"(off|shadow)\""
    [[ $MOD_OPTIONS =~ $live && ! $MOD_PROJECT =~ $lowered ]]
}
RE_MOD_OFF='"hindsight-mod@inline"[[:space:]]*:[[:space:]]*false'
RE_MOD_OPTIONS='"hindsight-mod@inline"[[:space:]]*:[[:space:]]*[{][[:space:]]*"options"[[:space:]]*:[[:space:]]*[{]([^}]*)'
if mod_installed; then
    slurp "${CLAUDE_CONFIG_DIR:-$CLAUDE_HOME/.claude}/settings.json"
    if [[ ! $TEXT =~ $RE_MOD_OFF && $TEXT =~ $RE_MOD_OPTIONS ]]; then
        MOD_OPTIONS="${BASH_REMATCH[1]}"
        if [ -n "${CLAUDE_PROJECT_DIR:-}" ]; then
            find_project_root "$CLAUDE_PROJECT_DIR"
            slurp "$PROJECT_ROOT/hindsight-mod.json"
            MOD_PROJECT="$TEXT"
        fi
        mod_live retain_mode && RETAIN_ON=true
        mod_live recall_mode && RECALL_ON=true
    fi
fi

# La sezione "Retain a fine task" (marker RETAIN:manual) vale solo nei progetti
# SENZA retain automatico: dove retain_enabled e' true salva gia' il gate
# del retain automatico, e la regola agent-side creerebbe salvataggi doppi.
RETAIN_DROP=0
[ "$RETAIN_ON" = true ] && RETAIN_DROP=1
# Stesso criterio per "Recall a inizio task" (marker RECALL:manual): dove
# recall_enabled e' true le memorie le inietta gia' l'hook UserPromptSubmit.
RECALL_DROP=0
[ "$RECALL_ON" = true ] && RECALL_DROP=1

# Il file contiene blocchi per-OS delimitati da <!-- OS:windows --> e
# <!-- OS:linux -->: tieni solo quelli dell'OS corrente e togli i marker.
OS_DROP=windows
[ "$WIN" = 1 ] && OS_DROP=linux
# Filtro in puro bash (niente sed: col sed nativo ucrt64 la path conversion
# MSYS2 mangia le espressioni che contengono slash).
# MAIN:only ha un flag suo perche' contiene blocchi RECALL/RETAIN: con un solo
# flag la loro chiusura riaprirebbe l'output dentro il blocco MAIN:only.
# Accumula in OUT invece di usare $(...), che su MSYS costa un fork.
OUT=
filter_os() {
    local drop=0 main_drop=0 line
    while IFS= read -r line; do
        case "$line" in
        *"<!-- MAIN:only -->"*) [ "$MODE" = subagent ] && main_drop=1; continue ;;
        *"<!-- /MAIN:only -->"*) main_drop=0; continue ;;
        *"<!-- OS:$OS_DROP -->"*) drop=1; continue ;;
        *"<!-- /OS:$OS_DROP -->"*) drop=0; continue ;;
        *"<!-- OS:"* | *"<!-- /OS:"*) continue ;;
        *"<!-- RETAIN:manual -->"*) [ "$RETAIN_DROP" -eq 1 ] && drop=1; continue ;;
        *"<!-- /RETAIN:manual -->"*) [ "$RETAIN_DROP" -eq 1 ] && drop=0; continue ;;
        *"<!-- RECALL:manual -->"*) [ "$RECALL_DROP" -eq 1 ] && drop=1; continue ;;
        *"<!-- /RECALL:manual -->"*) [ "$RECALL_DROP" -eq 1 ] && drop=0; continue ;;
        esac
        (( drop || main_drop )) && continue
        OUT+="$line"$'\n'
    done < "$FILE"
}

filter_os
if [ "$MODE" != subagent ]; then
    printf '%s' "$OUT"
    exit 0
fi
# Escape JSON: prima il backslash, poi virgolette e controlli. Il file non ha
# altri caratteri di controllo.
OUT="${OUT//\\/\\\\}"
OUT="${OUT//\"/\\\"}"
OUT="${OUT//$'\t'/\\t}"
OUT="${OUT//$'\r'/}"
OUT="${OUT//$'\n'/\\n}"
printf '{"hookSpecificOutput":{"hookEventName":"SubagentStart","additionalContext":"%s"}}\n' "$OUT"
