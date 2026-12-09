#!/usr/bin/env python3
"""Record di metriche del workflow di Trinity: una riga JSON per ogni PR mergiata.

Uso: workflow_metrics.py <cartella-progetto> [--pr N] [--projects-dir DIR] [--output FILE]

Legge GitHub (gh), Git, Linear (skills/linear) e i transcript di Claude Code, senza modificarli.
I record vanno su stdout, o nel file di `--output` (il record di una PR già presente viene
sostituito); su stderr un riepilogo con soli conteggi e identificativi, mai il testo dei
messaggi. Un dato assente diventa null.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

TRINITY_ROOT = Path(__file__).resolve().parents[2]
SCHEMA = 1
# Pausa massima contata tra due righe: il tempo di attesa dell'utente resta fuori.
GAP_CAP_SECONDS = 300
LINEAR_BATCH = 50
CONTINUED_IN_TAIL = 64 * 1024
TIMED_TYPES = {"user", "assistant", "system", "attachment"}
REVIEW_COMMANDS = {"3_independent-review", "4_review-fix-loop"}
REMOVE_COMMAND = "5_remove-worktree"
CI_SUCCESS = {"SUCCESS"}
CI_FAILURE = {"FAILURE", "ERROR", "TIMED_OUT", "STARTUP_FAILURE", "ACTION_REQUIRED"}

# ID esteso (ICH-291) o compatto (ICH-291-292-293): i numeri che seguono appartengono allo
# stesso team. Il lookahead evita di leggere come issue la versione di un modello (…-5.6-sol).
ISSUE_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]*)-(\d+)((?:-\d+(?![A-Za-z0-9.]))*)")
COMMAND_RE = re.compile(r"<command-name>/?trinity:workflow:([^<\s]+)</command-name>")
ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.S)
TITLE_RE = re.compile(r"^(\w+)(?:\(([^)]+)\))?!?:")
# Riga fissa dei report: commands/workflow/metrics-line.md.
METRICS_RE = re.compile(r"^workflow-metrics: (\{.*\})[ \t]*$", re.M)
# Riga che la mod litellm-bridge legge nel primo messaggio del subagente per scegliere il modello
# (~/.claude/mods/litellm-bridge/hooks/register.ts). Il transcript registra comunque il litellm-model
# dell'agente. [gpt-model: …] è il nome della riga fino al 2026-12-04: resta per i transcript storici.
GPT_MODEL_RE = re.compile(r"^\s*\[(?:litellm|gpt)-model:\s*(claude-[\w.-]+)\s*\]", re.M)
# Il modello dei messaggi che Claude Code o un hook scrivono al posto del modello.
SYNTHETIC_MODEL = "<synthetic>"
CREATE_COMMAND = "1_create-worktree"
WORK_COMMAND = "2_work-issue"
EFFORTS = {"Low", "Medium", "High"}
# Il file dei record nel progetto, scritto da commands/workflow/5_remove-worktree.md.
RECORDS_FILE = "memory/metriche.jsonl"

ERRORS: Counter = Counter()


# --- Chiamate esterne (sostituite nei test) ------------------------------------------------


def _run(cmd: list[str], cwd: str | Path | None = None) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def gh(*args: str, cwd: str | Path | None = None) -> str | None:
    p = _run(["gh", *args], cwd)
    return p.stdout if p is not None and p.returncode == 0 else None


def git(repo: str | Path, *args: str) -> str | None:
    p = _run(["git", "-C", str(repo), *args])
    return p.stdout.strip() if p is not None and p.returncode == 0 else None


def linear(document: str) -> tuple[dict | None, bool]:
    """Esegue una query su Linear. Restituisce (dati, errore GraphQL)."""
    # Con bash esplicito: su Windows uno script .sh non si lancia da solo.
    p = _run([
        shutil.which("bash") or "bash",
        str(TRINITY_ROOT / "scripts/bin/run-python.sh"),
        str(TRINITY_ROOT / "skills/linear/scripts/linear.py"),
        "query",
        document,
    ])
    if p is None:
        return None, False
    if p.returncode != 0:
        # linear.py fallisce per intero anche se una sola issue non esiste.
        return None, "GraphQL errors" in p.stderr
    try:
        data = json.loads(p.stdout)
    except json.JSONDecodeError:
        return None, False
    return (data if isinstance(data, dict) else None), False


# --- Parsing -------------------------------------------------------------------------------


def parse_ts(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def issues_in(text: str) -> list[str]:
    """Tutti gli ID di issue nel testo, nelle forme estesa e compatta, senza doppioni."""
    found: list[str] = []
    for m in ISSUE_RE.finditer(text):
        team = m.group(1)
        for number in [m.group(2), *re.findall(r"\d+", m.group(3))]:
            issue = f"{team}-{number}"
            if issue not in found:
                found.append(issue)
    return found


def parse_branch(branch: str) -> list[str]:
    """`<prefix>/<ISSUES>` -> issue. Nei branch storici segue l'etichetta del modello (`…-opus`)."""
    m = ISSUE_RE.search(branch)
    return issues_in(m.group(0)) if m else []


