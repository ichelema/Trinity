// Pubblica lo status trinity/review e attiva l'auto-merge per i command del workflow di Trinity.
//
// Uso:
//   bun review-gate.mjs status --branch <branch> --sha <sha> --blocking <n> [--incomplete] [--repo <owner/repo>] [--dry-run]
//   bun review-gate.mjs automerge --branch <branch> [--registry <file> --issue <issue-id>] [--wait <secondi>] [--repo <owner/repo>] [--dry-run]
//   bun review-gate.mjs hold --branch <branch> [--repo <owner/repo>] [--dry-run]
//
// status: success con --blocking 0 e senza --incomplete, failure altrimenti; pubblica solo se <sha> è la
// HEAD della PR aperta di <branch>, l'unico commit su cui lo status sblocca il merge.
// automerge: lancia `gh pr merge --auto --merge` solo se il repository consente l'auto-merge e il merge
// commit, le regole del branch di default richiedono trinity/review, la PR è aperta, non in draft e verso
// il branch di default, lo status sulla sua HEAD è success e il registro di issue-cycle non ha righe
// [questione] o [interruzione] per la issue. --merge e non --squash: 5_remove-worktree riconosce un branch
// mergiato solo se i suoi commit sono nel branch di default. --match-head-commit lega l'attivazione alla
// HEAD controllata. Un auto-merge già attivo passa gli stessi controlli: se ne manca uno, lo disattiva.
// Con --wait, se l'auto-merge è attivo ma GitHub non ha ancora fatto il merge (check richiesti in corso),
// controlla la PR ogni 20 secondi fino a <secondi> dall'avvio: `merged` dice se il merge è avvenuto,
// `blocked` che la PR non ci arriverà da sola (chiusa, auto-merge disattivato, conflitti, un check
// richiesto fallito), `pending` che l'attesa è scaduta. Una chiamata Bash in primo piano dura al massimo 10
// minuti e ogni chiamata a gh al massimo 30 secondi: issue-cycle passa 540 e rilancia finché `pending` è
// true. Una PR già mergiata dà `merged: true`.
// hold: disattiva l'auto-merge già attivo sulla PR, così il verde della review non la unisce prima dei
// controlli di automerge.
//
// Su stdout una riga JSON. Exit 0 quando lo script ha deciso, anche senza pubblicare o attivare nulla (il
// motivo è in `reason`); 1 per argomenti sbagliati, con l'uso su stderr; 2 se gh o il registro falliscono,
// con il messaggio in `error`. Senza --repo il repository è quello della directory corrente.

import { readFileSync } from 'node:fs'

const CONTEXT = 'trinity/review'
const USAGE = [
  'uso: bun review-gate.mjs status --branch <branch> --sha <sha> --blocking <n> [--incomplete] [--repo <owner/repo>] [--dry-run]',
  '     bun review-gate.mjs automerge --branch <branch> [--registry <file> --issue <issue-id>] [--wait <secondi>] [--repo <owner/repo>] [--dry-run]',
  '     bun review-gate.mjs hold --branch <branch> [--repo <owner/repo>] [--dry-run]',
].join('\n')
const FLAGS = {
  status: { branch: 'value', sha: 'value', blocking: 'value', incomplete: 'bool', repo: 'value', 'dry-run': 'bool' },
  automerge: { branch: 'value', registry: 'value', issue: 'value', wait: 'value', repo: 'value', 'dry-run': 'bool' },
  hold: { branch: 'value', repo: 'value', 'dry-run': 'bool' },
}
const PR_FIELDS = 'number,state,isDraft,baseRefName,headRefOid,autoMergeRequest'
const WAIT_FIELDS = 'number,state,mergeStateStatus,autoMergeRequest,statusCheckRollup'
const POLL_MS = 20_000
const GH_TIMEOUT_MS = 30_000
// Gli esiti con cui un check non diventa più verde senza un nuovo push o un nuovo run.
const FAILED = new Set(['FAILURE', 'ERROR', 'CANCELLED', 'TIMED_OUT', 'ACTION_REQUIRED', 'STARTUP_FAILURE'])

