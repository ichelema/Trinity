import { expect, test } from 'bun:test'
import { readFileSync } from 'node:fs'
import { loopDefaults, parseLoopArgs, resolveLoop } from './review-loop-models.mjs'

// Gli alias del proxy LiteLLM al 2026-12-15, già senza gli alias Claude dei launcher.
const ALIASES = [
  'claude-deepseek-flash-high', 'claude-deepseek-flash-low', 'claude-deepseek-flash-max', 'claude-gemini-4-neon',
  'claude-gpt-5-6-sol-high', 'claude-gpt-5-6-sol-max', 'claude-gpt-5-6-sol-xhigh',
  'claude-gpt-6-2-sol-high', 'claude-gpt-6-2-sol-max', 'claude-gpt-6-2-sol-xhigh',
  'claude-gpt-6-3-astra-high', 'claude-gpt-6-3-astra-low', 'claude-gpt-6-3-astra-max',
  'claude-gpt-6-3-astra-medium', 'claude-gpt-6-3-astra-ultra', 'claude-gpt-6-3-astra-xhigh',
  'claude-gpt-6-luna-high', 'claude-gpt-6-luna-low', 'claude-gpt-6-luna-max',
  'claude-gpt-6-luna-medium', 'claude-gpt-6-luna-xhigh',
  'claude-kimi-k3-1-pro-high', 'claude-kimi-k3-1-pro-low', 'claude-kimi-k3-1-pro-max',
]
const DEFAULTS = {
  rounds: 3,
  opus: ['fable-xhigh', 'claude-deepseek-flash-high'],
  gpt: ['claude-gpt-6-2-sol-high', 'sonnet-high'],
  lastcheck: 'claude-gpt-6-2-sol-high',
}
const run = (...argv) => resolveLoop(parseLoopArgs(argv, DEFAULTS), ALIASES)
const SCRIPT = `${import.meta.dir}/review-loop-models.mjs`

const FABLE_XHIGH = { type: 'trinity:reviewer', model: 'fable', effort: 'xhigh', label: 'fable-xhigh' }
const DEEPSEEK = { type: 'litellm-bridge:reviewer', model: 'claude-deepseek-flash-high', label: 'deepseek-flash-high' }
const SOL_HIGH = { type: 'litellm-bridge:reviewer', model: 'claude-gpt-6-2-sol-high', label: 'gpt-6-2-sol-high' }
const SONNET_HIGH = { type: 'trinity:reviewer', model: 'sonnet', effort: 'high', label: 'sonnet-high' }

test('senza argomenti: i modelli di sempre', () => {
  expect(run('ICH-97')).toEqual({
    issues: ['ICH-97'],
    rounds: 3,
    opus: { reviewer: FABLE_XHIGH, verify: DEEPSEEK },
    gpt: { reviewer: SOL_HIGH, verify: SONNET_HIGH },
    lastcheck: SOL_HIGH,
  })
})

test('i default di GPT vengono dal litellm-model di agents/reviewer.md', () => {
  const file = `${import.meta.dir}/../../agents/reviewer.md`
  const gpt = /^litellm-model:\s*(\S+)/m.exec(readFileSync(file, 'utf8'))[1]
  const defaults = loopDefaults()
  expect(defaults.gpt[0]).toBe(gpt)
  expect(defaults.lastcheck).toBe(gpt)
  expect(defaults.opus).toEqual(DEFAULTS.opus)
})

test("l'esempio completo", () => {
  const out = run('ICH-97', 'ICH-98', 'round=3', 'model=fable-max,deepseek', 'model2=gpt-sol-high,sonnet-max', 'lastcheck=gpt-astra-max')
  expect(out.issues).toEqual(['ICH-97', 'ICH-98'])
  expect(out.rounds).toBe(3)
  expect(out.opus).toEqual({ reviewer: { type: 'trinity:reviewer', model: 'fable', effort: 'max', label: 'fable-max' }, verify: DEEPSEEK })
  expect(out.gpt).toEqual({ reviewer: SOL_HIGH, verify: { type: 'trinity:reviewer', model: 'sonnet', effort: 'max', label: 'sonnet-max' } })
  expect(out.lastcheck).toEqual({ type: 'litellm-bridge:reviewer', model: 'claude-gpt-6-3-astra-max', label: 'gpt-6-3-astra-max' })
  expect(out.warnings).toBeUndefined()
})

test('senza verify resta quello predefinito della review', () => {
  const out = run('ICH-1', 'model=opus-max', 'model2=astra-xhigh')
  expect(out.opus.verify).toEqual(DEEPSEEK)
  expect(out.gpt.reviewer.model).toBe('claude-gpt-6-3-astra-xhigh')
  expect(out.gpt.verify).toEqual(SONNET_HIGH)
  expect(out.lastcheck).toEqual(SOL_HIGH)
})

