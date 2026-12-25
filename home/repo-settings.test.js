import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, mkdir, writeFile, readFile, rm, symlink } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { run } from './adapter.js';
import { repoSettings } from './repo-settings.js';

const script = resolve('hooks/dev-loop.sh');
async function fixture(t, shared = false) {
  const dir = await mkdtemp(join(tmpdir(), 'repo-settings-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const root = join(dir, 'repo'), remote = join(dir, 'remote.git');
  await run('git', ['init', '--bare', remote]);
  await run('git', ['init', '-b', 'main', root]);
  const git = (...args) => run('git', args, { cwd: root });
  await git('config', 'user.name', 'Test'); await git('config', 'user.email', 'test@example.com');
  await writeFile(join(root, 'other'), 'original\n');
  if (shared) { await mkdir(join(root, '.claude')); await writeFile(join(root, '.claude/dev-loop.md'), '# settings\nrouting: on\nunknown: keep\n'); }
  await git('add', '.'); await git('commit', '-m', 'initial');
  await git('config', `url.${remote}.insteadOf`, 'https://github.com/owner/repo.git');
  await git('remote', 'add', 'origin', 'https://github.com/owner/repo.git'); await git('push', '-u', 'origin', 'main');
  await git('update-ref', 'refs/remotes/origin/main', 'HEAD');
  const A = { home: () => dir, exec: async (cmd, args, opts = {}) => {
    if (cmd === 'gh') {
      if (args[0] === 'api') return { code: 0, stdout: JSON.stringify({ login: 'tester', id: 1 }), stderr: '' };
      if (args[0] === 'repo' && args[1] === 'view') return { code: 0, stdout: JSON.stringify({ nameWithOwner: 'owner/repo', defaultBranchRef: { name: 'trunk' }, url: 'https://github.com/owner/repo' }), stderr: '' };
      if (args[0] === 'pr' && args[1] === 'create') return { code: 0, stdout: 'https://github.com/owner/repo/pull/1\n', stderr: '' };
    }
    return run(cmd, args, opts);
  } };
  return { root, git, api: repoSettings(A, script) };
}

test('personal settings preserve unrelated text and detect stale versions', async (t) => {
  const { root, api, git } = await fixture(t);
  const info = await api.inspect({ path: root });
  assert.equal(info.slug, 'owner/repo'); assert.equal(info.base, 'trunk');
  const before = await api.read(root);
  await api.save({ path: root, version: before.version, values: { routing: 'off', tracking: 'on', mode: 'auto' }, share: false });
  const after = await api.read(root);
  assert.equal(after.values.tracking, 'on'); assert.equal(after.values.mode, 'auto');
  assert.match((await git('status', '--porcelain')).stdout, /^$/);
  await assert.rejects(api.save({ path: root, version: before.version, values: { mode: 'ask' }, share: false }), { code: 'STALE' });
});

test('shared settings publish from reader branch without staging checkout edits', async (t) => {
  const { root, api, git } = await fixture(t, true);
  await writeFile(join(root, 'other'), 'edited\n');
  const before = await api.read(root);
  assert.equal(before.shared, true); assert.equal(before.values.tracking, 'on');
  const result = await api.save({ path: root, version: before.version, values: { mode: 'auto' }, share: true });
  assert.equal(result.pr, 'https://github.com/owner/repo/pull/1');
  const published = await git('show', `refs/remotes/origin/${result.branch}:.claude/dev-loop.md`);
  assert.match(published.stdout, /unknown: keep/); assert.match(published.stdout, /mode: auto/);
  assert.equal((await git('show', `refs/remotes/origin/${result.branch}:other`)).stdout, 'original\n');
  assert.equal(await readFile(join(root, 'other'), 'utf8'), 'edited\n');
  assert.equal((await git('diff', '--cached', '--name-only')).stdout, '');
});

test('routing changes retain legacy tracking consent', async (t) => {
  const { root, api } = await fixture(t, true);
  const before = await api.read(root);
  const result = await api.save({ path: root, version: before.version, values: { routing: 'off' }, share: true });
  const { git } = await import('./adapter.js').then(() => ({ git: (...args) => run('git', args, { cwd: root }) }));
  const text = (await git('show', `refs/remotes/origin/${result.branch}:.claude/dev-loop.md`)).stdout;
  assert.match(text, /tracking: on/);
});

test('publishing personal settings does not include other private text', async (t) => {
  const { root, api, git } = await fixture(t);
  await mkdir(join(root, '.claude')); await writeFile(join(root, '.claude/dev-loop.md'), 'routing: off\nprivate: secret\n');
  const before = await api.read(root);
  const result = await api.save({ path: root, version: before.version, values: { mode: 'auto' }, share: true });
  const text = (await git('show', `refs/remotes/origin/${result.branch}:.claude/dev-loop.md`)).stdout;
  assert.doesNotMatch(text, /private: secret/); assert.match(text, /mode: auto/);
});

test('linked checkout writes personal settings to the main checkout', async (t) => {
  const { root, api, git } = await fixture(t);
  const linked = `${root}-linked`;
  await git('worktree', 'add', '-b', 'topic', linked);
  const before = await api.read(linked);
  await api.save({ path: linked, version: before.version, values: { mode: 'auto' }, share: false });
  assert.match(await readFile(join(root, '.claude/dev-loop.md'), 'utf8'), /mode: auto/);
  assert.equal((await api.read(linked)).values.mode, 'auto');
});

test('shared review lenses preserve headings and expose their source', async (t) => {
  const { root, api, git } = await fixture(t, true);
  await mkdir(join(root, 'docs')); await writeFile(join(root, 'docs/review-lenses.md'), '# Review lenses\n\nPlease review carefully.\n\n- correctness: Check errors.\n\n## Notes\nKeep this.\n');
  await git('add', 'docs/review-lenses.md'); await git('commit', '-m', 'lenses'); await git('push');
  const before = await api.read(root);
  assert.equal(before.sharedLenses, true); assert.equal(before.base, 'main'); assert.equal(before.file, '.claude/dev-loop.md');
  assert.equal(before.values.lenses, '- correctness: Check errors.');
  const result = await api.save({ path: root, version: before.version, values: { lenses: '- safety: Check changes.' }, share: true });
  const text = (await git('show', `refs/remotes/origin/${result.branch}:docs/review-lenses.md`)).stdout;
  assert.match(text, /Please review carefully/); assert.match(text, /- safety: Check changes\./); assert.match(text, /## Notes\nKeep this/);
});

test('rejects unsafe links and invalid settings', async (t) => {
  const { root, api, git } = await fixture(t);
  const before = await api.read(root);
  await assert.rejects(api.save({ path: root, version: before.version, values: { mode: 'auto\ntracking: on' }, share: false }), /Invalid/);
  await symlink('/tmp', join(root, '.claude'));
  await assert.rejects(api.save({ path: root, version: before.version, values: { mode: 'auto' }, share: false }), /symbolic link/);
  await git('remote', 'set-url', 'origin', '/tmp/not-github');
  await assert.rejects(api.inspect({ path: root }), /GitHub/);
});

test('publishes to the branch named by symbolic origin HEAD', async (t) => {
  const { root, api, git } = await fixture(t, true);
  await git('push', 'origin', 'main:trunk');
  await git('fetch', 'origin', 'trunk');
  await git('symbolic-ref', 'refs/remotes/origin/HEAD', 'refs/remotes/origin/trunk');
  await git('update-ref', '-d', 'refs/remotes/origin/main');
  const before = await api.read(root);
  assert.equal(before.base, 'trunk');
  const result = await api.save({ path: root, version: before.version, values: { mode: 'auto' }, share: true });
  assert.match(result.pr, /pull/);
});

test('refuses a symbolic link for the local exclude file', async (t) => {
  const { root, api, git } = await fixture(t);
  const exclude = (await git('rev-parse', '--git-path', 'info/exclude')).stdout.trim();
  await rm(join(root, exclude)); await symlink('/dev/null', join(root, exclude));
  const before = await api.read(root);
  await assert.rejects(api.save({ path: root, version: before.version, values: { mode: 'auto' }, share: false }), /symbolic link/);
});

test('publishing personal lenses does not include private document text', async (t) => {
  const { root, api, git } = await fixture(t);
  await mkdir(join(root, 'docs')); await writeFile(join(root, 'docs/review-lenses.md'), '# Private\nSecret notes\n- old: private\n');
  const before = await api.read(root);
  const result = await api.save({ path: root, version: before.version, values: { lenses: '- safety: Check changes.' }, share: true });
  const text = (await git('show', `refs/remotes/origin/${result.branch}:docs/review-lenses.md`)).stdout;
  assert.doesNotMatch(text, /Secret notes|Private|private/); assert.match(text, /- safety: Check changes/);
});
