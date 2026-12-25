import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, mkdir, writeFile, readFile, rm, symlink, realpath } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { run } from './adapter.js';
import { repoSettings } from './repo-settings.js';

const script = resolve('hooks/dev-loop.sh');
async function fixture(t, shared = false, options = {}) {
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
      if (args[0] === 'repo' && args[1] === 'view') return { code: 0, stdout: JSON.stringify({ nameWithOwner: options.slug ?? 'owner/repo', defaultBranchRef: { name: 'trunk' }, url: 'https://github.com/owner/repo' }), stderr: '' };
      if (args[0] === 'pr' && args[1] === 'list') { assert.equal(args[args.indexOf('--limit') + 1], '1000'); return { code: 0, stdout: JSON.stringify(options.pending ?? []), stderr: '' }; }
      if (args[0] === 'pr' && args[1] === 'create') return options.failPr ? { code: 1, stdout: '', stderr: 'secret command details' } : { code: 0, stdout: 'https://github.com/owner/repo/pull/1\n', stderr: '' };
      if (args[0] === 'repo' && args[1] === 'clone') {
        const result = await run('git', ['clone', '-b', 'main', remote, args[3]]);
        await run('git', ['remote', 'set-url', 'origin', 'https://github.com/owner/repo.git'], { cwd: args[3] });
        return result;
      }
      throw new Error(`Unexpected gh call: ${args.join(' ')}`);
    }
    return run(cmd, args, opts);
  } };
  return { dir, root, git, api: repoSettings(A, script) };
}

