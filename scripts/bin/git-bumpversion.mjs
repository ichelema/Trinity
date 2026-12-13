#!/usr/bin/env bun
// Rilascio di un progetto: numero di versione, CHANGELOG.md, commit di bump, tag e GitHub Release.
//
// Uso: git bumpversion [X.Y.Z] [--dry-run]
//      git bumpversion --publish
//
//   senza argomenti   in un terminale: mostra la proposta, chiede il numero, fa il bump in locale e chiede
//                     se pubblicare
//   X.Y.Z             bump in locale con quel numero, senza domande; non pubblica
//   --dry-run         mostra la proposta e che cosa cambierebbe; non tocca niente
//   --publish         pubblica il tag che sta su HEAD: push di branch e tag, poi GitHub Release
//
// Il numero proposto viene dai tipi dei commit dopo l'ultimo tag vX.Y.Z: un cambio incompatibile porta al
// MAJOR (in 0.x al MINOR), un feat al MINOR, il resto al PATCH. Il changelog non si genera dai commit: le
// voci di [Unreleased] passano sotto la versione nuova. Senza CHANGELOG.md lo script fa solo bump e tag.
// La versione sta in uno di questi posti, cercati in ordine: VERSION, .claude-plugin/plugin.json,
// lib/<nome>/version.rb oppure <nome>/.claude-plugin/plugin.json, project(… VERSION …) di CMakeLists.txt.
//
// Esce con 1 se un controllo ferma il rilascio, con 2 per un uso sbagliato.

