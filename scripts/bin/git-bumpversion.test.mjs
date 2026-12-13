import { afterAll, expect, test } from 'bun:test'
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import {
  compareVersions, countCommits, cutChangelog, FORMATS, outline, parseArgs, proposeVersion, releaseNotes,
  unreleasedNotes, UsageError,
} from './git-bumpversion.mjs'

const SCRIPT = `${import.meta.dir}/git-bumpversion.mjs`
const commit = (subject, body = '') => ({ subject, body })
const propose = (current, ...subjects) => proposeVersion(current, countCommits(subjects.map(s => commit(s))))

const CHANGELOG = `# Changelog

## [Unreleased]

### Added

- Voce nuova (ICH-1).

### Fixed

- Voce corretta (ICH-2), con una seconda riga
  che continua qui.

## [0.1.0] - 2026-10-27

### Added

- Prima versione.

[Unreleased]: https://github.com/me/app/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/me/app/commits/master
`

test('argomenti: numero, --dry-run e --publish', () => {
  expect(parseArgs([])).toEqual({ version: null, dryRun: false, publish: false })
  expect(parseArgs(['0.2.0', '--dry-run'])).toEqual({ version: '0.2.0', dryRun: true, publish: false })
  expect(parseArgs(['--publish'])).toEqual({ version: null, dryRun: false, publish: true })
})

test('argomenti sbagliati', () => {
  for (const argv of [['v0.2.0'], ['0.2'], ['0.2.0', '0.3.0'], ['--push'], ['0.2.0', '--publish'], ['--publish', '--dry-run']]) {
    expect(() => parseArgs(argv)).toThrow(UsageError)
  }
})

test('confronto delle versioni per numero, non per testo', () => {
  expect(compareVersions('0.10.0', '0.9.9')).toBeGreaterThan(0)
  expect(compareVersions('1.0.0', '1.0.0')).toBe(0)
  expect(compareVersions('0.2.1', '0.2.10')).toBeLessThan(0)
})

test('tipi dei commit, con scope e senza', () => {
  const counts = countCommits([
    commit('fix(ui): a'), commit('fix: b'), commit('feat(ui): c'), commit('docs(handoff): d [skip ci]'),
    commit('Merge pull request #76 from me/bug/ICH-658'), commit('refactor(core)!: e'),
    commit('fix(api): f', 'testo\n\nBREAKING CHANGE: la firma cambia'),
  ])
  expect(counts.types).toEqual({ fix: 3, feat: 1, docs: 1, 'senza tipo': 1, refactor: 1 })
  expect(counts.feat).toEqual(['feat(ui): c'])
  expect(counts.breaking).toEqual(['refactor(core)!: e', 'fix(api): f'])
})

test('numero proposto dai tipi dei commit', () => {
  expect(propose('0.2.0', 'fix(ui): a', 'perf: b', 'docs: c')).toBe('0.2.1')
  expect(propose('0.2.3', 'fix: a', 'feat(ui): b')).toBe('0.3.0')
  expect(propose('1.4.2', 'feat: a', 'fix(api)!: b')).toBe('2.0.0')
  expect(propose('0.2.0')).toBe('0.2.1')
})

test('in 0.x un cambio incompatibile porta al MINOR, non alla 1.0.0', () => {
  expect(propose('0.4.7', 'fix(wrapper)!: a')).toBe('0.5.0')
})

test('file VERSION', () => {
  expect(FORMATS.plain.read('1.2.3\n')).toBe('1.2.3')
  expect(FORMATS.plain.write('1.2.3\n', '1.3.0')).toBe('1.3.0\n')
})

test('plugin.json: cambia solo il campo version', () => {
  const text = '{\n  "name": "trinity",\n  "version": "0.12.1",\n  "skills": ["./skills/x/"]\n}\n'
  expect(FORMATS.plugin.read(text)).toBe('0.12.1')
  expect(FORMATS.plugin.write(text, '0.13.0')).toBe(text.replace('0.12.1', '0.13.0'))
})