test('personal settings preserve unrelated text and detect stale versions', async (t) => {
  const { root, api, git } = await fixture(t);
  const info = await api.inspect({ path: root });
  assert.equal(info.slug, 'owner/repo'); assert.equal(info.base, 'trunk');
  const before = await api.read(root);
  assert.equal(before.configured, false);
  await api.save({ path: root, version: before.version, values: { routing: 'off', tracking: 'on', mode: 'auto' }, share: false });
  const after = await api.read(root);
  assert.equal(after.configured, true);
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


test('personal saves exclude scratch entries', async (t) => {
  const { root, api, git } = await fixture(t);
  const before = await api.read(root);
  await api.save({ path: root, version: before.version, values: { mode: 'auto' }, share: false });
  const exclude = (await git('rev-parse', '--git-path', 'info/exclude')).stdout.trim();
  const text = await readFile(join(root, exclude), 'utf8');
  assert.match(text, /\/\.claude\/worktrees\//); assert.match(text, /\/\.claude\/dispatch-log\.md/);
});

test('read reports an open settings PR for the reader base', async (t) => {
  const { root, api } = await fixture(t, true, { pending: [
    { headRefName: 'other', url: 'https://github.com/owner/repo/pull/1' },
    { headRefName: 'forge/settings-abc', url: 'https://github.com/owner/repo/pull/2' }
  ] });
  assert.equal((await api.read(root)).pending, 'https://github.com/owner/repo/pull/2');
});

test('clone checks destination and returns the inspected checkout', async (t) => {
  const { dir, api } = await fixture(t);
  const path = join(dir, 'clone');
  const result = await api.clone({ slug: 'owner/repo', path });
  assert.equal(result.slug, 'owner/repo'); assert.equal(result.path, await realpath(path));
  await assert.rejects(api.clone({ slug: 'owner/repo', path }), /already exists/);
});

test('PR failure supplies a recovery URL without exposing command output', async (t) => {
  const { root, api } = await fixture(t, true, { failPr: true });
  const before = await api.read(root);
  await assert.rejects(api.save({ path: root, version: before.version, values: { mode: 'auto' }, share: true }), (error) => {
    assert.match(error.pr, /^https:\/\/github\.com\/owner\/repo\/compare\/main\.\.\./);
    assert.doesNotMatch(error.message, /secret command details/); return true;
  });
});

test('editing existing shared lenses alone does not create dev-loop settings', async (t) => {
  const { root, api, git } = await fixture(t);
  await mkdir(join(root, 'docs')); await writeFile(join(root, 'docs/review-lenses.md'), '# Review\n\n- old: Check old.\n');
  await git('add', 'docs/review-lenses.md'); await git('commit', '-m', 'lenses'); await git('push');
  const before = await api.read(root);
  const result = await api.save({ path: root, version: before.version, values: { lenses: '- new: Check new.' }, share: true });
  assert.notEqual((await git('cat-file', '-e', `refs/remotes/origin/${result.branch}:.claude/dev-loop.md`)).code, 0);
});

test('dev-loop lens edits preserve other Markdown sections and their lists', async (t) => {
  const { root, api, git } = await fixture(t, true);
  await writeFile(join(root, '.claude/dev-loop.md'), '# settings\n\n## Lenses\n- old: Old check.\n\n## Notes\n- keep: Other list.\n');
  await git('add', '.claude/dev-loop.md'); await git('commit', '-m', 'notes'); await git('push');
  const before = await api.read(root);
  const result = await api.save({ path: root, version: before.version, values: { lenses: '- new: New check.' }, share: true });
  const text = (await git('show', `refs/remotes/origin/${result.branch}:.claude/dev-loop.md`)).stdout;
  assert.match(text, /## Notes\n- keep: Other list\./); assert.match(text, /- new: New check\./);
});


test('inline lens updates preserve subsequent settings and other section lists', async (t) => {
  const { root, api, git } = await fixture(t, true);
  await writeFile(join(root, '.claude/dev-loop.md'), 'routing: on\n## Lenses\n- old: Old check.\ntracking: off\n## Notes\n- keep: Other list.\n');
  await git('add', '.claude/dev-loop.md'); await git('commit', '-m', 'inline'); await git('push');
  const before = await api.read(root);
  const result = await api.save({ path: root, version: before.version, values: { lenses: '- new: New check.' }, share: true });
  const text = (await git('show', `refs/remotes/origin/${result.branch}:.claude/dev-loop.md`)).stdout;
  assert.match(text, /tracking: off/); assert.match(text, /- keep: Other list/);
});

test('publishing personal settings includes known values but not unrelated text', async (t) => {
  const { root, api, git } = await fixture(t);
  await mkdir(join(root, '.claude')); await writeFile(join(root, '.claude/dev-loop.md'), 'routing: on\ntracking: off\nprivate: secret\n');
  const before = await api.read(root);
  const result = await api.save({ path: root, version: before.version, values: { mode: 'auto' }, share: true });
  const text = (await git('show', `refs/remotes/origin/${result.branch}:.claude/dev-loop.md`)).stdout;
  assert.match(text, /routing: on/); assert.match(text, /tracking: off/); assert.doesNotMatch(text, /private/);
});

test('never overwrite lenses tracked on the checkout but absent on the reader base', async (t) => {
  const { root, api, git } = await fixture(t);
  await git('checkout', '-b', 'topic'); await mkdir(join(root, 'docs'));
  await writeFile(join(root, 'docs/review-lenses.md'), '- old: Tracked.\n');
  await git('add', 'docs/review-lenses.md'); await git('commit', '-m', 'topic lenses');
  const before = await api.read(root);
  await assert.rejects(api.save({ path: root, version: before.version, values: { lenses: '- new: New.' }, share: false }), /tracked/);
  assert.equal(await readFile(join(root, 'docs/review-lenses.md'), 'utf8'), '- old: Tracked.\n');
});

test('shared saves also exclude scratch entries locally', async (t) => {
  const { root, api, git } = await fixture(t, true);
  const before = await api.read(root);
  await api.save({ path: root, version: before.version, values: { mode: 'auto' }, share: true });
  const exclude = (await git('rev-parse', '--git-path', 'info/exclude')).stdout.trim();
  const text = await readFile(join(root, exclude), 'utf8');
  assert.match(text, /\/\.claude\/worktrees\//); assert.match(text, /\/\.claude\/dispatch-log\.md/);
});

test('lens editing preserves lists after nested headings and supports CRLF', async (t) => {
  const { root, api, git } = await fixture(t, true);
  await writeFile(join(root, '.claude/dev-loop.md'), 'routing: on\r\n# Lenses\r\n- old: Old check.\r\n## Notes\r\n- keep: Other list.\r\n');
  await git('add', '.claude/dev-loop.md'); await git('commit', '-m', 'nested notes'); await git('push');
  const before = await api.read(root);
  assert.equal(before.values.lenses, '- old: Old check.');
  const result = await api.save({ path: root, version: before.version, values: { lenses: '- new: New check.' }, share: true });
  const text = (await git('show', `refs/remotes/origin/${result.branch}:.claude/dev-loop.md`)).stdout;
  assert.match(text, /- new: New check/); assert.match(text, /## Notes\n- keep: Other list/);
});

test('publishing personal inline lenses retains them without private prose', async (t) => {
  const { root, api, git } = await fixture(t);
  await mkdir(join(root, '.claude')); await writeFile(join(root, '.claude/dev-loop.md'), 'routing: off\nprivate: secret\n## Lenses\n- correctness: Check errors.\n## Notes\n- private: secret\n');
  const before = await api.read(root);
  const result = await api.save({ path: root, version: before.version, values: { mode: 'auto' }, share: true });
  const text = (await git('show', `refs/remotes/origin/${result.branch}:.claude/dev-loop.md`)).stdout;
  assert.match(text, /- correctness: Check errors/); assert.doesNotMatch(text, /private|secret/);
});

test('tracked lens protection is case insensitive', async (t) => {
  const { root, api, git } = await fixture(t);
  await git('checkout', '-b', 'topic'); await mkdir(join(root, 'docs'));
  await writeFile(join(root, 'docs/Review-Lenses.md'), '- old: Tracked.\n');
  await git('add', 'docs/Review-Lenses.md'); await git('commit', '-m', 'topic lenses');
  await writeFile(join(root, 'docs/review-lenses.md'), '- local: Personal.\n');
  const before = await api.read(root);
  await assert.rejects(api.save({ path: root, version: before.version, values: { lenses: '- new: New.' }, share: false }), /tracked/);
});


test('CRLF lens documents preserve unrelated sections', async (t) => {
  const { root, api, git } = await fixture(t, true);
  await mkdir(join(root, 'docs')); await writeFile(join(root, 'docs/review-lenses.md'), '## Lenses\r\n- old: Check old.\r\n## Notes\r\n- keep: Untouched.\r\n');
  await git('add', 'docs/review-lenses.md'); await git('commit', '-m', 'CRLF lenses'); await git('push');
  const before = await api.read(root); assert.equal(before.values.lenses, '- old: Check old.');
  const result = await api.save({ path: root, version: before.version, values: { lenses: '- new: Check new.' }, share: true });
  const text = (await git('show', `refs/remotes/origin/${result.branch}:docs/review-lenses.md`)).stdout;
  assert.match(text, /## Notes\r?\n- keep: Untouched\./); assert.match(text, /- new: Check new\./);
});

test('a checkout pointing at another remote invalidates an earlier read', async (t) => {
  const options = {};
  const { api, root, git } = await fixture(t, false, options);
  const before = await api.read(root);
  options.slug = 'someone/repo';
  await git('remote', 'set-url', 'origin', 'https://github.com/someone/repo.git');
  assert.notEqual((await api.read(root)).version, before.version);
});