export class ArgError extends Error {}
export class RunError extends Error {}

const short = sha => sha.slice(0, 7)

export function parseArgs(argv) {
  const [command, ...rest] = argv
  const flags = FLAGS[command]
  if (!flags) throw new ArgError(command ? `comando sconosciuto: "${command}"` : 'manca il comando: status, automerge o hold')
  const opts = {}
  for (let i = 0; i < rest.length; i++) {
    const match = /^--([a-z-]+)(?:=(.*))?$/.exec(rest[i])
    if (!match || !(match[1] in flags)) throw new ArgError(`argomento non riconosciuto: "${rest[i]}"`)
    const [, name, inline] = match
    if (name in opts) throw new ArgError(`--${name} indicato due volte`)
    if (flags[name] === 'bool') {
      if (inline !== undefined) throw new ArgError(`--${name} non vuole un valore`)
      opts[name] = true
      continue
    }
    const value = inline ?? rest[++i]
    if (!value || (inline === undefined && value.startsWith('--'))) throw new ArgError(`--${name} senza valore`)
    opts[name] = value
  }
  if (!opts.branch) throw new ArgError('manca --branch <branch>, il branch della PR')
  if (opts.repo && !/^[\w.-]+\/[\w.-]+$/.test(opts.repo)) throw new ArgError(`--repo vuole <owner>/<repo>: "${opts.repo}"`)
  const common = { command, branch: opts.branch, repo: opts.repo ?? null, dryRun: Boolean(opts['dry-run']) }
  if (command === 'status') {
    const sha = opts.sha?.toLowerCase()
    if (!sha) throw new ArgError('manca --sha <sha>, lo SHA recensito')
    if (!/^[0-9a-f]{40}$/.test(sha)) throw new ArgError(`--sha vuole lo SHA completo, 40 cifre esadecimali: "${opts.sha}"`)
    if (opts.blocking === undefined) throw new ArgError('manca --blocking <n>, i finding BLOCKER e HIGH aperti')
    if (!/^\d+$/.test(opts.blocking)) throw new ArgError(`--blocking vuole un intero da 0 in su: "${opts.blocking}"`)
    return { ...common, sha, blocking: Number(opts.blocking), incomplete: Boolean(opts.incomplete) }
  }
  if (command === 'hold') return common
  if (Boolean(opts.registry) !== Boolean(opts.issue)) throw new ArgError('--registry e --issue vanno indicati insieme')
  if (opts.issue && !/^[A-Za-z][A-Za-z0-9]*-\d+$/.test(opts.issue)) {
    throw new ArgError(`--issue vuole un ID come ICH-72: "${opts.issue}"`)
  }
  if (opts.wait !== undefined && !/^[1-9]\d*$/.test(opts.wait)) {
    throw new ArgError(`--wait vuole i secondi, un intero da 1 in su: "${opts.wait}"`)
  }
  return { ...common, registry: opts.registry ?? null, issue: opts.issue ?? null, wait: opts.wait ? Number(opts.wait) : null }
}

// Con bloccanti aperti il testo li conta anche se la review è incompleta: è l'informazione più utile.
export function statusFor({ blocking, incomplete }) {
  if (blocking > 0) {
    const noun = blocking === 1 ? 'finding bloccante aperto' : 'finding bloccanti aperti'
    return { state: 'failure', description: `${blocking} ${noun} (BLOCKER/HIGH)` }
  }
  if (incomplete) return { state: 'failure', description: 'review non completata' }
  return { state: 'success', description: 'nessun finding bloccante' }
}

