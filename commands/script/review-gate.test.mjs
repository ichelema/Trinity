import { expect, test } from 'bun:test'
import { ArgError, RunError, enableAutoMerge, parseArgs, publishStatus, registryBlockers, statusFor } from './review-gate.mjs'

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

const status = (...argv) => parseArgs(['status', '--branch', 'feat', '--sha', SHA, '--repo', REPO, ...argv])
const automerge = (...argv) => parseArgs(['automerge', '--branch', 'feat', '--repo', REPO, ...argv])

// Le chiamate più specifiche prima: "api repos/ichelema/demo" è prefisso anche di rules e commits.
const gate = ({ settings = {}, rules, review = 'success', prs = [pr()], merge = { code: 0, stdout: '', stderr: '' } } = {}) => fakeGh([
  [`api repos/${REPO}/rules/branches/master`, ok(rules ?? [
    { type: 'pull_request', parameters: {} },
    { type: 'required_status_checks', parameters: { required_status_checks: [{ context: 'ci-ok' }, { context: 'trinity/review' }] } },
  ])],
  [`api repos/${REPO}/commits/`, ok({ state: 'pending', statuses: review ? [{ context: 'trinity/review', state: review }] : [] })],
  [`api repos/${REPO}`, ok({ allow_auto_merge: true, allow_merge_commit: true, default_branch: 'master', ...settings })],
  ['pr view feat', prs.map(value => (value && 'number' in value ? ok(value) : value))],
  ['pr merge feat', merge],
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

test('parseArgs: status e automerge', () => {
  expect(status('--blocking', '0')).toEqual({
    command: 'status', branch: 'feat', repo: REPO, dryRun: false, sha: SHA, blocking: 0, incomplete: false,
  })
  expect(parseArgs(['status', '--branch=feat', `--sha=${SHA.toUpperCase()}`, '--blocking=2', '--incomplete', '--dry-run']))
    .toEqual({ command: 'status', branch: 'feat', repo: null, dryRun: true, sha: SHA, blocking: 2, incomplete: true })
  expect(parseArgs(['automerge', '--branch', 'improvments/ICH-1', '--registry', '/tmp/r.md', '--issue', 'ICH-1'])).toEqual({
    command: 'automerge', branch: 'improvments/ICH-1', repo: null, dryRun: false, registry: '/tmp/r.md', issue: 'ICH-1',
  })
  expect(automerge()).toEqual({ command: 'automerge', branch: 'feat', repo: REPO, dryRun: false, registry: null, issue: null })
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
  expect(error(['automerge', '--branch', 'feat', '--repo', 'demo'])).toContain('<owner>/<repo>')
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

test('automerge: attiva con --auto --merge quando tutto è in regola', () => {
  const gh = gate({ prs: [pr(), pr({ autoMergeRequest: { mergeMethod: 'MERGE' } })] })
  const result = enableAutoMerge(automerge('--registry', 'r.md', '--issue', 'ICH-1'), gh, () => REGISTRY)
  expect(result).toEqual({ command: 'automerge', enabled: true, merged: false, pr: 7 })
  expect(gh.calls).toContain(`pr merge feat -R ${REPO} --auto --merge`)
})

test('automerge: con i check già verdi gh fa il merge subito', () => {
  const gh = gate({ prs: [pr(), pr({ state: 'MERGED' })] })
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
  let gh = gate({ prs: [pr({ autoMergeRequest: { mergeMethod: 'MERGE' } })] })
  expect(enableAutoMerge(automerge(), gh)).toEqual({ command: 'automerge', enabled: true, alreadyEnabled: true, pr: 7 })
  expect(gh.calls.some(call => call.startsWith('pr merge'))).toBe(false)
  gh = gate()
  expect(enableAutoMerge(automerge('--dry-run'), gh)).toEqual({ command: 'automerge', enabled: false, dryRun: true, pr: 7 })
  expect(gh.calls.some(call => call.startsWith('pr merge'))).toBe(false)
  gh = gate({ merge: fail('GraphQL: Auto merge is not allowed for this repository (enablePullRequestAutoMerge)\n') })
  expect(() => enableAutoMerge(automerge(), gh)).toThrow('Auto merge is not allowed')
  expect(() => enableAutoMerge(automerge('--registry', '/nessun/registro.md', '--issue', 'ICH-1'), gate()))
    .toThrow('registro non leggibile: /nessun/registro.md (ENOENT)')
})

test('CLI: argomenti sbagliati escono con 1 e l\'uso su stderr', () => {
  const proc = Bun.spawnSync(['bun', SCRIPT, 'status', '--branch', 'feat'], { stdout: 'pipe', stderr: 'pipe' })
  expect(proc.exitCode).toBe(1)
  expect(proc.stdout.toString()).toBe('')
  expect(proc.stderr.toString()).toContain('review-gate: manca --sha')
  expect(proc.stderr.toString()).toContain('uso: bun review-gate.mjs status')
})
