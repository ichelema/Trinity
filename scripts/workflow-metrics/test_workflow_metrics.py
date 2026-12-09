#!/usr/bin/env python3
"""Test di workflow_metrics.py con transcript di prova e gh/Linear finti.

I dati stanno in una cartella temporanea: i test non leggono i transcript veri.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import workflow_metrics as wm

SECRET = "TESTO-SEGRETO-DA-NON-STAMPARE"


def user(ts: str, text: str, branch: str = "master") -> dict:
    return {"type": "user", "timestamp": ts, "gitBranch": branch, "version": "2.1.0",
            "message": {"role": "user", "content": text}}


def command(ts: str, name: str, args: str) -> dict:
    text = f"<command-name>/trinity:workflow:{name}</command-name>\n<command-args>{args}</command-args>"
    return user(ts, text)


def assistant(ts: str, request: str, output: int, model: str = "claude-opus-5-5", content=None) -> dict:
    return {"type": "assistant", "timestamp": ts, "requestId": request, "gitBranch": "master",
            "message": {"model": model, "id": f"msg_{request}", "content": content or [{"type": "text", "text": SECRET}],
                        "usage": {"input_tokens": 1, "output_tokens": output,
                                  "cache_creation_input_tokens": 2, "cache_read_input_tokens": 3}}}


def write_jsonl(path: Path, lines: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(line) + "\n" for line in lines) + "{riga troncata\n", encoding="utf-8")


def fake_gh(prs: list[dict], details: dict | None = None):
    def gh(*args, cwd=None):
        if args[:2] == ("repo", "view"):
            return "owner/name\n"
        if args[:2] == ("pr", "list"):
            return json.dumps(prs)
        if args[:2] == ("pr", "view"):
            return json.dumps(details or {"additions": 1, "deletions": 0, "changedFiles": 1, "commits": [{}],
                                          "statusCheckRollup": [], "files": [], "mergeCommit": None})
        raise AssertionError(args)
    return gh


class ParsingTests(unittest.TestCase):
    def test_issue_ids_compact_and_extended(self):
        self.assertEqual(wm.issues_in("ICH-291-292-293"), ["ICH-291", "ICH-292", "ICH-293"])
        self.assertEqual(wm.issues_in("improvments+ICH-291-292-293-opus"), ["ICH-291", "ICH-292", "ICH-293"])
        self.assertEqual(wm.issues_in("ICH-97 ICH-98 fable"), ["ICH-97", "ICH-98"])
        self.assertEqual(wm.issues_in("ICH-605 opus soft"), ["ICH-605"])
        self.assertEqual(wm.issues_in("master ICH-72 gpt-5.6-sol auto loop"), ["ICH-72"])

    def test_branch(self):
        self.assertEqual(wm.parse_branch("improvments/ICH-605"), ["ICH-605"])
        self.assertEqual(wm.parse_branch("improvments/ICH-97-98"), ["ICH-97", "ICH-98"])
        # Branch storici, con l'etichetta del modello in fondo.
        self.assertEqual(wm.parse_branch("improvments/ICH-97-98-fable"), ["ICH-97", "ICH-98"])
        self.assertEqual(wm.parse_branch("bug/ICH-72-gpt-5.6-sol"), ["ICH-72"])
        self.assertEqual(wm.parse_branch("feature/x"), [])

    def test_work_model_is_the_session_model_with_most_output_in_2_work_issue(self):
        def seg(command: str, output: dict) -> dict:
            return {"command": command, "tokens": {m: {"output": n} for m, n in output.items()}}
        segments = [seg("1_create-worktree", {"claude-opus-5-5": 500}),
                    seg("2_work-issue", {"claude-fable-5-2": 30, "claude-opus-5-5": 20}),
                    seg("2_work-issue", {"claude-fable-5-2": 10}),
                    seg("4_review-fix-loop", {"claude-opus-5-5": 900})]
        self.assertEqual(wm.work_model(segments), "claude-fable-5-2")
        self.assertIsNone(wm.work_model(segments[:1]))

    def test_save_records_keeps_other_lines_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory" / "metriche.jsonl"
            separators = json.dumps({"repo": "o/n", "pr": 2, "title_scope": "a b"}, ensure_ascii=False)
            others = [separators, "illeggibile\u0085coda", json.dumps({"repo": "o/n", "pr": [1]}), "crlf\r"]
            path.parent.mkdir()
            path.write_bytes(("\n".join(others) + "\n").encode("utf-8"))
            self.assertEqual(wm.save_records(path, [{"repo": "o/n", "pr": 1}]), (1, 0))
            self.assertEqual(wm.save_records(path, [{"repo": "o/n", "pr": 1}]), (0, 1))
            lines = path.read_bytes().decode("utf-8").split("\n")
        self.assertEqual(lines, [*others, '{"repo": "o/n", "pr": 1}', ""])

    def test_records_file_does_not_count_as_memory(self):
        self.assertEqual(wm.memory_and_handoff(["README.md", "memory/metriche.jsonl"]), (False, False))
        self.assertEqual(wm.memory_and_handoff(["memory/metriche.jsonl", "memory/x.md"]), (True, False))

    def test_usage_counted_once_per_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s1.jsonl"
            write_jsonl(path, [
                command("2026-11-01T10:00:00Z", "2_work-issue", "ICH-1 opus"),
                assistant("2026-11-01T10:00:01Z", "req_1", 100),
                assistant("2026-11-01T10:00:02Z", "req_1", 100),
                assistant("2026-11-01T10:00:03Z", "req_1", 100),
            ])
            segments, _ = wm.session_segments(path, set(), set())
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0]["tokens"], {"claude-opus-5-5": {"input": 1, "output": 100, "cache_read": 3, "cache_write": 2}})


class LinearTests(unittest.TestCase):
    def test_linear_runs_the_wrapper_with_bash(self):
        done = subprocess.CompletedProcess([], 0, stdout='{"i0": null}', stderr="")
        with mock.patch.object(wm, "_run", return_value=done) as run:
            self.assertEqual(wm.linear("{ }"), ({"i0": None}, False))
        cmd = run.call_args.args[0]
        self.assertEqual(Path(cmd[0]).stem, "bash")
        self.assertTrue(cmd[1].endswith("scripts/bin/run-python.sh"))


class MainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.project = root / "progetto"
        self.project.mkdir()
        git = ["git", "-C", str(self.project), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        (self.project / "README.md").write_text("x\n", encoding="utf-8")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "init"], check=True)
        self.projects_dir = root / "projects"
        self.projects_dir.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, gh, linear=None, extra=()):
        out, err = io.StringIO(), io.StringIO()
        linear = linear or mock.Mock(return_value=({}, False))
        with mock.patch.object(wm, "gh", side_effect=gh), mock.patch.object(wm, "linear", linear), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = wm.main([str(self.project), "--projects-dir", str(self.projects_dir), *extra])
        return code, [json.loads(line) for line in out.getvalue().splitlines()], out.getvalue(), err.getvalue(), linear

    def test_project_without_ci_linear_and_transcripts(self):
        prs = [{"number": 1, "title": "Aggiunge x", "createdAt": "2026-11-01T09:00:00Z",
                "mergedAt": "2026-11-01T12:00:00Z", "headRefName": "feature/x", "baseRefName": "master"}]
        code, records, _, err, linear = self.run_main(fake_gh(prs))
        self.assertEqual(code, 0)
        linear.assert_not_called()
        [record] = records
        self.assertEqual(list(record), ["schema", "repo", "pr", "issues", "branch", "model", "title_type", "title_scope",
                                        "linear", "effort_estimate", "workflow", "timeline", "phases", "review",
                                        "change", "delivery"])
        self.assertEqual(record["issues"], [])
        self.assertIsNone(record["model"])
        self.assertIsNone(record["title_type"])
        self.assertEqual(record["linear"], [])
        self.assertEqual(record["phases"], [])
        self.assertEqual(record["workflow"], {"trinity_commit": None, "claude_md_commit": None, "claude_code_version": None})
        self.assertIsNone(record["timeline"]["first_command_at"])
        self.assertEqual(record["review"], {"rounds": None, "reviewers": []})
        self.assertEqual(record["delivery"], {"ci_success": None, "ci_failure": None, "merged": True,
                                              "memory_updated": None, "handoff_updated": None})
        self.assertIn("PR senza transcript: 1 (#1)", err)

    def test_two_batches_in_one_session_and_subagents(self):
        folder = self.projects_dir / wm.re.sub(r"[^A-Za-z0-9]", "-", str(self.project.resolve()))
        launch = [{"type": "tool_use", "id": "toolu_A", "name": "Agent",
                   "input": {"subagent_type": "trinity:reviewer", "description": SECRET}}]
        write_jsonl(folder / "sess.jsonl", [
            user("2026-11-01T09:00:00Z", SECRET),
            command("2026-11-01T10:00:00Z", "3_independent-review", f"ICH-1 opus soft {SECRET}"),
            assistant("2026-11-01T10:01:00Z", "r1", 10, content=launch),
            assistant("2026-11-01T10:30:00Z", "r2", 20),
            command("2026-11-01T11:00:00Z", "2_work-issue", "ICH-2-3"),
            assistant("2026-11-01T11:02:00Z", "r3", 40),
        ])
        subagents = folder / "sess" / "subagents"
        metas = {
            "a1": {"agentType": "trinity:reviewer", "description": SECRET, "toolUseId": "toolu_A",
                   "spawnDepth": 1, "model": "sonnet", "effort": "high"},
            "a2": {"agentType": "general-purpose", "description": SECRET, "spawnDepth": 1, "model": "claude-opus-5-5"},
            "a3": {"agentType": "trinity:reviewer", "description": SECRET, "toolUseId": "toolu_X",
                   "parentAgentId": "a1", "spawnDepth": 2},
        }
        first_ts = {"a1": "2026-11-01T10:01:01Z", "a2": "2026-11-01T11:05:00Z", "a3": "2026-11-01T11:30:00Z"}
        for agent_id, meta in metas.items():
            write_jsonl(subagents / f"agent-{agent_id}.jsonl", [
                user(first_ts[agent_id], SECRET),
                assistant(first_ts[agent_id], f"q_{agent_id}", 7, model="claude-sonnet-5-5"),
                assistant(first_ts[agent_id], f"q_{agent_id}", 7, model="claude-sonnet-5-5"),
            ])
            (subagents / f"agent-{agent_id}.meta.json").write_text(json.dumps(meta), encoding="utf-8")

        prs = [
            {"number": 1, "title": "fix(ui): a", "createdAt": "2026-11-01T09:30:00Z", "mergedAt": "2026-11-01T10:50:00Z",
             "headRefName": "bug/ICH-1-opus", "baseRefName": "master"},
            {"number": 2, "title": "feat: b", "createdAt": "2026-11-01T11:10:00Z", "mergedAt": "2026-11-01T12:00:00Z",
             "headRefName": "improvments/ICH-2-3", "baseRefName": "master"},
        ]
        details = {"additions": 5, "deletions": 1, "changedFiles": 2, "commits": [{}, {}],
                   "statusCheckRollup": [{"__typename": "CheckRun", "conclusion": "SUCCESS"},
                                         {"__typename": "StatusContext", "state": "FAILURE"}],
                   "files": [{"path": "a.rb"}], "mergeCommit": {"oid": "0" * 40}}
        nodes = {"i0": {"identifier": "ICH-1", "estimate": 2, "priority": 3, "labels": {"nodes": [{"name": "Bug"}]}},
                 "i1": None, "i2": None}
        code, records, out, err, linear = self.run_main(fake_gh(prs, details), mock.Mock(return_value=(nodes, False)))

        self.assertEqual(code, 0)
        self.assertNotIn(SECRET, out)
        self.assertNotIn(SECRET, err)
        first, second = records

        self.assertIsNone(first["model"])  # nessuna fase 2_work-issue: l'etichetta `opus` del branch non conta
        self.assertEqual(first["title_type"], "fix")
        self.assertEqual(first["title_scope"], "ui")
        self.assertEqual(first["linear"], [{"id": "ICH-1", "estimate": 2, "priority": 3, "labels": ["Bug"]}])
        self.assertEqual((first["delivery"]["ci_success"], first["delivery"]["ci_failure"]), (1, 1))
        [phase] = first["phases"]
        self.assertEqual(phase["command"], "3_independent-review")
        self.assertEqual(phase["active_minutes"], 6.0)  # 1 min + 29 min limitati a 5
        self.assertEqual(phase["tokens"]["claude-opus-5-5"]["output"], 30)
        self.assertEqual([(s["type"], s["depth"]) for s in phase["subagents"]], [("trinity:reviewer", 1), ("trinity:reviewer", 2)])
        self.assertEqual(phase["subagents"][0]["tokens"]["claude-sonnet-5-5"]["output"], 7)
        self.assertEqual(first["review"]["reviewers"], [{"type": "trinity:reviewer", "model": "sonnet"}])
        self.assertEqual(first["timeline"]["first_command_at"], "2026-11-01T10:00:00Z")
        self.assertEqual(first["workflow"]["claude_code_version"], "2.1.0")

        self.assertEqual(second["issues"], ["ICH-2", "ICH-3"])
        self.assertEqual(second["model"], "claude-opus-5-5")  # la sessione, non il subagente su Sonnet
        [phase] = second["phases"]
        self.assertEqual(phase["command"], "2_work-issue")
        self.assertEqual(phase["tokens"]["claude-opus-5-5"]["output"], 40)
        self.assertEqual([s["type"] for s in phase["subagents"]], ["general-purpose"])
        self.assertEqual(second["review"]["reviewers"], [])
        self.assertIn("PR senza transcript: 0", err)
        self.assertIn("transcript 4", err)  # una riga troncata per file

    def test_memory_and_handoff_follow_the_tree_of_each_merge(self):
        git = ["git", "-C", str(self.project), "-c", "user.name=t", "-c", "user.email=t@t"]
        before = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        (self.project / "memory").mkdir()
        (self.project / "memory" / "x.md").write_text("x\n", encoding="utf-8")
        (self.project / "handoff.md").write_text("x\n", encoding="utf-8")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "memoria"], check=True)
        after = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        prs = [{"number": n, "title": "a", "createdAt": "2026-11-01T09:00:00Z", "mergedAt": "2026-11-01T10:00:00Z",
                "headRefName": f"feature/{n}", "baseRefName": "master"} for n in (1, 2, 3)]
        details = {
            # PR 1: mergiata prima che memory/ e handoff.md esistessero.
            "1": {"changedFiles": 1, "files": [{"path": "README.md"}], "mergeCommit": {"oid": before}},
            "2": {"changedFiles": 1, "files": [{"path": "handoff.md"}], "mergeCommit": {"oid": after}},
            # PR 3: elenco dei file troncato da gh.
            "3": {"changedFiles": 150, "files": [{"path": "README.md"}], "mergeCommit": {"oid": after}},
        }

        def gh(*args, cwd=None):
            if args[:2] == ("pr", "view"):
                return json.dumps(details[args[2]])
            return fake_gh(prs)(*args, cwd=cwd)

        _, records, _, _, _ = self.run_main(gh)
        self.assertEqual([(r["delivery"]["memory_updated"], r["delivery"]["handoff_updated"]) for r in records],
                         [(None, None), (False, True), (None, None)])

    def test_resumed_session_copy_is_counted_once(self):
        folder = self.projects_dir / wm.re.sub(r"[^A-Za-z0-9]", "-", str(self.project.resolve()))
        original = [
            {**command("2026-11-01T10:00:00Z", "2_work-issue", "ICH-1 opus"), "uuid": "u1"},
            {**assistant("2026-11-01T10:01:00Z", "r1", 10), "uuid": "u2"},
        ]
        write_jsonl(folder / "a-originale.jsonl", [
            *original, {"type": "continued-in", "timestamp": "2026-11-01T10:02:00Z", "continuedInSessionId": "0-ripresa"}])
        # La ripresa ricopia le righe con lo stesso uuid, poi continua nella stessa fase.
        write_jsonl(folder / "0-ripresa.jsonl", [*original, {**assistant("2026-11-01T10:03:00Z", "r2", 5), "uuid": "u3"}])
        # La copia sembra più vecchia: decide la riga `continued-in`, non l'ultima scrittura.
        os.utime(folder / "0-ripresa.jsonl", (1_000_000, 1_000_000))
        prs = [{"number": 1, "title": "a", "createdAt": "2026-11-01T09:30:00Z", "mergedAt": "2026-11-01T11:00:00Z",
                "headRefName": "bug/ICH-1-opus", "baseRefName": "master"}]
        _, [record], _, _, _ = self.run_main(fake_gh(prs))
        phases = record["phases"]
        self.assertEqual([(p["command"], p["session"]) for p in phases],
                         [("2_work-issue", "a-originale"), ("2_work-issue", "0-ripresa")])
        self.assertEqual([p["tokens"]["claude-opus-5-5"]["output"] for p in phases], [10, 5])

    def test_remove_worktree_goes_to_its_branch_when_issues_repeat(self):
        folder = self.projects_dir / wm.re.sub(r"[^A-Za-z0-9]", "-", str(self.project.resolve()))
        write_jsonl(folder / "sess.jsonl", [
            command("2026-11-01T09:00:00Z", "2_work-issue", "ICH-5 opus"),
            command("2026-11-01T10:10:00Z", "5_remove-worktree", "improvments+ICH-5-opus"),
            command("2026-11-01T10:20:00Z", "2_work-issue", "ICH-5 fable"),
        ])
        prs = [
            {"number": 1, "title": "a", "createdAt": "2026-11-01T09:30:00Z", "mergedAt": "2026-11-01T10:00:00Z",
             "headRefName": "improvments/ICH-5-opus", "baseRefName": "master"},
            {"number": 2, "title": "b", "createdAt": "2026-11-01T10:30:00Z", "mergedAt": "2026-11-01T11:00:00Z",
             "headRefName": "improvments/ICH-5-fable", "baseRefName": "master"},
        ]
        _, records, _, err, _ = self.run_main(fake_gh(prs))
        self.assertEqual([p["command"] for p in records[0]["phases"]], ["2_work-issue", "5_remove-worktree"])
        self.assertEqual([p["command"] for p in records[1]["phases"]], ["2_work-issue"])
        self.assertIn("tratti di command senza PR: 0", err)

    def test_command_with_part_of_the_issues_goes_to_the_branch_that_has_them(self):
        folder = self.projects_dir / wm.re.sub(r"[^A-Za-z0-9]", "-", str(self.project.resolve()))
        write_jsonl(folder / "sess.jsonl", [
            command("2026-11-01T09:00:00Z", "4_review-fix-loop", "ICH-5 opus"),
            # Più issue di ogni branch: nessuna PR le contiene tutte.
            command("2026-11-01T09:10:00Z", "1_create-worktree", "master ICH-5 ICH-6 ICH-7 opus"),
        ])
        prs = [{"number": 1, "title": "a", "createdAt": "2026-11-01T09:30:00Z", "mergedAt": "2026-11-01T10:00:00Z",
                "headRefName": "improvments/ICH-5-6-opus", "baseRefName": "master"}]
        _, [record], _, err, _ = self.run_main(fake_gh(prs))
        self.assertEqual([p["command"] for p in record["phases"]], ["4_review-fix-loop"])
        self.assertIn("tratti di command senza PR: 1\n    sess 2026-11-01T09:10:00Z 1_create-worktree", err)

    def test_metrics_lines_fill_effort_and_review(self):
        folder = self.projects_dir / wm.re.sub(r"[^A-Za-z0-9]", "-", str(self.project.resolve()))
        reviewer = {"type": "trinity:reviewer", "model": "sonnet", "verdict": "APPROVABILE CON RISERVE",
                    "findings": {"BLOCKER": 0, "HIGH": 0, "MEDIUM": 1, "LOW": 2}, "confirmed": 2, "plausible": 1,
                    "by_severity": {"BLOCKER": {"confirmed": 0, "plausible": 0}, "HIGH": {"confirmed": 0, "plausible": 0},
                                    "MEDIUM": {"confirmed": 1, "plausible": 0}, "LOW": {"confirmed": 1, "plausible": 1}},
                    "refuted": 4, "requirements": {"met": 5, "total": 6},
                    "triage": {s: {"fixed": n, "deferred": 0, "discarded": 0, "open": 0}
                               for s, n in (("BLOCKER", 0), ("HIGH", 0), ("MEDIUM", 1), ("LOW", 2))}}
        create = {"command": "1_create-worktree", "effort": "Medium"}
        review = {"command": "3_independent-review", "mode": "soft", "reviewers": [reviewer]}
        loop = [{"command": "4_review-fix-loop", "round": n, "reviewers": [reviewer, reviewer],
                 "fixed": n, "deferred": 0, "discarded": 1} for n in (1, 2)]

        def text(*blocks: str) -> list[dict]:
            return [{"type": "text", "text": b} for b in blocks]

        def line(data: dict) -> str:
            return "workflow-metrics: " + json.dumps(data)

        write_jsonl(folder / "sess.jsonl", [
            command("2026-11-01T09:00:00Z", "1_create-worktree", "master ICH-1 opus"),
            assistant("2026-11-01T09:01:00Z", "r1", 1, content=text(f"| Effort | Medium |\n\n```text\n{line(create)}\n```")),
            # Un tipo sbagliato scarta la riga senza fermare lo script.
            assistant("2026-11-01T09:02:00Z", "r1b", 1, content=text(line({**create, "effort": ["High"]}))),
            # Righe d'esempio in un altro tratto: il command non coincide.
            command("2026-11-01T09:10:00Z", "2_work-issue", "ICH-1 opus"),
            assistant("2026-11-01T09:11:00Z", "r2", 1, content=text(line(review), line({**create, "effort": "High"}))),
            user("2026-11-01T09:12:00Z", line(review)),
            command("2026-11-01T09:20:00Z", "3_independent-review", "ICH-1 opus soft"),
            # Il secondo blocco comincia con la riga; la riga del command 1 e il JSON rotto non valgono.
            assistant("2026-11-01T09:21:00Z", "r3", 1, content=text(
                "**APPROVABILE CON RISERVE**", f"{line(review)}\n{line(create)}\nworkflow-metrics: {{rotto")),
            command("2026-11-01T09:30:00Z", "4_review-fix-loop", "ICH-1 opus"),
            # Il round 2 ripetuto: vale l'ultima riga.
            assistant("2026-11-01T09:31:00Z", "r4", 1, content=text(line({**loop[1], "fixed": 9}))),
            assistant("2026-11-01T09:40:00Z", "r5", 1, content=text("\n".join(line(r) for r in loop))),
            assistant("2026-11-01T09:41:00Z", "r6", 1, content=text(line({**loop[0], "round": [1]}),
                                                                   line({**loop[0], "round": {"n": 1}}))),
        ])
        prs = [{"number": 1, "title": "a", "createdAt": "2026-11-01T09:15:00Z", "mergedAt": "2026-11-01T10:00:00Z",
                "headRefName": "improvments/ICH-1-opus", "baseRefName": "master"}]
        _, [record], _, _, _ = self.run_main(fake_gh(prs))
        self.assertEqual(record["effort_estimate"], "Medium")
        self.assertEqual(record["review"]["rounds"], [review, *loop])

    def test_command_ends_at_the_first_prompt_after_its_metrics_line(self):
        folder = self.projects_dir / wm.re.sub(r"[^A-Za-z0-9]", "-", str(self.project.resolve()))
        branch = "bug/ICH-1-opus"

        def human(ts: str, text: str, on: str = "master") -> dict:
            return {**user(ts, text, on), "origin": {"kind": "human"}}

        line = "workflow-metrics: " + json.dumps({"command": "3_independent-review", "mode": "soft", "reviewers": []})
        write_jsonl(folder / "sess.jsonl", [
            command("2026-11-01T10:00:00Z", "3_independent-review", "ICH-1 opus"),
            # Una risposta prima della riga resta nel command.
            human("2026-11-01T10:01:00Z", "procedi"),
            assistant("2026-11-01T10:02:00Z", "r1", 10, content=[{"type": "text", "text": line}]),
            # La notifica di un subagente non è un messaggio dell'utente.
            {**user("2026-11-01T10:03:00Z", SECRET), "isMeta": True, "origin": {"kind": "peer"}},
            assistant("2026-11-01T10:04:00Z", "r2", 20),
            # Dopo la riga, il primo messaggio dell'utente chiude il command: il lavoro dopo va fuori
            # dai command, alla PR solo sul suo branch.
            human("2026-11-01T10:05:00Z", SECRET, branch),
            {**assistant("2026-11-01T10:06:00Z", "r3", 40), "gitBranch": branch},
            human("2026-11-01T10:07:00Z", SECRET),
            assistant("2026-11-01T10:08:00Z", "r4", 80),
        ])
        prs = [{"number": 1, "title": "a", "createdAt": "2026-11-01T09:30:00Z", "mergedAt": "2026-11-01T11:00:00Z",
                "headRefName": branch, "baseRefName": "master"}]
        _, [record], _, _, _ = self.run_main(fake_gh(prs))
        self.assertEqual([(p["command"], p["tokens"]["claude-opus-5-5"]["output"]) for p in record["phases"]],
                         [("3_independent-review", 30), (None, 40)])

    def test_line_rewritten_after_the_fixes_replaces_the_report_line(self):
        folder = self.projects_dir / wm.re.sub(r"[^A-Za-z0-9]", "-", str(self.project.resolve()))

        def line(triage) -> str:
            reviewer = {"type": "trinity:reviewer", "model": "fable", "verdict": "APPROVABILE CON RISERVE",
                        "findings": {"BLOCKER": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 2}, "confirmed": 2, "plausible": 0,
                        "triage": triage}
            return "workflow-metrics: " + json.dumps({"command": "3_independent-review", "mode": "soft",
                                                      "reviewers": [reviewer]})

        done = {s: {"fixed": n, "deferred": 0, "discarded": 2 - n if s == "LOW" else 0, "open": 0}
                for s, n in (("BLOCKER", 0), ("HIGH", 0), ("MEDIUM", 0), ("LOW", 1))}
        answer = {**user("2026-11-01T10:11:00Z", ""), "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "Your questions have been answered"}]}}
        write_jsonl(folder / "sess.jsonl", [
            command("2026-11-01T10:00:00Z", "3_independent-review", "ICH-1 opus soft"),
            assistant("2026-11-01T10:10:00Z", "r1", 10, content=[{"type": "text", "text": line(None)}]),
            # La risposta alla domanda sui fix è il risultato di un tool, non un messaggio dell'utente:
            # il command continua con i fix e chiude con la riga riscritta.
            answer,
            assistant("2026-11-01T10:30:00Z", "r2", 20, content=[{"type": "text", "text": line(done)}]),
        ])
        prs = [{"number": 1, "title": "a", "createdAt": "2026-11-01T09:15:00Z", "mergedAt": "2026-11-01T11:00:00Z",
                "headRefName": "improvments/ICH-1-opus", "baseRefName": "master"}]
        _, [record], _, _, _ = self.run_main(fake_gh(prs))
        [rnd] = record["review"]["rounds"]
        self.assertEqual(rnd["reviewers"][0]["triage"], done)
        self.assertEqual([(p["command"], p["tokens"]["claude-opus-5-5"]["output"]) for p in record["phases"]],
                         [("3_independent-review", 30)])

    def test_rows_rewritten_by_a_compaction_do_not_count_twice(self):
        folder = self.projects_dir / wm.re.sub(r"[^A-Za-z0-9]", "-", str(self.project.resolve()))

        def review(low: int) -> dict:
            return {"command": "3_independent-review", "mode": "soft", "reviewers": [
                {"type": "trinity:reviewer", "model": "fable", "verdict": "APPROVABILE CON RISERVE",
                 "findings": {"BLOCKER": 0, "HIGH": 0, "MEDIUM": 0, "LOW": low}, "confirmed": low, "plausible": 0}]}

        def report(ts: str, request: str, output: int, data: dict, **extra) -> dict:
            text = "workflow-metrics: " + json.dumps(data)
            return assistant(ts, request, output, content=[{"type": "text", "text": text}], **extra)

        first = command("2026-11-01T10:00:00Z", "3_independent-review", "ICH-1 opus soft")
        write_jsonl(folder / "sess.jsonl", [
            first,
            report("2026-11-01T10:10:00Z", "r1", 10, review(2)),
            # La compattazione di un hook rimette nel transcript command e report già visti: ora
            # nuova, riga utente scritta dall'hook, messaggio non scritto dal modello.
            {**first, "timestamp": "2026-11-01T10:30:00Z", "rowSource": "hook"},
            {**report("2026-11-01T10:30:00Z", "copia", 10, review(2), model="<synthetic>"), "requestId": None},
            command("2026-11-01T10:31:00Z", "3_independent-review", "ICH-1 opus soft"),
            report("2026-11-01T10:40:00Z", "r2", 20, review(1)),
        ])
        prs = [{"number": 1, "title": "a", "createdAt": "2026-11-01T09:15:00Z", "mergedAt": "2026-11-01T11:00:00Z",
                "headRefName": "improvments/ICH-1-opus", "baseRefName": "master"}]
        _, [record], _, _, _ = self.run_main(fake_gh(prs))
        self.assertEqual(record["review"]["rounds"], [review(2), review(1)])
        self.assertEqual([(p["command"], p["tokens"]["claude-opus-5-5"]["output"]) for p in record["phases"]],
                         [("3_independent-review", 10), ("3_independent-review", 20)])

    def test_gpt_bridge_tokens_go_to_the_model_of_the_prompt_line(self):
        folder = self.projects_dir / wm.re.sub(r"[^A-Za-z0-9]", "-", str(self.project.resolve()))
        launch = [{"type": "tool_use", "id": f"toolu_{k}", "name": "Agent", "input": {"subagent_type": SECRET}}
                  for k in ("G1", "G2", "T1", "G3")]
        write_jsonl(folder / "sess.jsonl", [
            command("2026-11-01T10:00:00Z", "4_review-fix-loop", "ICH-1 opus"),
            assistant("2026-11-01T10:01:00Z", "r1", 1, content=launch),
        ])
        subagents = folder / "sess" / "subagents"
        override = "[litellm-model: claude-deepseek-flash]\n\nLeggi review.md"
        # Il transcript registra il litellm-model dell'agente anche quando la mod usa la riga del prompt.
        agents = {
            "g1": ("litellm-bridge:reviewer", "toolu_G1", override),
            "g2": ("litellm-bridge:reviewer", "toolu_G2", "Leggi review.md"),
            # La riga vale solo per i gemelli litellm-bridge.
            "t1": ("trinity:reviewer", "toolu_T1", override),
            # Nomi della mod e della riga nei transcript storici.
            "g3": ("gpt-bridge:reviewer", "toolu_G3", "[gpt-model: claude-gpt-6-2-sol-xhigh]\n\nLeggi review.md"),
        }
        for agent_id, (kind, tool_use, prompt) in agents.items():
            model = "claude-gemini-4-neon" if kind.startswith(("litellm-bridge", "gpt-bridge")) else "claude-fable-5-2"
            write_jsonl(subagents / f"agent-{agent_id}.jsonl", [
                user("2026-11-01T10:01:01Z", prompt),
                assistant("2026-11-01T10:02:00Z", f"q_{agent_id}", 7, model=model),
                user("2026-11-01T10:03:00Z", "[litellm-model: claude-gpt-6-1-sol-high]"),
                assistant("2026-11-01T10:04:00Z", f"q2_{agent_id}", 5, model=model),
            ])
            (subagents / f"agent-{agent_id}.meta.json").write_text(json.dumps(
                {"agentType": kind, "toolUseId": tool_use, "spawnDepth": 1, "model": model}), encoding="utf-8")
        prs = [{"number": 1, "title": "a", "createdAt": "2026-11-01T09:30:00Z", "mergedAt": "2026-11-01T11:00:00Z",
                "headRefName": "bug/ICH-1-opus", "baseRefName": "master"}]
        _, [record], _, _, _ = self.run_main(fake_gh(prs))
        [phase] = record["phases"]
        self.assertEqual([(s["model"], {m: t["output"] for m, t in s["tokens"].items()}) for s in phase["subagents"]], [
            ("claude-deepseek-flash", {"claude-deepseek-flash": 12}),
            ("claude-gemini-4-neon", {"claude-gemini-4-neon": 12}),
            ("claude-gpt-6-2-sol-xhigh", {"claude-gpt-6-2-sol-xhigh": 12}),
            ("claude-fable-5-2", {"claude-fable-5-2": 12}),
        ])
        self.assertEqual([r["model"] for r in record["review"]["reviewers"]],
                         ["claude-deepseek-flash", "claude-gemini-4-neon", "claude-gpt-6-2-sol-xhigh", "claude-fable-5-2"])

    def test_output_replaces_the_record_of_the_same_pr(self):
        output = Path(self.tmp.name) / "memory" / "metriche.jsonl"
        output.parent.mkdir()
        other = json.dumps({"repo": "owner/name", "pr": 9, "title_type": "fix"})
        output.write_text(f"{other}\nriga illeggibile\n", encoding="utf-8")
        pr = {"number": 1, "title": "feat: a", "createdAt": "2026-11-01T09:00:00Z", "mergedAt": "2026-11-01T12:00:00Z",
              "headRefName": "feature/x", "baseRefName": "master"}
        first = self.run_main(fake_gh([pr]), extra=("--pr", "1", "--output", str(output)))
        second = self.run_main(fake_gh([{**pr, "title": "fix: a"}]), extra=("--pr", "1", "--output", str(output)))
        self.assertEqual([first[0], first[2]], [0, ""])
        self.assertIn("record nuovi 1, sostituiti 0", first[3])
        self.assertEqual([second[0], second[2]], [0, ""])
        self.assertIn("record nuovi 0, sostituiti 1", second[3])
        lines = output.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[:2], [other, "riga illeggibile"])
        self.assertEqual([(r["pr"], r["title_type"]) for r in map(json.loads, lines[2:])], [(1, "fix")])


if __name__ == "__main__":
    unittest.main()
