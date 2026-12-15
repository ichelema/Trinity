import { expect, test } from 'bun:test'
import { parseArgs, resolve } from './review-models.mjs'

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
const run = (...argv) => resolve(parseArgs(argv), ALIASES)
const SCRIPT = `${import.meta.dir}/review-models.mjs`

test('reviewer Claude, verify LiteLLM', () => {
  expect(run('ICH-72', 'model=fable-xhigh', 'verify=gpt-sol-high')).toEqual({
    issues: ['ICH-72'],
    mode: 'fable-xhigh/gpt-6-2-sol-high',
    reviewer: { type: 'trinity:reviewer', model: 'fable', effort: 'xhigh', label: 'fable-xhigh' },
    verify: { type: 'litellm-bridge:reviewer', model: 'claude-gpt-6-2-sol-high', label: 'gpt-6-2-sol-high' },
  })
})

test('nomi brevi LiteLLM: vince la versione più recente', () => {
  const out = run('ICH-1', 'ICH-2', 'model=gpt-sol-max', 'verify=deepseek')
  expect(out.issues).toEqual(['ICH-1', 'ICH-2'])
  expect(out.reviewer).toEqual({ type: 'litellm-bridge:reviewer', model: 'claude-gpt-6-2-sol-max', label: 'gpt-6-2-sol-max' })
  expect(out.verify).toEqual({ type: 'litellm-bridge:reviewer', model: 'claude-deepseek-flash-high', label: 'deepseek-flash-high' })
  expect(out.mode).toBe('gpt-6-2-sol-max/deepseek-flash-high')
  expect(out.warnings).toBeUndefined()
  const verify = spec => run('ICH-1', 'model=fable-high', `verify=${spec}`).verify.model
  expect(verify('gpt-5-sol')).toBe('claude-gpt-5-6-sol-high')
  expect(verify('deep-seek')).toBe('claude-deepseek-flash-high')
  expect(verify('astra-ultra')).toBe('claude-gpt-6-3-astra-ultra')
  expect(verify('claude-gpt-6-luna-low')).toBe('claude-gpt-6-luna-low')
})

test('un modello senza livelli ignora l\'effort indicato', () => {
  const out = run('ICH-1', 'model=fable-high', 'verify=gemini-low')
  expect(out.verify).toEqual({ type: 'litellm-bridge:reviewer', model: 'claude-gemini-4-neon', label: 'gemini-4-neon' })
  expect(out.mode).toBe('fable-high/gemini-4-neon')
  expect(out.warnings).toEqual(['gemini-4-neon non ha livelli di effort: "-low" ignorato'])
  expect(run('ICH-1', 'model=gemini-max', 'verify=sonnet').reviewer.model).toBe('claude-gemini-4-neon')
})

test('DeepSeek Flash ha i livelli low, high, max', () => {
  const verify = spec => run('ICH-1', 'model=fable-high', `verify=${spec}`).verify.model
  expect(verify('deep-seek-low')).toBe('claude-deepseek-flash-low')
  expect(verify('deepseek-max')).toBe('claude-deepseek-flash-max')
  expect(() => verify('claude-deepseek-flash-xhigh')).toThrow('deepseek-flash ha i livelli low, high, max')
})

test('i modelli Claude vanno al tool Agent e non chiedono il proxy', () => {
  const out = resolve(parseArgs(['ICH-1', 'model=opus-high', 'verify=sonnet-low']), null)
  expect(out.reviewer).toEqual({ type: 'trinity:reviewer', model: 'opus', effort: 'high', label: 'opus-high' })
  expect(out.verify).toEqual({ type: 'trinity:reviewer', model: 'sonnet', effort: 'low', label: 'sonnet-low' })
  expect(out.mode).toBe('opus-high/sonnet-low')
  expect(out.warnings).toBeUndefined()
  expect(run('ICH-1', 'model=fable', 'verify=claude-opus').verify)
    .toEqual({ type: 'trinity:reviewer', model: 'opus', effort: 'high', label: 'opus-high' })
})

test('senza effort vale high', () => {
  const out = run('ICH-1', 'model=luna', 'verify=haiku')
  expect(out.reviewer.model).toBe('claude-gpt-6-luna-high')
  expect(out.verify).toEqual({ type: 'trinity:reviewer', model: 'haiku', effort: 'high', label: 'haiku-high' })
})

test('combinazioni inesistenti o ambigue', () => {
  const verify = spec => () => run('ICH-1', 'model=fable-high', `verify=${spec}`)
  expect(verify('gpt-sol-medium')).toThrow('gpt-6-2-sol ha i livelli high, xhigh, max')
  expect(verify('kimi-medium')).toThrow('kimi-k3-1-pro ha i livelli low, high, max')
  expect(verify('gpt')).toThrow('ambiguo tra gpt-sol, gpt-astra, gpt-luna')
  expect(verify('mistral')).toThrow('nessun modello LiteLLM corrisponde a "mistral"')
  expect(verify('high')).toThrow('manca il nome del modello')
  expect(verify('opus-ultra')).toThrow("l'effort di opus è uno tra")
  expect(verify('opus-4-6')).toThrow('un modello Claude si scrive')
})

