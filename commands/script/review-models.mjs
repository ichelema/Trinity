// Risolve gli argomenti di /trinity:workflow:3_independent-review nel reviewer e nel verify da lanciare.
//
// Uso: bun review-models.mjs <issue-id...> [hard|soft] [model=<modello>] [verify=<modello>]
//
// Su stdout un JSON {issues, mode, reviewer, verify}; un errore va su stderr, con l'uso, ed esce con 1.
// I modelli Claude vanno al tool Agent e girano senza LiteLLM: si risolvono senza rete. Gli altri si
// risolvono sugli alias del proxy (GET /v1/models), la lista con cui litellm-bridge valida la riga
// [litellm-model: …], così script e mod accettano gli stessi nomi.

import { homedir } from 'node:os'

const LITELLM = 'http://127.0.0.1:4000'
const USAGE = 'uso: /trinity:workflow:3_independent-review <issue-id...> [hard|soft] [model=<modello>] [verify=<modello>]'
const EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max']
const LEVELS = [...EFFORTS, 'ultra']
// I soli modelli che il parametro `model` del tool Agent accetta.
const CLAUDE = /^(?:claude-)?(fable|opus|sonnet|haiku)(?:-([a-z]+))?$/
// Anche gli alias claude-opus, claude-fable… del proxy: servono ai launcher e non vanno mai scelti.
const CLAUDE_NAME = /^(?:claude-)?(?:fable|opus|sonnet|haiku)(?:-|$)/
const PRESETS = {
  hard: { model: 'fable-xhigh', verify: 'claude-gpt-6-2-sol-high' },
  soft: { model: 'fable-high', verify: 'claude-deepseek-flash' },
}

export class ArgError extends Error {}

export function parseArgs(argv) {
  const issues = []
  const specs = {}
  let preset
  for (const token of argv.flatMap(arg => arg.split(/\s+/)).filter(Boolean)) {
    const lower = token.toLowerCase()
    const option = /^(model|verify)=(.*)$/.exec(lower)
    if (Object.hasOwn(PRESETS, lower)) {
      if (preset) throw new ArgError(`un solo preset: "${preset}" e "${lower}"`)
      preset = lower
    } else if (option) {
      const [, key, spec] = option
      if (key in specs) throw new ArgError(`${key}= indicato due volte`)
      if (!spec) throw new ArgError(`${key}= senza modello`)
      specs[key] = spec
    } else if (/^[a-z][a-z0-9]*-\d+$/i.test(token)) {
      issues.push(token)
    } else {
      throw new ArgError(`argomento non riconosciuto: "${token}"`)
    }
  }
  if (!issues.length) throw new ArgError("manca l'ID della issue (es. ICH-72)")
  const base = PRESETS[preset ?? 'hard']
  return { issues, model: specs.model ?? base.model, verify: specs.verify ?? base.verify }
}

// claude-gpt-6-2-sol-high → famiglia gpt-6-2-sol, livello high; claude-deepseek-flash → livello null.
function split(alias) {
  const parts = alias.replace(/^claude-/, '').split('-')
  const level = LEVELS.includes(parts.at(-1)) ? parts.pop() : null
  return { family: parts.join('-'), level }
}

const version = family => family.split('-').filter(part => /^\d+$/.test(part)).map(Number)

function compare(a, b) {
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    if ((a[i] ?? -1) !== (b[i] ?? -1)) return (a[i] ?? -1) - (b[i] ?? -1)
  }
  return 0
}

const named = list => list.filter(Boolean).sort((a, b) => LEVELS.indexOf(a) - LEVELS.indexOf(b))

const catalog = levels => [...levels]
  .map(([family, list]) => (named(list).length ? `${family} (${named(list).join(', ')})` : family))
  .join('; ')