test("l'effort su un modello senza livelli si ignora, con un avviso", () => {
  const out = run('ICH-1', 'model=fable-high,gemini-low')
  expect(out.opus.verify.model).toBe('claude-gemini-4-neon')
  expect(out.warnings).toEqual(['gemini-4-neon non ha livelli di effort: "-low" ignorato'])
  expect(run('ICH-1', 'model=fable-high,deepseek-low').opus.verify.model).toBe('claude-deepseek-flash-low')
})

test('round da 1 a 5', () => {
  expect(run('ICH-1', 'round=1').rounds).toBe(1)
  expect(run('ICH-1', 'ROUND=5').rounds).toBe(5)
  for (const bad of ['0', '6', '2.5', 'tre', '-1']) {
    expect(() => run('ICH-1', `round=${bad}`)).toThrow('serve un numero da 1 a 5')
  }
})

test('modelli uguali dove servono due pareri', () => {
  expect(() => run('ICH-1', 'model=fable-max', 'model2=fable-high,gpt-sol-high'))
    .toThrow('model= e model2= hanno lo stesso reviewer (fable-max, fable-high)')
  expect(() => run('ICH-1', 'model=fable-max,fable-low')).toThrow('review opus (model=): reviewer (fable-max) e verify (fable-low)')
  expect(() => run('ICH-1', 'model2=gpt-sol-max,gpt-sol-high')).toThrow('review gpt (model2=): reviewer (gpt-6-2-sol-max)')
  // Il lastcheck può coincidere con un reviewer: oggi è lo stesso GPT della review gpt.
  expect(run('ICH-1', 'lastcheck=fable-max').lastcheck.label).toBe('fable-max')
})

test('argomenti non validi', () => {
  const parse = (...argv) => () => parseLoopArgs(argv, DEFAULTS)
  expect(parse()).toThrow("manca l'ID della issue")
  expect(parse('round=2')).toThrow("manca l'ID della issue")
  expect(parse('ICH-1', 'hard')).toThrow('argomento non riconosciuto: "hard"')
  expect(parse('ICH-1', 'verify=sonnet')).toThrow('argomento non riconosciuto: "verify=sonnet"')
  expect(parse('ICH-1', 'model=')).toThrow('model= senza valore')
  expect(parse('ICH-1', 'lastcheck=opus', 'lastcheck=sonnet')).toThrow('lastcheck= indicato due volte')
  expect(parse('ICH-1', 'model=fable,deepseek,sonnet')).toThrow('serve <reviewer> oppure <reviewer>,<verify>')
  expect(parse('ICH-1', 'model2=,sonnet')).toThrow('serve <reviewer> oppure <reviewer>,<verify>')
  expect(() => run('ICH-1', 'model2=gtp-sol-high')).toThrow('nessun modello LiteLLM corrisponde a "gtp-sol-high"')
})

test('proxy irraggiungibile: i default passano con un avviso, i nomi brevi no', () => {
  const out = resolveLoop(parseLoopArgs(['ICH-1'], DEFAULTS), null)
  expect(out.gpt.reviewer).toEqual(SOL_HIGH)
  expect(out.warnings).toEqual([
    'proxy LiteLLM non raggiungibile: alias claude-deepseek-flash-high non verificato',
    'proxy LiteLLM non raggiungibile: alias claude-gpt-6-2-sol-high non verificato',
  ])
  expect(() => resolveLoop(parseLoopArgs(['ICH-1', 'lastcheck=gpt-astra-max'], DEFAULTS), null)).toThrow('proxy LiteLLM non raggiungibile')
})

test('da riga di comando: JSON su stdout, errore su stderr con exit 1', () => {
  const ok = Bun.spawnSync([process.execPath, SCRIPT, 'ICH-9', 'round=2', 'model=opus-max,sonnet', 'model2=haiku,fable-low', 'lastcheck=sonnet-max'])
  expect(ok.exitCode).toBe(0)
  const out = JSON.parse(ok.stdout.toString())
  expect(out.rounds).toBe(2)
  expect(out.gpt.verify.label).toBe('fable-low')

  const bad = Bun.spawnSync([process.execPath, SCRIPT, 'ICH-9', 'round=9'])
  expect(bad.exitCode).toBe(1)
  expect(bad.stdout.toString()).toBe('')
  expect(bad.stderr.toString()).toContain('review-loop-models: round=9: serve un numero da 1 a 5')
  expect(bad.stderr.toString()).toContain('uso: /trinity:workflow:4_review-fix-loop')
})