test('reviewer e verify devono essere modelli diversi', () => {
  expect(() => run('ICH-1', 'model=fable-high', 'verify=fable-low')).toThrow('sono lo stesso modello')
  expect(() => run('ICH-1', 'model=gpt-sol-max', 'verify=gpt-sol-high'))
    .toThrow('reviewer (gpt-6-2-sol-max) e verify (gpt-6-2-sol-high)')
  expect(run('ICH-1', 'model=gpt-sol-max', 'verify=gpt-5-6-sol-high').verify.model).toBe('claude-gpt-5-6-sol-high')
})

test('argomenti non validi', () => {
  expect(() => parseArgs([])).toThrow("manca l'ID della issue")
  expect(() => parseArgs(['model=fable-high', 'verify=sonnet'])).toThrow("manca l'ID della issue")
  expect(() => parseArgs(['ICH-1', 'verify=sonnet'])).toThrow('manca model=<modello>')
  expect(() => parseArgs(['ICH-1', 'model=fable-high'])).toThrow('manca verify=<modello>')
  expect(() => parseArgs(['ICH-1', 'hard', 'model=fable', 'verify=sonnet'])).toThrow('argomento non riconosciuto: "hard"')
  expect(() => parseArgs(['ICH-1', 'model=', 'verify=sonnet'])).toThrow('model= senza modello')
  expect(() => parseArgs(['ICH-1', 'model=opus', 'model=sonnet'])).toThrow('model= indicato due volte')
  expect(parseArgs(['ICH-1 ICH-2  MODEL=Opus verify=sonnet'])).toEqual({ issues: ['ICH-1', 'ICH-2'], model: 'opus', verify: 'sonnet' })
})

test('since= limita la review ai commit dei fix', () => {
  const out = run('ICH-1', 'model=fable-high', 'verify=deepseek', 'since=7371D9E')
  expect(out.since).toBe('7371d9e')
  expect(out.mode).toBe('fable-high/deepseek-flash-high+fix')
  const full = 'cd945436a1cac5d290b51fa720d4f605c709d87f'
  expect(run('ICH-1', 'model=fable-high', 'verify=sonnet', `since=${full}`).since).toBe(full)
  expect('since' in run('ICH-1', 'model=fable-high', 'verify=sonnet')).toBe(false)
  for (const bad of ['since=', 'since=HEAD~3', 'since=7371d9', `since=${full}0`]) {
    expect(() => parseArgs(['ICH-1', 'model=opus', 'verify=sonnet', bad])).toThrow('since= vuole lo SHA recensito')
  }
  expect(() => parseArgs(['ICH-1', 'model=opus', 'verify=sonnet', 'since=7371d9e', 'since=cd94543']))
    .toThrow('since= indicato due volte')
})

test('proxy irraggiungibile: alias completi con avviso, nomi brevi in errore', () => {
  const out = resolve(parseArgs(['ICH-1', 'model=fable-xhigh', 'verify=claude-gpt-6-2-sol-high']), null)
  expect(out.verify.model).toBe('claude-gpt-6-2-sol-high')
  expect(out.warnings).toEqual(['proxy LiteLLM non raggiungibile: alias claude-gpt-6-2-sol-high non verificato'])
  expect(() => resolve(parseArgs(['ICH-1', 'model=fable', 'verify=gpt-sol-max']), null)).toThrow('proxy LiteLLM non raggiungibile')
})

test('da riga di comando: JSON su stdout, errore su stderr con exit 1', () => {
  const ok = Bun.spawnSync([process.execPath, SCRIPT, 'ICH-9', 'model=fable-low', 'verify=sonnet'])
  expect(ok.exitCode).toBe(0)
  expect(JSON.parse(ok.stdout.toString()).mode).toBe('fable-low/sonnet-high')
  const fix = Bun.spawnSync([process.execPath, SCRIPT, 'ICH-9', 'model=fable-low', 'verify=sonnet', 'since=7371d9e'])
  expect(JSON.parse(fix.stdout.toString())).toMatchObject({ mode: 'fable-low/sonnet-high+fix', since: '7371d9e' })

  const bad = Bun.spawnSync([process.execPath, SCRIPT, 'ICH-9', 'model=fable-low'])
  expect(bad.exitCode).toBe(1)
  expect(bad.stdout.toString()).toBe('')
  expect(bad.stderr.toString()).toContain('review-models: manca verify=<modello>')
  expect(bad.stderr.toString()).toContain('uso: /trinity:workflow:3_independent-review')
})
