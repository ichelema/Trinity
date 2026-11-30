#!/usr/bin/env python3
"""Test di workflow_report.py con record di prova, un listino finto e un repository git temporaneo.

I dati stanno in una cartella temporanea: i test non leggono record, transcript o listini veri.
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import workflow_metrics as wm
import workflow_report as wr

SESSION_A = "aaaaaaaa-1111-2222-3333-444444444444"
SESSION_B = "bbbbbbbb-1111-2222-3333-444444444444"


def tokens(model: str = "claude-opus-5-5", input: int = 0, output: int = 0) -> dict:
    return {model: {"input": input, "output": output, "cache_read": 0, "cache_write": 0}}


def phase(command: str | None, minutes: float, toks: dict | None = None, session: str = SESSION_A,
          subagents: list | None = None) -> dict:
    return {"command": command, "session": session, "started_at": "2026-11-01T09:00:00Z",
            "ended_at": "2026-11-01T09:30:00Z", "active_minutes": minutes, "tokens": toks or {},
            "subagents": subagents or []}


def record(pr: int, merged_at: str, phases: list | None = None, repo: str = "o/a", trinity_commit: str | None = None,
           rounds: list | None = None, ci_failure: int | None = None) -> dict:
    return {
        "schema": 1, "repo": repo, "pr": pr, "issues": [], "branch": f"feature/{pr}", "model": None,
        "workflow": {"trinity_commit": trinity_commit, "claude_md_commit": None, "claude_code_version": None},
        "timeline": {"first_command_at": None, "pr_opened_at": merged_at, "merged_at": merged_at},
        "phases": phases or [],
        "review": {"rounds": rounds, "reviewers": []},
        "delivery": {"ci_success": None if ci_failure is None else 1, "ci_failure": ci_failure, "merged": True},
    }


def reviewer(model: str, high: int, low: int) -> dict:
    return {"type": "trinity:reviewer", "model": model, "verdict": "APPROVABILE CON RISERVE",
            "findings": {"BLOCKER": 0, "HIGH": high, "MEDIUM": None, "LOW": low},
            "confirmed": 1, "plausible": None, "refuted": 2, "requirements": {"met": 1, "total": 1}}


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.project = self.root / "progetto"
        self.project.mkdir()
        self.pi_dir = self.root / "pi"
        self.pi_dir.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write_records(self, records: list, extra_lines: tuple[str, ...] = ()) -> Path:
        path = self.project / wm.RECORDS_FILE
        path.parent.mkdir(exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in records) + "".join(f"{x}\n" for x in extra_lines),
                        encoding="utf-8")
        return path

    def run_report(self, *extra: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = wr.main([str(self.project), "--pi-dir", str(self.pi_dir), *extra])
        return code, out.getvalue(), err.getvalue()

    def test_weeks_in_utc_with_empty_weeks_and_active_minutes(self):
        self.write_records([
            # Domenica 1 novembre, un secondo prima di mezzanotte UTC: W44.
            record(1, "2026-11-01T23:59:59Z", [phase("2_work-issue", 10)]),
            # Lunedì 2 novembre all'ora di Roma, ancora domenica in UTC: W44.
            record(2, "2026-11-02T00:30:00+01:00"),
            # Durata = somma degli active_minutes delle fasi.
            record(3, "2026-11-02T00:00:01Z", [phase("2_work-issue", 2.5), phase("3_independent-review", 4)]),
            record(4, "2026-11-17T10:00:00Z", [phase("2_work-issue", 1)]),
            record(1, "2026-11-03T10:00:00Z", repo="o/b"),
        ])
        code, out, err = self.run_report()
        self.assertEqual(code, 0)
        self.assertIn("| 2026-W44 | 2 | 10 (1 PR) |\n| 2026-W45 | 1 | 6.5 (1 PR) |\n"
                      "| 2026-W46 | 0 | — |\n| 2026-W47 | 1 | 1 (1 PR) |", out)
        self.assertIn("### `o/b`\n\n| Settimana | PR mergiate | Minuti attivi (mediana) |\n| --- | --- | --- |\n"
                      "| 2026-W45 | 1 | — (0 PR) |\n", out)
        self.assertIn('x-axis ["2026-W44", "2026-W45", "2026-W46", "2026-W47"]', out)
        self.assertIn('bar "o/a" [2, 1, 0, 1]\n    bar "o/b" [0, 1, 0, 0]', out)
        self.assertIn("- PR: 5", out)
        self.assertIn("PR nel report 5", err)

    def test_unreadable_and_duplicate_records(self):
        self.write_records([record(1, "2026-11-01T10:00:00Z", [phase("2_work-issue", 1)]),
                            {"repo": "o/a", "pr": 2, "timeline": {"merged_at": None}, "phases": []},
                            record(1, "2026-11-01T10:00:00Z", [phase("2_work-issue", 7)])],
                           extra_lines=("{riga troncata",))
        code, out, err = self.run_report()
        self.assertEqual(code, 0)
        self.assertIn("record letti 2, scartati 2, PR nel report 1", err)
        self.assertIn("| 2026-W44 | 1 | 7 (1 PR) |", out)  # vale l'ultimo record della stessa PR

    def test_costs_with_fake_price_list(self):
        def model(model_id: str, input_price: float | None) -> dict:
            entry = {"id": model_id, "name": "x"}
            if input_price is not None:
                entry["cost"] = {"input": input_price, "output": 25, "cacheRead": 0.5, "cacheWrite": 6.25}
            return entry

        (self.pi_dir / "models.json").write_text(json.dumps(
            {"providers": {"deepseek": {"models": [model("deepseek-flash", 0.3)]}}}), encoding="utf-8")
        (self.pi_dir / "models-store.json").write_text(json.dumps({
            # Un altro provider prima nel file: vale comunque anthropic.
            "openrouter": {"models": [model("claude-opus-5-5", 100)]},
            "deepseek": {"models": [model("deepseek-flash", 99)]},
            "openai": {"models": [model("gpt-6.2-sol", 2)]},
            "anthropic": {"models": [model("claude-opus-5-5", 5), model("claude-nocost", None)]},
        }), encoding="utf-8")
        nested = {"type": "general-purpose", "model": None, "effort": None, "depth": 2,
                  "tokens": tokens("claude-deepseek-flash", input=1_000_000)}
        self.write_records([record(1, "2026-11-01T10:00:00Z", [
            phase(None, 1, tokens(input=1_000_000, output=100_000)),
            phase("4_review-fix-loop", 1, {**tokens("claude-gpt-6-2-sol-high", input=1_000_000),
                                           **tokens("claude-nocost", input=5)}, subagents=[nested]),
        ])])
        code, out, _ = self.run_report()
        self.assertEqual(code, 0)
        self.assertIn("| (prima del primo command) | `claude-opus-5-5` | 1000000 | 100000 | 0 | 0 | $7.50 |", out)
        self.assertIn("| `4_review-fix-loop` | `claude-gpt-6-2-sol-high` | 1000000 | 0 | 0 | 0 | $2.00 |", out)
        self.assertIn("| `4_review-fix-loop` | `claude-deepseek-flash` | 1000000 | 0 | 0 | 0 | $0.30 |", out)
        self.assertIn("| `claude-nocost` | 5 | 0 | 0 | 0 | — |", out)
        self.assertIn("Modelli senza prezzo nel listino di Pi: `claude-nocost`.", out)
        self.assertIn("stima per difetto", out)

        # L'id anthropic esatto viene prima della conversione dei nomi LiteLLM.
        self.assertEqual(wr.price_of("claude-opus-5-5", {"claude-opus-5-5": "a", "opus-5.5": "b"}), "a")
        self.assertEqual(wr.price_of("claude-gemini-4-neon", {"gemini-4-neon": "g"}), "g")

        (self.pi_dir / "models-store.json").unlink()
        _, out, _ = self.run_report()
        self.assertIn("Listino di Pi assente o illeggibile", out)
        self.assertIn("| `claude-opus-5-5` | 1000000 | 100000 | 0 | 0 | — |", out)

    def test_session_keeps_only_its_phases(self):
        self.write_records([
            record(1, "2026-11-01T10:00:00Z", [phase("2_work-issue", 3, tokens(output=10), SESSION_A),
                                               phase("3_independent-review", 5, tokens(output=99), SESSION_B)]),
            record(2, "2026-11-01T11:00:00Z", [phase("2_work-issue", 8, tokens(output=7), SESSION_B)]),
        ])
        code, out, err = self.run_report("--session", SESSION_A[:8])
        self.assertEqual(code, 0)
        self.assertIn("PR nel report 1", err)
        self.assertIn("| 2026-W44 | 1 | 3 (1 PR) |", out)
        self.assertIn("| `claude-opus-5-5` | 0 | 10 | 0 | 0 |", out)
        self.assertNotIn("3_independent-review", out)
        self.assertEqual(self.run_report("--session", SESSION_A[:7])[0], 2)


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.trinity = root / "trinity"
        git = ["git", "-C", str(self.trinity), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", "init", "-q", str(self.trinity)], check=True)
        self.commits = {}
        for name in "ABC":
            (self.trinity / "commands").mkdir(exist_ok=True)
            (self.trinity / "commands" / "x.md").write_text(name, encoding="utf-8")
            subprocess.run([*git, "add", "."], check=True)
            subprocess.run([*git, "commit", "-q", "-m", f"commit {name}"], check=True)
            self.commits[name] = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True,
                                                check=True).stdout.strip()
        # La cartella del progetto non è un repository: il registro di CLAUDE.md dà errore, il report continua.
        self.project = root / "progetto"
        self.project.mkdir()
        self.records = root / "metriche.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def run_report(self, *extra: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(wm, "TRINITY_ROOT", self.trinity), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = wr.main([str(self.project), "--records", str(self.records), "--pi-dir", str(self.tmp.name), *extra])
        return code, out.getvalue(), err.getvalue()

    def test_before_and_after_with_pr_counts(self):
        rounds = [{"command": "3_independent-review", "reviewers": [reviewer("sonnet", 1, 2)]}]
        loop = [{"command": "4_review-fix-loop", "round": n, "reviewers": [reviewer("fable", 0, 1), reviewer("gpt", 1, 0)]}
                for n in (1, 2)]
        c, b, a = self.commits["C"], self.commits["B"], self.commits["A"]
        records = [
            record(1, "2026-11-01T10:00:00Z", [phase("2_work-issue", 10, tokens(output=100))], trinity_commit=c,
                   rounds=rounds, ci_failure=0),
            record(2, "2026-11-01T11:00:00Z", [phase("2_work-issue", 20, tokens(output=300))], trinity_commit=b,
                   rounds=rounds + loop, ci_failure=2),
            record(3, "2026-11-01T12:00:00Z", [phase("2_work-issue", 4, tokens(output=50))], trinity_commit=a),
            record(4, "2026-11-01T13:00:00Z", trinity_commit=None),
            record(5, "2026-11-01T14:00:00Z", trinity_commit="f" * 40),
        ]
        self.records.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        code, out, err = self.run_report("--commit", b[:7])
        self.assertEqual(code, 0, err)
        self.assertIn("| PR | 1 | 2 |", out)
        self.assertIn("| Minuti attivi (mediana) | 4 (1 PR) | 15 (2 PR) |", out)
        self.assertIn("| Token totali (mediana) | 50 (1 PR) | 200 (2 PR) |", out)
        self.assertIn("| Costo stimato (mediana, PR con costo completo) | — (0 PR) | — (0 PR) |", out)
        self.assertIn("| Round di review (media) | — (0 PR) | 2 (2 PR) |", out)
        # PR 1: 3 finding; PR 2: 3 + 2 round da 2 → 7.
        self.assertIn("| Finding (media) | — (0 PR) | 5 (2 PR) |", out)
        self.assertIn("| PR con CI fallita | — (0 PR) | 1 (2 PR) |", out)
        self.assertIn("PR senza versione (commit null o sconosciuto al repository): 2.", out)
        self.assertIn("| `fable` | 2 | 0 | 0 | 0 | 2 | 2 | 0 | 4 |", out)
        self.assertIn("Errore di git", out)
        self.assertIn("## Confronto", out)

        code, out, err = self.run_report("--commit", "0" * 12)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("sconosciuto", err)


if __name__ == "__main__":
    unittest.main()
