import { createHash, randomBytes } from 'node:crypto';
import { appendFile, lstat, mkdir, mkdtemp, readFile, realpath, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { basename, dirname, isAbsolute, join, resolve } from 'node:path';

const names = ['routing', 'tracking', 'mode', 'build-with', 'build-model', 'start-harness', 'start-place', 'icon', 'codex-models', 'pi-models', 'omp-models'];
const choices = { routing: ['on', 'off'], tracking: ['on', 'off'], mode: ['ask', 'auto', 'yolo'], 'build-with': ['full-access', 'sandboxed'], 'build-model': ['haiku', 'sonnet', 'opus', 'fable'], 'start-harness': ['claude', 'codex', 'pi', 'omp'], 'start-place': ['terminal', 'forge'] };
const stale = () => Object.assign(new Error('Settings changed. Reload and try again.'), { code: 'STALE' });
const digest = (s) => createHash('sha256').update(JSON.stringify(s)).digest('hex');
const missing = async (path) => { try { return await readFile(path, 'utf8'); } catch (e) { if (e.code === 'ENOENT') return null; throw e; } };
const exists = async (path) => { try { return await lstat(path); } catch (e) { if (e.code === 'ENOENT') return null; throw e; } };
const slugPattern = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;

export const validModel = (kind, value) => /^[A-Za-z0-9_.:~-]+(?:\/[A-Za-z0-9_.:~-]+)*$/.test(value) && (kind === 'codex' || value.includes('/'));

function validate(values) {
  if (!values || typeof values !== 'object' || Array.isArray(values)) throw new Error('Invalid settings.');
  for (const [key, value] of Object.entries(values)) {
    if (![...names, 'lenses'].includes(key) || typeof value !== 'string' || value.includes('\r')) throw new Error(`Invalid ${key}.`);
    if (key === 'lenses') {
      if (value.split('\n').some((line) => line && !/^\s*[-*] [^:\n]+: .+$/.test(line))) throw new Error('Lenses must be Markdown list items with a name and description.');
    } else if (value.includes('\n') || (choices[key] && value && !choices[key].includes(value))) throw new Error(`Invalid ${key}.`);
    if (key.endsWith('-models') && value) {
      const entries = value.split(/\s+/), seen = new Set();
      for (const entry of entries) {
        const match = /^(haiku|sonnet|opus|fable)=(.+)$/.exec(entry);
        if (!match || seen.has(match[1]) || !validModel(key.slice(0, -7), match[2])) throw new Error(`Invalid ${key}.`);
        seen.add(match[1]);
      }
    }
    if (key === 'icon' && value && !/^[a-z0-9-]+$/.test(value)) throw new Error('Invalid icon.');
  }
}
function lensSection(text) {
  const match = /^#{1,6} Lenses[ \t]*\r?\n([\s\S]*?)(?=^#{1,6} |$(?![\s\S]))/m.exec(text);
  return match ? match[1] : text;
}
function replaceLenses(section, lenses) {
  let inserted = false;
  const result = section.replace(/^[ \t]*[-*] [^:\n]+: .*(?:\n|$)/gm, () => {
    if (inserted) return '';
    inserted = true;
    return lenses ? `${lenses}\n` : '';
  });
  return inserted ? result : `${result}${result && !result.endsWith('\n') ? '\n' : ''}${lenses}${lenses ? '\n' : ''}`;
}
function updateLenses(text, lenses, requireHeading = false) {
  const re = /(^#{1,6} Lenses[ \t]*\r?\n)([\s\S]*?)(?=^#{1,6} |$(?![\s\S]))/m;
  if (re.test(text)) return text.replace(re, (_, heading, section) => heading + replaceLenses(section, lenses));
  return requireHeading ? `${text}${text.endsWith('\n') ? '' : '\n'}\n## Lenses\n${lenses}${lenses ? '\n' : ''}` : replaceLenses(text, lenses);
}
const trackingLine = /^[ \t\v\f]*tracking(?:[ \t\v\f]*[:=]|[ \t\v\f]+(?:on|off)(?:[ \t\v\f]|#|$)).*$/m;
function parse(text, lensText) {
  const values = Object.fromEntries(names.map((key) => [key, text.match(new RegExp(`^${key}: ([^\\n]*)$`, 'm'))?.[1] ?? '']));
  if (/^routing: on$/m.test(text)) values.routing = 'on';
  const tracking = text.split('\n').filter((line) => trackingLine.test(line));
  values.tracking = tracking.length ? (tracking.length === 1 && tracking[0] === 'tracking: on' ? 'on' : 'off') : (values.routing === 'on' ? 'on' : 'off');
  values.lenses = lensText !== null ? lensSection(lensText.replace(/\r/g, '')).split('\n').filter((line) => /^\s*[-*] [^:]+: .+$/.test(line)).join('\n') : (text.match(/^#{1,6} Lenses[ \t]*\r?\n([\s\S]*?)(?=^#{1,6} |$(?![\s\S]))/m)?.[1] ?? '').split('\n').filter((line) => /^[ \t]*[-*] [^:]+: .+$/.test(line)).join('\n');
  return values;
}
function update(text, values, oldValues) {
  if ('routing' in values && !('tracking' in values) && !trackingLine.test(text)) values = { ...values, tracking: oldValues.tracking };
  for (const [key, value] of Object.entries(values)) {
    if (key === 'lenses') continue;
    const pattern = key === 'tracking' ? trackingLine.source : `^${key}:.*`;
    const re = new RegExp(pattern + '(?:\\n|$)', ['routing', 'tracking'].includes(key) ? 'gm' : 'm');
    let line = value ? `${key}: ${value}\n` : '';
    text = text.replace(re, () => { const first = line; line = ''; return first; });
    if (line) text += (text && !text.endsWith('\n') ? '\n' : '') + line;
  }
  return text;
}

export function repoSettings(A, script) {
  async function command(cmd, args, cwd, input) {
    const result = await A.exec(cmd, args, { cwd, input });
    if (result.code !== 0) throw new Error((result.stderr || result.stdout || `${cmd} failed`).trim());
    return result.stdout ?? '';
  }
  const git = (cwd, ...args) => command('git', args, cwd);
  const gh = (cwd, ...args) => command('gh', args, cwd);
  async function identity(cwd, slug) {
    await gh(cwd, 'api', 'user');
    const repo = JSON.parse(await gh(cwd, 'repo', 'view', ...(slug ? [slug] : []), '--json', 'nameWithOwner,defaultBranchRef,url'));
    if (!slugPattern.test(repo.nameWithOwner ?? '') || !repo.defaultBranchRef?.name || !/^https:\/\/github\.com\//.test(repo.url ?? '')) throw new Error('GitHub repository could not be verified.');
    if (slug && repo.nameWithOwner.toLowerCase() !== slug.toLowerCase()) throw new Error('GitHub repository does not match the requested repository.');
    return { slug: repo.nameWithOwner, base: repo.defaultBranchRef.name };
  }
  async function inspect({ path, slug, clone = false }) {
    if (typeof path !== 'string' || !isAbsolute(path)) throw new Error('Choose an absolute path.');
    if (clone) {
      if (!slugPattern.test(slug ?? '')) throw new Error('Enter a GitHub repository as owner/name.');
      if (await exists(path)) throw new Error('The destination already exists.');
      const parent = await realpath(dirname(path));
      return { ...await identity(parent, slug), path: join(parent, basename(path)) };
    }
    const root = (await git(path, 'rev-parse', '--show-toplevel')).trim();
    if (await realpath(path) !== await realpath(root)) throw new Error('Choose the root of the checkout.');
    const remote = (await git(root, 'config', '--get', 'remote.origin.url')).trim();
    const match = /^(?:https:\/\/github\.com\/|git@github\.com:)([A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+?)(?:\.git)?\/?$/.exec(remote);
    if (!match) throw new Error('The origin remote must be a GitHub repository.');
    const info = await identity(root, match[1]);
    if (slug && slug.toLowerCase() !== info.slug.toLowerCase()) throw new Error('The checkout belongs to another repository.');
    const worktrees = await git(root, 'worktree', 'list', '--porcelain');
    const main = worktrees.match(/^worktree (.+)$/m)?.[1] ?? root;
    return { ...info, path: await realpath(main) };
  }
  async function clone({ slug, path }) {
    const target = await inspect({ slug, path, clone: true });
    await gh(dirname(target.path), 'repo', 'clone', target.slug, target.path);
    return inspect({ path: target.path, slug: target.slug });
  }
  async function state(path) {
    const info = await inspect({ path });
    const worktrees = await git(info.path, 'worktree', 'list', '--porcelain');
    const main = worktrees.match(/^worktree (.+)$/m)?.[1] ?? info.path;
    const source = (await command('bash', [script, '--source'], info.path)).trim();
    let ref = (await command('bash', [script, '--base'], info.path)).trim();
    if (ref.endsWith('/HEAD')) ref = (await git(info.path, 'symbolic-ref', ref)).trim();
    const commit = ref ? (await git(info.path, 'rev-parse', ref)).trim() : '';
    const split = source.indexOf(':'), sourceRef = split < 0 ? '' : source.slice(0, split), file = split < 0 ? '.claude/dev-loop.md' : source.slice(split + 1);
    const raw = source ? await command('bash', [script, '--raw'], info.path) : null;
    const text = raw?.replace(/\r/g, '') ?? '';
    const lensFile = 'docs/review-lenses.md';
    let lenses = null, sharedLenses = false;
    if (commit && await git(info.path, 'ls-tree', commit, '--', lensFile)) {
      lenses = await git(info.path, 'show', `${commit}:${lensFile}`);
      sharedLenses = true;
    }
    if (lenses === null) lenses = await missing(join(info.path, lensFile));
    const shared = !!sourceRef;
    return { ...info, main, source, sourceRef, file, ref, commit, raw, text, lenses, shared, sharedLenses, values: parse(text, lenses), version: digest([info.slug, info.path, info.base, source, ref, commit, raw, lenses]) };
  }
  async function read(path) {
    const { version, source, shared, sharedLenses, values, ref, file, slug, path: root } = await state(path);
    const base = ref.replace(/^refs\/remotes\/origin\//, '');
    const prs = base ? JSON.parse(await gh(root, 'pr', 'list', '--repo', slug, '--state', 'open', '--base', base, '--limit', '1000', '--json', 'headRefName,url')) : [];
    const pending = prs.find((pr) => pr.headRefName.startsWith('forge/settings-'))?.url;
    return { version, configured: !!source, shared, sharedLenses, values, base, file, ...(pending ? { pending } : {}) };
  }
  async function safePath(root, file) {
    const target = join(root, file);
    for (const part of [dirname(target), target]) if ((await exists(part))?.isSymbolicLink()) throw new Error('Settings cannot be written through a symbolic link.');
    return target;
  }
  async function save({ path, version, values, share }) {
    validate(values);
    const current = await state(path);
    if (current.version !== version) throw stale();
    if (current.shared && !share) throw new Error('These settings are shared; save them through a pull request.');
    if (current.sharedLenses && 'lenses' in values && !share) throw new Error('Review lenses are shared; save them through a pull request.');
    const original = share && !current.shared ? '# dev loop\n' : current.text || '# dev loop\n';
    const changes = share && !current.shared ? { ...Object.fromEntries(names.filter((key) => current.text.match(new RegExp(`^${key}: `, 'm'))).map((key) => [key, current.values[key]])), ...(current.lenses === null && current.values.lenses ? { lenses: current.values.lenses } : {}), ...values } : values;
    const newText = update(original, changes, current.values);
    const lensInFile = 'lenses' in values && current.lenses !== null;
    const lensText = lensInFile && (!share || current.sharedLenses) ? current.lenses : '';
    const newLenses = lensInFile ? updateLenses(lensText.replace(/\r/g, ''), values.lenses).replace(/\n/g, lensText.includes('\r\n') ? '\r\n' : '\n') : '';
    const text = 'lenses' in changes && !lensInFile ? updateLenses(newText, changes.lenses, true) : newText;
    const writeSettings = Object.keys(values).some((key) => key !== 'lenses') || !lensInFile;
    const target = await safePath(current.main, current.file);
    const lensTarget = lensInFile ? await safePath(current.main, 'docs/review-lenses.md') : null;
    const exclude = (await git(current.path, 'rev-parse', '--git-path', 'info/exclude')).trim();
    const excludePath = resolve(current.path, exclude);
    if ((await exists(excludePath))?.isSymbolicLink()) throw new Error('The local exclude file is a symbolic link.');
    const oldExclude = await missing(excludePath) ?? '';
    const personal = share ? [] : [...(writeSettings ? [current.file] : []), ...(lensTarget ? ['docs/review-lenses.md'] : [])];
    const additions = ['.claude/worktrees/', '.claude/dispatch-log.md', ...personal].filter((f) => !oldExclude.split('\n').includes(`/${f}`));
    if (additions.length) await appendFile(excludePath, '\n' + additions.map((f) => `/${f}\n`).join(''));
    if (!share) {
      if (writeSettings && await exists(target) && !current.source) throw new Error('An existing settings file would be overwritten.');
      if (lensTarget && !current.sharedLenses && (await A.exec('git', ['ls-files', '--error-unmatch', '--', ':(icase)docs/review-lenses.md'], { cwd: current.path })).code === 0) throw new Error('The review lenses file is tracked on this checkout.');
      if (writeSettings) await mkdir(dirname(target), { recursive: true });
      if ((await state(path)).version !== version) throw stale();
      for (const file of personal) {
        if ((await A.exec('git', ['check-ignore', '-q', '--', file], { cwd: current.path })).code !== 0) {
          const message = `Git may show private changes in ${dirname(file)}. Check the repo’s ignore rules before saving.`;
          throw Object.assign(new Error(message), { publicMessage: message });
        }
      }
      async function publish(path, content, expected) {
        const result = await A.writeText(path, content, expected, dirname(excludePath));
        if (result.concurrent || result.warning) {
          const message = `Check the saved settings in ${path}.` + (result.recovery ? ` The previous file is at ${result.recovery}.` : '');
          throw Object.assign(new Error(message), { publicMessage: message });
        }
      }
      if (writeSettings) await publish(target, current.raw?.includes('\r\n') ? text.replace(/\n/g, '\r\n') : text, current.raw);
      if (lensTarget) await publish(lensTarget, newLenses, current.lenses);
      return {};
    }
    if (!current.ref.startsWith('refs/remotes/origin/') || current.ref === 'refs/remotes/origin/HEAD') throw new Error('The reader does not use a publishable origin branch.');
    const base = current.ref.slice('refs/remotes/origin/'.length);
    await git(current.path, 'fetch', 'origin', base);
    if ((await git(current.path, 'rev-parse', current.ref)).trim() !== current.commit) throw stale();
    const temp = await mkdtemp(join(tmpdir(), 'forge-settings-'));
    const index = join(temp, 'index');
    const indexed = (...args) => command('env', [`GIT_INDEX_FILE=${index}`, 'git', ...args], current.path);
    try {
      await indexed('read-tree', current.commit);
      const add = async (file, content) => {
        const oid = (await command('git', ['hash-object', '-w', '--stdin'], current.path, content)).trim();
        await indexed('update-index', '--add', '--cacheinfo', `100644,${oid},${file}`);
      };
      if (writeSettings) await add(current.file, text);
      if (lensInFile) await add('docs/review-lenses.md', newLenses);
      const tree = (await indexed('write-tree')).trim();
      const commit = (await command('git', ['commit-tree', tree, '-p', current.commit, '-m', 'Update Forge settings'], current.path)).trim();
      const branch = `forge/settings-${randomBytes(6).toString('hex')}`;
      await git(current.path, 'push', 'origin', `${commit}:refs/heads/${branch}`);
      try {
        const pr = (await gh(current.path, 'pr', 'create', '--repo', current.slug, '--base', base, '--head', branch, '--title', 'Update Forge settings', '--body', 'Update repository settings.')).trim();
        return { pr, branch };
      } catch { const pr = `https://github.com/${current.slug}/compare/${encodeURIComponent(base)}...${encodeURIComponent(branch)}?expand=1`; throw Object.assign(new Error('The branch was pushed, but the pull request could not be created.'), { pr }); }
    } finally { await rm(temp, { recursive: true, force: true }); }
  }
  return { inspect, clone, read, save };
}
