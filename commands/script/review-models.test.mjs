import { expect, test } from 'bun:test'
import { parseArgs, resolve } from './review-models.mjs'

// Gli alias del proxy LiteLLM al 2026-12-13, già senza gli alias Claude dei launcher.
const ALIASES = [
  'claude-deepseek-flash', 'claude-gemini-4-neon',
  'claude-gpt-5-6-sol-high', 'claude-gpt-5-6-sol-max', 'claude-gpt-5-6-sol-xhigh',
  'claude-gpt-6-2-sol-high', 'claude-gpt-6-2-sol-max', 'claude-gpt-6-2-sol-xhigh',
  'claude-gpt-6-3-astra-high', 'claude-gpt-6-3-astra-low', 'claude-gpt-6-3-astra-max',
  'claude-gpt-6-3-astra-medium', 'claude-gpt-6-3-astra-ultra', 'claude-gpt-6-3-astra-xhigh',
  'claude-gpt-6-luna-high', 'claude-gpt-6-luna-low', 'claude-gpt-6-luna-max',
  'claude-gpt-6-luna-medium', 'claude-gpt-6-luna-xhigh',
  'claude-kimi-k3-high', 'claude-kimi-k3-low', 'claude-kimi-k3-max',
]
const run = (...argv) => resolve(parseArgs(argv), ALIASES)
const SCRIPT = `${import.meta.dir}/review-models.mjs`

test('senza preset vale hard', () => {
  expect(run('ICH-72')).toEqual({
    issues: ['ICH-72'],
    mode: 'hard',
    reviewer: { type: 'trinity:reviewer', model: 'fable', effort: 'xhigh' },
    verify: { type: 'litellm-bridge:reviewer', model: 'claude-gpt-6-2-sol-high' },
  })
})

test('soft, con il preset in qualunque posizione', () => {
  expect(run('SOFT', 'ICH-1', 'ICH-2')).toEqual({
    issues: ['ICH-1', 'ICH-2'],
    mode: 'soft',
    reviewer: { type: 'trinity:reviewer', model: 'fable', effort: 'high' },
    verify: { type: 'litellm-bridge:reviewer', model: 'claude-deepseek-flash' },
  })
})

test('nomi brevi LiteLLM: vince la versione più recente', () => {
  const out = run('ICH-1', 'model=gpt-sol-max', 'verify=deepseek')
  expect(out.reviewer).toEqual({ type: 'litellm-bridge:reviewer', model: 'claude-gpt-6-2-sol-max' })
  expect(out.verify).toEqual({ type: 'litellm-bridge:reviewer', model: 'claude-deepseek-flash' })
  expect(out.mode).toBe('gpt-6-2-sol-max/deepseek-flash')
  expect(run('ICH-1', 'verify=gpt-5-sol').verify.model).toBe('claude-gpt-5-6-sol-high')
  expect(run('ICH-1', 'verify=deep-seek').verify.model).toBe('claude-deepseek-flash')
  expect(run('ICH-1', 'verify=astra-ultra').verify.model).toBe('claude-gpt-6-3-astra-ultra')
  expect(run('ICH-1', 'verify=claude-gpt-6-luna-low').verify.model).toBe('claude-gpt-6-luna-low')
})

test('i modelli Claude vanno al tool Agent e non chiedono il proxy', () => {
  const out = resolve(parseArgs(['ICH-1', 'model=opus-high', 'verify=sonnet-low']), null)
  expect(out.reviewer).toEqual({ type: 'trinity:reviewer', model: 'opus', effort: 'high' })
  expect(out.verify).toEqual({ type: 'trinity:reviewer', model: 'sonnet', effort: 'low' })
  expect(out.mode).toBe('opus-high/sonnet-low')
  expect(out.warnings).toBeUndefined()
  expect(run('ICH-1', 'verify=claude-opus').verify).toEqual({ type: 'trinity:reviewer', model: 'opus', effort: 'high' })
})

test('senza effort vale high', () => {
  const out = run('ICH-1', 'model=luna', 'verify=haiku')
  expect(out.reviewer.model).toBe('claude-gpt-6-luna-high')
  expect(out.verify).toEqual({ type: 'trinity:reviewer', model: 'haiku', effort: 'high' })
})

