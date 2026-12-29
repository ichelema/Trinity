"""Parita' tra inject-core-behavior.sh (lettura flag in puro bash) e
lib/hindsight_config.py, che resta la fonte di verita' della config.

Per ogni caso costruisce un plugin finto in una tempdir (lo script sotto test,
una copia di lib/ e i JSON di config), poi confronta i blocchi RETAIN/RECALL
iniettati dallo script con quello che avrebbe deciso il vecchio hook: blocco
scartato solo se `hindsight_config.py --get <chiave>` stampa "True".

In modalita' `subagent` (hook SubagentStart) controlla anche che i blocchi
MAIN:only spariscano, compresi i RECALL/RETAIN annidati, e che l'output sia
JSON valido.

InjectCoreBehaviorMod copre i flag della mod hindsight-mod (ICH-504), che
hindsight_config.py non conosce: lì gli esiti attesi sono scritti nei casi.
HOME è sempre una cartella finta, così nessun test legge i settings veri.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "hooks" / "bin" / "inject-core-behavior.sh"
BASH = shutil.which("bash") or "bash"  # su Windows "bash" nudo sarebbe WSL

SPECIALI = 'speciali: \\x1b "virgolette"\ttab'

CORE = f"""intro
<!-- MAIN:only --> <!-- commento -->
solo-main
<!-- /MAIN:only -->
{SPECIALI}
<!-- OS:windows -->
solo-windows
<!-- /OS:windows -->
<!-- OS:linux -->
solo-linux
<!-- /OS:linux -->
<!-- MAIN:only --> <!-- commento -->
<!-- RECALL:manual --> <!-- commento -->
corpo-recall
<!-- /RECALL:manual -->
tra-recall-retain
<!-- RETAIN:manual --> <!-- commento -->
corpo-retain
<!-- /RETAIN:manual -->
<!-- /MAIN:only -->
fine
"""

ENV_KEYS = ("CLAUDE_PROJECT_DIR", "HS_CONFIG_FILE", "HS_CFG_RETAIN_ENABLED", "HS_CFG_RECALL_ENABLED",
            "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_PLUGIN_DIRS")


class InjectCoreBehaviorCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "plugin"
        (self.root / "hooks" / "bin").mkdir(parents=True)
        shutil.copy(SCRIPT, self.root / "hooks" / "bin" / "inject-core-behavior.sh")
        shutil.copytree(REPO / "hooks" / "hindsight" / "lib", self.root / "hooks" / "hindsight" / "lib")
        (self.root / "core-behavior.md").write_text(CORE, encoding="utf-8", newline="\n")
        self.project = self.tmp / "project"
        self.project.mkdir()
        self.home = self.tmp / "home"
        (self.home / ".claude").mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, path: Path, data):
        text = data if isinstance(data, str) else json.dumps(data, indent=2)
        path.write_text(text, encoding="utf-8", newline="\n")

    def _env(self, extra: dict) -> dict:
        env = {k: v for k, v in os.environ.items() if k not in ENV_KEYS}
        env["HOME"] = env["USERPROFILE"] = str(self.home)
        env.update(extra)
        return env

    def _bash(self, env: dict, *args: str) -> str:
        r = subprocess.run([BASH, (self.root / "hooks" / "bin" / "inject-core-behavior.sh").as_posix(), *args],
                           env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return r.stdout


class InjectCoreBehaviorParity(InjectCoreBehaviorCase):
    def _python_drops(self, env: dict) -> dict:
        cfg_py = self.root / "hooks" / "hindsight" / "lib" / "hindsight_config.py"
        out = {}
        for key in ("retain_enabled", "recall_enabled"):
            r = subprocess.run([sys.executable, str(cfg_py), "--get", key], env=env,
                               capture_output=True, text=True, timeout=60)
            out[key] = r.stdout.strip() == "True"
        return out

    def _check(self, plugin, project=None, extra=None):
        """Confronta lo script con hindsight_config.py; ritorna i drop attesi."""
        if plugin is not None:
            self._write(self.root / "hindsight.config.json", plugin)
        if project is not None:
            self._write(self.project / "hindsight.config.json", project)
        env = self._env({"CLAUDE_PROJECT_DIR": str(self.project), **(extra or {})})
        expected = self._python_drops(env)
        out = self._bash(env)
        self.assertEqual("corpo-retain" not in out, expected["retain_enabled"], out)
        self.assertEqual("corpo-recall" not in out, expected["recall_enabled"], out)
        self.assertNotIn("RETAIN:manual", out)
        self.assertNotIn("RECALL:manual", out)
        self.assertNotIn("MAIN:only", out)
        self.assertIn("solo-main", out)
        self.assertIn("tra-recall-retain", out)
        self.assertIn(SPECIALI, out)
        self.assertTrue(out.startswith("intro\n") and out.endswith("fine\n"), out)
        return expected

    def test_both_false_keeps_blocks(self):
        exp = self._check({"recall_enabled": False, "retain_enabled": False})
        self.assertEqual(exp, {"retain_enabled": False, "recall_enabled": False})

    def test_both_true_drops_blocks(self):
        exp = self._check({"recall_enabled": True, "retain_enabled": True})
        self.assertEqual(exp, {"retain_enabled": True, "recall_enabled": True})

    def test_missing_keys_use_default_true(self):
        self._check({"debug_log_enabled": True})

    def test_missing_plugin_file_uses_default_true(self):
        self._check(None)

    def test_project_overrides_plugin(self):
        self._check({"recall_enabled": False, "retain_enabled": False}, {"retain_enabled": True})

    def test_project_null_is_ignored(self):
        self._check({"recall_enabled": False, "retain_enabled": True}, {"retain_enabled": None, "recall_enabled": None})

    def test_project_non_bool_keeps_block(self):
        self._check({"recall_enabled": True, "retain_enabled": True}, {"retain_enabled": "yes", "recall_enabled": 1})

    def test_env_overrides_files(self):
        self._check({"recall_enabled": False, "retain_enabled": True}, None,
                    {"HS_CFG_RECALL_ENABLED": "1", "HS_CFG_RETAIN_ENABLED": "NO"})

    def test_env_invalid_is_ignored(self):
        self._check({"recall_enabled": False, "retain_enabled": True}, None,
                    {"HS_CFG_RECALL_ENABLED": "si", "HS_CFG_RETAIN_ENABLED": "off"})

    def test_forced_file_skips_plugin_and_project(self):
        forced = self.tmp / "forced.json"
        self._write(forced, {"recall_enabled": True, "retain_enabled": False})
        self._check({"recall_enabled": False, "retain_enabled": True}, {"recall_enabled": False},
                    {"HS_CONFIG_FILE": str(forced)})

    def test_minified_json_on_one_line(self):
        self._check('{"recall_enabled":true,"retain_enabled":false}')

    def test_os_blocks(self):
        self._write(self.root / "hindsight.config.json", {"recall_enabled": False, "retain_enabled": False})
        out = self._bash(self._env({}))
        keep, drop = ("solo-windows", "solo-linux") if sys.platform == "win32" else ("solo-linux", "solo-windows")
        self.assertIn(keep, out)
        self.assertNotIn(drop, out)
        self.assertNotIn("<!-- OS:", out)

    def test_subagent_drops_main_only(self):
        # Con i flag a true la chiusura di RECALL azzera `drop`: senza un flag
        # separato per MAIN:only, tra-recall-retain passerebbe.
        keep_os = "solo-windows" if sys.platform == "win32" else "solo-linux"
        for flag in (False, True):
            with self.subTest(flag=flag):
                self._write(self.root / "hindsight.config.json",
                            {"recall_enabled": flag, "retain_enabled": flag})
                out = self._bash(self._env({"CLAUDE_PROJECT_DIR": str(self.project)}), "subagent")
                hso = json.loads(out)["hookSpecificOutput"]
                self.assertEqual(hso["hookEventName"], "SubagentStart")
                ctx = hso["additionalContext"]
                for gone in ("solo-main", "corpo-recall", "tra-recall-retain", "corpo-retain", "<!--"):
                    self.assertNotIn(gone, ctx)
                self.assertEqual(ctx, f"intro\n{SPECIALI}\n{keep_os}\nfine\n")


class InjectCoreBehaviorMod(InjectCoreBehaviorCase):
    """Legacy spento e mod installata in ~/.claude/mods, salvo dove il caso dice altro."""

    def setUp(self):
        super().setUp()
        self._legacy(recall=False, retain=False)
        self.mod = self._install(self.home / ".claude" / "mods")
        # Il progetto è la sua radice git anche se TMPDIR sta dentro un altro repo.
        (self.project / ".git").mkdir()

    def _install(self, parent: Path) -> Path:
        mod = parent / "hindsight-mod"
        (mod / ".claude-plugin").mkdir(parents=True)
        self._write(mod / ".claude-plugin" / "plugin.json", {"name": "hindsight-mod"})
        return mod

    def _legacy(self, recall, retain):
        self._write(self.root / "hindsight.config.json", {"recall_enabled": recall, "retain_enabled": retain})

    def _settings(self, options, **more):
        data = {**more, "pluginConfigs": {"hindsight-mod@inline": {"options": options}}}
        self._write(self.home / ".claude" / "settings.json", data)

    def _run(self, project=None, **extra) -> str:
        env = self._env({"CLAUDE_PROJECT_DIR": str(project or self.project),
                         "CLAUDE_CODE_PLUGIN_DIRS": "~/.claude/mods", **extra})
        out = self._bash({k: v for k, v in env.items() if v is not None})
        self.assertTrue(out.startswith("intro\n") and out.endswith("fine\n"), out)
        return out

    def _dropped(self, project=None, **extra) -> set:
        out = self._run(project, **extra)
        return {k for k in ("recall", "retain") if f"corpo-{k}" not in out}

    def _git(self, cwd: Path, *args: str):
        env = {k: v for k, v in self._env({}).items() if not k.startswith("GIT_")}
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd, env=env,
                       check=True, capture_output=True, timeout=60)

    def test_live_drops_only_its_block(self):
        for key, other in (("recall", "retain"), ("retain", "recall")):
            for value in ("off", "shadow", None):
                with self.subTest(live=key, other=value):
                    self._settings({f"{key}_mode": "live", f"{other}_mode": value})
                    self.assertEqual(self._dropped(), {key})
        self._settings({"recall_mode": "live", "retain_mode": "live"})
        self.assertEqual(self._dropped(), {"recall", "retain"})

    def test_not_live_follows_legacy(self):
        for value in ("off", "shadow", None, "LIVE", "", True):
            for on in ("recall", "retain"):
                with self.subTest(value=value, legacy=on):
                    self._legacy(recall=on == "recall", retain=on == "retain")
                    self._settings({"recall_mode": value, "retain_mode": value})
                    self.assertEqual(self._dropped(), {on})

    def test_live_with_legacy_on(self):
        self._legacy(recall=True, retain=False)
        self._settings({"recall_mode": "live"})
        self.assertEqual(self._dropped(), {"recall"})

    def test_rollback_restores_rules(self):
        self._settings({"recall_mode": "live", "retain_mode": "live"})
        self.assertEqual(self._dropped(), {"recall", "retain"})
        self._settings({"recall_mode": "live", "retain_mode": "off"})
        self.assertEqual(self._dropped(), {"recall"})
        self._settings({"recall_mode": "off", "retain_mode": "off"})
        self.assertEqual(self._dropped(), set())

    def test_flags_off_give_the_same_text_as_no_mod(self):
        without = self._run(CLAUDE_CODE_PLUGIN_DIRS=None)
        self._settings({"failcheck_mode": "shadow", "knowledge_page_mode": "live"})
        self.assertEqual(self._run(), without)
        self._settings({"recall_mode": "off", "retain_mode": "shadow"})
        self.assertEqual(self._run(), without)

    def test_legacy_overrides_do_not_touch_the_mod(self):
        self._settings({"recall_mode": "live"})
        self.assertEqual(self._dropped(HS_CFG_RECALL_ENABLED="0"), {"recall"})
        forced = self.tmp / "forced.json"
        self._write(forced, {"recall_enabled": False, "retain_enabled": False})
        self.assertEqual(self._dropped(HS_CONFIG_FILE=str(forced)), {"recall"})

    def test_project_lowers_one_flag(self):
        self._settings({"recall_mode": "live", "retain_mode": "live"})
        for key, other in (("recall", "retain"), ("retain", "recall")):
            for value in ("off", "shadow"):
                with self.subTest(key=key, value=value):
                    self._write(self.project / "hindsight-mod.json", {f"{key}_mode": value})
                    self.assertEqual(self._dropped(), {other})

    def test_project_never_raises(self):
        self._write(self.project / "hindsight-mod.json", {"recall_mode": "live", "retain_mode": "live"})
        for value in ("off", "shadow", None):
            with self.subTest(value=value):
                self._settings({"recall_mode": value, "retain_mode": value})
                self.assertEqual(self._dropped(), set())

    def test_project_null_and_invalid_are_ignored(self):
        self._settings({"recall_mode": "live", "retain_mode": "live"})
        for value in (None, "OFF", False, "live"):
            with self.subTest(value=value):
                self._write(self.project / "hindsight-mod.json", {"recall_mode": value, "retain_mode": value})
                self.assertEqual(self._dropped(), {"recall", "retain"})

    def test_project_file_is_at_the_git_root(self):
        self._settings({"recall_mode": "live"})
        self._git(self.project, "init", "-q")
        sub = self.project / "a" / "b"
        sub.mkdir(parents=True)
        self._write(sub / "hindsight-mod.json", {"recall_mode": "off"})
        self.assertEqual(self._dropped(sub), {"recall"})
        self._write(self.project / "hindsight-mod.json", {"recall_mode": "off"})
        self.assertEqual(self._dropped(sub), set())

    def test_worktree_uses_the_main_working_tree(self):
        self._settings({"recall_mode": "live"})
        self._git(self.project, "init", "-q")
        self._git(self.project, "commit", "-q", "--allow-empty", "-m", "x")
        self._write(self.project / "hindsight-mod.json", {"recall_mode": "off"})
        for name, wt in (("dentro", self.project / "wt" / "uno"), ("fuori", self.tmp / "due")):
            self._git(self.project, "worktree", "add", "-q", "--detach", str(wt))
            relative = os.path.relpath(self.project / ".git" / "worktrees" / wt.name, wt).replace(os.sep, "/")
            for kind in ("assoluto", "relativo"):
                with self.subTest(worktree=name, gitdir=kind):
                    if kind == "relativo":
                        self._write(wt / ".git", f"gitdir: {relative}\n")
                    self.assertEqual(self._dropped(wt), set())
            self._write(wt / "hindsight-mod.json", {"recall_mode": "off"})
        (self.project / "hindsight-mod.json").unlink()
        self.assertEqual(self._dropped(self.tmp / "due"), {"recall"})

    def test_submodule_is_its_own_root(self):
        self._settings({"recall_mode": "live"})
        self._git(self.project, "init", "-q")
        sub = self.project / "sub"
        sub.mkdir()
        # il secondo gitdir è quello di un submodule dentro un worktree collegato
        for gitdir in ("../.git/modules/sub", "../.git/worktrees/wt/modules/sub"):
            with self.subTest(gitdir=gitdir):
                self._write(sub / ".git", f"gitdir: {gitdir}\n")
                self._write(self.project / "hindsight-mod.json", {"recall_mode": "off"})
                self._write(sub / "hindsight-mod.json", {})
                self.assertEqual(self._dropped(sub), {"recall"})
                self._write(self.project / "hindsight-mod.json", {})
                self._write(sub / "hindsight-mod.json", {"recall_mode": "off"})
                self.assertEqual(self._dropped(sub), set())

    def test_outside_git_only_the_session_folder_counts(self):
        if any((parent / ".git").exists() for parent in self.project.parents):
            self.skipTest(f"{self.tmp} sta dentro un repo git: sposta TMPDIR")
        (self.project / ".git").rmdir()
        self._settings({"recall_mode": "live"})
        sub = self.project / "a"
        sub.mkdir()
        self._write(self.project / "hindsight-mod.json", {"recall_mode": "off"})
        self.assertEqual(self._dropped(sub), {"recall"})
        self.assertEqual(self._dropped(self.project), set())

    def test_mod_not_installed_follows_legacy(self):
        live = {"recall_mode": "live", "retain_mode": "live"}
        self._settings(live)
        for dirs in (None, "", "~/altro", ".claude/mods", str(self.home / ".claude")):
            with self.subTest(dirs=dirs):
                self.assertEqual(self._dropped(CLAUDE_CODE_PLUGIN_DIRS=dirs), set())
        self._settings(live, enabledPlugins={"hindsight-mod@inline": False})
        self.assertEqual(self._dropped(), set())
        self._settings(live)
        (self.mod / ".claude-plugin" / "plugin.json").unlink()
        self.assertEqual(self._dropped(), set())
        self._legacy(recall=True, retain=False)
        self.assertEqual(self._dropped(), {"recall"})

    @unittest.skipIf(sys.platform == "win32", "su Windows i link simbolici vogliono un privilegio")
    def test_linked_mod(self):
        self._settings({"recall_mode": "live"})
        target = self._install(self.tmp / "altrove")
        shutil.rmtree(self.mod)
        self.mod.symlink_to(target)
        self.assertEqual(self._dropped(), {"recall"})
        shutil.rmtree(target)
        self.assertEqual(self._dropped(), set())

    def test_plugin_dirs_entries(self):
        self._settings({"recall_mode": "live"}, enabledPlugins={"hindsight-mod@inline": True, "replay@inline": False})
        for dirs in ("~/.claude/mods/", "~/.claude/mods/hindsight-mod", str(self.mod),
                     os.pathsep.join(("~/altro", "", "~/.claude/mods"))):
            with self.subTest(dirs=dirs):
                self.assertEqual(self._dropped(CLAUDE_CODE_PLUGIN_DIRS=dirs), {"recall"})

    def test_config_dir_replaces_home(self):
        self._settings({"recall_mode": "live"})
        other = self.tmp / "config"
        other.mkdir()
        self.assertEqual(self._dropped(CLAUDE_CONFIG_DIR=str(other)), set())
        shutil.copy(self.home / ".claude" / "settings.json", other)
        self._settings({})
        self.assertEqual(self._dropped(CLAUDE_CONFIG_DIR=str(other)), {"recall"})

    def test_other_plugins_do_not_count(self):
        live = {"options": {"recall_mode": "live", "retain_mode": "live"}}
        self._write(self.home / ".claude" / "settings.json", {"pluginConfigs": {
            "altra@inline": live, "hindsight-mod@inline": {"options": {"retain_mode": "off"}}, "zeta@inline": live}})
        self.assertEqual(self._dropped(), set())

    def test_minified_and_crlf_settings(self):
        path = self.home / ".claude" / "settings.json"
        data = {"pluginConfigs": {"hindsight-mod@inline": {"options": {"a": 1, "recall_mode": "live"}}}}
        self._write(path, json.dumps(data, separators=(",", ":")))
        self.assertEqual(self._dropped(), {"recall"})
        path.write_bytes(json.dumps(data, indent=2).replace("\n", "\r\n").encode())
        self.assertEqual(self._dropped(), {"recall"})

    def test_bad_files_keep_the_base_text(self):
        settings = self.home / ".claude" / "settings.json"
        project = self.project / "hindsight-mod.json"
        for content in (b"", b"{", b"[]", b"\xef\xbb\xbf{}", b"\xff\x00\x01"):
            with self.subTest(content=content):
                settings.write_bytes(content)
                self.assertEqual(self._dropped(), set())
                self._settings({"recall_mode": "live"})
                project.write_bytes(content)
                self.assertEqual(self._dropped(), {"recall"})
        project.unlink()
        project.mkdir()
        self.assertEqual(self._dropped(), {"recall"})
        settings.unlink()
        self.assertEqual(self._dropped(), set())
        settings.mkdir()
        self.assertEqual(self._dropped(), set())

    def test_missing_environment_keeps_the_base_text(self):
        self._settings({"recall_mode": "live"})
        self.assertEqual(self._dropped(CLAUDE_PROJECT_DIR=None), {"recall"})
        if sys.platform != "win32":  # MSYS2 rimette HOME da solo
            self.assertEqual(self._dropped(HOME=None), set())

    def test_windows_paths(self):
        # Fuori da Windows OSTYPE=msys fa percorrere allo script lo stesso ramo.
        self._settings({"recall_mode": "live"})
        win = {"OSTYPE": "msys", "CLAUDE_CODE_PLUGIN_DIRS": "Q:\\altro;~\\.claude\\mods"}
        for project in ("Q:\\non\\esiste", "Q:/non/esiste", "Q:", "relativo"):
            with self.subTest(project=project):
                self.assertEqual(self._dropped(project, **win), {"recall"})
        self._git(self.project, "init", "-q")
        (self.project / "a").mkdir()
        self._write(self.project / "hindsight-mod.json", {"recall_mode": "off"})
        self.assertEqual(self._dropped(str(self.project / "a").replace("/", "\\"), **win), set())

    def test_windows_home_is_userprofile(self):
        # Come Claude Code: su Windows la home è USERPROFILE, altrove HOME.
        self._settings({"recall_mode": "live"})
        other = self.tmp / "altra-home"
        other.mkdir()
        profile = str(self.home).replace("/", "\\")
        win = {"OSTYPE": "msys"}
        self.assertEqual(self._dropped(HOME=str(other), USERPROFILE=profile, **win), {"recall"})
        self.assertEqual(self._dropped(HOME=str(self.home), USERPROFILE=str(other), **win), set())
        if sys.platform != "win32":
            self.assertEqual(self._dropped(USERPROFILE=None, **win), {"recall"})
            self.assertEqual(self._dropped(USERPROFILE=str(other)), {"recall"})

    def test_settings_content_is_never_printed(self):
        secret = "sk-finta-0123456789"
        self._settings({"recall_mode": "live", "openai_api_key": secret}, env={"CHIAVE": secret})
        self.assertNotIn(secret, self._run())  # stderr è vuoto: lo controlla _bash


if __name__ == "__main__":
    unittest.main()