test('version.rb: cambia solo la costante VERSION', () => {
  const text = 'module Notcurses\n  VERSION = "0.1.0"\n\n  HEADER_VERSION = [3, 0, 17].freeze\nend\n'
  expect(FORMATS.ruby.read(text)).toBe('0.1.0')
  expect(FORMATS.ruby.write(text, '0.20.0')).toBe(text.replace('"0.1.0"', '"0.20.0"'))
  expect(FORMATS.ruby.write("  VERSION = '0.1.0'.freeze\n", '0.2.0')).toBe("  VERSION = '0.2.0'.freeze\n")
  expect(FORMATS.ruby.read('  HEADER_VERSION = "1.2.3"\n')).toBeUndefined()
})

test('CMakeLists.txt: cambia solo la versione di project()', () => {
  const text = 'cmake_minimum_required(VERSION 4.5)\n\nproject(Ethereal VERSION 0.0.0 LANGUAGES C)\n'
  expect(FORMATS.cmake.read(text)).toBe('0.0.0')
  expect(FORMATS.cmake.write(text, '0.1.0')).toBe(text.replace('0.0.0', '0.1.0'))
  expect(FORMATS.cmake.read('project(\n  my-app\n  VERSION 1.2.3\n  LANGUAGES CXX)\n')).toBe('1.2.3')
  expect(FORMATS.cmake.read('cmake_minimum_required(VERSION 4.5.1)\nproject(App LANGUAGES C)\n')).toBeUndefined()
})

test('taglio del changelog: le voci passano sotto la versione e i link si aggiornano', () => {
  expect(cutChangelog(CHANGELOG, '0.2.0', '2026-12-13')).toBe(`# Changelog

## [Unreleased]

## [0.2.0] - 2026-12-13

### Added

- Voce nuova (ICH-1).

### Fixed

- Voce corretta (ICH-2), con una seconda riga
  che continua qui.

## [0.1.0] - 2026-10-27

### Added

- Prima versione.

[Unreleased]: https://github.com/me/app/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/me/app/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/me/app/commits/master
`)
})

test('taglio del changelog con la sola sezione [Unreleased] e senza link', () => {
  expect(cutChangelog('# Changelog\n\n## [Unreleased]\n\n### Fixed\n\n- Una voce.\n', '0.1.0', '2026-12-13'))
    .toBe('# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-12-13\n\n### Fixed\n\n- Una voce.\n')
})

