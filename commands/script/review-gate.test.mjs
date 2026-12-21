import { expect, test } from 'bun:test'
import {
  ArgError, RunError, enableAutoMerge, failedCheck, holdAutoMerge, parseArgs, publishStatus, registryBlockers, statusFor,
} from './review-gate.mjs'

const SHA = 'a'.repeat(40)
const OTHER = 'b'.repeat(40)
const REPO = 'ichelema/demo'
const SCRIPT = `${import.meta.dir}/review-gate.mjs`

// gh finto: risponde con la prima regola il cui prefisso coincide con gli argomenti e registra le chiamate.
// Una risposta può essere una lista: le chiamate successive prendono gli elementi in ordine.
function fakeGh(routes) {
  const calls = []
  const gh = args => {
    calls.push(args.join(' '))
    const route = routes.find(([prefix]) => args.join(' ').startsWith(prefix))
    if (!route) throw new Error(`chiamata gh inattesa: ${args.join(' ')}`)
    return Array.isArray(route[1]) ? route[1].shift() : route[1]
  }
  gh.calls = calls
  return gh
}
const ok = value => ({ code: 0, stdout: JSON.stringify(value), stderr: '' })
const fail = stderr => ({ code: 1, stdout: '', stderr })
const pr = (over = {}) => ({
  number: 7, state: 'OPEN', isDraft: false, baseRefName: 'master', headRefOid: SHA, autoMergeRequest: null, ...over,
})
const NO_PR = fail('no pull requests found for branch "feat"\n')
const AUTO = { autoMergeRequest: { mergeMethod: 'MERGE' } }
// La PR vista dall'attesa di --wait: auto-merge attivo, review verde, ci-ok (richiesto) ancora in corso.
const poll = (over = {}) => ({
  number: 7, state: 'OPEN', mergeStateStatus: 'BLOCKED', ...AUTO,
  statusCheckRollup: [
    { __typename: 'StatusContext', context: 'trinity/review', state: 'SUCCESS' },
    { __typename: 'CheckRun', name: 'ci-ok', status: 'IN_PROGRESS', conclusion: '' },
  ],
  ...over,
})
// Orologio finto: sleep fa avanzare il tempo e registra le attese.
const fakeClock = () => {
  const clock = { t: 0, sleeps: [] }
  clock.now = () => clock.t
  clock.sleep = ms => {
    clock.sleeps.push(ms)
    clock.t += ms
  }
  return clock
}

const status = (...argv) => parseArgs(['status', '--branch', 'feat', '--sha', SHA, '--repo', REPO, ...argv])
const automerge = (...argv) => parseArgs(['automerge', '--branch', 'feat', '--repo', REPO, ...argv])

// Le chiamate più specifiche prima: "api repos/ichelema/demo" è prefisso anche di rules e commits, e
// "pr merge 7" anche della disattivazione. La PR si cerca per branch (`prs`), poi si legge per numero (`polls`).
const DONE = { code: 0, stdout: '', stderr: '' }
const reply = value => ('code' in value ? value : ok(value))
const gate = ({
  settings = {}, rules, review = 'success', prs = [pr()], polls = [], merge = DONE, disable = DONE,
} = {}) => fakeGh([
  [`api repos/${REPO}/rules/branches/master`, ok(rules ?? [
    { type: 'pull_request', parameters: {} },
    { type: 'required_status_checks', parameters: { required_status_checks: [{ context: 'ci-ok' }, { context: 'trinity/review' }] } },
  ])],
  [`api repos/${REPO}/commits/`, ok({ state: 'pending', statuses: review ? [{ context: 'trinity/review', state: review }] : [] })],
  [`api repos/${REPO}`, ok({ allow_auto_merge: true, allow_merge_commit: true, default_branch: 'master', ...settings })],
  ['pr view feat', prs.map(reply)],
  ['pr view 7', polls.map(reply)],
  [`pr merge 7 -R ${REPO} --disable-auto`, disable],
  ['pr merge 7', merge],
])
const REGISTRY = [
  '# issue-cycle loop master',
  '## ICH-1',
  '- [decisione] step 2: interpretazione conservativa — specifica ambigua',
  '- [esito] PR https://github.com/ichelema/demo/pull/7, semplificazione 1 fix, verifica PASS, review 2 round, 1 fix,',
  '  residui nessuno, auto-merge <attivo|non attivato: motivo>',
  '## ICH-2',
  '- [questione] step 2c: app non provata (lib/demo.rb:12)',
  '- [interruzione] step 4: push rifiutato — riprendi con /trinity:workflow:4_review-fix-loop ICH-2',
  '## Escluse',
  '- [questione] non deve contare per ICH-2',
].join('\n')

