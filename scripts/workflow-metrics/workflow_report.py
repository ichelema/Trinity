#!/usr/bin/env python3
"""Report Markdown delle metriche del workflow di Trinity, dai record di workflow_metrics.py.

Uso: workflow_report.py <cartella-progetto>... [--records FILE]... [--since YYYY-MM-DD]
     [--until YYYY-MM-DD] [--pr N] [--session ID] [--commit SHA] [--pi-dir DIR] [--output FILE]

Legge i record di `memory/metriche.jsonl` di ogni progetto (o i file di `--records`) e scrive il
report su stdout, o nel file di `--output`: avanzamento per settimana, token e costo stimato con il
listino di Pi, review, registro delle modifiche e, con `--commit`, il confronto prima e dopo quel
commit. Su stderr un riepilogo con soli conteggi.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import workflow_metrics as wm

KINDS = ("input", "output", "cache_read", "cache_write")
# Chiavi di `cost` nel listino di Pi, nello stesso ordine di KINDS; USD per milione di token.
PRICE_KEYS = ("input", "output", "cacheRead", "cacheWrite")
SEVERITIES = ("BLOCKER", "HIGH", "MEDIUM", "LOW")
STORE_ORDER = ("anthropic", "openai", "google", "deepseek")
EFFORT_SUFFIX_RE = re.compile(r"-(?:low|medium|high|xhigh|max)$")
TRINITY_PATHS = ("commands/", "agents/", "core-behavior.md", "CLAUDE_*.md")
NO_COMMAND = "(prima del primo command)"
DASH = "—"


# --- Record --------------------------------------------------------------------------------


def merged(record: dict) -> datetime:
    return wm.parse_ts(record["timeline"]["merged_at"]).astimezone(timezone.utc)


def valid(record) -> bool:
    if not (isinstance(record, dict) and isinstance(record.get("repo"), str) and isinstance(record.get("pr"), int)
            and isinstance(record.get("timeline"), dict) and isinstance(record.get("phases"), list)):
        return False
    return wm.parse_ts(record["timeline"].get("merged_at")) is not None


def load_records(paths: list[Path]) -> tuple[list[dict], int, int]:
    """I record dei file, uno per `repo`+`pr` (vale l'ultimo). Restituisce (record, letti, scartati)."""
    by_key: dict[tuple, dict] = {}
    read = skipped = 0
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            print(f"workflow-report: file dei record assente o illeggibile: {path}", file=sys.stderr)
            continue
        for line in text.split("\n"):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                record = None
            if not valid(record):
                skipped += 1
                continue
            read += 1
            by_key.pop((record["repo"], record["pr"]), None)
            by_key[(record["repo"], record["pr"])] = record
    return sorted(by_key.values(), key=merged), read, skipped


def only_session(records: list[dict], session: str) -> list[dict]:
    """Le PR con una fase della sessione, con le sole fasi di quella sessione."""
    kept = []
    for record in records:
        phases = [p for p in record["phases"] if (p.get("session") or "").startswith(session)]
        if phases:
            kept.append({**record, "phases": phases})
    return kept


def token_items(record: dict):
    """(command, modello, token) per ogni fase e ogni suo subagente, annidati compresi."""
    for phase in record["phases"]:
        for tokens in [phase.get("tokens") or {}, *((s.get("tokens") or {}) for s in phase.get("subagents") or [])]:
            for model, counts in tokens.items():
                yield phase.get("command"), model, counts


def rounds_of(record: dict) -> list | None:
    rounds = (record.get("review") or {}).get("rounds")
    return rounds if isinstance(rounds, list) else None


def reviewers_of(record: dict):
    for rnd in rounds_of(record) or []:
        for reviewer in (rnd.get("reviewers") or []) if isinstance(rnd, dict) else []:
            if isinstance(reviewer, dict):
                yield reviewer


def count(value) -> int:
    """Un conteggio della riga workflow-metrics: null (valore ignoto) vale 0."""
    return value if isinstance(value, int) else 0


# --- Listino di Pi -------------------------------------------------------------------------


def load_prices(pi_dir: Path) -> tuple[dict | None, str | None]:
    """Il listino: id -> cost. Prima models.json (modelli personalizzati), poi models-store.json.

    Restituisce (listino, nota); listino None se models-store.json manca o un file è illeggibile.
    """
    prices: dict[str, dict] = {}
    for name in ("models.json", "models-store.json"):
        path = pi_dir / name
        if name == "models.json" and not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            data = None
        if not isinstance(data, dict):
            return None, f"Listino di Pi assente o illeggibile (`{path}`): i costi non sono calcolati."
        if name == "models.json":
            providers = list((data.get("providers") or {}).values())
        else:
            # Stabile: dopo i quattro provider principali, gli altri nell'ordine del file.
            order = sorted(data, key=lambda p: STORE_ORDER.index(p) if p in STORE_ORDER else len(STORE_ORDER))
            providers = [data[p] for p in order]
        for provider in providers:
            for model in (provider.get("models") or []) if isinstance(provider, dict) else []:
                if isinstance(model, dict) and isinstance(model.get("id"), str) and isinstance(model.get("cost"), dict):
                    prices.setdefault(model["id"], model["cost"])
    return prices, None


def price_of(model: str, prices: dict | None) -> dict | None:
    """Il prezzo del modello: id esatto, poi il nome LiteLLM ricondotto all'id di Pi.

    `claude-gpt-6-2-sol-high` -> `gpt-6.2-sol`: senza `claude-`, senza effort, punto tra le cifre.
    """
    if prices is None:
        return None
    if model in prices:
        return prices[model]
    name = EFFORT_SUFFIX_RE.sub("", model.removeprefix("claude-"))
    return prices.get(re.sub(r"(?<=\d)-(?=\d)", ".", name))


def cost_of(model: str, counts: dict, prices: dict | None) -> float | None:
    price = price_of(model, prices)
    if price is None:
        return None
    return sum((counts.get(k) or 0) * (price.get(p) or 0) for k, p in zip(KINDS, PRICE_KEYS)) / 1_000_000


# --- Numeri per PR -------------------------------------------------------------------------


def pr_stats(record: dict, prices: dict | None) -> dict:
    """I numeri di una PR. Senza fasi, minuti, token e costo sono None."""
    phases = record["phases"]
    items = list(token_items(record))
    costs = [cost_of(model, counts, prices) for _, model, counts in items]
    rounds = rounds_of(record)
    ci_failure = (record.get("delivery") or {}).get("ci_failure")
    return {
        "minutes": sum(p.get("active_minutes") or 0 for p in phases) if phases else None,
        "tokens": sum(counts.get(k) or 0 for _, _, counts in items for k in KINDS) if phases else None,
        # Costo completo: ogni modello della PR ha un prezzo.
        "cost": sum(costs) if phases and None not in costs else None,
        "rounds": len(rounds) if rounds is not None else None,
        "findings": (sum(count((r.get("findings") or {}).get(s)) for r in reviewers_of(record) for s in SEVERITIES)
                     if rounds is not None else None),
        "ci_failed": ci_failure > 0 if isinstance(ci_failure, int) else None,
    }


# --- Formattazione -------------------------------------------------------------------------


def num(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0")


def usd(value: float | None) -> str:
    return DASH if value is None else f"${value:.2f}"


def with_n(values: list, aggregate, fmt=num) -> str:
    """Il valore aggregato dei valori non None, con il numero di PR da cui viene."""
    values = [v for v in values if v is not None]
    return f"{fmt(aggregate(values))} ({len(values)} PR)" if values else f"{DASH} (0 PR)"


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    return lines + ["| " + " | ".join(row) + " |" for row in rows]


def week_label(day: date) -> str:
    iso = day.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def weeks_between(first: datetime, last: datetime) -> list[str]:
    """Le settimane ISO dalla prima all'ultima data, comprese quelle senza PR."""
    monday = first.date() - timedelta(days=first.weekday())
    weeks = []
    while monday <= last.date():
        weeks.append(week_label(monday))
        monday += timedelta(days=7)
    return weeks


# --- Sezioni -------------------------------------------------------------------------------


def header_section(records: list[dict], filters: list[str]) -> list[str]:
    repos = sorted({r["repo"] for r in records})
    lines = ["# Metriche del workflow", "",
             f"- Progetti: {', '.join(f'`{r}`' for r in repos) or DASH}"]
    if records:
        lines.append(f"- Periodo (merge): dal {merged(records[0]).date()} al {merged(records[-1]).date()}")
    lines += [f"- Filtri: {', '.join(filters) or 'nessuno'}", f"- PR: {len(records)}", ""]
    return lines


def progress_section(records: list[dict], stats: dict) -> list[str]:
    lines = ["## Avanzamento", "",
             "Minuti attivi: somma degli `active_minutes` delle fasi della PR, senza le pause.", ""]
    repos = sorted({r["repo"] for r in records})
    all_weeks = weeks_between(merged(records[0]), merged(records[-1]))
    series = {}
    for repo in repos:
        own = [r for r in records if r["repo"] == repo]
        by_week: dict[str, list[dict]] = {}
        for record in own:
            by_week.setdefault(week_label(merged(record).date()), []).append(record)
        rows = []
        for week in weeks_between(merged(own[0]), merged(own[-1])):
            group = by_week.get(week, [])
            minutes = [stats[id(r)]["minutes"] for r in group]
            rows.append([week, str(len(group)), with_n(minutes, statistics.median) if group else DASH])
        lines += [f"### `{repo}`", "", *table(["Settimana", "PR mergiate", "Minuti attivi (mediana)"], rows), ""]
        series[repo] = [len(by_week.get(week, [])) for week in all_weeks]
    lines += ["```mermaid", "xychart-beta", '    title "PR mergiate per settimana"',
              "    x-axis [" + ", ".join(f'"{w}"' for w in all_weeks) + "]", '    y-axis "PR"']
    lines += [f'    bar "{repo}" [{", ".join(map(str, values))}]' for repo, values in series.items()]
    return lines + ["```", ""]


def cost_section(records: list[dict], stats: dict, prices: dict | None, price_note: str | None) -> list[str]:
    by_command: dict[tuple, dict] = {}
    by_model: dict[str, dict] = {}
    for record in records:
        for command, model, counts in token_items(record):
            for totals in (by_command.setdefault((command, model), dict.fromkeys(KINDS, 0)),
                           by_model.setdefault(model, dict.fromkeys(KINDS, 0))):
                for k in KINDS:
                    totals[k] += counts.get(k) or 0

    def row(label: list[str], model: str, totals: dict) -> list[str]:
        return [*label, *(str(totals[k]) for k in KINDS), usd(cost_of(model, totals, prices))]

    kinds = list(KINDS)
    lines = ["## Costi", "", "### Token per command e per modello", "", "Fasi e subagenti, annidati compresi.", ""]
    ordered = sorted(by_command, key=lambda key: (key[0] is not None, key[0] or "", key[1]))
    lines += table(["Command", "Modello", *kinds, "Costo stimato"],
                   [row([NO_COMMAND if c is None else f"`{c}`", f"`{m}`"], m, by_command[(c, m)]) for c, m in ordered])
    lines += ["", "### Totale per modello", ""]
    lines += table(["Modello", *kinds, "Costo stimato"],
                   [row([f"`{m}`"], m, by_model[m]) for m in sorted(by_model)])
    lines.append("")
    if price_note:
        lines += [price_note, ""]
    else:
        missing = sorted(m for m in by_model if price_of(m, prices) is None)
        if missing:
            lines += [f"Modelli senza prezzo nel listino di Pi: {', '.join(f'`{m}`' for m in missing)}.", ""]
        lines += ["Il costo usa il listino di Pi senza le fasce `tiers` per contesto lungo: il record somma i "
                  "token per fase, non per richiesta, e il costo è una stima per difetto.", ""]

    reviewed = [stats[id(r)]["rounds"] for r in records]
    lines += ["### Review", "",
              f"- Round di review per PR (media): {with_n(reviewed, statistics.mean)}",
              f"- PR senza dati di review: {reviewed.count(None)}", ""]
    columns = ["n", *SEVERITIES, "confirmed", "plausible", "refuted"]
    by_reviewer: dict[str, dict] = {}
    for record in records:
        for reviewer in reviewers_of(record):
            totals = by_reviewer.setdefault(str(reviewer.get("model")), dict.fromkeys(columns, 0))
            totals["n"] += 1
            findings = reviewer.get("findings") or {}
            for key in SEVERITIES:
                totals[key] += count(findings.get(key))
            for key in ("confirmed", "plausible", "refuted"):
                totals[key] += count(reviewer.get(key))
    if by_reviewer:
        lines += table(["Modello del reviewer", "Reviewer lanciati", *SEVERITIES, "Confirmed", "Plausible", "Refuted"],
                       [[f"`{m}`", *(str(by_reviewer[m][k]) for k in columns)] for m in sorted(by_reviewer)])
        lines += ["", "Un conteggio null nella riga `workflow-metrics` vale 0.", ""]
    return lines


def git_changes(repo_dir: Path, ref: str, paths: tuple[str, ...], since: datetime, until: datetime) -> list | None:
    out = wm.git(repo_dir, "log", f"--since={since.isoformat()}", f"--until={until.isoformat()}",
                 "--format=%cI%x09%h%x09%s", ref, "--", *paths)
    if out is None:
        return None
    changes = []
    for line in out.splitlines():
        stamp, short, subject = line.split("\t", 2)
        changes.append((wm.parse_ts(stamp).astimezone(timezone.utc), short, subject))
    return changes


def project_name(project: Path) -> str:
    """Il nome della radice del worktree principale: un worktree ha il nome del branch."""
    common = wm.git(project, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common.removesuffix("/.git")).name if common else project.name


def changes_section(records: list[dict], projects: list[Path], trinity_ref: str) -> list[str]:
    starts = [wm.parse_ts(r["timeline"].get(k)) for r in records for k in ("first_command_at", "pr_opened_at")]
    since = min(s.astimezone(timezone.utc) for s in starts + [merged(records[0])] if s is not None)
    until = merged(records[-1])
    lines = ["## Registro delle modifiche", "",
             f"Commit dal {since:%Y-%m-%d %H:%M} al {until:%Y-%m-%d %H:%M} UTC: Trinity (`commands/`, `agents/`, "
             "`core-behavior.md`, `CLAUDE_*.md`) e `CLAUDE.md` di ogni progetto.", ""]
    sources = [("Trinity", wm.TRINITY_ROOT, trinity_ref, TRINITY_PATHS)]
    sources += [(project_name(p), p, "HEAD", ("CLAUDE.md",)) for p in projects]
    rows = []
    for origin, repo_dir, ref, paths in sources:
        changes = git_changes(repo_dir, ref, paths, since, until)
        if changes is None:
            lines.append(f"- Errore di git su `{repo_dir}`: commit di {origin} non elencati.")
            continue
        rows += [(when, origin, short, subject) for when, short, subject in changes]
    if lines[-1] != "":
        lines.append("")
    if not rows:
        return lines + ["Nessun commit nel periodo.", ""]
    rows.sort(key=lambda r: r[0])
    return lines + table(["Data (UTC)", "Origine", "Commit", "Oggetto"],
                         [[f"{w:%Y-%m-%d %H:%M}", o, f"`{h}`", s.replace("|", "\\|")] for w, o, h, s in rows]) + [""]


def resolve_commit(sha: str, projects: list[Path]) -> tuple[Path, str, str] | None:
    """Dove sta il commit: (repository, campo di `workflow` da confrontare, hash completo)."""
    candidates = [(wm.TRINITY_ROOT, "trinity_commit")] + [(p, "claude_md_commit") for p in projects]
    for repo_dir, field in candidates:
        full = wm.git(repo_dir, "rev-parse", "--verify", "-q", f"{sha}^{{commit}}")
        if full:
            return repo_dir, field, full
    return None


def compare_section(records: list[dict], stats: dict, target: tuple[Path, str, str]) -> list[str]:
    repo_dir, field, full = target
    groups: dict[str, list[dict]] = {"prima": [], "dopo": [], "senza": []}
    for record in records:
        commit = (record.get("workflow") or {}).get(field)
        if not isinstance(commit, str) or not wm.git(repo_dir, "rev-parse", "--verify", "-q", f"{commit}^{{commit}}"):
            groups["senza"].append(record)
        elif wm.git(repo_dir, "merge-base", "--is-ancestor", full, commit) is not None:
            groups["dopo"].append(record)
        else:
            groups["prima"].append(record)

    def cells(key: str, aggregate, fmt=num) -> list[str]:
        return [with_n([stats[id(r)][key] for r in groups[g]], aggregate, fmt) for g in ("prima", "dopo")]

    def ci(group: list[dict]) -> str:
        known = [stats[id(r)]["ci_failed"] for r in group if stats[id(r)]["ci_failed"] is not None]
        return f"{sum(known)} ({len(known)} PR)" if known else f"{DASH} (0 PR)"

    rows = [
        ["PR", str(len(groups["prima"])), str(len(groups["dopo"]))],
        ["Minuti attivi (mediana)", *cells("minutes", statistics.median)],
        ["Token totali (mediana)", *cells("tokens", statistics.median)],
        ["Costo stimato (mediana, PR con costo completo)", *cells("cost", statistics.median, usd)],
        ["Round di review (media)", *cells("rounds", statistics.mean)],
        ["Finding (media)", *cells("findings", statistics.mean)],
        ["PR con CI fallita", ci(groups["prima"]), ci(groups["dopo"])],
    ]
    origin = "Trinity" if field == "trinity_commit" else project_name(repo_dir)
    return ["## Confronto", "",
            f"Commit `{full[:7]}` di {origin}: «dopo» sono le PR con `workflow.{field}` che lo contiene, "
            "«prima» le altre con un commit noto.", "",
            *table(["", "Prima", "Dopo"], rows), "",
            f"PR senza versione (commit null o sconosciuto al repository): {len(groups['senza'])}.", "",
            "Tra parentesi il numero di PR da cui viene ogni valore. Con poche PR, e lotti diversi tra loro, "
            "solo una differenza grande è significativa (per esempio il reviewer su Fable contro Sonnet).", ""]


# --- CLI -----------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Report Markdown delle metriche del workflow.")
    parser.add_argument("projects", nargs="+", type=Path, help="cartelle dei progetti (repo git)")
    parser.add_argument("--records", type=Path, action="append",
                        help=f"file dei record da leggere al posto di <cartella>/{wm.RECORDS_FILE}; ripetibile")
    parser.add_argument("--since", type=date.fromisoformat, help="solo PR mergiate da questa data (UTC, inclusa)")
    parser.add_argument("--until", type=date.fromisoformat, help="solo PR mergiate fino a questa data (UTC, inclusa)")
    parser.add_argument("--pr", type=int, help="solo questa PR")
    parser.add_argument("--session", help="solo le fasi di questa sessione (ID o prefisso di almeno 8 caratteri)")
    parser.add_argument("--commit", help="confronta le PR prima e dopo questo commit (Trinity o progetto)")
    parser.add_argument("--pi-dir", type=Path, default=Path.home() / ".pi" / "agent",
                        help="cartella del listino di Pi (default: ~/.pi/agent)")
    parser.add_argument("--output", type=Path, help="file Markdown al posto di stdout")
    args = parser.parse_args(argv)

    projects = [p.resolve() for p in args.projects]
    for project in projects:
        if not project.is_dir():
            print(f"workflow-report: cartella inesistente: {project}", file=sys.stderr)
            return 2
    if args.session is not None and len(args.session) < 8:
        print("workflow-report: --session vuole un ID o un prefisso di almeno 8 caratteri", file=sys.stderr)
        return 2
    target = resolve_commit(args.commit, projects) if args.commit else None
    if args.commit and target is None:
        print(f"workflow-report: commit {args.commit} sconosciuto a Trinity e ai progetti", file=sys.stderr)
        return 2

    all_records, read, skipped = load_records(args.records or [p / wm.RECORDS_FILE for p in projects])
    records = [r for r in all_records
               if (args.since is None or merged(r).date() >= args.since)
               and (args.until is None or merged(r).date() <= args.until)
               and (args.pr is None or r["pr"] == args.pr)]
    if args.session:
        records = only_session(records, args.session)
    filters = [f"{name} `{value}`" for name, value in (("--since", args.since), ("--until", args.until),
                                                       ("--pr", args.pr), ("--session", args.session),
                                                       ("--commit", args.commit)) if value is not None]

    prices, price_note = load_prices(args.pi_dir)
    stats = {id(r): pr_stats(r, prices) for r in records}
    lines = header_section(records, filters)
    if records:
        trinity_ref = "origin/HEAD" if wm.git(wm.TRINITY_ROOT, "rev-parse", "--verify", "-q", "origin/HEAD") else "HEAD"
        lines += progress_section(records, stats)
        lines += cost_section(records, stats, prices, price_note)
        lines += changes_section(records, projects, trinity_ref)
        if target:
            lines += compare_section(records, stats, target)
    else:
        lines += ["Nessuna PR con questi filtri.", ""]
    text = "\n".join(lines)

    if args.output:
        try:
            args.output.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"workflow-report: impossibile scrivere {args.output}: {exc}", file=sys.stderr)
            return 1
    else:
        sys.stdout.write(text)
    print(f"workflow-report: record letti {read}, scartati {skipped}, PR nel report {len(records)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
