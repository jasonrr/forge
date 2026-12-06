import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, existsSync, readlinkSync, readdirSync, lstatSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { PAGE } from './blocks.mjs'

const ROOT = fileURLToPath(new URL('..', import.meta.url)).replace(/\/$/, '')
const INSTALL = join(ROOT, 'scripts/install-openmausbot-skill.sh')
const SKILL = readFileSync(join(ROOT, 'openmausbot/forge-show/SKILL.md'), 'utf8')
const COMMAND = 'node "$HOME/.claude/skills/forge-show/page.mjs"'
// A home with a space in it: the commands a skill ships must survive one.
const made = []
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }) })
const scratch = () => { const d = mkdtempSync(join(tmpdir(), 'forge-skill-')); made.push(d); return d }
const home = () => { const h = join(scratch(), 'my home'); mkdirSync(h); return h }
const install = (HOME) => spawnSync('bash', [INSTALL], { encoding: 'utf8', env: { ...process.env, HOME } })

test('the skill names the command, show_html and every page block type', () => {
  assert.ok(SKILL.includes(COMMAND), 'SKILL.md must carry the exact command the test runs')
  assert.match(SKILL, /^---\nname: forge-show\ndescription: .+\n---\n/)
  assert.match(SKILL, /show_html/)
  for (const type of PAGE) assert.ok(SKILL.includes(`type:"${type}"`), `SKILL.md does not describe ${type}`)
  for (const type of ['log', 'choice', 'confirm']) assert.ok(!SKILL.includes(`type:"${type}"`), `${type} is Herdr only`)
})

test('install links the skill, is idempotent, and moves a real folder aside', () => {
  const HOME = home()
  const dst = join(HOME, '.claude/skills/forge-show')
  const first = install(HOME)
  assert.equal(first.status, 0, first.stderr)
  assert.equal(readlinkSync(dst), join(ROOT, 'openmausbot/forge-show'))
  const second = install(HOME)
  assert.equal(second.status, 0, second.stderr)
  assert.match(second.stdout, /already linked/)

  const HOME2 = home()
  mkdirSync(join(HOME2, '.claude/skills/forge-show'), { recursive: true })
  writeFileSync(join(HOME2, '.claude/skills/forge-show/keep.txt'), 'mine')
  assert.equal(install(HOME2).status, 0)
  assert.equal(readlinkSync(join(HOME2, '.claude/skills/forge-show')), join(ROOT, 'openmausbot/forge-show'))
  const backups = readdirSync(join(HOME2, '.claude')).filter((n) => n.startsWith('forge-show-skill.bak-'))
  assert.equal(backups.length, 1)
  assert.equal(readFileSync(join(HOME2, '.claude', backups[0], 'keep.txt'), 'utf8'), 'mine')
  assert.deepEqual(readdirSync(join(HOME2, '.claude/skills')), ['forge-show'], 'the backup must not sit in skills/, where it would load as a second skill')
})

test("the skill's command, run through the link, writes the page folder", () => {
  const HOME = home()
  assert.equal(install(HOME).status, 0)
  const work = join(scratch(), 'work folder')
  mkdirSync(join(work, '.forge-show'), { recursive: true })
  writeFileSync(join(work, '.forge-show/sales.json'), JSON.stringify({ pane: 'sales', title: 'Sales', blocks: [{ type: 'stats', items: [{ label: 'A', value: 1 }] }] }))
  const r = spawnSync('sh', ['-c', COMMAND + ' .forge-show/sales.json'], { cwd: work, encoding: 'utf8', env: { ...process.env, HOME } })
  assert.equal(r.status, 0, r.stderr)
  assert.match(JSON.parse(r.stdout.trim()).result, /call show_html with path "\.forge-show\/sales"/)
  assert.ok(existsSync(join(work, '.forge-show/sales/index.html')))
})

const pack = (HOME, ...args) => spawnSync('bash', [INSTALL, '--pack', ...args], { encoding: 'utf8', env: { ...process.env, HOME } })
const LINKS = { 'forge-coordinate': 'engine/skills/coordinate', 'forge-muster': 'openmausbot/forge-muster', 'forge-show': 'openmausbot/forge-show' }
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
  for (const words of ['their own request', 'muster status --json', 'hermes muster status --json', 'muster decisions answer', 'forge-coordinate', '--role', 'every 5 minutes', '"Sandboxed", "sandboxed run"']) {
    assert.ok(skill.includes(words), `the bot skill lacks ${words}`)
  }
  for (const words of ['gh pr merge', 'forge-start', 'forge-plan', 'forge-debug', 'prompts/standards', 'muster wait']) {
    assert.ok(!skill.includes(words), `the bot skill must not say ${words}`)
  }
  assert.doesNotMatch(skill, /^WAKE$/m)
  assert.doesNotMatch(skill, /\b(supervised|walled|grade|ad[ -]hoc)\b/i)
  // The skill sends the bot to these two, links that stay inside engine/.
  for (const name of ['design.md', 'standard.md']) assert.ok(readFileSync(join(ROOT, 'engine/skills/coordinate', name), 'utf8'))
})

test('the bot skill keeps watching when a status command fails', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.ok(!skill.includes('missing or fails is a backend this machine does not use'))
  assert.match(skill, /failing, not unused/)
  assert.match(skill, /keep the schedule/)
  assert.match(skill, /Delete it only when every backend you started a run on has answered/)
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

test("an --into install's drawing command runs without ~/.claude/skills", () => {
  const HOME = home()
  const into = join(HOME, 'bot one/.agents/skills')
  assert.equal(pack(HOME, '--into', into).status, 0)
  const command = SKILL.match(/`(node "<this skill's folder>\/page\.mjs")/)?.[1]
  assert.ok(command, 'SKILL.md must say what to run when the ~/.claude/skills path is missing')
  const work = join(HOME, 'bot one')
  mkdirSync(join(work, '.forge-show'))
  writeFileSync(join(work, '.forge-show/sales.json'), JSON.stringify({ pane: 'sales', title: 'Sales', blocks: [{ type: 'markdown', text: 'hi' }] }))
  const r = spawnSync('sh', ['-c', command.replace("<this skill's folder>", join(into, 'forge-show')) + ' .forge-show/sales.json'], { cwd: work, encoding: 'utf8', env: { ...process.env, HOME } })
  assert.equal(r.status, 0, r.stderr)
  assert.ok(existsSync(join(work, '.forge-show/sales/index.html')))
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
