"""mcp/hindsight-mcp-filter.mjs davanti a un finto mcp-remote, senza rete.

Il finto bridge legge le richieste JSON-RPC e risponde con risultati preparati:
- `recall`: risultato completo del server (metadati, `scores`, campi vuoti in coda),
  ripetuto in `structuredContent` e nel testo;
- altri tool, `recall` con `isError` e `recall` con testo non JSON: devono passare com'erano.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FILTER = os.path.join(HERE, "mcp", "hindsight-mcp-filter.mjs")
NODE = shutil.which("node") or ""

FULL = {
    "results": [
        {
            "id": "a1",
            "text": "fatto uno | When: 28 novembre 2026",
            "fact_type": "world",
            "entities": None,
            "context_ref": "c1",
            "occurred_start": "2026-11-28T00:00:00.050000+00:00",
            "occurred_end": "2026-11-28T00:00:00.050000+00:00",
            "mentioned_at": "2026-11-28T18:09:27.726139+00:00",
            "document_id": "doc-1",
            "metadata": {},
            "chunk_id": "chunk-1",
            "tags": ["claude-code", "repo:notcursesruby"],
            "source_fact_ids": None,
            "scores": {"final": 0.77, "reranker": 0.71},
        },
        {
            "id": "b2",
            "text": "fatto due",
            "fact_type": "observation",
            "occurred_start": None,
            "mentioned_at": "2026-11-08T20:35:22.492975+00:00",
            "source_fact_ids": ["s1"],
        },
    ],
    "trace": None,
    "entities": None,
    "chunks": {"c1": {"text": "chunk chiesto"}},
    "contexts": {"c1": "Claude Code riferisce il proprio lavoro: notcursesruby"},
}

FAKE = textwrap.dedent("""
    import readline from "node:readline";
    const full = JSON.parse(process.env.FULL);
    const rl = readline.createInterface({ input: process.stdin });
    rl.on("line", (line) => {
      const m = JSON.parse(line);
      if (m.id == null) return;
      const name = m.params?.name;
      const q = m.params?.arguments?.query;
      let result;
      if (name === "recall" && q === "errore") {
        result = { content: [{ type: "text", text: JSON.stringify(full) }], structuredContent: full, isError: true };
      } else if (name === "recall" && q === "testo") {
        result = { content: [{ type: "text", text: "non JSON" }], isError: false };
      } else if (name === "recall" && q === "senza-results") {
        result = { content: [{ type: "text", text: '{ "error": "x" }' }], isError: false };
      } else if (q === "argomenti") {
        result = { content: [{ type: "text", text: JSON.stringify(m.params.arguments) }], isError: false };
      } else if (name === "recall") {
        result = { content: [{ type: "text", text: JSON.stringify(full) }], structuredContent: full, isError: false };
      } else {
        result = { content: [{ type: "text", text: JSON.stringify(full) }], structuredContent: full, isError: false };
      }
      process.stdout.write(JSON.stringify({ jsonrpc: "2.0", id: m.id, result }) + "\\n");
    });
    rl.on("close", () => process.exit(3));
""")

COMPACT = {
    "results": [
        {"id": "a1", "fact_type": "world", "date": "2026-11-28", "text": "fatto uno | When: 28 novembre 2026"},
        {"id": "b2", "fact_type": "observation", "date": "2026-11-08", "text": "fatto due", "source_fact_ids": ["s1"]},
    ],
    "chunks": {"c1": {"text": "chunk chiesto"}},
}


def call(i, name, query="q", **args):
    return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": {"query": query, **args}}}


@unittest.skipUnless(NODE, "node non trovato nel PATH")
class FilterTest(unittest.TestCase):
    def run_filter(self, requests, via_symlink=False):
        with tempfile.TemporaryDirectory() as tmp:
            fake = os.path.join(tmp, "fake.mjs")
            with open(fake, "w", encoding="utf-8") as f:
                f.write(FAKE)
            script = FILTER
            if via_symlink:
                link = os.path.join(tmp, "link")
                os.symlink(os.path.dirname(FILTER), link)
                script = os.path.join(link, os.path.basename(FILTER))
            proc = subprocess.run(
                [NODE, script, NODE, fake],
                input="".join(json.dumps(r) + "\n" for r in requests),
                capture_output=True,
                text=True,
                timeout=30,
                env={**os.environ, "FULL": json.dumps(FULL)},
            )
        out = [json.loads(line) for line in proc.stdout.splitlines() if line]
        return proc, {m["id"]: m for m in out}

    def test_recall_ridotto_in_testo_e_structured(self):
        _, out = self.run_filter([call(1, "recall")])
        res = out[1]["result"]
        self.assertEqual(res["structuredContent"], COMPACT)
        self.assertEqual(json.loads(res["content"][0]["text"]), COMPACT)
        self.assertFalse(res["isError"])

    def test_altri_tool_e_casi_limite_invariati(self):
        _, out = self.run_filter(
            [call(1, "get_memory"), call(2, "recall", "errore"), call(3, "recall", "testo"), call(4, "recall", "senza-results")]
        )
        self.assertEqual(out[1]["result"]["structuredContent"], FULL)
        self.assertEqual(out[2]["result"]["structuredContent"], FULL)
        self.assertEqual(out[3]["result"]["content"][0]["text"], "non JSON")
        self.assertEqual(out[4]["result"]["content"][0]["text"], '{ "error": "x" }')

    def test_max_tokens_predefinito_solo_nel_recall_che_non_lo_indica(self):
        _, out = self.run_filter(
            [call(1, "recall", "argomenti"), call(2, "recall", "argomenti", max_tokens=6000), call(3, "reflect", "argomenti")]
        )
        args = {i: json.loads(m["result"]["content"][0]["text"]) for i, m in out.items()}
        self.assertEqual(args[1], {"query": "argomenti", "max_tokens": 2500})
        self.assertEqual(args[2], {"query": "argomenti", "max_tokens": 6000})
        self.assertEqual(args[3], {"query": "argomenti"})

    @unittest.skipIf(os.name == "nt", "symlink di cartella non garantiti su Windows")
    def test_avvio_da_un_percorso_con_symlink(self):
        # /Dati -> /mnt/data sulla VPS: node risolve il symlink in import.meta.url ma non in
        # argv[1]; il confronto fra i due non deve impedire l'avvio del bridge.
        proc, out = self.run_filter([call(1, "recall")], via_symlink=True)
        self.assertIn(1, out, proc.stderr)
        self.assertEqual(out[1]["result"]["structuredContent"], COMPACT)

    def test_codice_di_uscita_del_bridge(self):
        proc, out = self.run_filter([call(7, "recall")])
        self.assertIn(7, out)
        self.assertEqual(proc.returncode, 3)


if __name__ == "__main__":
    unittest.main()