test('taglio del changelog: i casi che fermano il rilascio', () => {
  const empty = CHANGELOG.replace(/### Added\n\n- Voce nuova[^]*?che continua qui\.\n\n/, '')
  expect(() => cutChangelog(empty, '0.2.0', '2026-12-13')).toThrow('[Unreleased] è vuoto')
  expect(() => cutChangelog(CHANGELOG.replace('[Unreleased]', '[Non rilasciato]'), '0.2.0', '2026-12-13'))
    .toThrow('non ha la sezione')
  expect(() => cutChangelog(CHANGELOG, '0.1.0', '2026-12-13')).toThrow('ha già la sezione [0.1.0]')
})

test('note di una versione: solo la sua sezione, senza i link in fondo', () => {
  expect(releaseNotes(CHANGELOG, '0.1.0')).toBe('### Added\n\n- Prima versione.')
  expect(unreleasedNotes(CHANGELOG)).toStartWith('### Added\n\n- Voce nuova (ICH-1).')
  expect(unreleasedNotes(CHANGELOG)).toEndWith('che continua qui.')
  expect(() => releaseNotes(CHANGELOG, '0.3.0')).toThrow('non ha la sezione [0.3.0]')
})

test('indice delle voci: una riga per voce, sotto la sua sezione', () => {
  expect(outline(unreleasedNotes(CHANGELOG))).toEqual([
    { title: 'Added', entries: ['Voce nuova (ICH-1).'] },
    { title: 'Fixed', entries: ['Voce corretta (ICH-2), con una seconda riga'] },
  ])
})

// --- Prove su un repository temporaneo, con un remote locale e un gh finto nel PATH ---

const sandboxes = []
afterAll(() => {
  for (const dir of sandboxes) rmSync(dir, { recursive: true, force: true })
})

const GH = `#!/usr/bin/env bash
echo "$*" >> "$GH_LOG"
case "$1 $2" in
  "release view") [ -f "$GH_LOG.created" ] ;;
  "release create") cat > "$GH_LOG.notes"; : > "$GH_LOG.created" ;;
esac
`

// files: { percorso: contenuto }. Il repository parte con un commit, origin/master e origin/HEAD.
function project(files) {
  const dir = mkdtempSync(join(tmpdir(), 'git-bumpversion-test-'))
  sandboxes.push(dir)
  const repo = join(dir, 'repo')
  const env = {
    ...process.env,
    GIT_CONFIG_GLOBAL: join(dir, 'gitconfig'),
    GIT_CONFIG_NOSYSTEM: '1',
    GH_LOG: join(dir, 'gh.log'),
    PATH: `${join(dir, 'bin')}:${process.env.PATH}`,
  }
  mkdirSync(join(dir, 'bin'))
  writeFileSync(join(dir, 'bin/gh'), GH)
  chmodSync(join(dir, 'bin/gh'), 0o755)
  writeFileSync(env.GIT_CONFIG_GLOBAL, '[user]\n\tname = Test\n\temail = test@example.com\n')
  const exec = (command, args, cwd = repo) => {
    const result = Bun.spawnSync([command, ...args], { cwd, env })
    return { code: result.exitCode, out: result.stdout.toString().trim(), err: result.stderr.toString().trim() }
  }
  const git = (...args) => {
    const result = exec('git', args)
    if (result.code !== 0) throw new Error(`git ${args.join(' ')}: ${result.err}`)
    return result.out
  }
  const write = (path, content) => {
    mkdirSync(dirname(join(repo, path)), { recursive: true })
    writeFileSync(join(repo, path), content)
  }
  const add = (subject, path = 'file.txt') => {
    write(path, `${subject}\n`)
    git('add', '--', path)
    git('commit', '--quiet', '-m', subject)
  }
  exec('git', ['init', '--quiet', '--bare', join(dir, 'remote.git')], dir)
  exec('git', ['init', '--quiet', '-b', 'master', repo], dir)
  for (const [path, content] of Object.entries(files)) write(path, content)
  git('add', '--all')
  git('commit', '--quiet', '-m', 'chore: start')
  git('remote', 'add', 'origin', join(dir, 'remote.git'))
  git('push', '--quiet', '-u', 'origin', 'master')
  git('remote', 'set-head', 'origin', 'master')
  return {
    dir, repo, git, add, write,
    read: path => readFileSync(join(repo, path), 'utf8'),
    bump: (...args) => exec('bun', [SCRIPT, ...args]),
    remote: (...args) => exec('git', args, join(dir, 'remote.git')).out,
    gh: () => readFileSync(env.GH_LOG, 'utf8').trim().split('\n'),
    ghNotes: () => readFileSync(`${env.GH_LOG}.notes`, 'utf8'),
  }
}

// Un progetto alla 0.1.0 con il suo tag e una voce in [Unreleased].
function released(extra = {}) {
  const app = project({ VERSION: '0.1.0\n', 'CHANGELOG.md': CHANGELOG, ...extra })
  app.git('tag', '-a', 'v0.1.0', '-m', 'Release v0.1.0')
  app.git('push', '--quiet', 'origin', 'v0.1.0')
  return app
}

test('bump in locale: versione, changelog, un commit e un tag, niente push', () => {
  const app = released()
  app.add('feat(ui): c')
  const before = app.remote('rev-parse', 'master')
  const { code, out } = app.bump('0.2.0')
  expect(code).toBe(0)
  expect(app.read('VERSION')).toBe('0.2.0\n')
  expect(app.read('CHANGELOG.md')).toContain('## [Unreleased]\n\n## [0.2.0] - ')
  expect(app.read('CHANGELOG.md')).toContain('[0.2.0]: https://github.com/me/app/compare/v0.1.0...v0.2.0')
  expect(app.git('log', '-1', '--format=%s')).toBe('chore(release): 0.2.0')
  expect(app.git('show', '--format=', '--name-only', 'HEAD').split('\n').sort()).toEqual(['CHANGELOG.md', 'VERSION'])
  expect(app.git('tag', '--points-at', 'HEAD')).toBe('v0.2.0')
  expect(app.git('cat-file', '-t', 'v0.2.0')).toBe('tag')
  expect(app.git('status', '--porcelain')).toBe('')
  expect(app.remote('rev-parse', 'master')).toBe(before)
  expect(app.remote('tag', '--list')).toBe('v0.1.0')
  expect(out).toContain('git bumpversion --publish')
})

test('--dry-run propone il numero dai commit dopo il tag e non tocca niente', () => {
  const app = released()
  app.add('fix(ui): a')
  const head = app.git('rev-parse', 'HEAD')
  const fix = app.bump('--dry-run')
  expect(fix.code).toBe(0)
  expect(fix.out).toMatch(/proposta\s+0\.1\.1/)
  expect(fix.out).toMatch(/commit dal tag\s+1: 1 fix/)
  expect(fix.out).toContain('- Voce corretta (ICH-2), con una seconda riga')
  app.add('feat(ui): b')
  const feat = app.bump('--dry-run')
  expect(feat.out).toMatch(/proposta\s+0\.2\.0/)
  expect(feat.out).toContain('non ho toccato niente')
  expect(app.git('rev-parse', 'HEAD')).not.toBe(head)
  expect(app.git('log', '-1', '--format=%s')).toBe('feat(ui): b')
  expect(app.git('status', '--porcelain')).toBe('')
  expect(app.git('tag', '--list')).toBe('v0.1.0')
  expect(app.read('VERSION')).toBe('0.1.0\n')
})

test('la proposta elenca al massimo 10 titoli di commit per tipo', () => {
  const app = released()
  for (let n = 1; n <= 12; n++) app.add(`feat(ui): novità ${n}`)
  app.add('fix(api)!: firma nuova')
  const { out } = app.bump('--dry-run')
  expect(out).toContain('cambi incompatibili (1):\n  - fix(api)!: firma nuova')
  expect(out).toContain('feat (12):\n  - feat(ui): novità 12')
  expect(out).toContain('  - feat(ui): novità 3\n  … e altri 2\n')
  expect(out).not.toContain('novità 2\n')
  expect(out).toMatch(/proposta\s+0\.2\.0/)
})

test('senza terminale e senza argomenti: errore di uso', () => {
  const { code, err } = released().bump()
  expect(code).toBe(2)
  expect(err).toContain('serve il numero, --dry-run o --publish')
})

test('i controlli che fermano il rilascio escono con 1 e non cambiano niente', () => {
  const cases = [
    ['modifiche non committate', app => app.write('VERSION', '0.1.5\n'), 'modifiche non committate'],
    ['branch diverso da quello di default', app => app.git('switch', '--quiet', '-c', 'lavoro'), 'il rilascio parte da "master"'],
    ['tag già presente', app => app.git('tag', 'v0.2.0'), 'il tag v0.2.0 esiste già'],
    ['indietro rispetto a origin', app => { app.add('fix: a'); app.git('push', '--quiet'); app.git('reset', '--quiet', '--hard', 'HEAD~1') }, 'sei indietro rispetto a origin/master'],
    ['worktree collegato', app => app.git('worktree', 'add', '--quiet', '--detach', join(app.dir, 'wt')), 'worktree collegato', 'wt'],
  ]
  for (const [name, prepare, message, cwd] of cases) {
    const app = released()
    prepare(app)
    const head = app.git('rev-parse', 'HEAD')
    const { code, err } = cwd
      ? (() => {
          const result = Bun.spawnSync(['bun', SCRIPT, '0.2.0'], { cwd: join(app.dir, cwd), env: { ...process.env, GIT_CONFIG_GLOBAL: join(app.dir, 'gitconfig'), GIT_CONFIG_NOSYSTEM: '1' } })
          return { code: result.exitCode, err: result.stderr.toString() }
        })()
      : app.bump('0.2.0')
    expect([name, code]).toEqual([name, 1])
    expect(err).toContain(message)
    expect(app.git('rev-parse', 'HEAD')).toBe(head)
    expect(app.git('log', '-1', '--format=%s')).not.toBe('chore(release): 0.2.0')
  }
})

test('numero non maggiore, changelog vuoto e file di versione diverso dal tag', () => {
  const lower = released().bump('0.1.0')
  expect(lower.code).toBe(1)
  expect(lower.err).toContain('0.1.0 non è maggiore della versione attuale 0.1.0')

  const empty = project({ VERSION: '0.1.0\n', 'CHANGELOG.md': '# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-10-27\n\n- x\n' }).bump('0.2.0')
  expect(empty.code).toBe(1)
  expect(empty.err).toContain('[Unreleased] è vuoto')

  const drift = released()
  drift.write('VERSION', '0.1.9\n')
  drift.git('commit', '--quiet', '-am', 'chore: versione a mano')
  const { code, err } = drift.bump('0.2.0')
  expect(code).toBe(1)
  expect(err).toContain("VERSION dice 0.1.9, ma l'ultimo tag è v0.1.0")
})

test('più problemi insieme: li elenca tutti in una volta', () => {
  const app = released()
  app.git('switch', '--quiet', '-c', 'lavoro')
  app.write('VERSION', '0.1.5\n')
  const { code, err } = app.bump('--dry-run')
  expect(code).toBe(1)
  expect(err).toContain('il rilascio parte da "master"')
  expect(err).toContain('modifiche non committate')
})

test('senza nessun tag il primo rilascio può usare il numero già nel file', () => {
  const app = project({ VERSION: '0.1.0\n', 'CHANGELOG.md': '# Changelog\n\n## [Unreleased]\n\n### Added\n\n- Prima versione.\n' })
  expect(app.bump('0.1.0').code).toBe(0)
  expect(app.git('tag', '--points-at', 'HEAD')).toBe('v0.1.0')
  expect(app.read('CHANGELOG.md')).toContain('## [Unreleased]\n\n## [0.1.0] - ')
})

test('un file non tracciato non ferma il rilascio e resta fuori dal commit', () => {
  const app = released()
  app.write('appunti.md', 'x\n')
  expect(app.bump('0.2.0').code).toBe(0)
  expect(app.git('status', '--porcelain')).toBe('?? appunti.md')
})

test('--publish: push di branch e tag, poi GitHub Release con le note della versione', () => {
  const app = released()
  app.add('fix(ui): a')
  expect(app.bump('0.1.1').code).toBe(0)
  const { code, out } = app.bump('--publish')
  expect(code).toBe(0)
  expect(app.remote('rev-parse', 'master')).toBe(app.git('rev-parse', 'HEAD'))
  expect(app.remote('rev-parse', 'v0.1.1^{commit}')).toBe(app.git('rev-parse', 'HEAD'))
  expect(app.gh()).toEqual(['release view v0.1.1', 'release create v0.1.1 --title v0.1.1 --verify-tag --notes-file -'])
  expect(app.ghNotes()).toBe('### Added\n\n- Voce nuova (ICH-1).\n\n### Fixed\n\n- Voce corretta (ICH-2), con una seconda riga\n  che continua qui.\n')
  expect(out).toContain('GitHub Release v0.1.1: creata')

  const again = app.bump('--publish')
  expect(again.code).toBe(0)
  expect(again.out).toContain('esiste già')
  expect(app.gh().filter(line => line.startsWith('release create'))).toHaveLength(1)
})

test('--publish con il branch già sul remote spinge il solo tag', () => {
  const app = released()
  app.add('fix(ui): a')
  app.bump('0.1.1')
  app.git('push', '--quiet', 'origin', 'master')
  expect(app.remote('tag', '--list')).toBe('v0.1.0')
  expect(app.bump('--publish').code).toBe(0)
  expect(app.remote('tag', '--list')).toBe('v0.1.0\nv0.1.1')
})

test('--publish senza il tag su HEAD si ferma prima del push', () => {
  const app = released()
  app.add('fix(ui): a')
  const { code, err } = app.bump('--publish')
  expect(code).toBe(1)
  expect(err).toContain('HEAD non ha il tag v0.1.0')
  expect(app.remote('rev-parse', 'master')).not.toBe(app.git('rev-parse', 'HEAD'))
})

test('plugin.json senza CHANGELOG.md: solo bump e tag, note generate da GitHub', () => {
  const app = project({ '.claude-plugin/plugin.json': '{\n  "name": "trinity",\n  "version": "0.12.1"\n}\n' })
  app.git('tag', '-a', 'v0.12.1', '-m', 'release v0.12.1')
  expect(app.bump('0.12.2').err).toContain('nessun commit dopo v0.12.1')
  app.add('fix(workflow): a')
  expect(app.bump('--dry-run').out).toMatch(/proposta\s+0\.12\.2/)
  expect(app.bump('0.12.2').code).toBe(0)
  expect(app.read('.claude-plugin/plugin.json')).toBe('{\n  "name": "trinity",\n  "version": "0.12.2"\n}\n')
  expect(app.git('show', '--format=', '--name-only', 'HEAD')).toBe('.claude-plugin/plugin.json')
  expect(app.bump('--publish').code).toBe(0)
  expect(app.gh().at(-1)).toBe('release create v0.12.2 --title v0.12.2 --verify-tag --generate-notes')
})

test('version.rb di una gem, con un tag che non è una versione', () => {
  const app = project({
    'lib/app/version.rb': 'module App\n  VERSION = "0.1.0"\nend\n',
    'lib/app.rb': 'require "app/version"\n',
    'CHANGELOG.md': CHANGELOG,
  })
  app.git('tag', 'legacy-baseline')
  const { code, out } = app.bump('--dry-run')
  expect(code).toBe(0)
  expect(out).toMatch(/versione attuale\s+0\.1\.0 \(lib\/app\/version\.rb\)/)
  expect(out).toMatch(/ultimo tag\s+nessuno/)
  expect(app.bump('0.2.0').code).toBe(0)
  expect(app.read('lib/app/version.rb')).toBe('module App\n  VERSION = "0.2.0"\nend\n')
})

test('plugin.json in una sottocartella, ignorando gli esempi più in profondità', () => {
  const manifest = version => `{\n  "name": "mod",\n  "version": "${version}"\n}\n`
  const app = project({
    'mod/.claude-plugin/plugin.json': manifest('0.1.0'),
    'doc/esempi/altra/.claude-plugin/plugin.json': manifest('9.9.9'),
  })
  app.add('feat: a')
  const { code, out } = app.bump('--dry-run')
  expect(code).toBe(0)
  expect(out).toMatch(/versione attuale\s+0\.1\.0 \(mod\/\.claude-plugin\/plugin\.json\)/)
  expect(app.bump('0.2.0').code).toBe(0)
  expect(app.read('mod/.claude-plugin/plugin.json')).toBe(manifest('0.2.0'))
  expect(app.read('doc/esempi/altra/.claude-plugin/plugin.json')).toBe(manifest('9.9.9'))
})

test('versione in CMakeLists.txt', () => {
  const cmake = version => `cmake_minimum_required(VERSION 4.5)\n\nproject(Ethereal VERSION ${version} LANGUAGES C)\n`
  const app = project({ 'CMakeLists.txt': cmake('0.0.0') })
  app.add('feat(build): a')
  const { code, out } = app.bump('--dry-run')
  expect(code).toBe(0)
  expect(out).toMatch(/versione attuale\s+0\.0\.0 \(CMakeLists\.txt\)/)
  expect(out).toMatch(/proposta\s+0\.1\.0/)
  expect(app.bump('0.1.0').code).toBe(0)
  expect(app.read('CMakeLists.txt')).toBe(cmake('0.1.0'))
  expect(app.git('tag', '--points-at', 'HEAD')).toBe('v0.1.0')
})

test('nessun file di versione, oppure due version.rb', () => {
  const none = project({ 'README.md': 'x\n', 'CMakeLists.txt': 'project(App LANGUAGES C)\n' }).bump('--dry-run')
  expect(none.code).toBe(1)
  expect(none.err).toContain('crea il file VERSION')
  const mixed = project({ 'lib/a/version.rb': '  VERSION = "0.1.0"\n', 'mod/.claude-plugin/plugin.json': '{"version": "0.1.0"}\n' }).bump('--dry-run')
  expect(mixed.err).toContain('più file di versione: lib/a/version.rb, mod/.claude-plugin/plugin.json')
  const two = project({ 'lib/a/version.rb': '  VERSION = "0.1.0"\n', 'lib/b/version.rb': '  VERSION = "0.1.0"\n' }).bump('--dry-run')
  expect(two.code).toBe(1)
  expect(two.err).toContain('più file di versione: lib/a/version.rb, lib/b/version.rb')
})