// Le righe [questione] e [interruzione] della sezione "## <issue-id>" del registro; null se la sezione manca.
export function registryBlockers(text, issue) {
  const lines = text.split(/\r?\n/)
  const start = lines.findIndex(line => line.trim() === `## ${issue}`)
  if (start < 0) return null
  const blockers = []
  for (const line of lines.slice(start + 1)) {
    if (/^#{1,2}\s/.test(line)) break
    if (/^\s*- \[(?:questione|interruzione)\]/.test(line)) blockers.push(line.trim())
  }
  return blockers
}

// Il primo check richiesto fallito tra i check della PR: i check run hanno name e conclusion (vuota se in
// corso), gli status come trinity/review context e state.
export function failedCheck(rollup, required) {
  const failed = (rollup ?? []).find(check => required.includes(check.name ?? check.context)
    && FAILED.has(check.conclusion ?? check.state))
  return failed ? `il check richiesto ${failed.name ?? failed.context} è fallito (${failed.conclusion ?? failed.state})` : null
}

// gh(args) → { code, stdout, stderr }: questo lancia gh, i test ne passano uno finto. gh assente o fermo
// oltre GH_TIMEOUT_MS è un errore di gh come gli altri.
export function realGh(args) {
  try {
    const proc = Bun.spawnSync(['gh', ...args], {
      stdout: 'pipe', stderr: 'pipe', timeout: GH_TIMEOUT_MS, env: { ...process.env, GH_PROMPT_DISABLED: '1' },
    })
    if (proc.signalCode) return { code: 124, stdout: '', stderr: `interrotto (${proc.signalCode}) dopo al massimo ${GH_TIMEOUT_MS / 1000} secondi` }
    return { code: proc.exitCode, stdout: proc.stdout.toString(), stderr: proc.stderr.toString() }
  } catch (error) {
    return { code: 127, stdout: '', stderr: error.message }
  }
}

// gh aggiunge al suo stderr righe di suggerimento ("hint: …" e righe indentate): non sono l'errore. Per le
// chiamate che cambiano la PR il messaggio porta `label` al posto dell'invocazione, da non riproporre.
const ghError = (args, { code, stderr }, label = `gh ${args.join(' ')}`) => {
  const message = stderr.split('\n').filter(line => line.trim() && !/^(?:hint:|\s)/.test(line)).join(' ')
  return new RunError(`${label}: ${message || `exit ${code}`}`)
}

function parseJson(args, stdout) {
  try {
    return JSON.parse(stdout)
  } catch {
    throw new RunError(`gh ${args.join(' ')}: output non JSON`)
  }
}

function ghJson(gh, args) {
  const result = gh(args)
  if (result.code !== 0) throw ghError(args, result)
  return parseJson(args, result.stdout)
}

function mutate(gh, args, label) {
  const result = gh(args)
  if (result.code !== 0) throw ghError(args, result, label)
}

const resolveRepo = (gh, repo) => repo ?? ghJson(gh, ['repo', 'view', '--json', 'nameWithOwner']).nameWithOwner

function findPr(gh, repo, branch) {
  const args = ['pr', 'view', branch, '-R', repo, '--json', PR_FIELDS]
  const result = gh(args)
  if (result.code !== 0) {
    if (/no pull requests found/i.test(result.stderr)) return null
    throw ghError(args, result)
  }
  return parseJson(args, result.stdout)
}

const realClock = { now: () => Date.now(), sleep: ms => Bun.sleepSync(ms) }

// Aspetta il merge che l'auto-merge fa quando i check richiesti sono verdi, fino a deadline; si ferma prima se
// la PR non può più arrivarci da sola. Un errore di gh non decide nulla: riprova al giro seguente.
function waitForMerge(gh, repo, number, required, deadline, clock) {
  const stop = (enabled, reason) => ({ enabled, merged: false, blocked: true, reason })
  for (;;) {
    let pr = null
    try {
      pr = ghJson(gh, ['pr', 'view', number, '-R', repo, '--json', WAIT_FIELDS])
    } catch (error) {
      if (!(error instanceof RunError) || clock.now() >= deadline) throw error
    }
    if (pr?.state === 'MERGED') return { merged: true }
    // Chiusa o senza auto-merge, la PR non è più in coda per il merge: `enabled` torna false.
    if (pr && pr.state !== 'OPEN') return stop(false, `la PR #${number} è stata chiusa`)
    if (pr && !pr.autoMergeRequest) return stop(false, `l'auto-merge della PR #${number} è stato disattivato`)
    const blocked = pr && (pr.mergeStateStatus === 'DIRTY'
      ? `la PR #${number} ha conflitti con il branch di destinazione`
      : failedCheck(pr.statusCheckRollup, required))
    if (blocked) return stop(true, blocked)
    const left = deadline - clock.now()
    if (left <= 0) {
      return { merged: false, pending: true, reason: `attesa scaduta: GitHub non ha ancora fatto il merge della PR #${number}` }
    }
    clock.sleep(Math.min(POLL_MS, left))
  }
}

export function publishStatus(opts, gh = realGh) {
  const { state, description } = statusFor(opts)
  const result = { command: 'status', state, description, sha: opts.sha }
  const repo = resolveRepo(gh, opts.repo)
  const pr = findPr(gh, repo, opts.branch)
  const reason = !pr ? `nessuna PR per il branch ${opts.branch}`
    : pr.state !== 'OPEN' ? `la PR #${pr.number} non è aperta (${pr.state})`
    : pr.headRefOid !== opts.sha
      ? `${short(opts.sha)} non è la HEAD della PR #${pr.number} (${short(pr.headRefOid)}): lo status non sbloccherebbe il merge`
    : null
  if (reason) return { ...result, published: false, reason }
  if (opts.dryRun) return { ...result, published: false, dryRun: true, pr: pr.number }
  ghJson(gh, [
    'api', '-X', 'POST', `repos/${repo}/statuses/${opts.sha}`,
    '-f', `state=${state}`, '-f', `context=${CONTEXT}`, '-f', `description=${description}`,
  ])
  return { ...result, published: true, pr: pr.number }
}

function readRegistry(path) {
  try {
    return readFileSync(path, 'utf8')
  } catch (error) {
    throw new RunError(`registro non leggibile: ${path} (${error.code ?? error.message})`)
  }
}

// Il motivo per cui la PR non può andare, o restare, in auto-merge; null se può.
function refusal(gh, repo, pr, base, opts, readFile) {
  if (pr.isDraft) return `la PR #${pr.number} è in draft`
  if (pr.baseRefName !== base) return `la PR #${pr.number} punta a ${pr.baseRefName}, non a ${base}`
  const method = pr.autoMergeRequest?.mergeMethod
  if (method && method !== 'MERGE') return `l'auto-merge della PR #${pr.number} usa ${method}, non MERGE`
  const { statuses = [] } = ghJson(gh, ['api', `repos/${repo}/commits/${pr.headRefOid}/status`])
  const review = statuses.find(status => status.context === CONTEXT)
  if (review?.state !== 'success') return `lo status ${CONTEXT} sulla HEAD ${short(pr.headRefOid)} è ${review?.state ?? 'assente'}`
  if (!opts.registry) return null
  const blockers = registryBlockers(readFile(opts.registry), opts.issue)
  if (blockers === null) return `il registro non ha la sezione ## ${opts.issue}`
  if (!blockers.length) return null
  return `il registro di ${opts.issue} ha ${blockers.length} ${blockers.length === 1 ? 'riga' : 'righe'} [questione] o [interruzione]`
}

export function enableAutoMerge(opts, gh = realGh, readFile = readRegistry, clock = realClock) {
  const deadline = clock.now() + (opts.wait ?? 0) * 1000
  const no = reason => ({ command: 'automerge', enabled: false, reason })
  const repo = resolveRepo(gh, opts.repo)
  const pr = findPr(gh, repo, opts.branch)
  if (!pr) return no(`nessuna PR per il branch ${opts.branch}`)
  // Prima di ogni altro controllo: al rilancio dopo `pending` GitHub può aver fatto il merge nel frattempo.
  if (pr.state === 'MERGED') return { command: 'automerge', enabled: false, merged: true, alreadyMerged: true, pr: pr.number }
  if (pr.state !== 'OPEN') return no(`la PR #${pr.number} non è aperta (${pr.state})`)
  const settings = ghJson(gh, ['api', `repos/${repo}`])
  if (!settings.allow_auto_merge) return no("il repository non consente l'auto-merge")
  if (!settings.allow_merge_commit) return no('il repository non consente il merge commit')
  const base = settings.default_branch
  const rules = ghJson(gh, ['api', `repos/${repo}/rules/branches/${base}`])
  const required = rules.filter(rule => rule.type === 'required_status_checks')
    .flatMap(rule => (rule.parameters?.required_status_checks ?? []).map(check => check.context))
  if (!required.includes(CONTEXT)) return no(`le regole di ${base} non richiedono lo status ${CONTEXT}`)
  const number = String(pr.number)
  const reason = refusal(gh, repo, pr, base, opts, readFile)
  if (reason && pr.autoMergeRequest && !opts.dryRun) {
    mutate(gh, ['pr', 'merge', number, '-R', repo, '--disable-auto'], `disattivazione dell'auto-merge della PR #${number}`)
    return no(`${reason}: auto-merge già attivo disattivato`)
  }
  if (reason) return no(reason)
  const result = { command: 'automerge', enabled: true, pr: pr.number }
  if (pr.autoMergeRequest) result.alreadyEnabled = true
  // --dry-run riporta lo stato reale senza cambiarlo e senza aspettare.
  if (opts.dryRun) return { ...result, enabled: Boolean(pr.autoMergeRequest), dryRun: true }
  if (!pr.autoMergeRequest) {
    // --match-head-commit: se un push ha spostato la HEAD dopo il controllo dello status, GitHub rifiuta.
    const args = ['pr', 'merge', number, '-R', repo, '--auto', '--merge', '--match-head-commit', pr.headRefOid]
    mutate(gh, args, `attivazione dell'auto-merge della PR #${number}`)
  }
  // Con --wait la prima lettura dopo l'attivazione è già un giro dell'attesa, che ritenta gli errori di gh.
  if (opts.wait) return { ...result, ...waitForMerge(gh, repo, number, required, deadline, clock) }
  // Con i check già verdi gh fa il merge subito invece di attivare l'auto-merge.
  return { ...result, merged: ghJson(gh, ['pr', 'view', number, '-R', repo, '--json', 'state']).state === 'MERGED' }
}

export function holdAutoMerge(opts, gh = realGh) {
  const repo = resolveRepo(gh, opts.repo)
  const pr = findPr(gh, repo, opts.branch)
  if (!pr) return { command: 'hold', disabled: false, reason: `nessuna PR per il branch ${opts.branch}` }
  if (pr.state !== 'OPEN' || !pr.autoMergeRequest) return { command: 'hold', disabled: false, pr: pr.number }
  if (opts.dryRun) return { command: 'hold', disabled: false, dryRun: true, pr: pr.number }
  mutate(gh, ['pr', 'merge', String(pr.number), '-R', repo, '--disable-auto'], `disattivazione dell'auto-merge della PR #${pr.number}`)
  return { command: 'hold', disabled: true, pr: pr.number }
}

if (import.meta.main) {
  let opts
  try {
    opts = parseArgs(process.argv.slice(2))
  } catch (error) {
    if (!(error instanceof ArgError)) throw error
    console.error(`review-gate: ${error.message}\n${USAGE}`)
    process.exit(1)
  }
  try {
    const run = { status: publishStatus, automerge: enableAutoMerge, hold: holdAutoMerge }[opts.command]
    console.log(JSON.stringify(run(opts)))
  } catch (error) {
    if (!(error instanceof RunError)) throw error
    console.log(JSON.stringify({ command: opts.command, error: error.message }))
    process.exit(2)
  }
}