test('parseArgs: status, automerge e hold', () => {
  expect(status('--blocking', '0')).toEqual({
    command: 'status', branch: 'feat', repo: REPO, dryRun: false, sha: SHA, blocking: 0, incomplete: false,
  })
  expect(parseArgs(['status', '--branch=feat', `--sha=${SHA.toUpperCase()}`, '--blocking=2', '--incomplete', '--dry-run']))
    .toEqual({ command: 'status', branch: 'feat', repo: null, dryRun: true, sha: SHA, blocking: 2, incomplete: true })
  expect(parseArgs(['automerge', '--branch', 'improvments/ICH-1', '--registry', '/tmp/r.md', '--issue', 'ICH-1'])).toEqual({
    command: 'automerge', branch: 'improvments/ICH-1', repo: null, dryRun: false, registry: '/tmp/r.md', issue: 'ICH-1', wait: null,
  })
  expect(automerge()).toEqual({
    command: 'automerge', branch: 'feat', repo: REPO, dryRun: false, registry: null, issue: null, wait: null,
  })
  expect(automerge('--wait', '540')).toMatchObject({ wait: 540 })
  expect(parseArgs(['hold', '--branch', 'feat', '--dry-run'])).toEqual({ command: 'hold', branch: 'feat', repo: null, dryRun: true })
})

test('parseArgs: errori', () => {
  const error = argv => {
    try {
      parseArgs(argv)
    } catch (caught) {
      expect(caught).toBeInstanceOf(ArgError)
      return caught.message
    }
    throw new Error(`nessun errore per ${argv.join(' ')}`)
  }
  expect(error([])).toContain('manca il comando')
  expect(error(['merge'])).toContain('comando sconosciuto')
  expect(error(['status', '--sha', SHA, '--blocking', '0'])).toContain('manca --branch')
  expect(error(['status', '--branch', 'feat', '--blocking', '0'])).toContain('manca --sha')
  expect(error(['status', '--branch', 'feat', '--sha', 'abc1234', '--blocking', '0'])).toContain('SHA completo')
  expect(error(['status', '--branch', 'feat', '--sha', SHA])).toContain('manca --blocking')
  expect(error(['status', '--branch', 'feat', '--sha', SHA, '--blocking', '-1'])).toContain('intero')
  expect(error(['status', '--branch', '--sha', SHA, '--blocking', '0'])).toContain('--branch senza valore')
  expect(error(['status', '--branch', 'feat', '--sha', SHA, '--blocking', '0', '--dry-run=1'])).toContain('non vuole un valore')
  expect(error(['status', '--branch', 'feat', '--branch', 'x'])).toContain('due volte')
  expect(error(['status', '--branch', 'feat', '--registry', 'r.md'])).toContain('non riconosciuto')
  expect(error(['automerge', '--branch', 'feat', '--registry', 'r.md'])).toContain('insieme')
  expect(error(['automerge', '--branch', 'feat', '--issue', 'ICH-1'])).toContain('insieme')
  expect(error(['automerge', '--branch', 'feat', '--registry', 'r.md', '--issue', 'ICH'])).toContain('ICH-72')
  expect(error(['hold', '--branch', 'feat', '--wait', '540'])).toContain('non riconosciuto')
  expect(error(['automerge', '--branch', 'feat', '--repo', 'demo'])).toContain('<owner>/<repo>')
  expect(error(['automerge', '--branch', 'feat', '--wait', '0'])).toContain('--wait vuole i secondi')
  expect(error(['automerge', '--branch', 'feat', '--wait', '9m'])).toContain('--wait vuole i secondi')
  expect(error(['status', '--branch', 'feat', '--wait', '540'])).toContain('non riconosciuto')
})

