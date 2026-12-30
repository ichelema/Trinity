// Filtro stdio tra Claude Code e mcp-remote: riduce le risposte del tool `recall`.
//
// Uso: node hindsight-mcp-filter.mjs <comando> [argomenti...]
// Avvia il comando (mcp-remote) e inoltra i messaggi JSON-RPC, uno per riga, nei due versi.
// Le risposte a `tools/call` di `recall` perdono i metadati che il modello non usa: ogni
// risultato tiene `id`, `fact_type`, `date` e `text`. Il server ripete lo stesso oggetto in
// `structuredContent` e nel testo, quindi il filtro riduce tutti e due. Un messaggio che non
// riesce a ridurre passa com'è.
// Un `recall` senza `max_tokens` parte con RECALL_MAX_TOKENS: il server non ha una variabile per
// cambiare il default (4096) del tool MCP.
import { spawn } from "node:child_process";
import { realpathSync } from "node:fs";
import { pathToFileURL } from "node:url";

const RECALL_MAX_TOKENS = 2500;

export function compactRecall(obj) {
  if (!obj || typeof obj !== "object" || !Array.isArray(obj.results)) return obj;
  const out = {
    results: obj.results.map((r) => {
      const day = (r.occurred_start || r.mentioned_at || "").slice(0, 10);
      const m = { id: r.id, fact_type: r.fact_type };
      if (day) m.date = day;
      m.text = r.text;
      if (r.source_fact_ids != null) m.source_fact_ids = r.source_fact_ids;
      return m;
    }),
  };
  // Blocchi chiesti in modo esplicito (include_chunks, include_entities, ...): restano.
  // `contexts` arriva sempre (server 1.3.2+) e senza `context_ref`, tolto sopra, non serve.
  for (const [k, v] of Object.entries(obj)) if (k !== "results" && k !== "contexts" && v != null) out[k] = v;
  return out;
}

export function compactResult(result) {
  if (!result || result.isError) return result;
  const next = { ...result };
  if (next.structuredContent) next.structuredContent = compactRecall(next.structuredContent);
  if (Array.isArray(next.content)) {
    next.content = next.content.map((c) => {
      if (c?.type !== "text") return c;
      try {
        const parsed = JSON.parse(c.text);
        if (!Array.isArray(parsed?.results)) return c;
        return { ...c, text: JSON.stringify(compactRecall(parsed)) };
      } catch {
        return c;
      }
    });
  }
  return next;
}

function lines(stream, onLine) {
  let buf = "";
  stream.setEncoding("utf8");
  stream.on("data", (d) => {
    buf += d;
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      onLine(buf.slice(0, i));
      buf = buf.slice(i + 1);
    }
  });
  stream.on("end", () => {
    if (buf) onLine(buf);
  });
}

function main(argv) {
  if (!argv.length) {
    process.stderr.write("[hindsight-mcp-filter] manca il comando da avviare\n");
    process.exit(2);
  }
  const child = spawn(argv[0], argv.slice(1), { stdio: ["pipe", "pipe", "inherit"] });
  const recallIds = new Set();

  lines(process.stdin, (line) => {
    let out = line;
    try {
      const m = JSON.parse(line);
      if (m.method === "tools/call" && m.params?.name === "recall" && m.id != null) {
        recallIds.add(m.id);
        if (m.params.arguments && m.params.arguments.max_tokens == null) {
          m.params.arguments.max_tokens = RECALL_MAX_TOKENS;
          out = JSON.stringify(m);
        }
      }
    } catch {}
    child.stdin.write(out + "\n");
  });
  process.stdin.on("end", () => child.stdin.end());

  lines(child.stdout, (line) => {
    let out = line;
    try {
      const m = JSON.parse(line);
      if (m.id != null && recallIds.has(m.id) && ("result" in m || "error" in m)) {
        recallIds.delete(m.id);
        if (m.result) out = JSON.stringify({ ...m, result: compactResult(m.result) });
      }
    } catch {}
    process.stdout.write(out + "\n");
  });

  for (const sig of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(sig, () => child.kill(sig));
  child.on("error", (e) => {
    process.stderr.write(`[hindsight-mcp-filter] avvio fallito: ${e.message}\n`);
    process.exit(1);
  });
  // `close` arriva dopo la fine di stdout del figlio: le ultime righe sono già inoltrate.
  child.on("close", (code, signal) => {
    process.exitCode = code ?? (signal ? 1 : 0);
    process.stdin.destroy();
  });
}

// realpath: node risolve i symlink in import.meta.url ma non in argv[1] (sulla VPS /Dati ->
// /mnt/data); senza, main non parte e il server MCP chiude subito la connessione.
if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) main(process.argv.slice(2));