import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const USAGE = 'uso: git bumpversion [X.Y.Z] [--dry-run]\n     git bumpversion --publish'
const SEMVER = /^\d+\.\d+\.\d+$/
const COMMIT = /^(\w+)(?:\([^)]*\))?(!)?:\s/
const BREAKING = /^BREAKING[ -]CHANGE:/m
const UNRELEASED = /^## \[Unreleased\]\s*$/i
const SECTION = /^## \[/
// I link di riferimento in fondo al changelog: [0.1.0]: https://…
const LINK = /^\[[^\]]+\]:\s*\S+/
const COMPARE = /^\[Unreleased\]:\s*(\S+)\/compare\/(\S+?)\.\.\.HEAD\s*$/i
const RUBY_VERSION = /^(\s*VERSION\s*=\s*)(["'])(\d+\.\d+\.\d+)\2/m
// project(Nome VERSION 1.2.3 …), anche su più righe; non cmake_minimum_required(VERSION 4.5).
const CMAKE_VERSION = /(\bproject\s*\(\s*[\w.-]+\s+VERSION\s+)(\d+\.\d+\.\d+)/i
// Oltre questo numero di caratteri GitHub rifiuta il corpo di una release.
const NOTES_LIMIT = 125000
const ENTRY_WIDTH = 100
// Quanti titoli di commit mostra ogni elenco della proposta: il resto è un conteggio.
const SUBJECTS = 10

export class UsageError extends Error {}
export class BumpError extends Error {}

export function parseArgs(argv) {
  const args = { version: null, dryRun: false, publish: false }
  for (const arg of argv) {
    if (arg === '--dry-run') args.dryRun = true
    else if (arg === '--publish') args.publish = true
    else if (SEMVER.test(arg) && !args.version) args.version = arg
    else throw new UsageError(`argomento non riconosciuto: "${arg}"`)
  }
  if (args.publish && (args.version || args.dryRun)) throw new UsageError('--publish si usa da solo')
  return args
}

const parts = version => version.split('.').map(Number)

export function compareVersions(a, b) {
  const [x, y] = [parts(a), parts(b)]
  return x[0] - y[0] || x[1] - y[1] || x[2] - y[2]
}

// commits: [{ subject, body }]. `breaking` e `feat` tengono i titoli, perché decidono il numero.
export function countCommits(commits) {
  const counts = { types: {}, breaking: [], feat: [] }
  for (const { subject, body = '' } of commits) {
    const [, type = 'senza tipo', bang] = COMMIT.exec(subject) || []
    counts.types[type] = (counts.types[type] || 0) + 1
    if (bang || BREAKING.test(body)) counts.breaking.push(subject)
    else if (type === 'feat') counts.feat.push(subject)
  }
  return counts
}

export function proposeVersion(current, counts) {
  const [major, minor, patch] = parts(current)
  if (counts.breaking.length && major > 0) return `${major + 1}.0.0`
  if (counts.breaking.length || counts.feat.length) return `${major}.${minor + 1}.0`
  return `${major}.${minor}.${patch + 1}`
}

// Come si legge e si scrive il numero in ogni tipo di file di versione.
export const FORMATS = {
  plain: {
    read: text => text.trim(),
    write: (_text, next) => `${next}\n`,
  },
  plugin: {
    read: text => JSON.parse(text).version,
    write: (text, next) => text.replace(/("version"\s*:\s*")[^"]*"/, (_match, head) => `${head}${next}"`),
  },
  ruby: {
    read: text => RUBY_VERSION.exec(text)?.[3],
    write: (text, next) => text.replace(RUBY_VERSION, (_match, head, quote) => `${head}${quote}${next}${quote}`),
  },
  cmake: {
    read: text => CMAKE_VERSION.exec(text)?.[2],
    write: (text, next) => text.replace(CMAKE_VERSION, (_match, head) => `${head}${next}`),
  },
}

// I percorsi `<cartella>/<nome>/<file>` che esistono, per ogni <nome> dentro <cartella>.
function oneLevelDown(root, folder, file) {
  const base = join(root, folder)
  if (!existsSync(base)) return []
  return readdirSync(base).map(name => join(folder, name, file)).filter(path => existsSync(join(root, path)))
}

export function findVersionFile(root) {
  if (existsSync(join(root, 'VERSION'))) return { path: 'VERSION', format: FORMATS.plain }
  const plugin = '.claude-plugin/plugin.json'
  if (existsSync(join(root, plugin))) return { path: plugin, format: FORMATS.plugin }
  // La gem in lib/<nome>/ e il plugin che sta in una sottocartella del repository.
  const found = [
    ...oneLevelDown(root, 'lib', 'version.rb').map(path => ({ path, format: FORMATS.ruby })),
    ...oneLevelDown(root, '.', plugin).map(path => ({ path, format: FORMATS.plugin })),
  ]
  if (found.length > 1) throw new BumpError(`più file di versione: ${found.map(({ path }) => path).join(', ')}`)
  if (found.length) return found[0]
  const cmake = join(root, 'CMakeLists.txt')
  if (existsSync(cmake) && FORMATS.cmake.read(readFileSync(cmake, 'utf8'))) {
    return { path: 'CMakeLists.txt', format: FORMATS.cmake }
  }
  throw new BumpError('nessun file di versione: crea il file VERSION con il numero attuale, per esempio 0.1.0')
}

// Il testo di una sezione, dal titolo escluso fino alla sezione successiva o ai link in fondo.
function sectionBody(lines, start) {
  let end = start + 1
  while (end < lines.length && !SECTION.test(lines[end]) && !LINK.test(lines[end])) end++
  return { end, body: lines.slice(start + 1, end).join('\n').trim() }
}

function unreleased(lines) {
  const start = lines.findIndex(line => UNRELEASED.test(line))
  if (start < 0) throw new BumpError('CHANGELOG.md non ha la sezione "## [Unreleased]"')
  return { start, ...sectionBody(lines, start) }
}

export const unreleasedNotes = text => unreleased(text.split('\n')).body

// Le voci di [Unreleased] passano sotto "## [X.Y.Z] - data" e in cima resta un [Unreleased] vuoto.
export function cutChangelog(text, version, date) {
  const lines = text.split('\n')
  const { start, end, body } = unreleased(lines)
  if (!body) throw new BumpError('[Unreleased] è vuoto: niente da rilasciare')
  if (lines.some(line => line.startsWith(`## [${version}]`))) {
    throw new BumpError(`CHANGELOG.md ha già la sezione [${version}]`)
  }
  const rest = lines.slice(end).flatMap(line => {
    const [, base, previous] = COMPARE.exec(line) || []
    if (!base) return [line]
    return [
      `[Unreleased]: ${base}/compare/v${version}...HEAD`,
      `[${version}]: ${base}/compare/${previous}...v${version}`,
    ]
  })
  return [...lines.slice(0, start + 1), '', `## [${version}] - ${date}`, '', ...body.split('\n'), '', ...rest].join('\n')
}

export function releaseNotes(text, version) {
  const lines = text.split('\n')
  const start = lines.findIndex(line => line.startsWith(`## [${version}]`))
  if (start < 0) throw new BumpError(`CHANGELOG.md non ha la sezione [${version}]`)
  return sectionBody(lines, start).body
}

// Le sezioni di un blocco di note, ognuna con la prima riga delle sue voci.
export function outline(notes) {
  const sections = []
  for (const line of notes.split('\n')) {
    const title = /^### (.+)$/.exec(line)?.[1]
    if (title) {
      sections.push({ title: title.trim(), entries: [] })
    } else if (line.startsWith('- ')) {
      if (!sections.length) sections.push({ title: 'senza sezione', entries: [] })
      sections.at(-1).entries.push(line.slice(2))
    }
  }
  return sections
}

function today() {
  const now = new Date()
  const pad = number => String(number).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

function run(command, args, { cwd, check = true, stdin } = {}) {
  const result = Bun.spawnSync([command, ...args], { cwd, ...(stdin === undefined ? {} : { stdin }) })
  const out = result.stdout.toString().trim()
  if (check && result.exitCode !== 0) {
    throw new BumpError(`${command} ${args.join(' ')}: ${result.stderr.toString().trim() || out}`)
  }
  return { ok: result.exitCode === 0, out }
}

function openRepo() {
  const top = run('git', ['rev-parse', '--show-toplevel'], { check: false })
  if (!top.ok) throw new BumpError('non sei in un repository git')
  const root = top.out
  return {
    root,
    git: (...args) => run('git', args, { cwd: root }).out,
    tryGit: (...args) => run('git', args, { cwd: root, check: false }),
  }
}

// I controlli che non dipendono dal numero: ritorna il branch di default e i motivi per fermarsi.
function preflight({ git, tryGit }) {
  const problems = []
  const [gitDir, commonDir] = git('rev-parse', '--path-format=absolute', '--git-dir', '--git-common-dir').split('\n')
  if (gitDir !== commonDir) problems.push('sei in un worktree collegato: lancia dal checkout principale')
  const head = tryGit('symbolic-ref', '--short', 'refs/remotes/origin/HEAD')
  const base = head.ok ? head.out.replace(/^origin\//, '') : null
  const branch = tryGit('symbolic-ref', '--short', 'HEAD').out
  if (!base) problems.push('origin/HEAD non è impostato: lancia "git remote set-head origin --auto"')
  else if (branch !== base) problems.push(`sei su "${branch || 'una HEAD staccata'}": il rilascio parte da "${base}"`)
  if (git('status', '--porcelain', '--untracked-files=no')) problems.push('ci sono modifiche non committate')
  if (base) {
    if (!tryGit('fetch', '--quiet', 'origin', base).ok) problems.push(`"git fetch origin ${base}" è fallito`)
    else if (git('rev-list', '--count', `HEAD..origin/${base}`) !== '0') {
      problems.push(`sei indietro rispetto a origin/${base}: lancia "git pull --ff-only"`)
    }
  }
  return { base, problems }
}

function readVersion(root) {
  const file = findVersionFile(root)
  const text = readFileSync(join(root, file.path), 'utf8')
  const current = file.format.read(text)
  if (!SEMVER.test(current ?? '')) throw new BumpError(`${file.path} non contiene una versione X.Y.Z`)
  return { file, text, current }
}

function inspect(repo) {
  const { root, git } = repo
  const { base, problems } = preflight(repo)
  const { file, text, current } = readVersion(root)
  const lastTag = git('tag', '--merged', 'HEAD', '--list', 'v[0-9]*', '--sort=-v:refname')
    .split('\n').find(tag => SEMVER.test(tag.slice(1))) || null
  if (lastTag && lastTag !== `v${current}`) problems.push(`${file.path} dice ${current}, ma l'ultimo tag è ${lastTag}`)
  const commits = git('log', '--no-merges', '--format=%s%x1f%b%x1e', lastTag ? `${lastTag}..HEAD` : 'HEAD')
    .split('\x1e').map(entry => entry.trim()).filter(Boolean).map(entry => {
      const [subject, body = ''] = entry.split('\x1f')
      return { subject, body }
    })
  const counts = countCommits(commits)
  const changelogPath = join(root, 'CHANGELOG.md')
  const changelog = existsSync(changelogPath) ? readFileSync(changelogPath, 'utf8') : null
  let notes = null
  if (changelog === null) {
    if (!commits.length) problems.push(`nessun commit dopo ${lastTag || "l'inizio"}: niente da rilasciare`)
  } else {
    try {
      notes = unreleasedNotes(changelog)
      if (!notes) problems.push('[Unreleased] è vuoto: niente da rilasciare')
    } catch (error) {
      if (!(error instanceof BumpError)) throw error
      problems.push(error.message)
    }
  }
  return {
    base, problems, file, text, current, lastTag, commits, counts, changelog, notes,
    proposal: proposeVersion(current, counts),
  }
}

const log = line => console.log(line)
const row = (label, value) => log(`${label.padEnd(18)}${value}`)

function report({ file, current, lastTag, commits, counts, proposal, notes }, withEntries) {
  const types = Object.entries(counts.types).sort((a, b) => b[1] - a[1]).map(([type, n]) => `${n} ${type}`)
  row('versione attuale', `${current} (${file.path})`)
  row('ultimo tag', lastTag || 'nessuno')
  row(lastTag ? 'commit dal tag' : 'commit in tutto', `${commits.length}${types.length ? `: ${types.join(', ')}` : ''}`)
  for (const [title, subjects] of [['cambi incompatibili', counts.breaking], ['feat', counts.feat]]) {
    if (!subjects.length) continue
    log(`${title} (${subjects.length}):`)
    for (const subject of subjects.slice(0, SUBJECTS)) log(`  - ${subject}`)
    if (subjects.length > SUBJECTS) log(`  … e altri ${subjects.length - SUBJECTS}`)
  }
  row('proposta', proposal)
  if (!notes) return
  const sections = outline(notes)
  row('[Unreleased]', sections.map(({ title, entries }) => `${title} ${entries.length}`).join(', '))
  if (!withEntries) return
  for (const { title, entries } of sections) {
    log(`  ${title}`)
    for (const entry of entries) {
      log(`    - ${entry.length > ENTRY_WIDTH ? `${entry.slice(0, ENTRY_WIDTH - 1)}…` : entry}`)
    }
  }
}

function stopIf(problems) {
  if (problems.length) throw new BumpError(`il rilascio si ferma:\n${problems.map(problem => `  - ${problem}`).join('\n')}`)
}

function ask(question, fallback) {
  return (prompt(question) ?? '').trim() || fallback
}

function askVersion(proposal) {
  for (;;) {
    const answer = ask(`Numero di versione [${proposal}]:`, proposal)
    if (SEMVER.test(answer)) return answer
    log(`"${answer}" non è un numero X.Y.Z`)
  }
}

function bump({ root, git, tryGit }, { file, text, changelog }, next) {
  const version = file.format.write(text, next)
  if (file.format.read(version) !== next) throw new BumpError(`non riesco a scrivere la versione in ${file.path}`)
  const files = [file.path]
  writeFileSync(join(root, file.path), version)
  if (changelog !== null) {
    writeFileSync(join(root, 'CHANGELOG.md'), cutChangelog(changelog, next, today()))
    files.push('CHANGELOG.md')
  }
  try {
    git('add', '--', ...files)
    git('commit', '--quiet', '-m', `chore(release): ${next}`)
  } catch (error) {
    // L'albero era pulito: i soli cambi sono quelli scritti qui sopra.
    tryGit('restore', '--staged', '--worktree', '--', ...files)
    throw error
  }
  git('tag', '-a', `v${next}`, '-m', `Release v${next}`)
}

function publish(repo) {
  const { root, git } = repo
  const { base, problems } = preflight(repo)
  const { current } = readVersion(root)
  const tag = `v${current}`
  if (!git('tag', '--points-at', 'HEAD').split('\n').includes(tag)) {
    problems.push(`HEAD non ha il tag ${tag}: prima fai il bump con "git bumpversion X.Y.Z"`)
  }
  if (!Bun.which('gh')) problems.push('manca il comando gh')
  const changelogPath = join(root, 'CHANGELOG.md')
  let notes = null
  if (existsSync(changelogPath)) {
    try {
      notes = releaseNotes(readFileSync(changelogPath, 'utf8'), current)
      if (notes.length > NOTES_LIMIT) {
        problems.push(`le note di [${current}] sono ${notes.length} caratteri: GitHub ne accetta ${NOTES_LIMIT}`)
      }
    } catch (error) {
      if (!(error instanceof BumpError)) throw error
      problems.push(error.message)
    }
  }
  stopIf(problems)
  git('push', '--atomic', 'origin', base, `refs/tags/${tag}`)
  log(`push di ${base} e di ${tag}: fatto`)
  if (run('gh', ['release', 'view', tag], { cwd: root, check: false }).ok) {
    log(`la GitHub Release ${tag} esiste già: niente da fare`)
    return
  }
  const create = ['release', 'create', tag, '--title', tag, '--verify-tag']
  if (notes === null) run('gh', [...create, '--generate-notes'], { cwd: root })
  else run('gh', [...create, '--notes-file', '-'], { cwd: root, stdin: new TextEncoder().encode(`${notes}\n`) })
  log(`GitHub Release ${tag}: creata`)
}

function main(argv) {
  const args = parseArgs(argv)
  const interactive = Boolean(process.stdin.isTTY && process.stdout.isTTY)
  const asking = !args.version && !args.dryRun && !args.publish
  if (asking && !interactive) throw new UsageError('senza un terminale serve il numero, --dry-run o --publish')
  const repo = openRepo()
  if (args.publish) return publish(repo)

  const state = inspect(repo)
  report(state, asking || args.dryRun)
  if (asking) stopIf(state.problems)
  const next = args.version ?? (args.dryRun ? state.proposal : askVersion(state.proposal))

  const problems = [...state.problems]
  const order = compareVersions(next, state.current)
  // Senza nessun tag di versione il primo rilascio può uscire con il numero già scritto nel file.
  if (order < 0 || (order === 0 && state.lastTag)) {
    problems.push(`${next} non è maggiore della versione attuale ${state.current}`)
  }
  if (repo.tryGit('rev-parse', '-q', '--verify', `refs/tags/v${next}`).ok) problems.push(`il tag v${next} esiste già`)
  if (state.notes && state.changelog.split('\n').some(line => line.startsWith(`## [${next}]`))) {
    problems.push(`CHANGELOG.md ha già la sezione [${next}]`)
  }

  const changes = [`${state.file.path}: ${state.current} → ${next}`]
  if (state.changelog !== null) changes.push(`CHANGELOG.md: [Unreleased] → [${next}] - ${today()}`)
  changes.push(`commit "chore(release): ${next}" e tag v${next}`)
  if (args.dryRun) {
    log(`con ${next} farei:`)
    for (const change of changes) log(`  - ${change}`)
    stopIf(problems)
    log('prova finita: non ho toccato niente')
    return
  }
  stopIf(problems)
  bump(repo, state, next)
  for (const change of changes) log(`fatto: ${change}`)
  if (asking && /^s/i.test(ask('Pubblico adesso, con push e GitHub Release? [s/N]', 'n'))) return publish(repo)
  log('in locale è tutto pronto: per pubblicare lancia "git bumpversion --publish"')
}

if (import.meta.main) {
  try {
    main(process.argv.slice(2))
  } catch (error) {
    if (error instanceof UsageError) {
      console.error(`git bumpversion: ${error.message}\n${USAGE}`)
      process.exit(2)
    }
    if (!(error instanceof BumpError)) throw error
    console.error(`git bumpversion: ${error.message}`)
    process.exit(1)
  }
}