test('statusFor: verde solo senza bloccanti e con la review completa', () => {
  expect(statusFor({ blocking: 0, incomplete: false })).toEqual({ state: 'success', description: 'nessun finding bloccante' })
  expect(statusFor({ blocking: 1, incomplete: false }))
    .toEqual({ state: 'failure', description: '1 finding bloccante aperto (BLOCKER/HIGH)' })
  expect(statusFor({ blocking: 3, incomplete: false }).description).toBe('3 finding bloccanti aperti (BLOCKER/HIGH)')
  expect(statusFor({ blocking: 0, incomplete: true })).toEqual({ state: 'failure', description: 'review non completata' })
  expect(statusFor({ blocking: 2, incomplete: true }))
    .toEqual({ state: 'failure', description: '2 finding bloccanti aperti (BLOCKER/HIGH)' })
})

test('registryBlockers: solo la sezione della issue', () => {
  expect(registryBlockers(REGISTRY, 'ICH-1')).toEqual([])
  expect(registryBlockers(REGISTRY, 'ICH-2')).toEqual([
    '- [questione] step 2c: app non provata (lib/demo.rb:12)',
    '- [interruzione] step 4: push rifiutato — riprendi con /trinity:workflow:4_review-fix-loop ICH-2',
  ])
  expect(registryBlockers(REGISTRY, 'ICH-3')).toBeNull()
  expect(registryBlockers(REGISTRY.replaceAll('\n', '\r\n'), 'ICH-2')).toHaveLength(2)
})

test('status: pubblica sulla HEAD della PR aperta', () => {
  const gh = fakeGh([['pr view feat', ok(pr())], [`api -X POST repos/${REPO}/statuses/${SHA}`, ok({ state: 'success' })]])
  expect(publishStatus(status('--blocking', '0'), gh)).toEqual({
    command: 'status', state: 'success', description: 'nessun finding bloccante', sha: SHA, published: true, pr: 7,
  })
  expect(gh.calls.at(-1)).toBe(
    `api -X POST repos/${REPO}/statuses/${SHA} -f state=success -f context=trinity/review -f description=nessun finding bloccante`,
  )
})

test('status: failure con i bloccanti aperti o la review incompleta', () => {
  const post = () => [`api -X POST repos/${REPO}/statuses/${SHA}`, ok({ state: 'failure' })]
  let gh = fakeGh([['pr view feat', ok(pr())], post()])
  expect(publishStatus(status('--blocking', '2'), gh)).toMatchObject({ state: 'failure', published: true })
  expect(gh.calls.at(-1)).toContain('-f state=failure -f context=trinity/review -f description=2 finding bloccanti aperti')
  gh = fakeGh([['pr view feat', ok(pr())], post()])
  expect(publishStatus(status('--blocking', '0', '--incomplete'), gh))
    .toMatchObject({ state: 'failure', description: 'review non completata', published: true })
})

test('status: non pubblica fuori dalla HEAD della PR aperta', () => {
  const refuse = (reply, ...argv) => {
    const gh = fakeGh([['pr view feat', reply]])
    const result = publishStatus(status('--blocking', '0', ...argv), gh)
    expect(gh.calls).toHaveLength(1)
    expect(result.published).toBe(false)
    return result.reason
  }
  expect(refuse(ok(pr({ headRefOid: OTHER })))).toBe(
    'aaaaaaa non è la HEAD della PR #7 (bbbbbbb): lo status non sbloccherebbe il merge',
  )
  expect(refuse(NO_PR)).toBe('nessuna PR per il branch feat')
  expect(refuse(ok(pr({ state: 'MERGED' })))).toBe('la PR #7 non è aperta (MERGED)')
  const gh = fakeGh([['pr view feat', ok(pr())]])
  expect(publishStatus(status('--blocking', '0', '--dry-run'), gh)).toMatchObject({ published: false, dryRun: true, pr: 7 })
  expect(gh.calls).toHaveLength(1)
})

