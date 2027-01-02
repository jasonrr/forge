import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chmod, mkdtemp, mkdir, writeFile, readFile, rm, symlink, realpath } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { nodeAdapter, run } from './adapter.js';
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
  const A = { ...nodeAdapter(), home: () => dir, exec: async (cmd, args, opts = {}) => {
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
  return { dir, root, git, A, api: repoSettings(A, script) };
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

test('routing and tracking edits agree with hooks even with duplicate and malformed declarations', async (t) => {
  const { root, api } = await fixture(t);
  const file = join(root, '.claude/dev-loop.md');
  await mkdir(join(root, '.claude'));
  await writeFile(file, 'routing: off\nrouting: on\nkeep this\n');
  const before = await api.read(root);
  assert.equal(before.values.routing, 'on');
  assert.equal(before.values.tracking, 'on');
  await api.save({ path: root, version: before.version, values: { routing: 'off' } });
  assert.equal(await readFile(file, 'utf8'), 'routing: off\nkeep this\ntracking: on\n');
  await writeFile(file, 'tracking=off\n  tracking on#old\ntracking: off\ntracking: on\ntracking notes\n');
  const after = await api.read(root);
  assert.equal(after.values.tracking, 'off');
  await api.save({ path: root, version: after.version, values: { tracking: 'on' } });
  assert.equal(await readFile(file, 'utf8'), 'tracking: on\ntracking notes\n');
  assert.equal((await run('bash', [resolve('hooks/tracking.sh')], { cwd: root })).code, 0);
});

test('personal settings and lenses check the exact original at publication and ignore recovery files', async (t) => {
  const { root, git, api, A } = await fixture(t);
  await writeFile(join(root, '.gitignore'), '!/.claude/.forge-save-??????/\n!/docs/.forge-save-??????/\n');
  await git('add', '.gitignore'); await git('commit', '-m', 'override local ignore rules');
  for (const [name, values] of [['.claude/dev-loop.md', { mode: 'auto' }], ['docs/review-lenses.md', { lenses: '- new: Check.' }]]) {
    const file = join(root, name);
    await mkdir(join(root, name.split('/')[0]));
    await writeFile(file, '# private\r\n');
    const { version } = await api.read(root);
    const write = A.writeText;
    A.writeText = async (...args) => {
      assert.equal(args[2], '# private\r\n');
      await writeFile(file, 'concurrent edit');
      return write(...args);
    };
    await assert.rejects(api.save({ path: root, version, values }), { code: 'STALE' });
    assert.equal(await readFile(file, 'utf8'), 'concurrent edit');
    A.writeText = async (...args) => {
      const result = await write(...args);
      assert.match(result.recovery, /\/\.git\/info\/\.forge-save-[^/]+\/previous.md$/);
      assert.equal(await readFile(result.recovery, 'utf8'), 'concurrent edit');
      return result;
    };
    await api.save({ path: root, version: (await api.read(root)).version, values });
    A.writeText = write;
    assert.equal((await git('status', '--porcelain', '-uall')).stdout, '');
  }
});

test('concurrent publication reports where to recover the displaced version', async (t) => {
  const { root, api, A } = await fixture(t);
  A.writeText = async () => ({ concurrent: true, recovery: '/tmp/previous.md' });
  await assert.rejects(api.save({ path: root, version: (await api.read(root)).version, values: { mode: 'auto' } }),
    { publicMessage: /\/tmp\/previous.md/ });
});

test('a repository ignore exception cannot expose personal settings', async (t) => {
  const { root, api, git } = await fixture(t);
  await writeFile(join(root, '.gitignore'), '!/.claude/dev-loop.md\n');
  await git('add', '.gitignore');
  await assert.rejects(api.save({ path: root, version: (await api.read(root)).version, values: { mode: 'auto' } }), /ignore/);
  await assert.rejects(readFile(join(root, '.claude/dev-loop.md')), { code: 'ENOENT' });
});

test('unreadable personal settings are never offered for editing', async (t) => {
  const { root, api } = await fixture(t);
  await mkdir(join(root, '.claude'));
  const file = join(root, '.claude/dev-loop.md');
  await writeFile(file, 'private', { mode: 0o200 });
  try { await assert.rejects(api.read(root)); } finally { await chmod(file, 0o600); }
  assert.equal(await readFile(file, 'utf8'), 'private');
});

test('a tracked blob read failure cannot produce an empty settings form', async (t) => {
  const { root, api, A, dir } = await fixture(t, true);
  await writeFile(join(dir, 'git'), '#!/bin/sh\nif [ "$1 $2" = "cat-file blob" ]; then exit 1; fi\nPATH="${PATH#*:}" exec git "$@"\n', { mode: 0o700 });
  const exec = A.exec;
  A.exec = (cmd, args, opts) => cmd === 'bash' ? run('env', ['PATH=' + dir + ':' + process.env.PATH, cmd, ...args], opts) : exec(cmd, args, opts);
  await assert.rejects(api.read(root));
});

test('a missing tracked blob is not mistaken for missing settings', async (t) => {
  const { root, api, git } = await fixture(t, true);
  const oid = (await git('rev-parse', 'HEAD:.claude/dev-loop.md')).stdout.trim();
  await rm(join(root, '.git/objects', oid.slice(0, 2), oid.slice(2)));
  await assert.rejects(api.read(root));
});

test('a failed shared review lenses read cannot fall back to personal text', async (t) => {
  const { root, api, git, A } = await fixture(t);
  await mkdir(join(root, 'docs'));
  await writeFile(join(root, 'docs/review-lenses.md'), '- safety: Check changes.\n');
  await git('add', 'docs/review-lenses.md'); await git('commit', '-m', 'lenses'); await git('push');
  const exec = A.exec;
  A.exec = (cmd, args, opts) => cmd === 'git' && args[0] === 'show' ? { code: 1 } : exec(cmd, args, opts);
  await assert.rejects(api.read(root));
});

test('model selectors with nested providers and aliases round trip', async (t) => {
  const { root, api } = await fixture(t);
  const before = await api.read(root);
  const values = { 'pi-models': 'opus=openrouter/~anthropic/claude-opus-latest', 'omp-models': 'sonnet=openrouter/vendor/model' };
  await api.save({ path: root, version: before.version, values, share: false });
  const after = await api.read(root);
  assert.equal(after.values['pi-models'], values['pi-models']);
  assert.equal(after.values['omp-models'], values['omp-models']);
});

test('start defaults round trip, clear and reject invalid values', async (t) => {
  const { root, api } = await fixture(t);
  let state = await api.read(root);
  await api.save({ path: root, version: state.version, values: { 'start-harness': 'codex', 'start-place': 'forge' }, share: false });
  state = await api.read(root);
  assert.equal(state.values['start-harness'], 'codex');
  assert.equal(state.values['start-place'], 'forge');
  await assert.rejects(api.save({ path: root, version: state.version, values: { 'start-place': 'sandboxed' }, share: false }), /Invalid/);
  await api.save({ path: root, version: state.version, values: { 'start-harness': '', 'start-place': '' }, share: false });
  state = await api.read(root);
  assert.equal(state.values['start-harness'], '');
  assert.equal(state.values['start-place'], '');
});

test('shared start defaults are published and invalid harnesses are rejected', async (t) => {
  const { root, api, git } = await fixture(t, true);
  const before = await api.read(root);
  await assert.rejects(api.save({ path: root, version: before.version, values: { 'start-harness': 'unknown' }, share: true }), /Invalid start-harness/);
  const result = await api.save({ path: root, version: before.version, values: { 'start-harness': 'pi', 'start-place': 'terminal' }, share: true });
  const text = (await git('show', `refs/remotes/origin/${result.branch}:.claude/dev-loop.md`)).stdout;
  assert.match(text, /^start-harness: pi$/m);
  assert.match(text, /^start-place: terminal$/m);
});
