// Risolve gli argomenti di /trinity:workflow:4_review-fix-loop: round, le due review e il lastcheck.
//
// Uso: bun review-loop-models.mjs <issue-id...> [round=N] [model=<reviewer>[,<verify>]]
//        [model2=<reviewer>[,<verify>]] [lastcheck=<modello>]
//
// Su stdout un JSON {issues, rounds, opus, gpt, lastcheck}: `opus` e `gpt` sono le due review, ognuna
// con reviewer e verify; `lastcheck` è il reviewer del round di verifica. Senza argomenti valgono i
// modelli di sempre: il GPT della review `gpt` e del lastcheck è il litellm-model di agents/reviewer.md,
// lo stesso che litellm-bridge usa quando il prompt non indica un modello. I nomi dei modelli seguono
// le regole di review-models.mjs.

import { readFileSync } from 'node:fs'
import { ArgError, isClaude, proxyAliases, resolveSpec } from './review-models.mjs'

const USAGE = 'uso: /trinity:workflow:4_review-fix-loop <issue-id...> [round=N] [model=<reviewer>[,<verify>]] '
  + '[model2=<reviewer>[,<verify>]] [lastcheck=<modello>]'
const MAX_ROUNDS = 5

export function loopDefaults(file = `${import.meta.dir}/../../agents/reviewer.md`) {
  const frontmatter = readFileSync(file, 'utf8').split(/^---$/m)[1] ?? ''
  const gpt = /^litellm-model:\s*(\S+)/m.exec(frontmatter)?.[1]
  if (!gpt) throw new ArgError(`litellm-model non trovato in ${file}`)
  return { rounds: 3, opus: ['fable-xhigh', 'claude-deepseek-flash-high'], gpt: [gpt, 'sonnet-high'], lastcheck: gpt }
}

function rounds(value) {
  const n = Number(value)
  if (!/^\d+$/.test(value) || n < 1 || n > MAX_ROUNDS) throw new ArgError(`round=${value}: serve un numero da 1 a ${MAX_ROUNDS}`)
  return n
}

// model=fable-max,deepseek → [reviewer, verify]; senza verify resta quello predefinito della review.
function pair(key, value, [, defaultVerify]) {
  const parts = value.split(',')
  if (parts.length > 2 || parts.some(part => !part)) throw new ArgError(`${key}=${value}: serve <reviewer> oppure <reviewer>,<verify>`)
  return [parts[0], parts[1] ?? defaultVerify]
}

export function parseLoopArgs(argv, defaults = loopDefaults()) {
  const issues = []
  const given = {}
  for (const token of argv.flatMap(arg => arg.split(/\s+/)).filter(Boolean)) {
    const option = /^(round|model|model2|lastcheck)=(.*)$/.exec(token.toLowerCase())
    if (option) {
      const [, key, value] = option
      if (key in given) throw new ArgError(`${key}= indicato due volte`)
      if (!value) throw new ArgError(`${key}= senza valore`)
      given[key] = value
    } else if (/^[a-z][a-z0-9]*-\d+$/i.test(token)) {
      issues.push(token)
    } else {
      throw new ArgError(`argomento non riconosciuto: "${token}"`)
    }
  }
  if (!issues.length) throw new ArgError("manca l'ID della issue (es. ICH-72)")
  return {
    issues,
    rounds: given.round ? rounds(given.round) : defaults.rounds,
    opus: given.model ? pair('model', given.model, defaults.opus) : defaults.opus,
    gpt: given.model2 ? pair('model2', given.model2, defaults.gpt) : defaults.gpt,
    lastcheck: given.lastcheck ?? defaults.lastcheck,
  }
}

function review(name, [reviewerSpec, verifySpec], aliases) {
  const reviewer = resolveSpec(reviewerSpec, aliases)
  const verify = resolveSpec(verifySpec, aliases)
  if (reviewer.id === verify.id) {
    throw new ArgError(`review ${name}: reviewer (${reviewer.agent.label}) e verify (${verify.agent.label}) `
      + 'sono lo stesso modello: il verify serve a un secondo parere')
  }
  return { reviewer, verify }
}

// `aliases`: gli alias LiteLLM senza quelli Claude; null se il proxy non ha risposto.
export function resolveLoop({ issues, rounds, opus, gpt, lastcheck }, aliases) {
  const first = review('opus (model=)', opus, aliases)
  const second = review('gpt (model2=)', gpt, aliases)
  if (first.reviewer.id === second.reviewer.id) {
    throw new ArgError(`model= e model2= hanno lo stesso reviewer (${first.reviewer.agent.label}, `
      + `${second.reviewer.agent.label}): le due review servono a due pareri da modelli diversi`)
  }
  const last = resolveSpec(lastcheck, aliases)
  const warnings = [...new Set([first.reviewer, first.verify, second.reviewer, second.verify, last].flatMap(r => r.warnings))]
  return {
    issues,
    rounds,
    opus: { reviewer: first.reviewer.agent, verify: first.verify.agent },
    gpt: { reviewer: second.reviewer.agent, verify: second.verify.agent },
    lastcheck: last.agent,
    ...(warnings.length ? { warnings } : {}),
  }
}

if (import.meta.main) {
  try {
    const args = parseLoopArgs(process.argv.slice(2))
    const offline = [...args.opus, ...args.gpt, args.lastcheck].every(isClaude)
    console.log(JSON.stringify(resolveLoop(args, offline ? [] : await proxyAliases())))
  } catch (error) {
    if (!(error instanceof ArgError)) throw error
    console.error(`review-loop-models: ${error.message}\n${USAGE}`)
    process.exit(1)
  }
}