test('status: senza --repo usa il repository della directory, e gh che fallisce è un RunError', () => {
  const gh = fakeGh([
    ['repo view', ok({ nameWithOwner: REPO })],
    ['pr view feat', ok(pr())],
    ['api -X POST', { code: 1, stdout: '', stderr: 'hint: suggerimento\n  dettaglio\nHTTP 403: Resource not accessible\n' }],
  ])
  const opts = parseArgs(['status', '--branch', 'feat', '--sha', SHA, '--blocking', '0'])
  expect(() => publishStatus(opts, gh)).toThrow(RunError)
  // Le righe di suggerimento di gh non finiscono nel messaggio.
  expect(() => publishStatus(opts, gh)).toThrow(/statuses\/a{40} .*: HTTP 403: Resource not accessible$/)
  expect(gh.calls.slice(0, 3)).toEqual([
    'repo view --json nameWithOwner',
    `pr view feat -R ${REPO} --json number,state,isDraft,baseRefName,headRefOid,autoMergeRequest`,
    `api -X POST repos/${REPO}/statuses/${SHA} -f state=success -f context=trinity/review -f description=nessun finding bloccante`,
  ])
  expect(() => publishStatus(opts, fakeGh([['repo view', ok({ nameWithOwner: REPO })], ['pr view feat', fail('HTTP 502')]])))
    .toThrow('HTTP 502')
})

test('automerge: attiva con --auto --merge sulla HEAD controllata quando tutto è in regola', () => {
  const gh = gate({ polls: [{ state: 'OPEN' }] })
  const result = enableAutoMerge(automerge('--registry', 'r.md', '--issue', 'ICH-1'), gh, () => REGISTRY)
  expect(result).toEqual({ command: 'automerge', enabled: true, merged: false, pr: 7 })
  expect(gh.calls).toContain(`pr merge 7 -R ${REPO} --auto --merge --match-head-commit ${SHA}`)
  expect(gh.calls.at(-1)).toBe(`pr view 7 -R ${REPO} --json state`)
})

test('automerge: con i check già verdi gh fa il merge subito', () => {
  const gh = gate({ polls: [{ state: 'MERGED' }] })
  expect(enableAutoMerge(automerge(), gh)).toEqual({ command: 'automerge', enabled: true, merged: true, pr: 7 })
})

test('automerge: non attiva se il repository o le regole non lo prevedono', () => {
  const reason = (options, ...argv) => {
    const gh = gate(options)
    const result = enableAutoMerge(automerge(...argv), gh, () => REGISTRY)
    expect(result.enabled).toBe(false)
    expect(gh.calls.some(call => call.startsWith('pr merge'))).toBe(false)
    return result.reason
  }
  expect(reason({ settings: { allow_auto_merge: false } })).toBe("il repository non consente l'auto-merge")
  expect(reason({ settings: { allow_merge_commit: false } })).toBe('il repository non consente il merge commit')
  expect(reason({ rules: [{ type: 'required_status_checks', parameters: { required_status_checks: [{ context: 'ci-ok' }] } }] }))
    .toBe('le regole di master non richiedono lo status trinity/review')
  expect(reason({ rules: [] })).toBe('le regole di master non richiedono lo status trinity/review')
  expect(reason({ prs: [NO_PR] })).toBe('nessuna PR per il branch feat')
  expect(reason({ prs: [pr({ state: 'CLOSED' })] })).toBe('la PR #7 non è aperta (CLOSED)')
  expect(reason({ prs: [pr({ isDraft: true })] })).toBe('la PR #7 è in draft')
  expect(reason({ prs: [pr({ baseRefName: 'develop' })] })).toBe('la PR #7 punta a develop, non a master')
  expect(reason({ review: 'failure' })).toBe('lo status trinity/review sulla HEAD aaaaaaa è failure')
  expect(reason({ review: null })).toBe('lo status trinity/review sulla HEAD aaaaaaa è assente')
  expect(reason({}, '--registry', 'r.md', '--issue', 'ICH-2')).toBe('il registro di ICH-2 ha 2 righe [questione] o [interruzione]')
  expect(reason({}, '--registry', 'r.md', '--issue', 'ICH-9')).toBe('il registro non ha la sezione ## ICH-9')
})