def message_text(line: dict) -> str:
    content = (line.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        # A capo tra i blocchi: una riga workflow-metrics resta a inizio riga.
        return "\n".join(b["text"] for b in content if isinstance(b, dict) and isinstance(b.get("text"), str))
    return ""


def metrics_lines(line: dict, command: str | None) -> list[dict]:
    """Le righe workflow-metrics di una riga assistant, solo quelle del command del tratto.

    Il controllo su `command` scarta le righe d'esempio scritte in un altro tratto. La riga la
    scrive un modello: un `round` non intero o un `effort` non stringa scarta la riga, invece di
    fermare lo script. Un messaggio con il modello `<synthetic>` non l'ha scritto il modello: è la
    copia di un report che una compattazione rimette nel transcript, e non vale una seconda volta.
    """
    if (line.get("message") or {}).get("model") == SYNTHETIC_MODEL:
        return []
    found = []
    for m in METRICS_RE.finditer(message_text(line)):
        try:
            data = json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
        if (isinstance(data, dict) and command and data.get("command") == command
                and isinstance(data.get("round", 0), int) and isinstance(data.get("effort", ""), str)):
            found.append(data)
    return found


def workflow_command(line: dict) -> tuple[str, str] | None:
    """Il command del workflow lanciato da una riga utente: (nome, argomenti).

    Una riga con `rowSource` = `hook` l'ha scritta un hook, non l'utente: una compattazione (mod
    vcc-compact) rimette così nel transcript i command già lanciati, con `uuid` e ora nuovi. Non
    apre un tratto: senza questo controllo command e report contavano due volte (hindsight-mod
    #58 e ratacharm #41, dicembre 2026).
    """
    if line.get("type") != "user" or line.get("rowSource") == "hook":
        return None
    text = message_text(line)
    m = COMMAND_RE.search(text)
    if not m:
        return None
    args = ARGS_RE.search(text)
    return m.group(1), args.group(1) if args else ""


def human_prompt(line: dict) -> bool:
    """Un messaggio scritto dall'utente: non una notifica, un hook o il testo di una skill."""
    origin = line.get("origin")
    return line.get("type") == "user" and isinstance(origin, dict) and origin.get("kind") == "human"


def removed_branch(command: str, args: str) -> str | None:
    """5_remove-worktree riceve il worktree `<prefix>+<base-name>`: il branch è `<prefix>/<base-name>`."""
    if command != REMOVE_COMMAND:
        return None
    name = next((token for token in args.split() if "+" in token), None)
    return name.rstrip("/").rsplit("/", 1)[-1].replace("+", "/", 1) if name else None


def read_jsonl(path: Path):
    try:
        with path.open(encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                try:
                    line = json.loads(raw)
                except json.JSONDecodeError:
                    ERRORS["transcript"] += 1
                    continue
                if isinstance(line, dict):
                    yield line
    except OSError:
        ERRORS["transcript"] += 1


def count_usage(tokens: dict, line: dict, seen: set) -> None:
    """Somma l'usage di una riga assistant, una volta per requestId (le righe lo ripetono).

    Una riga senza requestId né id del messaggio non ha doppioni riconoscibili: conta sempre.
    """
    msg = line.get("message") or {}
    usage, model = msg.get("usage"), msg.get("model")
    if line.get("type") != "assistant" or not isinstance(usage, dict) or not model or model == SYNTHETIC_MODEL:
        return
    key = line.get("requestId") or msg.get("id")
    if key in seen:
        return
    if key:
        seen.add(key)
    t = tokens.setdefault(model, {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0})
    t["input"] += usage.get("input_tokens") or 0
    t["output"] += usage.get("output_tokens") or 0
    t["cache_read"] += usage.get("cache_read_input_tokens") or 0
    t["cache_write"] += usage.get("cache_creation_input_tokens") or 0


def new_segment(command: str | None, issues: frozenset, branch: str | None, session: str) -> dict:
    return {
        "command": command, "issues": issues, "branch": branch, "session": session,
        "start": None, "started_at": None, "end": None, "ended_at": None, "last": None,
        "active": 0.0, "version": None, "tokens": {}, "subagents": [], "first_level": [], "metrics": [],
        "closed": False,
    }


def add_line(seg: dict, line: dict, ts: datetime) -> None:
    if seg["last"] is not None:
        seg["active"] += min(max((ts - seg["last"]).total_seconds(), 0.0), GAP_CAP_SECONDS)
    seg["last"] = ts
    if seg["start"] is None:
        seg["start"], seg["started_at"] = ts, line["timestamp"]
    if seg["end"] is None or ts >= seg["end"]:
        seg["end"], seg["ended_at"] = ts, line["timestamp"]
    if line.get("version"):
        seg["version"] = line["version"]


def session_segments(path: Path, seen_lines: set, seen_requests: set) -> tuple[list[dict], dict]:
    """Divide una sessione in tratti, uno per command del workflow.

    Un tratto finisce al command successivo o al primo messaggio dell'utente dopo una riga
    workflow-metrics del suo command, che chiude il report: quello che l'utente chiede dopo non è
    lavoro del command. Le righe fuori dai command formano un tratto senza command per ogni gitBranch.
    Una sessione ripresa in un file nuovo ricopia le righe della sessione di partenza con lo
    stesso `uuid`: una riga già vista in `seen_lines` decide solo il tratto corrente, senza
    aggiungere tempo né token. Restituisce (tratti, mappa id del tool_use che lancia un
    subagente -> tratto).
    """
    session = path.stem
    segments: list[dict] = []
    prelude: dict[str, dict] = {}
    current = None
    tool_uses: dict[str, dict] = {}
    for line in read_jsonl(path):
        ts = parse_ts(line.get("timestamp")) if line.get("type") in TIMED_TYPES else None
        if ts is None:
            continue
        command = workflow_command(line)
        if command:
            current = new_segment(command[0], frozenset(issues_in(command[1])), removed_branch(*command), session)
            segments.append(current)
        elif current is not None and current["closed"] and human_prompt(line):
            current = None
        if current is not None and line.get("type") == "assistant" and metrics_lines(line, current["command"]):
            current["closed"] = True
        uuid = line.get("uuid")
        if uuid in seen_lines:
            continue
        if uuid:
            seen_lines.add(uuid)
        seg = current
        if seg is None:
            branch = line.get("gitBranch")
            if not branch:
                continue
            if branch not in prelude:
                prelude[branch] = new_segment(None, frozenset(), branch, session)
            seg = prelude[branch]
        add_line(seg, line, ts)
        count_usage(seg["tokens"], line, seen_requests)
        if line.get("type") == "assistant":
            seg["metrics"].extend(metrics_lines(line, seg["command"]))
            content = (line.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if (isinstance(block, dict) and block.get("type") == "tool_use"
                        and block.get("name") in ("Agent", "Task") and block.get("id")):
                    tool_uses[block["id"]] = seg
    return [s for s in [*prelude.values(), *segments] if s["start"] is not None], tool_uses


def load_subagents(directory: Path) -> dict[str, dict]:
    agents = {}
    for path in sorted(directory.glob("agent-*.jsonl")):
        agent_id = path.stem.removeprefix("agent-")
        meta_path = path.with_name(f"{path.stem}.meta.json")
        meta = {}
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                ERRORS["transcript"] += 1
            if not isinstance(meta, dict):
                meta = {}
        tokens: dict = {}
        seen: set = set()
        first = None
        prompt = None
        for line in read_jsonl(path):
            if first is None and line.get("type") in TIMED_TYPES:
                first = parse_ts(line.get("timestamp"))
            if prompt is None and line.get("type") == "user":
                prompt = message_text(line)
            count_usage(tokens, line, seen)
        override = GPT_MODEL_RE.search(prompt or "")
        # gpt-bridge: nome della mod fino al 2026-12-04, per i transcript storici.
        if override and str(meta.get("agentType", "")).startswith(("litellm-bridge:", "gpt-bridge:")):
            model = override.group(1)
            merged = {k: sum(t[k] for t in tokens.values()) for k in ("input", "output", "cache_read", "cache_write")}
            tokens = {model: merged} if tokens else {}
            meta = {**meta, "model": model}
        agents[agent_id] = {"meta": meta, "tokens": tokens, "first": first}
    return agents


def attach_subagents(agents: dict, tool_uses: dict, command_segments: list[dict]) -> None:
    """Lega ogni subagente a un tratto: padre, poi toolUseId, poi tempo della prima riga."""

    def resolve(agent_id: str, visited: set) -> dict | None:
        visited.add(agent_id)
        meta = agents[agent_id]["meta"]
        parent = meta.get("parentAgentId")
        if parent in agents and parent not in visited:
            return resolve(parent, visited)
        if meta.get("toolUseId") in tool_uses:
            return tool_uses[meta["toolUseId"]]
        first = agents[agent_id]["first"]
        if first is None:
            return None
        before = [s for s in command_segments if s["start"] <= first]
        return before[-1] if before else None

    for agent_id, agent in agents.items():
        seg = resolve(agent_id, set())
        if seg is None:
            continue
        meta = agent["meta"]
        seg["subagents"].append({
            "type": meta.get("agentType"),
            "model": meta.get("model"),
            "effort": meta.get("effort"),
            "depth": meta.get("spawnDepth"),
            "tokens": agent["tokens"],
        })
        if not meta.get("parentAgentId"):
            seg["first_level"].append({"type": meta.get("agentType"), "model": meta.get("model")})


def transcript_folders(projects_dir: Path, project_root: Path) -> list[Path]:
    enc = re.sub(r"[^A-Za-z0-9]", "-", str(project_root))
    folders = [projects_dir / enc] if (projects_dir / enc).is_dir() else []
    return folders + sorted(p for p in projects_dir.glob(f"{enc}--claude-worktrees-*") if p.is_dir())


def first_timestamp(path: Path) -> str:
    for line in read_jsonl(path):
        if line.get("type") in TIMED_TYPES and isinstance(line.get("timestamp"), str):
            return line["timestamp"]
    return ""


def continued_in(path: Path) -> str | None:
    """La sessione in cui questa è stata ripresa (riga `continued-in`, scritta in fondo al file)."""
    try:
        with path.open("rb") as fh:
            fh.seek(max(fh.seek(0, os.SEEK_END) - CONTINUED_IN_TAIL, 0))
            tail = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    for raw in reversed(tail.splitlines()):
        if '"continued-in"' in raw:
            try:
                line = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(line, dict) and line.get("type") == "continued-in":
                return line.get("continuedInSessionId")
    return None


def collect_segments(folders: list[Path]) -> list[dict]:
    result = []
    seen_lines: set = set()
    seen_requests: set = set()
    paths = [p for folder in folders for p in folder.glob("*.jsonl")]
    copies = {continued_in(p) for p in paths}
    # Dalla sessione più vecchia: le righe ricopiate da una ripresa restano alla sessione di partenza.
    # La copia ha la stessa prima riga dell'originale: a parità va dopo la sessione che la nomina
    # in `continued-in`; senza quella riga decide l'ultima scrittura del file.
    paths.sort(key=lambda p: (parse_ts(first_timestamp(p)) or datetime.min.replace(tzinfo=timezone.utc),
                              p.stem in copies, p.stat().st_mtime, p.name))
    for path in paths:
        segments, tool_uses = session_segments(path, seen_lines, seen_requests)
        command_segments = sorted((s for s in segments if s["command"]), key=lambda s: s["start"])
        agents = load_subagents(path.parent / path.stem / "subagents")
        attach_subagents(agents, tool_uses, command_segments)
        result.extend(segments)
    return result


def pick_pr(candidates: list[dict], start: datetime, after_merge: bool) -> dict:
    """Tra PR con le stesse issue (o lo stesso branch) sceglie quella del tratto.

    Un tratto di lavoro va alla prima PR mergiata dopo il suo inizio; un tratto di
    5_remove-worktree, che arriva dopo il merge, all'ultima mergiata prima.
    """
    before = [p for p in candidates if p["merged"] <= start]
    after = [p for p in candidates if p["merged"] >= start]
    if after_merge and before:
        return max(before, key=lambda p: p["merged"])
    if after:
        return min(after, key=lambda p: p["merged"])
    return max(candidates, key=lambda p: p["merged"])


def assign_segments(segments: list[dict], prs: list[dict]) -> list[dict]:
    """Assegna i tratti alle PR. Restituisce i tratti con un command che non trovano una PR."""
    by_issues: dict[frozenset, list[dict]] = {}
    by_branch: dict[str, list[dict]] = {}
    for pr in prs:
        if pr["issues"]:
            by_issues.setdefault(frozenset(pr["issues"]), []).append(pr)
        by_branch.setdefault(pr["branch"], []).append(pr)
    unassigned = []
    for seg in segments:
        if seg["branch"]:
            candidates = by_branch.get(seg["branch"])
        elif seg["issues"]:
            # Senza una PR con le stesse issue, vale la PR il cui branch le contiene tutte: un
            # command può nominare solo una parte del lotto (es. una issue già chiusa).
            candidates = by_issues.get(seg["issues"]) or [
                pr for issues, group in by_issues.items() if seg["issues"] < issues for pr in group]
        else:
            # Un tratto senza issue non identifica una PR: sarebbe uguale a ogni branch senza issue.
            candidates = None
        if candidates:
            pick_pr(candidates, seg["start"], seg["command"] == REMOVE_COMMAND)["segments"].append(seg)
        elif seg["command"]:
            unassigned.append(seg)
    return unassigned


# --- Fonti per la PR -----------------------------------------------------------------------


def fetch_linear(issue_ids: list[str]) -> dict[str, dict | None]:
    fields = "identifier estimate priority labels{nodes{name}}"

    def document(ids: list[str]) -> str:
        return "{ " + " ".join(f'i{k}: issue(id:"{iid}"){{ {fields} }}' for k, iid in enumerate(ids)) + " }"

    nodes: dict[str, dict | None] = {}
    for start in range(0, len(issue_ids), LINEAR_BATCH):
        chunk = issue_ids[start:start + LINEAR_BATCH]
        data, graphql_error = linear(document(chunk))
        if data is not None:
            nodes.update({iid: data.get(f"i{k}") for k, iid in enumerate(chunk)})
            continue
        if not graphql_error:
            ERRORS["linear"] += 1
            print("workflow-metrics: Linear non raggiungibile, valori null", file=sys.stderr)
            return nodes
        # Una issue inesistente fa fallire tutto il blocco: si riprova una issue per volta.
        for iid in chunk:
            data, graphql_error = linear(document([iid]))
            if data is None:
                ERRORS["linear"] += 1
                if not graphql_error:
                    print("workflow-metrics: Linear non raggiungibile, valori null", file=sys.stderr)
                    return nodes
            else:
                nodes[iid] = data.get("i0")
    return nodes


def linear_entry(issue: str, node) -> dict:
    if not isinstance(node, dict):
        return {"id": issue, "estimate": None, "priority": None, "labels": None}
    labels = ((node.get("labels") or {}).get("nodes")) or []
    return {
        "id": issue,
        "estimate": node.get("estimate"),
        "priority": node.get("priority"),
        "labels": [label.get("name") for label in labels if isinstance(label, dict)],
    }


def ci_counts(rollup) -> tuple[int | None, int | None]:
    if not rollup:
        return None, None
    # CheckRun ha `conclusion`, StatusContext ha `state`.
    results = [(c.get("conclusion") or c.get("state") or "").upper() for c in rollup if isinstance(c, dict)]
    return sum(r in CI_SUCCESS for r in results), sum(r in CI_FAILURE for r in results)


def pr_details(repo: str, number: int) -> dict | None:
    out = gh("pr", "view", str(number), "-R", repo, "--json",
             "additions,deletions,changedFiles,commits,statusCheckRollup,files,mergeCommit")
    try:
        data = json.loads(out) if out is not None else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        ERRORS["gh"] += 1
        return None
    return data


def claude_md_commit(project: Path, merge_commit) -> str | None:
    oid = merge_commit.get("oid") if isinstance(merge_commit, dict) else None
    if not oid:
        return None
    out = git(project, "log", "-1", "--format=%H", f"{oid}^1", "--", "CLAUDE.md")
    if out is None:
        ERRORS["git"] += 1
    return out or None


def trinity_commit(ref: str, before: str | None) -> str | None:
    if before is None:
        return None
    out = git(TRINITY_ROOT, "log", "-1", "--first-parent", "--format=%H", f"--before={before}", ref)
    if out is None:
        ERRORS["git"] += 1
    return out or None


def memory_and_handoff(paths: list[str]) -> tuple[bool, bool]:
    """Se tra i percorsi c'è un file sotto `memory/` e un file `handoff.md`.

    Non conta `memory/metriche.jsonl`: lo scrive `5_remove-worktree` anche nei progetti senza
    `memory/`, e farebbe sembrare che il progetto la usi.
    """
    return (any(p.startswith("memory/") and p != RECORDS_FILE for p in paths),
            any(p.rsplit("/", 1)[-1] == "handoff.md" for p in paths))


def phase_record(seg: dict) -> dict:
    return {
        "command": seg["command"],
        "session": seg["session"],
        "started_at": seg["started_at"],
        "ended_at": seg["ended_at"],
        "active_minutes": round(seg["active"] / 60, 1),
        "tokens": seg["tokens"],
        "subagents": seg["subagents"],
    }


def work_model(segments: list[dict]) -> str | None:
    """Il modello che ha scritto il codice: quello della sessione con più token di output in
    2_work-issue. I subagenti non contano: trinity:implementer eredita il modello della sessione."""
    output: Counter = Counter()
    for seg in segments:
        if seg["command"] == WORK_COMMAND:
            for model, counts in seg["tokens"].items():
                output[model] += counts["output"]
    return output.most_common(1)[0][0] if output else None


def effort_estimate(segments: list[dict]) -> str | None:
    """L'effort dell'ultima riga valida di 1_create-worktree."""
    efforts = [m.get("effort") for s in segments if s["command"] == CREATE_COMMAND for m in s["metrics"]]
    efforts = [e for e in efforts if e in EFFORTS]
    return efforts[-1] if efforts else None


def review_rounds(segments: list[dict]) -> list[dict] | None:
    """Le righe dei command di review in ordine di tempo; in un tratto, l'ultima per ogni round,
    nell'ordine in cui compare l'ultima volta (quello del report finale)."""
    rounds = []
    for seg in segments:
        if seg["command"] in REVIEW_COMMANDS:
            last: dict = {}
            for m in seg["metrics"]:
                last.pop(m.get("round"), None)
                last[m.get("round")] = m
            rounds.extend(last.values())
    return rounds or None


def tree_has(project: Path, merge_commit) -> tuple[bool, bool]:
    """Se l'albero del merge della PR ha `memory/` e `handoff.md`: prima che esistano il dato è null."""
    oid = merge_commit.get("oid") if isinstance(merge_commit, dict) else None
    out = git(project, "ls-tree", "-r", "--name-only", oid) if oid else None
    if oid and out is None:
        ERRORS["git"] += 1
    return memory_and_handoff(out.splitlines() if out else [])


def build_record(repo: str, pr: dict, project: Path, linear_nodes: dict, trinity_ref: str) -> dict:
    segments = sorted(pr["segments"], key=lambda s: s["start"])
    commands = [s for s in segments if s["command"]]
    versions = [s["version"] for s in segments if s["version"]]
    title = TITLE_RE.match(pr["title"] or "")
    details = pr_details(repo, pr["number"]) or {}
    ci_success, ci_failure = ci_counts(details.get("statusCheckRollup"))
    files = [f.get("path", "") for f in details["files"] if isinstance(f, dict)] if isinstance(details.get("files"), list) else None
    if files is not None and isinstance(details.get("changedFiles"), int) and len(files) < details["changedFiles"]:
        files = None  # gh restituisce al massimo 100 file: un elenco troncato non dice cosa manca.
    # null quando il progetto non ha `memory/` o `handoff.md`, o gh non dà tutti i file della PR.
    touched = memory_and_handoff(files) if files is not None else (None, None)
    has = tree_has(project, details.get("mergeCommit"))
    memory_updated, handoff_updated = (t if h else None for t, h in zip(touched, has))
    commits = details.get("commits")
    return {
        "schema": SCHEMA,
        "repo": repo,
        "pr": pr["number"],
        "issues": pr["issues"],
        "branch": pr["branch"],
        "model": work_model(segments),
        "title_type": title.group(1) if title else None,
        "title_scope": title.group(2) if title else None,
        "linear": [linear_entry(i, linear_nodes.get(i)) for i in pr["issues"]],
        "effort_estimate": effort_estimate(segments),
        "workflow": {
            "trinity_commit": trinity_commit(trinity_ref, commands[-1]["started_at"] if commands else None),
            "claude_md_commit": claude_md_commit(project, details.get("mergeCommit")),
            "claude_code_version": versions[-1] if versions else None,
        },
        "timeline": {
            "first_command_at": commands[0]["started_at"] if commands else None,
            "pr_opened_at": pr["created_at"],
            "merged_at": pr["merged_at"],
        },
        "phases": [phase_record(s) for s in segments],
        "review": {
            "rounds": review_rounds(segments),
            "reviewers": [r for s in segments if s["command"] in REVIEW_COMMANDS for r in s["first_level"]
                          if "reviewer" in (r["type"] or "")],
        },
        "change": {
            "files_changed": details.get("changedFiles"),
            "additions": details.get("additions"),
            "deletions": details.get("deletions"),
            "commits": len(commits) if isinstance(commits, list) else None,
        },
        "delivery": {
            "ci_success": ci_success,
            "ci_failure": ci_failure,
            "merged": True,
            "memory_updated": memory_updated,
            "handoff_updated": handoff_updated,
        },
    }


# --- CLI -----------------------------------------------------------------------------------


def default_projects_dir() -> Path:
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(config) / "projects" if config else Path.home() / ".claude" / "projects"


def list_prs(repo: str) -> list[dict] | None:
    out = gh("pr", "list", "-R", repo, "--state", "merged", "--limit", "1000", "--json",
             "number,title,createdAt,mergedAt,headRefName,baseRefName")
    try:
        items = json.loads(out) if out is not None else None
    except json.JSONDecodeError:
        return None
    if not isinstance(items, list):
        return None
    prs = []
    for item in items:
        merged = parse_ts(item.get("mergedAt"))
        if merged is None:
            continue
        branch = item.get("headRefName") or ""
        prs.append({
            "number": item["number"], "title": item.get("title"), "branch": branch,
            "issues": parse_branch(branch), "created_at": item.get("createdAt"),
            "merged_at": item.get("mergedAt"), "merged": merged, "segments": [],
        })
    return sorted(prs, key=lambda p: p["number"])


def save_records(path: Path, records: list[dict]) -> tuple[int, int]:
    """Aggiunge i record al file e restituisce (nuovi, sostituiti).

    Un record con stessi `repo` e `pr` sostituisce quello vecchio. Le altre righe restano com'erano,
    anche se illeggibili, byte per byte. Il file si riscrive in un colpo solo con `os.replace`.
    """
    keys = {(r["repo"], r["pr"]) for r in records}
    kept, old_keys = [], set()
    if path.exists():
        # Solo "\n" separa le righe: splitlines() spezzerebbe anche su U+2028 e U+0085, che
        # json.dumps con ensure_ascii=False lascia dentro le stringhe.
        for line in path.read_text(encoding="utf-8", errors="surrogateescape", newline="").split("\n"):
            if not line.strip():
                continue
            try:
                old = json.loads(line)
            except json.JSONDecodeError:
                old = None
            repo, pr = (old.get("repo"), old.get("pr")) if isinstance(old, dict) else (None, None)
            key = (repo, pr) if isinstance(repo, str) and isinstance(pr, int) else None
            if key in keys:
                old_keys.add(key)
            else:
                kept.append(line)
    lines = kept + [json.dumps(r, ensure_ascii=False) for r in records]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", errors="surrogateescape", newline="\n")
    os.replace(tmp, path)
    return len(keys - old_keys), len(old_keys)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record di metriche del workflow, una riga JSON per PR mergiata.")
    parser.add_argument("project", help="cartella del progetto (repo git con remote GitHub)")
    parser.add_argument("--pr", type=int, help="solo questa PR")
    parser.add_argument("--projects-dir", type=Path, default=None,
                        help="cartella dei transcript (default: $CLAUDE_CONFIG_DIR/projects o ~/.claude/projects)")
    parser.add_argument("--output", type=Path, default=None,
                        help="file .jsonl dove aggiungere i record al posto di stdout; "
                             "il record di una PR già presente viene sostituito")
    args = parser.parse_args(argv)
    ERRORS.clear()

    project = Path(args.project).resolve()
    if not project.is_dir():
        print(f"workflow-metrics: cartella inesistente: {project}", file=sys.stderr)
        return 2
    common = git(project, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        print(f"workflow-metrics: non è un repository git: {project}", file=sys.stderr)
        return 2
    # La radice del worktree principale dà il nome delle cartelle dei transcript.
    project_root = Path(common.removesuffix("/.git"))

    repo = (gh("repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner", cwd=project) or "").strip()
    prs = list_prs(repo) if repo else None
    if prs is None:
        print("workflow-metrics: impossibile elencare le PR mergiate con gh", file=sys.stderr)
        return 1
    selected = [p for p in prs if args.pr is None or p["number"] == args.pr]
    if args.pr is not None and not selected:
        print(f"workflow-metrics: PR #{args.pr} non trovata tra le PR mergiate di {repo}", file=sys.stderr)
        return 2

    # Le regole di assegnazione guardano tutte le PR, anche con --pr.
    folders = transcript_folders(args.projects_dir or default_projects_dir(), project_root)
    unassigned = assign_segments(collect_segments(folders), prs)

    trinity_ref = "origin/HEAD" if git(TRINITY_ROOT, "rev-parse", "--verify", "-q", "origin/HEAD") else "HEAD"
    linear_nodes = fetch_linear(sorted({i for p in selected for i in p["issues"]}))

    records = [build_record(repo, pr, project, linear_nodes, trinity_ref) for pr in selected]
    no_transcript = [pr["number"] for pr in selected if not pr["segments"]]
    saved = None
    if args.output:
        try:
            saved = save_records(args.output, records)
        except OSError as exc:
            print(f"workflow-metrics: impossibile scrivere {args.output}: {exc}", file=sys.stderr)
            return 1
    else:
        for record in records:
            print(json.dumps(record, ensure_ascii=False))

    print(f"workflow-metrics: {repo}, cartelle di transcript: {len(folders)}", file=sys.stderr)
    if saved:
        print(f"  {args.output}: record nuovi {saved[0]}, sostituiti {saved[1]}", file=sys.stderr)
    print(f"  PR elaborate: {len(selected)}", file=sys.stderr)
    listed = f" ({', '.join(f'#{n}' for n in no_transcript)})" if no_transcript else ""
    print(f"  PR senza transcript: {len(no_transcript)}{listed}", file=sys.stderr)
    # Per esempio un command con una parte delle issue del branch, o una PR non ancora mergiata.
    listed = "".join(f"\n    {s['session'][:8]} {s['started_at']} {s['command']}" for s in unassigned)
    print(f"  tratti di command senza PR: {len(unassigned)}{listed}", file=sys.stderr)
    print("  errori: " + ", ".join(f"{s} {ERRORS[s]}" for s in ("gh", "git", "linear", "transcript")), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
