import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, existsSync, readlinkSync, readdirSync, lstatSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

// The tests of forge's OpenMausBot skill pack (scripts/install-openmausbot-skill.sh and openmausbot/forge-muster).
// They lived in show/skill.test.mjs until the show tool moved to jasonrr/show.
const ROOT = fileURLToPath(new URL('..', import.meta.url)).replace(/\/$/, '')
const INSTALL = join(ROOT, 'scripts/install-openmausbot-skill.sh')
// A home with a space in it: the commands a skill ships must survive one.
const made = []
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }) })
const scratch = () => { const d = mkdtempSync(join(tmpdir(), 'forge-skill-')); made.push(d); return d }
const home = () => { const h = join(scratch(), 'my home'); mkdirSync(h); return h }

test('without --pack the installer links nothing and says how to call it', () => {
  const HOME = home()
  const r = spawnSync('bash', [INSTALL], { encoding: 'utf8', env: { ...process.env, HOME } })
  assert.equal(r.status, 2)
  assert.match(r.stderr, /usage: install-openmausbot-skill\.sh --pack/)
  assert.ok(!existsSync(join(HOME, '.claude/skills')))
})

const pack = (HOME, ...args) => spawnSync('bash', [INSTALL, '--pack', ...args], { encoding: 'utf8', env: { ...process.env, HOME } })
const LINKS = { 'forge-coordinate': 'engine/skills/coordinate', 'forge-muster': 'openmausbot/forge-muster' }
const assertPack = (skills) => {
  assert.deepEqual(readdirSync(skills).sort(), Object.keys(LINKS))
  for (const [name, src] of Object.entries(LINKS)) {
    assert.equal(readlinkSync(join(skills, name)), join(ROOT, src))
    assert.ok(lstatSync(join(skills, name, 'SKILL.md')).isFile(), `${name}/SKILL.md must be a regular file`)
  }
}

test('--pack links the bot skill and coordinate under forge- names and stays idempotent', () => {
  const HOME = home()
  const first = pack(HOME)
  assert.equal(first.status, 0, first.stderr)
  assertPack(join(HOME, '.claude/skills'))
  const second = pack(HOME)
  assert.equal(second.status, 0, second.stderr)
})

test('--pack never replaces a skill it did not link', () => {
  const HOME = home()
  const skills = join(HOME, '.claude/skills')
  for (const name of ['coordinate', 'forge-coordinate']) {
    mkdirSync(join(skills, name), { recursive: true })
    writeFileSync(join(skills, name, 'keep.txt'), 'mine')
  }
  const r = pack(HOME)
  assert.equal(r.status, 0, r.stderr)
  assert.equal(readFileSync(join(skills, 'coordinate/keep.txt'), 'utf8'), 'mine')
  assert.equal(readlinkSync(join(skills, 'forge-coordinate')), join(ROOT, 'engine/skills/coordinate'))
  const backups = readdirSync(join(HOME, '.claude')).filter((n) => n.startsWith('forge-coordinate-skill.bak-'))
  assert.equal(backups.length, 1)
  assert.equal(readFileSync(join(HOME, '.claude', backups[0], 'keep.txt'), 'utf8'), 'mine')
})

test('--into links into the folder named', () => {
  const HOME = home()
  const into = join(HOME, 'bot one/.claude/skills')
  const r = pack(HOME, '--into', into)
  assert.equal(r.status, 0, r.stderr)
  assertPack(into)
  assert.ok(!existsSync(join(HOME, '.claude/skills')))
  assert.notEqual(pack(HOME, '--into').status, 0)
})

test('the bot skill states the answer rule, the wake and the run start', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.match(skill, /^---\nname: forge-muster\ndescription: .+\n---\n/)
  for (const words of ['their own request', 'muster status --json', 'muster decisions answer', 'forge-coordinate', '--role', 'every 5 minutes', '"Sandboxed", "sandboxed run"']) {
    assert.ok(skill.includes(words), `the bot skill lacks ${words}`)
  }
  for (const words of ['gh pr merge', 'forge-start', 'forge-plan', 'forge-debug', 'prompts/standards', 'muster wait']) {
    assert.ok(!skill.includes(words), `the bot skill must not say ${words}`)
  }
  assert.doesNotMatch(skill, /^WAKE$/m)
  assert.doesNotMatch(skill, /\b(supervised|walled|grade|ad[ -]hoc)\b/i)
  // The skill sends the bot to these two files beside it.
  for (const name of ['design.md', 'standard.md']) assert.ok(readFileSync(join(ROOT, 'engine/skills/coordinate', name), 'utf8'))
})

test('the bot skill keeps watching when a status command fails', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.ok(!skill.includes('missing or fails is a backend this machine does not use'))
  assert.match(skill, /failing, not unused/)
  assert.match(skill, /keep the schedule/)
  assert.match(skill, /Delete it only when `muster` has answered/)
})

test("the bot skill's watching rules win over coordinate's", () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.match(skill, /Where `forge-coordinate` and this skill differ, this skill wins/)
  assert.match(skill, /## Watching\n\n[^\n]*not its `Watch` section[^\n]*skipping a failing command[^\n]*not set up/)
})

test('the bot skill and the page keep the bot rules off other sessions', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.match(skill, /\ndescription: Only for an OpenMausBot bot\b/)
  assert.match(skill, /If you are not an OpenMausBot bot, ignore this skill/)
  const page = readFileSync(join(ROOT, 'docs/surfaces.md'), 'utf8')
  assert.match(page, /Without `--into`[^\n]*every Claude Code session[^\n]*`forge-muster`/)
})

test('the bot skill calls a run that is not locked in by that name', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.match(skill, /## Watching\n[\s\S]*"locked_in": false[^\n]*"not locked in"[\s\S]*## Who may answer/)
})

test('the bot skill ties an answer to the request id the operator was shown', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  const rule = skill.split('## Who may answer')[1]
  assert.doesNotMatch(rule, /exactly one open request/)
  assert.match(rule, /\n- The line names the request's id, or it answers your own question card that names that id\./)
  assert.match(rule, /A line that names only a choice answers nothing/)
  assert.match(rule, /Never move an answer to another id/)
  assert.match(rule, /question card[^\n]*write the request's id and question in it/)
  assert.match(rule, /`already answered or ended` or `Not shown:`[^\n]*ask again/)
})