test('automerge: già attivo, dry-run e merge che fallisce', () => {
  let gh = gate({ prs: [pr(AUTO)], polls: [{ state: 'OPEN' }] })
  expect(enableAutoMerge(automerge(), gh))
    .toEqual({ command: 'automerge', enabled: true, alreadyEnabled: true, merged: false, pr: 7 })
  expect(gh.calls.some(call => call.startsWith('pr merge'))).toBe(false)
  gh = gate()
  expect(enableAutoMerge(automerge('--dry-run'), gh)).toEqual({ command: 'automerge', enabled: false, dryRun: true, pr: 7 })
  expect(gh.calls.some(call => call.startsWith('pr merge'))).toBe(false)
  // Con l'auto-merge già attivo e in regola, --dry-run lo riporta attivo, senza aspettare.
  gh = gate({ prs: [pr(AUTO)] })
  expect(enableAutoMerge(automerge('--dry-run', '--wait', '540'), gh, undefined, fakeClock()))
    .toEqual({ command: 'automerge', enabled: true, alreadyEnabled: true, dryRun: true, pr: 7 })
  expect(gh.calls.some(call => call.startsWith('pr merge') || call.startsWith('pr view 7'))).toBe(false)
  // Il messaggio d'errore nomina l'operazione, non l'invocazione di merge da rilanciare.
  gh = gate({ merge: fail('GraphQL: Auto merge is not allowed for this repository (enablePullRequestAutoMerge)\n') })
  expect(() => enableAutoMerge(automerge(), gh)).toThrow(
    new RunError("attivazione dell'auto-merge della PR #7: GraphQL: Auto merge is not allowed for this repository (enablePullRequestAutoMerge)"),
  )
  expect(() => enableAutoMerge(automerge('--registry', '/nessun/registro.md', '--issue', 'ICH-1'), gate()))
    .toThrow('registro non leggibile: /nessun/registro.md (ENOENT)')
})

test('automerge: un auto-merge già attivo che non rispetta le regole viene disattivato', () => {
  const disabled = (options, ...argv) => {
    const gh = gate({ prs: [pr(AUTO)], ...options })
    const result = enableAutoMerge(automerge(...argv), gh, () => REGISTRY)
    expect(gh.calls).toContain(`pr merge 7 -R ${REPO} --disable-auto`)
    expect(gh.calls.some(call => call.includes('--auto --merge'))).toBe(false)
    expect(result.enabled).toBe(false)
    return result.reason
  }
  expect(disabled({}, '--registry', 'r.md', '--issue', 'ICH-2'))
    .toBe('il registro di ICH-2 ha 2 righe [questione] o [interruzione]: auto-merge già attivo disattivato')
  expect(disabled({ review: 'failure' })).toBe('lo status trinity/review sulla HEAD aaaaaaa è failure: auto-merge già attivo disattivato')
  expect(disabled({ prs: [pr({ autoMergeRequest: { mergeMethod: 'SQUASH' } })] }))
    .toBe("l'auto-merge della PR #7 usa SQUASH, non MERGE: auto-merge già attivo disattivato")
  // Con --dry-run lo segnala senza disattivarlo.
  const gh = gate({ prs: [pr(AUTO)], review: 'failure' })
  expect(enableAutoMerge(automerge('--dry-run'), gh))
    .toEqual({ command: 'automerge', enabled: false, reason: 'lo status trinity/review sulla HEAD aaaaaaa è failure' })
  expect(gh.calls.some(call => call.startsWith('pr merge'))).toBe(false)
})