function resolveLitellm(spec, aliases) {
  if (!aliases) {
    // Proxy irraggiungibile: come in litellm-bridge, un alias completo passa senza controllo.
    if (spec.startsWith('claude-')) return { model: spec, family: split(spec).family, unverified: true }
    throw new ArgError(`proxy LiteLLM non raggiungibile su ${LITELLM}: "${spec}" non si può risolvere. `
      + "Scrivi l'alias completo (es. claude-gpt-6-2-sol-high) o usa un modello Claude")
  }
  const exact = [spec, `claude-${spec}`].find(alias => aliases.includes(alias))
  if (exact) return { model: exact, family: split(exact).family }

  const levels = new Map()
  for (const alias of aliases) {
    const { family, level } = split(alias)
    levels.set(family, [...(levels.get(family) ?? []), level])
  }
  const { family: name, level } = split(spec)
  const tokens = name.split(/[-._]/).filter(Boolean)
  if (!tokens.length) throw new ArgError(`"${spec}": manca il nome del modello`)
  const matches = [...levels.keys()].filter(family => tokens.every(t => family.replaceAll('-', '').includes(t)))
  if (!matches.length) throw new ArgError(`nessun modello LiteLLM corrisponde a "${spec}". Modelli: ${catalog(levels)}`)
  const names = [...new Set(matches.map(family => family.split('-').filter(part => !/^\d+$/.test(part)).join('-')))]
  if (names.length > 1) throw new ArgError(`"${spec}" è ambiguo tra ${names.join(', ')}`)
  // Lo stesso modello in più versioni (gpt-5-6-sol, gpt-6-2-sol): vince la più recente.
  const family = matches.sort((a, b) => compare(version(b), version(a)))[0]
  const available = levels.get(family)
  const pick = level ?? (available.includes(null) ? null : 'high')
  if (!available.includes(pick)) {
    throw new ArgError(named(available).length
      ? `"${spec}": ${family} ha i livelli ${named(available).join(', ')}`
      : `"${spec}": ${family} non ha livelli di effort, togli "-${level}"`)
  }
  return { model: `claude-${family}${pick ? `-${pick}` : ''}`, family }
}

function resolveSpec(spec, aliases) {
  const claude = CLAUDE.exec(spec)
  if (claude) {
    const [, model, effort = 'high'] = claude
    if (!EFFORTS.includes(effort)) throw new ArgError(`"${spec}": l'effort di ${model} è uno tra ${EFFORTS.join(', ')}`)
    return { agent: { type: 'trinity:reviewer', model, effort }, id: model, label: `${model}-${effort}` }
  }
  if (CLAUDE_NAME.test(spec)) {
    throw new ArgError(`"${spec}": un modello Claude si scrive <modello>-<effort> (es. opus-high), `
      + 'con <modello> tra fable, opus, sonnet, haiku')
  }
  const { model, family, unverified } = resolveLitellm(spec, aliases)
  return { agent: { type: 'litellm-bridge:reviewer', model }, id: family, label: model.replace(/^claude-/, ''), unverified }
}

// `aliases`: gli alias LiteLLM senza quelli Claude; null se il proxy non ha risposto.
export function resolve({ issues, model, verify }, aliases) {
  const reviewer = resolveSpec(model, aliases)
  const verifier = resolveSpec(verify, aliases)
  if (reviewer.id === verifier.id) {
    throw new ArgError(`reviewer (${reviewer.label}) e verify (${verifier.label}) sono lo stesso modello: `
      + 'il verify serve a un secondo parere, sceglilo con verify=<modello>')
  }
  const label = `${reviewer.label}/${verifier.label}`
  const mode = Object.keys(PRESETS)
    .find(name => label === `${PRESETS[name].model}/${PRESETS[name].verify.replace(/^claude-/, '')}`) ?? label
  const warnings = [reviewer, verifier]
    .filter(r => r.unverified)
    .map(r => `proxy LiteLLM non raggiungibile: alias ${r.agent.model} non verificato`)
  return { issues, mode, reviewer: reviewer.agent, verify: verifier.agent, ...(warnings.length ? { warnings } : {}) }
}

export async function proxyAliases() {
  const key = await Bun.file(`${process.env.HOME || homedir()}/.litellm/master-key.txt`).text()
    .then(text => text.trim(), () => '')
  try {
    const res = await fetch(`${LITELLM}/v1/models`, {
      headers: key ? { 'x-litellm-api-key': `Bearer ${key}` } : {},
      signal: AbortSignal.timeout(5000),
    })
    if (!res.ok) return null
    const { data } = await res.json()
    return data.map(m => m.id).filter(id => typeof id === 'string' && !CLAUDE_NAME.test(id))
  } catch {
    return null
  }
}

if (import.meta.main) {
  try {
    const args = parseArgs(process.argv.slice(2))
    const offline = CLAUDE.test(args.model) && CLAUDE.test(args.verify)
    console.log(JSON.stringify(resolve(args, offline ? [] : await proxyAliases())))
  } catch (error) {
    if (!(error instanceof ArgError)) throw error
    console.error(`review-models: ${error.message}\n${USAGE}`)
    process.exit(1)
  }
}
