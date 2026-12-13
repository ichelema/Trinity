#!/usr/bin/env python3
"""Test di workflow_dashboard.py con record di prova, un listino finto e un repository git temporaneo.

I dati stanno in una cartella temporanea: i test non leggono record, transcript o listini veri.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import workflow_dashboard as wd
import workflow_metrics as wm

OPUS, FABLE = "claude-opus-5-5", "claude-fable-5-2"
# Un milione di token di output costa 10 dollari: i costi dei test si leggono a occhio.
PRICES = {m: {"input": 0, "output": 10, "cacheRead": 0, "cacheWrite": 0} for m in (OPUS, FABLE)}
NOW = datetime(2026, 11, 2, tzinfo=timezone.utc)


def tokens(model: str = OPUS, output: int = 0) -> dict:
    return {model: {"input": 0, "output": output, "cache_read": 0, "cache_write": 0}}


def phase(command: str | None, started_at: str, minutes: float = 0, toks: dict | None = None,
          subagents: list | None = None) -> dict:
    return {"command": command, "session": "s", "started_at": started_at, "ended_at": started_at,
            "active_minutes": minutes, "tokens": toks or {}, "subagents": subagents or []}


def reviewer(model: str = "fable", medium: int = 1, low: int = 2, confirmed: int | None = 2,
             plausible: int | None = 1, by_severity: dict | None = None, triage: dict | None = None) -> dict:
    out = {"type": "trinity:reviewer", "model": model, "verdict": "APPROVABILE CON RISERVE",
           "findings": {"BLOCKER": 0, "HIGH": 0, "MEDIUM": medium, "LOW": low}, "confirmed": confirmed,
           "plausible": plausible, "unrealistic": 1, "refuted": 4, "requirements": {"met": 5, "total": 6}}
    if by_severity is not None:
        out["by_severity"] = by_severity
    if triage is not None:
        out["triage"] = triage
    return out


def triage(medium: tuple[int, int, int, int], low: tuple[int, int, int, int]) -> dict:
    cells = {"BLOCKER": (0, 0, 0, 0), "HIGH": (0, 0, 0, 0), "MEDIUM": medium, "LOW": low}
    return {s: dict(zip(wd.TRIAGE, values)) for s, values in cells.items()}


def cross(medium: tuple[int, int], low: tuple[int, int]) -> dict:
    cells = {"BLOCKER": (0, 0), "HIGH": (0, 0), "MEDIUM": medium, "LOW": low}
    return {s: {"confirmed": c, "plausible": p} for s, (c, p) in cells.items()}


def record(pr: int, phases: list | None = None, rounds: list | None = None, model: str | None = None,
           first_command_at: str | None = "2026-11-01T09:00:00Z", effort: str | None = "High",
           issues: list | None = None) -> dict:
    return {
        "schema": 1, "repo": "o/progetto", "pr": pr, "issues": issues or [], "model": model, "title_type": "feat",
        "effort_estimate": effort,
        "workflow": {"trinity_commit": None, "claude_md_commit": None, "claude_code_version": None},
        "timeline": {"first_command_at": first_command_at, "pr_opened_at": "2026-11-01T09:30:00Z",
                     "merged_at": "2026-11-01T18:00:00+01:00"},
        "phases": phases or [],
        "review": {"rounds": rounds, "reviewers": []},
        "change": {"files_changed": 2, "additions": 30, "deletions": 12, "commits": 1},
        "delivery": {"ci_success": None, "ci_failure": None, "merged": True},
    }


class RowTests(unittest.TestCase):
    def test_orchestrator_is_the_session_model_of_the_work_phase(self):
        work = phase("2_work-issue", "2026-11-01T09:00:00Z", toks={**tokens(OPUS, 10), **tokens(FABLE, 90)})
        other = phase("5_remove-worktree", "2026-11-01T10:00:00Z", toks=tokens(OPUS, 500))
        # Conta la fase di lavoro, non il modello con più token nella PR né l'etichetta del branch.
        self.assertEqual(wd.orchestrator(record(1, [work, other], model="opus")), FABLE)
        # Senza 2_work-issue valgono le altre fasi; senza fasi resta l'etichetta.
        self.assertEqual(wd.orchestrator(record(1, [other], model="fable")), OPUS)
        self.assertEqual(wd.orchestrator(record(1, model="opus")), "opus")
        self.assertIsNone(wd.orchestrator(record(1)))

    def test_pr_row(self):
        phases = [phase("2_work-issue", "2026-11-01T09:00:00Z", 12.5, tokens(OPUS, 1_000_000)),
                  phase("4_review-fix-loop", "2026-11-01T10:00:00Z", 7.5, tokens(OPUS, 500_000))]
        row = wd.pr_row(record(7, phases, rounds=[{"command": "3_independent-review", "reviewers": []}],
                               issues=["ICH-1"]), PRICES)
        self.assertEqual(row, {
            "id": "o/progetto#7", "project": "progetto", "repo": "o/progetto", "pr": 7, "issues": ["ICH-1"],
            "type": "feat", "effort": "High", "orch": OPUS,
            # Tutte le ore in UTC, anche quelle scritte con un altro fuso.
            "start": "2026-11-01T09:00:00+00:00", "merged": "2026-11-01T17:00:00+00:00",
            "minutes": 20.0, "cost": 15.0, "lines": 42, "rounds": 1, "fixLoop": True,
            "phases": [["2_work-issue", 12.5, 10.0], ["4_review-fix-loop", 7.5, 5.0]],
        })
        # Senza command la PR comincia quando è stata aperta; un effort sconosciuto è None.
        bare = wd.pr_row(record(8, first_command_at=None, effort="Enorme"), PRICES)
        self.assertEqual((bare["start"], bare["effort"], bare["rounds"], bare["fixLoop"], bare["cost"]),
                         ("2026-11-01T09:30:00+00:00", None, 0, False, None))

    def test_review_rows_take_cost_minutes_and_start_from_the_phases(self):
        sub = [{"type": "trinity:reviewer", "model": "fable", "tokens": tokens(FABLE, 1_000_000)}]
        phases = [
            phase("2_work-issue", "2026-11-01T09:00:00Z", 30, tokens(OPUS, 9_000_000)),
            phase("3_independent-review", "2026-11-01T10:00:00Z", 8, tokens(OPUS, 1_000_000), sub),
            # Una fase sola per i due round del fix-loop: costo e minuti si dividono.
            phase("4_review-fix-loop", "2026-11-01T11:00:00Z", 40, tokens(OPUS, 4_000_000)),
        ]
        rounds = [
            {"command": "3_independent-review", "mode": "hard",
             "reviewers": [reviewer(by_severity=cross((1, 0), (1, 1)), triage=triage((1, 0, 0, 0), (1, 0, 0, 1)))]},
            {"command": "4_review-fix-loop", "round": 1, "reviewers": [
                # by_severity e triage che non tornano con findings: scartati. Conteggi null: la review
                # non ha numeri.
                reviewer("opus", by_severity=cross((1, 0), (1, 0)), triage=triage((1, 0, 0, 0), (1, 0, 0, 0))),
                {"type": "litellm-bridge:reviewer", "model": "claude-gpt-6-2-sol-high", "verdict": None,
                 "findings": None, "confirmed": None, "plausible": None, "refuted": None, "requirements": None}]},
            {"command": "4_review-fix-loop", "round": 2, "reviewers": [reviewer("opus", 0, 0, 0, 0)]},
        ]
        pr = wd.pr_row(record(7, phases, rounds), PRICES)
        rows = wd.review_rows(record(7, phases, rounds), pr, PRICES)
        self.assertEqual([(r["n"], r["mode"], r["reviewer"]) for r in rows],
                         [(1, "hard", "fable"), (2, "fix-loop", "opus"), (2, "fix-loop", "claude-gpt-6-2-sol-high"),
                          (3, "fix-loop", "opus")])
        self.assertEqual(rows[0], {
            "pr": "o/progetto#7", "n": 1, "ts": "2026-11-01T10:00:00+00:00", "mode": "hard", "reviewer": "fable",
            "verdict": "APPROVABILE CON RISERVE", "f": [0, 0, 1, 2], "sev": [[0, 0], [0, 0], [1, 0], [1, 1]],
            # Un MEDIUM e un LOW corretti, un LOW lasciato aperto.
            "tri": [[0, 0, 0, 0], [0, 0, 0, 0], [1, 0, 0, 0], [1, 0, 0, 1]],
            "confirmed": 2, "plausible": 1, "unrealistic": 1, "refuted": 4, "req": [5, 6],
            # La fase con il suo subagente: 10 + 10 dollari.
            "cost": 20.0, "minutes": 8,
        })
        # 40 dollari e 40 minuti sui due round; il primo round ha due reviewer.
        self.assertEqual([(r["cost"], r["minutes"], r["ts"]) for r in rows[1:]],
                         [(10.0, 10.0, "2026-11-01T11:00:00+00:00")] * 2 + [(20.0, 20.0, "2026-11-01T11:00:00+00:00")])
        self.assertEqual((rows[1]["sev"], rows[1]["tri"], rows[3]["tri"]), (None, None, None))
        self.assertEqual((rows[2]["f"], rows[2]["sev"], rows[2]["confirmed"], rows[2]["req"]), (None, None, None, None))
        self.assertEqual((rows[3]["f"], rows[3]["sev"]), ([0, 0, 0, 0], None))

    def test_review_without_its_phase_starts_with_the_pr_and_has_no_cost(self):
        rounds = [{"command": "3_independent-review", "mode": "soft", "reviewers": [reviewer()]}]
        rec = record(7, [phase("2_work-issue", "2026-11-01T09:00:00Z", 5, tokens(OPUS, 1))], rounds)
        [row] = wd.review_rows(rec, wd.pr_row(rec, PRICES), PRICES)
        self.assertEqual((row["ts"], row["cost"], row["minutes"]), ("2026-11-01T09:00:00+00:00", None, None))

    def test_two_phases_for_one_round_give_it_the_whole_cost(self):
        # La prima review non ha lasciato la riga: il round rimasto porta il costo di tutte e due.
        phases = [phase("3_independent-review", f"2026-11-01T1{h}:00:00Z", 5, tokens(OPUS, 1_000_000)) for h in (0, 1)]
        rounds = [{"command": "3_independent-review", "mode": "soft", "reviewers": [reviewer()]}]
        rec = record(7, phases, rounds)
        [row] = wd.review_rows(rec, wd.pr_row(rec, PRICES), PRICES)
        self.assertEqual((row["cost"], row["minutes"], row["ts"]), (20.0, 10.0, "2026-11-01T10:00:00+00:00"))

    def test_a_model_without_price_leaves_the_cost_empty(self):
        phases = [phase("3_independent-review", "2026-11-01T10:00:00Z", 5, tokens("modello-ignoto", 10))]
        rounds = [{"command": "3_independent-review", "mode": "soft", "reviewers": [reviewer()]}]
        rec = record(7, phases, rounds)
        pr = wd.pr_row(rec, PRICES)
        self.assertIsNone(pr["cost"])
        self.assertIsNone(wd.review_rows(rec, pr, PRICES)[0]["cost"])

    def test_the_reviewer_label_keeps_effort_and_verify_apart(self):
        litellm = {"type": "litellm-bridge:reviewer", "effort": None}
        rounds = [
            {"command": "4_review-fix-loop", "round": 1, "reviewers": [
                {**reviewer(), "effort": "max", "verify": "deepseek-flash"},
                {**reviewer("claude-gpt-6-2-sol-high"), **litellm, "verify": "sonnet-high"}]},
            # Il round di verifica non ha verify.
            {"command": "4_review-fix-loop", "round": 2, "reviewers": [
                {**reviewer("claude-gpt-6-3-astra-max"), **litellm, "verify": None}]},
            # I record fino al 2026-12-13 hanno il solo modello.
            {"command": "3_independent-review", "mode": "soft", "reviewers": [reviewer()]},
        ]
        rec = record(7, [phase("2_work-issue", "2026-11-01T09:00:00Z", 5, tokens(OPUS, 1))], rounds)
        rows = wd.review_rows(rec, wd.pr_row(rec, PRICES), PRICES)
        self.assertEqual([r["reviewer"] for r in rows], [
            "fable-max/deepseek-flash", "claude-gpt-6-2-sol-high/sonnet-high", "claude-gpt-6-3-astra-max", "fable"])


class TrinityTests(unittest.TestCase):
    """Storia di prova: A e C su master, B su un branch entrato in master con il merge M.

    09:00 base · 10:00 A (commands/) · 11:00 B (agents/, sul branch) · 12:00 C (core-behavior.md) ·
    13:00 M (merge del branch) · 14:00 D (docs/, fuori dai percorsi di Trinity).
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.trinity = Path(self.tmp.name) / "trinity"
        subprocess.run(["git", "init", "-q", "-b", "master", str(self.trinity)], check=True)
        self.commit("base", 9, "README.md")
        self.commit("A", 10, "commands/x.md")
        self.git("checkout", "-q", "-b", "side")
        self.commit("B </script>", 11, "agents/y.md")
        self.git("checkout", "-q", "master")
        self.commit("C", 12, "core-behavior.md")
        self.git("merge", "-q", "--no-ff", "-m", "M", "side", hour=13)
        self.commit("D", 14, "docs/z.md")
        patcher = mock.patch.object(wm, "TRINITY_ROOT", self.trinity)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def git(self, *args: str, hour: int = 9) -> None:
        stamp = f"2026-11-01T{hour:02d}:00:00+00:00"
        subprocess.run(["git", "-C", str(self.trinity), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                       env={**os.environ, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp})

    def commit(self, subject: str, hour: int, path: str) -> None:
        target = self.trinity / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(subject, encoding="utf-8")
        self.git("add", ".", hour=hour)
        self.git("commit", "-q", "-m", subject, hour=hour)

    def test_a_branch_commit_counts_from_its_merge(self):
        stamps = [f"2026-11-01T{h}:30:00+00:00" for h in ("10", "11", "12", "13")] + ["2026-11-01T08:00:00+00:00", None]
        changes, versions = wd.trinity_changes(stamps, "HEAD")
        # 10:30 e 11:30 hanno la stessa versione (A): alle 11:30 B non è ancora in master.
        self.assertEqual(versions, [0, 0, 1, 2, None, None])
        self.assertEqual([(c["subject"], c["files"], c["after"]) for c in changes], [
            ("A", ["commands/x.md"], [0, 1, 2]),
            # B è delle 11:00, ma la versione delle 12:30 (C) non lo contiene: conta dal merge.
            ("B </script>", ["agents/y.md"], [2]),
            ("C", ["core-behavior.md"], [1, 2]),
        ])
        self.assertEqual(changes[0]["ts"], "2026-11-01T10:00:00+00:00")
        self.assertEqual(len(changes[0]["sha"]), 7)

    def test_no_stamps_and_unknown_ref(self):
        self.assertEqual(wd.trinity_changes([None], "HEAD"), ([], [None]))
        self.assertIsNone(wd.trinity_changes(["2026-11-01T10:30:00+00:00"], "ramo-che-non-esiste"))

    def test_build_data_numbers_prs_and_reviews_together(self):
        rounds = [{"command": "3_independent-review", "mode": "soft", "reviewers": [reviewer()]}]
        phases = [phase("2_work-issue", "2026-11-01T10:30:00Z", 1, tokens(OPUS, 1)),
                  phase("3_independent-review", "2026-11-01T13:30:00Z", 1, tokens(OPUS, 1))]
        data = wd.build_data([record(1, phases, rounds, first_command_at="2026-11-01T10:30:00Z")], PRICES, "HEAD", NOW,
                             ["nota"])
        # La PR comincia con la versione A, la sua review gira dopo il merge di B. A è di prima del
        # periodo: restano B e C, tutte e due solo nella versione della review.
        self.assertEqual((data["prs"][0]["v"], data["reviews"][0]["v"]), (0, 1))
        self.assertEqual([(c["subject"], c["after"]) for c in data["changes"]], [("B </script>", [1]), ("C", [1])])
        self.assertEqual((data["generated"], data["notes"]), ("2026-11-02T00:00:00+00:00", ["nota"]))
        broken = wd.build_data([record(1, phases, rounds)], PRICES, "ramo-che-non-esiste", NOW, [])
        self.assertEqual((broken["changes"], broken["prs"][0]["v"], broken["reviews"][0]["v"]), ([], None, None))
        self.assertIn("non leggibile", broken["notes"][0])

    def test_main_writes_one_page_with_the_data_inside(self):
        root = Path(self.tmp.name)
        project = root / "progetto"
        (project / "memory").mkdir(parents=True)
        rounds = [{"command": "3_independent-review", "mode": "soft", "reviewers": [reviewer()]}]
        phases = [phase("3_independent-review", "2026-11-01T13:30:00Z", 1, tokens(OPUS, 1))]
        (project / wm.RECORDS_FILE).write_text(
            json.dumps(record(1, phases, rounds, issues=["</script><b>"])) + "\n{riga troncata\n", encoding="utf-8")
        output = root / "nuova" / "pagina.html"
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = wd.main([str(project), "--pi-dir", str(root / "senza-listino"), "--output", str(output)])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("record letti 1, scartati 1, PR 1, review 1, modifiche di Trinity 3", err.getvalue())
        page = output.read_text(encoding="utf-8")
        self.assertEqual(wd.TEMPLATE.read_text(encoding="utf-8").count(wd.PLACEHOLDER), 1)
        self.assertNotIn(wd.PLACEHOLDER, page)
        # Il titolo di commit e la issue con </script> non chiudono il blocco dei dati.
        _, _, rest = page.partition('<script id="data" type="application/json">')
        block, _, _ = rest.partition("</script>")
        data = json.loads(block)
        self.assertEqual(data["prs"][0]["issues"], ["</script><b>"])
        self.assertEqual([c["subject"] for c in data["changes"]], ["A", "B </script>", "C"])
        self.assertIn("Listino di Pi", data["notes"][0])

    def test_main_stops_on_a_missing_folder(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = wd.main([str(Path(self.tmp.name) / "manca")])
        self.assertEqual(code, 2)
        self.assertIn("cartella inesistente", err.getvalue())


# Dati di prova per la logica della pagina: tre PR e quattro review.
PAGE_PRS = [
    {"id": "A", "project": "p1", "effort": "High", "orch": OPUS, "start": "2026-11-01T10:00:00+00:00", "rounds": 2,
     "fixLoop": False, "minutes": 10, "cost": 2, "lines": 100, "v": 0},
    {"id": "B", "project": "p1", "effort": "High", "orch": OPUS, "start": "2026-11-02T10:00:00+00:00", "rounds": 1,
     "fixLoop": True, "minutes": 30, "cost": 6, "lines": 50, "v": 1},
    {"id": "C", "project": "p2", "effort": None, "orch": FABLE, "start": "2026-11-02T23:30:00+00:00", "rounds": 0,
     "fixLoop": False, "minutes": None, "cost": None, "lines": None, "v": 1},
]
PAGE_EMPTY = {"verdict": None, "f": None, "sev": None, "tri": None, "confirmed": None, "plausible": None, "unrealistic": None,
              "refuted": None, "req": None, "cost": None, "minutes": None}
PAGE_REVIEWS = [
    {"pr": "A", "n": 1, "ts": "2026-11-01T11:00:00+00:00", "mode": "soft", "reviewer": "fable", "v": 0,
     "verdict": "NON APPROVABILE", "f": [0, 1, 2, 3], "sev": [[0, 0], [1, 0], [1, 1], [0, 3]], "confirmed": 2,
     # Esito finale: 4 corretti, 1 MEDIUM scartato, 1 LOW lasciato aperto.
     "tri": [[0, 0, 0, 0], [1, 0, 0, 0], [1, 0, 1, 0], [2, 0, 0, 1]],
     "plausible": 4, "unrealistic": 1, "refuted": 2, "req": [4, 5], "cost": 1, "minutes": 5},
    {"pr": "A", "n": 2, "ts": "2026-11-01T12:00:00+00:00", "mode": "soft", "reviewer": "fable", "v": 0,
     "verdict": "APPROVABILE", "f": [0, 0, 0, 1], "sev": None, "tri": None, "confirmed": 1, "plausible": 0,
     "unrealistic": None, "refuted": 0, "req": [5, 5], "cost": 3, "minutes": 7},
    {"pr": "B", "n": 1, "ts": "2026-11-02T11:00:00+00:00", "mode": "hard", "reviewer": "gpt", "v": 1,
     "verdict": "APPROVABILE CON RISERVE", "f": [0, 0, 2, 0], "sev": [[0, 0], [0, 0], [2, 0], [0, 0]],
     # Un MEDIUM rimandato a una issue, uno scartato.
     "tri": [[0, 0, 0, 0], [0, 0, 0, 0], [0, 1, 1, 0], [0, 0, 0, 0]],
     "confirmed": 2, "plausible": 0, "unrealistic": 0, "refuted": 4, "req": None, "cost": None, "minutes": None},
    # Il secondo reviewer dello stesso giro non ha lasciato i conteggi, e la storia non copre la sua ora.
    {"pr": "B", "n": 1, "ts": "2026-11-02T11:00:00+00:00", "mode": "hard", "reviewer": "fable", "v": None, **PAGE_EMPTY},
]


@unittest.skipUnless(shutil.which("bun"), "serve Bun per eseguire il JavaScript della pagina")
class PageLogicTests(unittest.TestCase):
    """Filtri e medie della pagina: il blocco <core> del modello, eseguito con Bun."""

    def run_core(self, expression: str):
        core = wd.TEMPLATE.read_text(encoding="utf-8").split("// <core>")[1].split("// </core>")[0]
        data = json.dumps({"prs": PAGE_PRS, "reviews": PAGE_REVIEWS})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "core.js"
            path.write_text(f"{core}\nconst DATA = link({data});\nconsole.log(JSON.stringify({expression}));\n",
                            encoding="utf-8")
            out = subprocess.run(["bun", str(path)], capture_output=True, text=True, check=False,
                                 env={**os.environ, "TZ": "UTC"})
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_filters(self):
        ids = "(f => { const s = select(DATA, f); return [s.prs.map(p => p.id), s.reviews.map(r => r.pr + r.n + r.reviewer)]; })"
        self.assertEqual(self.run_core(f"{ids}({{}})"), [["A", "B", "C"], ["A1fable", "A2fable", "B1gpt", "B1fable"]])
        # Un filtro sul reviewer lascia solo le PR che hanno una sua review.
        self.assertEqual(self.run_core(f'{ids}({{reviewer: "gpt"}})'), [["B"], ["B1gpt"]])
        self.assertEqual(self.run_core(f'{ids}({{effort: "High", from: "2026-11-02"}})'), [["B"], ["B1gpt", "B1fable"]])
        self.assertEqual(self.run_core(f'{ids}({{effort: "N.D", to: "2026-11-02"}})'), [["C"], []])
        self.assertEqual(self.run_core(f'{ids}({{project: "p1", orch: "{OPUS}", mode: "soft"}})'), [["A"], ["A1fable", "A2fable"]])

    def test_pr_numbers_count_the_first_round_only(self):
        self.assertEqual(self.run_core("prStats(DATA.prs, DATA.reviews)"), {
            # A ha 6 finding al primo giro, B ne ha 2: il secondo giro di A e la review senza conteggi non contano.
            "n": 3, "firstN": 2, "first": [0, 0.5, 2, 1.5], "firstTotal": 4, "firstHigh": 0.5,
            "rounds": 1.5, "rejected": 0.5, "fixLoop": 1 / 3, "minutes": 20, "cost": 4, "lines": 75,
        })
        self.assertEqual(self.run_core("prStats([], DATA.reviews)")["first"], None)

    def test_review_numbers_skip_the_reviews_without_counts(self):
        self.assertEqual(self.run_core("reviewStats(DATA.reviews)"), {
            "n": 3, "all": 4, "prs": 2, "f": [0, 1, 4, 4], "perReview": 3, "fPer": [0, 1 / 3, 4 / 3, 4 / 3],
            "high": 1 / 3, "confirmed": 5 / 9, "dropped": 7 / 3, "rejected": 1 / 3, "req": 9 / 10, "cost": 2,
            "minutes": 6, "costPerFinding": 4 / 7, "sevN": 2, "sev": [[0, 0], [1, 0], [3, 1], [0, 3]],
            # Accettati: 4 corretti e 1 rimandato su 7 valutati; il finding lasciato aperto non conta.
            "triN": 2, "tri": [[0, 0, 0, 0], [1, 0, 0, 0], [1, 1, 2, 0], [2, 0, 0, 1]], "accepted": 5 / 7,
        })
        self.assertEqual(self.run_core("reviewStats([]).perReview"), None)

    def test_trend_and_before_after(self):
        self.assertEqual(self.run_core("trend(DATA.reviews)"), [
            {"day": "2026-11-01", "n": 2, "total": 3.5, "sev": [0, 0.5, 1, 2]},
            {"day": "2026-11-02", "n": 1, "total": 2, "sev": [0, 0, 2, 0]},
        ])
        sides = "(s => [s.before.map(r => r.pr + r.n), s.after.map(r => r.pr + r.n)])(beforeAfter(DATA.reviews, {after: [1]}))"
        # La review senza versione non sta da nessuna parte.
        self.assertEqual(self.run_core(sides), [["A1", "A2"], ["B1"]])


if __name__ == "__main__":
    unittest.main()