test('hold: disattiva solo un auto-merge attivo su una PR aperta', () => {
  let gh = gate({ prs: [pr(AUTO)] })
  expect(holdAutoMerge(automerge(), gh)).toEqual({ command: 'hold', disabled: true, pr: 7 })
  expect(gh.calls.at(-1)).toBe(`pr merge 7 -R ${REPO} --disable-auto`)
  for (const prs of [[pr()], [pr({ ...AUTO, state: 'MERGED' })]]) {
    gh = gate({ prs })
    expect(holdAutoMerge(automerge(), gh)).toEqual({ command: 'hold', disabled: false, pr: 7 })
    expect(gh.calls.some(call => call.startsWith('pr merge'))).toBe(false)
  }
  expect(holdAutoMerge(automerge(), gate({ prs: [NO_PR] })))
    .toEqual({ command: 'hold', disabled: false, reason: 'nessuna PR per il branch feat' })
  gh = gate({ prs: [pr(AUTO)] })
  expect(holdAutoMerge(automerge('--dry-run'), gh)).toEqual({ command: 'hold', disabled: false, dryRun: true, pr: 7 })
  expect(gh.calls.some(call => call.startsWith('pr merge'))).toBe(false)
  expect(() => holdAutoMerge(automerge(), gate({ prs: [pr(AUTO)], disable: fail('HTTP 403\n') })))
    .toThrow(new RunError("disattivazione dell'auto-merge della PR #7: HTTP 403"))
})

test('failedCheck: solo i check richiesti con un esito definitivo non verde', () => {
  const required = ['ci-ok', 'trinity/review']
  const run = (name, conclusion) => ({ __typename: 'CheckRun', name, status: conclusion ? 'COMPLETED' : 'IN_PROGRESS', conclusion })
  expect(failedCheck(poll().statusCheckRollup, required)).toBeNull()
  expect(failedCheck([run('ci-ok', 'SUCCESS'), run('lint', 'FAILURE')], required)).toBeNull()
  expect(failedCheck([run('ci-ok', 'CANCELLED')], required)).toBe('il check richiesto ci-ok è fallito (CANCELLED)')
  expect(failedCheck([{ __typename: 'StatusContext', context: 'trinity/review', state: 'FAILURE' }], required))
    .toBe('il check richiesto trinity/review è fallito (FAILURE)')
  expect(failedCheck([{ __typename: 'StatusContext', context: 'ci-ok', state: 'PENDING' }], required)).toBeNull()
  expect(failedCheck(null, required)).toBeNull()
})

test('automerge --wait: aspetta il merge che GitHub fa con i check richiesti verdi', () => {
  const clock = fakeClock()
  const gh = gate({ polls: [poll(), poll(), poll({ state: 'MERGED' })] })
  expect(enableAutoMerge(automerge('--wait', '540'), gh, undefined, clock))
    .toEqual({ command: 'automerge', enabled: true, merged: true, pr: 7 })
  expect(clock.sleeps).toEqual([20_000, 20_000])
  expect(gh.calls.at(-1)).toBe(`pr view 7 -R ${REPO} --json number,state,mergeStateStatus,autoMergeRequest,statusCheckRollup`)
})

test('automerge --wait: si ferma appena la PR non può più arrivare al merge da sola', () => {
  const stop = (...polls) => {
    const clock = fakeClock()
    const result = enableAutoMerge(automerge('--wait', '540'), gate({ polls }), undefined, clock)
    expect(result).toMatchObject({ merged: false, blocked: true })
    return [result.reason, result.enabled, clock.sleeps.length]
  }
  const failedCi = { __typename: 'CheckRun', name: 'ci-ok', status: 'COMPLETED', conclusion: 'FAILURE' }
  expect(stop(poll(), poll({ statusCheckRollup: [failedCi] }))).toEqual(['il check richiesto ci-ok è fallito (FAILURE)', true, 1])
  expect(stop(poll({ mergeStateStatus: 'DIRTY', statusCheckRollup: null })))
    .toEqual(['la PR #7 ha conflitti con il branch di destinazione', true, 0])
  // Chiusa o senza auto-merge, la PR non è più in coda: enabled torna false.
  expect(stop(poll({ state: 'CLOSED' }))).toEqual(['la PR #7 è stata chiusa', false, 0])
  expect(stop(poll({ autoMergeRequest: null }))).toEqual(["l'auto-merge della PR #7 è stato disattivato", false, 0])
})