test('sostituire solo il verify tiene il reviewer del preset', () => {
  const out = run('ICH-1', 'soft', 'verify=sonnet-max')
  expect(out.reviewer).toEqual({ type: 'trinity:reviewer', model: 'fable', effort: 'high' })
  expect(out.mode).toBe('fable-high/sonnet-max')
})

test('una combinazione uguale a un preset ne prende il nome', () => {
  expect(run('ICH-1', 'model=fable-xhigh', 'verify=gpt-sol-high').mode).toBe('hard')
})

test('combinazioni inesistenti o ambigue', () => {
  expect(() => run('ICH-1', 'verify=deep-seek-low')).toThrow('non ha livelli di effort, togli "-low"')
  expect(() => run('ICH-1', 'verify=gpt-sol-medium')).toThrow('gpt-6-2-sol ha i livelli high, xhigh, max')
  expect(() => run('ICH-1', 'verify=gpt')).toThrow('ambiguo tra gpt-sol, gpt-astra, gpt-luna')
  expect(() => run('ICH-1', 'verify=mistral')).toThrow('nessun modello LiteLLM corrisponde a "mistral"')
  expect(() => run('ICH-1', 'verify=high')).toThrow('manca il nome del modello')
  expect(() => run('ICH-1', 'model=opus-ultra')).toThrow("l'effort di opus è uno tra")
  expect(() => run('ICH-1', 'model=opus-4-6')).toThrow('un modello Claude si scrive')
})

test('reviewer e verify devono essere modelli diversi', () => {
  expect(() => run('ICH-1', 'model=fable-high', 'verify=fable-low')).toThrow('sono lo stesso modello')
  expect(() => run('ICH-1', 'model=gpt-sol-max')).toThrow('reviewer (gpt-6-2-sol-max) e verify (gpt-6-2-sol-high)')
  expect(run('ICH-1', 'model=gpt-sol-max', 'verify=gpt-5-6-sol-high').verify.model).toBe('claude-gpt-5-6-sol-high')
})

test('argomenti non validi', () => {
  expect(() => parseArgs([])).toThrow("manca l'ID della issue")
  expect(() => parseArgs(['model=fable-high'])).toThrow("manca l'ID della issue")
  expect(() => parseArgs(['ICH-1', 'hard', 'soft'])).toThrow('un solo preset')
  expect(() => parseArgs(['ICH-1', 'medio'])).toThrow('argomento non riconosciuto: "medio"')
  expect(() => parseArgs(['ICH-1', 'model='])).toThrow('model= senza modello')
  expect(() => parseArgs(['ICH-1', 'model=opus', 'model=sonnet'])).toThrow('model= indicato due volte')
  expect(parseArgs(['ICH-1 ICH-2  soft']).issues).toEqual(['ICH-1', 'ICH-2'])
})

test('proxy irraggiungibile: alias completi con avviso, nomi brevi in errore', () => {
  const out = resolve(parseArgs(['ICH-1']), null)
  expect(out.mode).toBe('hard')
  expect(out.warnings).toEqual(['proxy LiteLLM non raggiungibile: alias claude-gpt-6-2-sol-high non verificato'])
  expect(() => resolve(parseArgs(['ICH-1', 'verify=gpt-sol-max']), null)).toThrow('proxy LiteLLM non raggiungibile')
})

test('da riga di comando: JSON su stdout, errore su stderr con exit 1', () => {
  const ok = Bun.spawnSync([process.execPath, SCRIPT, 'ICH-9', 'model=fable-low', 'verify=sonnet'])
  expect(ok.exitCode).toBe(0)
  expect(JSON.parse(ok.stdout.toString()).mode).toBe('fable-low/sonnet-high')

  const bad = Bun.spawnSync([process.execPath, SCRIPT, 'model=fable-low'])
  expect(bad.exitCode).toBe(1)
  expect(bad.stdout.toString()).toBe('')
  expect(bad.stderr.toString()).toContain("review-models: manca l'ID della issue")
  expect(bad.stderr.toString()).toContain('uso: /trinity:workflow:3_independent-review')
})
