#!/usr/bin/env python3
"""Dashboard HTML delle metriche del workflow di Trinity, dai record di workflow_metrics.py.

Uso: workflow_dashboard.py <cartella-progetto>... [--pi-dir DIR] [--output FILE]

Legge i record di `memory/metriche.jsonl` di ogni progetto e scrive una pagina HTML sola, senza
server: i dati stanno dentro la pagina (il modello è `workflow_dashboard.html`) e i filtri girano
nel browser. La pagina confronta orchestratori, reviewer e review hard e soft a parità di effort, e
mostra i finding nel tempo con le modifiche di Trinity. Su stderr un riepilogo con soli conteggi.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import workflow_metrics as wm
import workflow_report as wr

TEMPLATE = Path(__file__).with_suffix(".html")
PLACEHOLDER = "__WORKFLOW_DATA__"
DEFAULT_OUTPUT = Path.home() / ".claude" / "tmp" / "analisi" / "workflow-dashboard.html"
FIX_LOOP = "4_review-fix-loop"
OUTCOMES = ("confirmed", "plausible", "unrealistic", "refuted")
# I due campi che dividono i finding per severità: l'esito dichiarato dal reviewer e quello finale.
DECLARED = ("confirmed", "plausible")
TRIAGE = ("fixed", "deferred", "discarded", "open")


def iso(value) -> str | None:
    """Il timestamp in UTC, nello stesso formato per tutta la pagina: si confronta come stringa."""
    stamp = wm.parse_ts(value)
    return stamp.astimezone(timezone.utc).isoformat(timespec="seconds") if stamp else None


# --- Righe per PR e per review -------------------------------------------------------------


def orchestrator(record: dict) -> str | None:
    """Il modello della sessione, come `wm.work_model`: più token di output in 2_work-issue.

    I record salvati prima del 2026-12-04 hanno in `model` l'etichetta del branch (`opus`): le fasi
    danno lo stesso nome a tutti i record. Senza 2_work-issue valgono tutte le fasi; senza fasi
    resta `model`.
    """
    for phases in ([p for p in record["phases"] if p.get("command") == wm.WORK_COMMAND], record["phases"]):
        output: Counter = Counter()
        for phase in phases:
            for model, counts in (phase.get("tokens") or {}).items():
                output[model] += counts.get("output") or 0
        if output:
            return output.most_common(1)[0][0]
    return record["model"] if isinstance(record.get("model"), str) else None


def phase_cost(phase: dict, prices: dict | None) -> float | None:
    """Il costo della fase con i suoi subagenti; None se un modello non ha prezzo."""
    costs = [wr.cost_of(model, counts, prices)
             for tokens in [phase.get("tokens") or {}, *((s.get("tokens") or {}) for s in phase.get("subagents") or [])]
             for model, counts in tokens.items()]
    return None if None in costs else sum(costs)


def round_shares(record: dict, rounds: list[dict], prices: dict | None) -> list[tuple]:
    """(costo, minuti, inizio) di ogni round, dalle fasi del suo command.

    La fase i di un command va al suo round i. Se fasi e round non sono lo stesso numero (un
    4_review-fix-loop ha più round in una fase; una review può non aver lasciato la riga), costo e
    minuti del command si dividono in parti uguali tra i suoi round.
    """
    shares: list[tuple] = [(None, None, None)] * len(rounds)
    for command in sorted(wm.REVIEW_COMMANDS):
        idx = [i for i, r in enumerate(rounds) if r.get("command") == command]
        phases = [p for p in record["phases"] if p.get("command") == command]
        if not idx or not phases:
            continue
        costs = [phase_cost(p, prices) for p in phases]
        minutes = [p.get("active_minutes") or 0 for p in phases]
        starts = [iso(p.get("started_at")) for p in phases]
        if len(phases) != len(idx):
            cost = None if None in costs else sum(costs) / len(idx)
            costs, minutes = [cost] * len(idx), [sum(minutes) / len(idx)] * len(idx)
            starts = [starts[min(j, len(phases) - 1)] for j in range(len(idx))]
        for i, cost, mins, start in zip(idx, costs, minutes, starts):
            shares[i] = (cost, mins, start)
    return shares


def by_severity(reviewer: dict, field: str, keys: tuple[str, ...]) -> list[list[int]] | None:
    """Un campo che divide i finding per severità, come una riga di numeri per severità.

    `by_severity` dà [[confirmed, plausible], …], `triage` [[fixed, deferred, discarded, open], …],
    nell'ordine di SEVERITIES. None se il campo manca o non torna con `findings`: la riga la
    scrive un modello.
    """
    cross, findings = reviewer.get(field), reviewer.get("findings")
    if not isinstance(cross, dict) or not isinstance(findings, dict):
        return None
    rows = []
    for severity in wr.SEVERITIES:
        cell = cross.get(severity)
        values = [cell.get(k) for k in keys] if isinstance(cell, dict) else [None]
        if not all(isinstance(v, int) for v in values) or sum(values) != wr.count(findings.get(severity)):
            return None
        rows.append(values)
    return rows


def reviewer_label(reviewer: dict) -> str | None:
    """Il reviewer come `<modello>[-<effort>][/<verify>]`: la dashboard separa così le combinazioni.

    `effort` e `verify` mancano nei record fino al 2026-12-13, e `effort` è null per i reviewer
    LiteLLM, che lo hanno nell'alias: lì resta la parte che c'è.
    """
    model, effort, verify = reviewer.get("model"), reviewer.get("effort"), reviewer.get("verify")
    if not isinstance(model, str):
        return None
    label = f"{model}-{effort}" if isinstance(effort, str) and effort else model
    return f"{label}/{verify}" if isinstance(verify, str) and verify else label


def review_rows(record: dict, pr: dict, prices: dict | None) -> list[dict]:
    """Una riga per reviewer di ogni round. `n` è la posizione del round nella PR, da 1."""
    rounds = [r for r in wr.rounds_of(record) or [] if isinstance(r, dict)]
    rows = []
    for n, (rnd, (cost, minutes, start)) in enumerate(zip(rounds, round_shares(record, rounds, prices)), 1):
        reviewers = [r for r in rnd.get("reviewers") or [] if isinstance(r, dict)]
        for reviewer in reviewers:
            findings, req = reviewer.get("findings"), reviewer.get("requirements")
            rows.append({
                "pr": pr["id"],
                "n": n,
                "ts": start or pr["start"],
                "mode": "fix-loop" if rnd.get("command") == FIX_LOOP else rnd.get("mode"),
                "reviewer": reviewer_label(reviewer),
                "verdict": reviewer.get("verdict"),
                # None: il report del reviewer mancava, la review non entra nelle medie.
                "f": [wr.count(findings.get(s)) for s in wr.SEVERITIES] if isinstance(findings, dict) else None,
                "sev": by_severity(reviewer, "by_severity", DECLARED),
                # L'esito finale di ogni finding; None nei record di prima del 2026-12-09.
                "tri": by_severity(reviewer, "triage", TRIAGE),
                **{k: reviewer.get(k) if isinstance(reviewer.get(k), int) else None for k in OUTCOMES},
                "req": ([req.get("met"), req.get("total")]
                        if isinstance(req, dict) and isinstance(req.get("met"), int) and isinstance(req.get("total"), int)
                        else None),
                # Il costo è della fase intera (orchestratore e subagenti), diviso tra i reviewer del round.
                "cost": None if cost is None else cost / len(reviewers),
                "minutes": None if minutes is None else minutes / len(reviewers),
            })
    return rows


def pr_row(record: dict, prices: dict | None) -> dict:
    stats = wr.pr_stats(record, prices)
    timeline, change = record["timeline"], record.get("change") or {}
    lines = [change.get("additions"), change.get("deletions")]
    merged = iso(timeline["merged_at"])
    return {
        "id": f"{record['repo']}#{record['pr']}",
        "project": record["repo"].rsplit("/", 1)[-1],
        "repo": record["repo"],
        "pr": record["pr"],
        "issues": [i for i in record.get("issues") or [] if isinstance(i, str)],
        "type": record.get("title_type"),
        "effort": record.get("effort_estimate") if record.get("effort_estimate") in wm.EFFORTS else None,
        "orch": orchestrator(record),
        "start": iso(timeline.get("first_command_at")) or iso(timeline.get("pr_opened_at")) or merged,
        "merged": merged,
        "minutes": stats["minutes"],
        "cost": stats["cost"],
        "lines": sum(lines) if all(isinstance(v, int) for v in lines) else None,
        "rounds": stats["rounds"] or 0,
        "fixLoop": any(p.get("command") == FIX_LOOP for p in record["phases"]),
        # Per il dettaglio della PR: command, minuti e costo di ogni fase.
        "phases": [[p.get("command"), p.get("active_minutes") or 0, phase_cost(p, prices)] for p in record["phases"]],
    }


# --- Modifiche di Trinity ------------------------------------------------------------------


def trinity_history(ref: str) -> list[tuple[str, str]] | None:
    """La catena first-parent di `ref`, dal più recente: (data del commit in UTC, hash)."""
    out = wm.git(wm.TRINITY_ROOT, "log", "--first-parent", "--format=%cI%x09%H", ref)
    if out is None:
        return None
    return [(iso(stamp), sha) for stamp, sha in (line.split("\t") for line in out.splitlines())]


def version_at(history: list[tuple[str, str]], stamp: str | None) -> str | None:
    """La versione di Trinity a quell'ora, come `wm.trinity_commit`: l'ultimo commit di prima."""
    if stamp is None:
        return None
    return next((sha for when, sha in history if when is not None and when <= stamp), None)


def trinity_changes(stamps: list[str | None], ref: str) -> tuple[list[dict], list[int | None]] | None:
    """Le modifiche di Trinity nel periodo, e per ogni ora la versione di Trinity di quel momento.

    Restituisce (modifiche, versioni): una versione è un indice, None se la storia non copre l'ora.
    `after` di una modifica ha gli indici delle versioni che discendono dal suo commit: il prima e
    dopo si decide così, e un commit di un branch conta da quando è entrato in `ref`, non dalla sua
    data. None se git non risponde.
    """
    known = [s for s in stamps if s]
    if not known:
        return [], [None] * len(stamps)
    history = trinity_history(ref)
    # Senza i merge: un merge che unisce due rami con modifiche diverse comparirebbe senza file.
    log = wm.git(wm.TRINITY_ROOT, "log", "--no-merges", f"--since={min(known)}", f"--until={max(known)}",
                 "--format=%x1e%H%x09%cI%x09%s", "--name-only", ref, "--", *wr.TRINITY_PATHS)
    if history is None or log is None:
        return None
    index: dict[str, int] = {}
    versions = []
    for stamp in stamps:
        sha = version_at(history, stamp)
        versions.append(None if sha is None else index.setdefault(sha, len(index)))
    ancestors = {sha: set((wm.git(wm.TRINITY_ROOT, "rev-list", sha) or "").split()) for sha in index}
    changes = []
    # `wm.git` toglie gli spazi in testa, e U+001E lo è: il primo blocco arriva senza separatore.
    for block in filter(str.strip, log.split("\x1e")):
        header, *files = [line for line in block.splitlines() if line]
        sha, stamp, subject = header.split("\t", 2)
        changes.append({"sha": sha[:7], "ts": iso(stamp), "subject": subject, "files": files,
                        "after": sorted(i for version, i in index.items() if sha in ancestors[version])})
    return sorted(changes, key=lambda c: c["ts"]), versions


# --- Pagina --------------------------------------------------------------------------------


def build_data(records: list[dict], prices: dict | None, ref: str, now: datetime, notes: list[str]) -> dict:
    prs = [pr_row(record, prices) for record in records]
    reviews = [row for record, pr in zip(records, prs) for row in review_rows(record, pr, prices)]
    # La versione di una PR è quella all'inizio del lavoro, di una review all'inizio della review.
    rows = prs + reviews
    found = trinity_changes([p["start"] for p in prs] + [r["ts"] for r in reviews], ref)
    if found is None:
        notes = [*notes, "Storia Git di Trinity non leggibile: mancano le modifiche e il prima e dopo."]
    changes, versions = found or ([], [None] * len(rows))
    for row, version in zip(rows, versions):
        row["v"] = version
    return {"generated": iso(now.isoformat()), "prs": prs, "reviews": reviews, "changes": changes, "notes": notes}


def render(data: dict) -> str:
    """La pagina: il modello con i dati al posto del segnaposto.

    `<` diventa \\u003c: un `</script>` in un titolo di commit non chiude il blocco dei dati.
    """
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace(PLACEHOLDER, payload)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dashboard HTML delle metriche del workflow.")
    parser.add_argument("projects", nargs="+", type=Path, help="cartelle dei progetti (repo git)")
    parser.add_argument("--pi-dir", type=Path, default=Path.home() / ".pi" / "agent",
                        help="cartella del listino di Pi (default: ~/.pi/agent)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help=f"file HTML da scrivere (default: {DEFAULT_OUTPUT})")
    args = parser.parse_args(argv)

    projects = [p.resolve() for p in args.projects]
    for project in projects:
        if not project.is_dir():
            print(f"workflow-dashboard: cartella inesistente: {project}", file=sys.stderr)
            return 2

    records, read, skipped = wr.load_records([p / wm.RECORDS_FILE for p in projects])
    prices, price_note = wr.load_prices(args.pi_dir)
    ref = "origin/HEAD" if wm.git(wm.TRINITY_ROOT, "rev-parse", "--verify", "-q", "origin/HEAD") else "HEAD"
    data = build_data(records, prices, ref, datetime.now(timezone.utc), [price_note] if price_note else [])
    page = render(data)
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(page, encoding="utf-8")
    except OSError as exc:
        print(f"workflow-dashboard: impossibile scrivere {args.output}: {exc}", file=sys.stderr)
        return 1
    print(f"workflow-dashboard: record letti {read}, scartati {skipped}, PR {len(data['prs'])}, "
          f"review {len(data['reviews'])}, modifiche di Trinity {len(data['changes'])}, pagina {args.output}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