test('automerge --wait: allo scadere esce con pending, senza superare il tempo dato', () => {
  const clock = fakeClock()
  const lint = { __typename: 'CheckRun', name: 'lint', status: 'COMPLETED', conclusion: 'FAILURE' }
  const polls = Array.from({ length: 4 }, () => poll({ statusCheckRollup: [lint] }))
  expect(enableAutoMerge(automerge('--wait', '50'), gate({ polls }), undefined, clock)).toEqual({
    command: 'automerge', enabled: true, merged: false, pending: true, pr: 7,
    reason: 'attesa scaduta: GitHub non ha ancora fatto il merge della PR #7',
  })
  expect(clock.sleeps).toEqual([20_000, 20_000, 10_000])
})

test('automerge --wait: aspetta anche con l\'auto-merge già attivo, non aspetta dopo un merge immediato', () => {
  let clock = fakeClock()
  expect(enableAutoMerge(automerge('--wait', '540'), gate({ prs: [pr(AUTO)], polls: [poll({ state: 'MERGED' })] }), undefined, clock))
    .toEqual({ command: 'automerge', enabled: true, alreadyEnabled: true, merged: true, pr: 7 })
  clock = fakeClock()
  const gh = gate({ polls: [poll({ state: 'MERGED' })] })
  expect(enableAutoMerge(automerge('--wait', '540'), gh, undefined, clock))
    .toEqual({ command: 'automerge', enabled: true, merged: true, pr: 7 })
  expect(clock.sleeps).toEqual([])
  expect(gh.calls.filter(call => call.startsWith('pr view'))).toHaveLength(2)
})

test('automerge: una PR già mergiata dà merged prima di ogni altro controllo', () => {
  const gh = gate({ prs: [pr({ state: 'MERGED' })] })
  expect(enableAutoMerge(automerge('--wait', '540'), gh, undefined, fakeClock()))
    .toEqual({ command: 'automerge', enabled: false, merged: true, alreadyMerged: true, pr: 7 })
  expect(gh.calls).toEqual([`pr view feat -R ${REPO} --json number,state,isDraft,baseRefName,headRefOid,autoMergeRequest`])
})

test('automerge --wait: un errore di gh dopo l\'attivazione si riprova al giro seguente, alla scadenza esce', () => {
  const blip = fail('HTTP 502: Bad Gateway\n')
  let clock = fakeClock()
  expect(enableAutoMerge(automerge('--wait', '540'), gate({ polls: [blip, poll({ state: 'MERGED' })] }), undefined, clock))
    .toMatchObject({ enabled: true, merged: true })
  expect(clock.sleeps).toEqual([20_000])
  clock = fakeClock()
  expect(() => enableAutoMerge(automerge('--wait', '20'), gate({ polls: [blip, blip] }), undefined, clock))
    .toThrow('HTTP 502: Bad Gateway')
})

test('gh con output non JSON è un RunError', () => {
  const gh = fakeGh([['pr view feat', { code: 0, stdout: '<html>', stderr: '' }]])
  expect(() => enableAutoMerge(automerge(), gh)).toThrow(new RunError(
    `gh pr view feat -R ${REPO} --json number,state,isDraft,baseRefName,headRefOid,autoMergeRequest: output non JSON`,
  ))
})

test('CLI: senza gh esce con 2 e il JSON error', () => {
  const proc = Bun.spawnSync([process.execPath, SCRIPT, 'hold', '--branch', 'feat', '--repo', REPO], {
    stdout: 'pipe', stderr: 'pipe', env: { PATH: import.meta.dir },
  })
  expect(proc.exitCode).toBe(2)
  const output = JSON.parse(proc.stdout.toString())
  expect(output.command).toBe('hold')
  expect(output.error).toContain('Executable not found')
})

test('CLI: argomenti sbagliati escono con 1 e l\'uso su stderr', () => {
  const proc = Bun.spawnSync(['bun', SCRIPT, 'status', '--branch', 'feat'], { stdout: 'pipe', stderr: 'pipe' })
  expect(proc.exitCode).toBe(1)
  expect(proc.stdout.toString()).toBe('')
  expect(proc.stderr.toString()).toContain('review-gate: manca --sha')
  expect(proc.stderr.toString()).toContain('uso: bun review-gate.mjs status')
})
