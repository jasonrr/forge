import test, { after } from 'node:test';
import { mkdtempSync, mkdirSync, realpathSync, symlinkSync, renameSync, rmSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import assert from 'node:assert/strict';
import { checkoutSettlement } from './tmux-settlement.mjs';

const root = realpathSync(mkdtempSync(join(tmpdir(), 'forge-settlement-paths-')));
const cwd = join(root, 'worker');
const elsewhere = join(root, 'elsewhere');
const alias = join(root, 'alias');
const nested = join(cwd, 'nested');
const nestedAlias = join(root, 'nested-alias');
const prefixSibling = cwd + '-other';
mkdirSync(cwd);
mkdirSync(elsewhere);
mkdirSync(nested);
mkdirSync(prefixSibling);
symlinkSync(cwd, alias);
symlinkSync(nested, nestedAlias);
after(() => rmSync(root, {recursive: true}));
const worker = '12345678-1234-1234-1234-123456789abc';
const other = '12345678-1234-1234-1234-123456789abd';
const thread = (id, overrides = {}) => ({
  id, cwd, status: { type: 'idle' }, turns: [{ status: 'completed' }], ...overrides,
});

function native({ rows = [thread(worker)], reads = rows, loaded = [worker], repeat = false } = {}) {
  const calls = [];
  return [async (method, params) => {
    calls.push([method, params]);
    if (method === 'thread/list') {
      assert.equal(params.cwd, cwd);
      assert.deepEqual(params.modelProviders, []);
      assert.equal(params.sourceKinds.length, 10);
      if (params.archived) return { data: [], nextCursor: null };
      if (!params.cursor && rows.length > 1) return { data: rows.slice(0, 1), nextCursor: 'next' };
      return { data: rows.slice(params.cursor ? 1 : 0), nextCursor: repeat ? 'next' : null };
    }
    if (method === 'thread/loaded/list') return { data: loaded, nextCursor: null };
    if (method === 'thread/read') return { thread: reads.find(row => row.id === params.threadId) };
    assert.fail('unexpected native method ' + method);
  }, calls];
}

test('reads complete checkout pages, both archive states, loaded IDs and exact turns', async () => {
  const [request, calls] = native({rows: [thread(worker), thread(other, {status: {type: 'notLoaded'}})]});
  assert.equal(await checkoutSettlement(request, cwd, worker), 2);
  assert.equal(calls.filter(([m]) => m === 'thread/list').length, 3);
  for (const id of [worker, other]) {
    assert.ok(calls.some(([m, p]) => m === 'thread/read' && p.threadId === id && p.includeTurns === true));
  }
});

test('refuses incomplete, mismatched, active, erroneous or nonterminal evidence', async () => {
  for (const bad of [
    { rows: [] }, { rows: [thread(other)] }, { rows: [thread(worker, {cwd: elsewhere})] },
    { rows: [thread(worker, {status: {type: 'active'}})] },
    { rows: [thread(worker, {status: {type: 'systemError'}})] },
    { reads: [thread(worker, {status: undefined})] },
    { reads: [thread(worker, {turns: []})] },
    { reads: [thread(worker, {turns: [{status: 'inProgress'}]})] },
    { rows: [thread(worker), thread(other)], repeat: true },
    { rows: [thread(worker)], loaded: [worker, other], reads: [thread(worker), thread(other, {status: {type: 'active'}})] },
    { rows: [thread(worker)], loaded: [worker, other] },
  ]) {
    const [request] = native(bad);
    await assert.rejects(checkoutSettlement(request, cwd, worker));
  }
});

test('ignores unrelated loaded thread only after reading its exact checkout', async () => {
  const [request] = native({
    loaded: [worker, other],
    reads: [thread(worker), thread(other, {cwd: elsewhere, status: {type: 'active'}})],
  });
  assert.equal(await checkoutSettlement(request, cwd, worker), 1);
});

test('refuses alias-equivalent loaded work and unresolved active checkout', async () => {
  for (const candidate of [alias, join(root, 'missing')]) {
    const [request] = native({
      loaded: [worker, other],
      reads: [thread(worker), thread(other, {cwd: candidate, status: {type: 'active'}})],
    });
    await assert.rejects(checkoutSettlement(request, cwd, worker));
  }
  const [request] = native({
    loaded: [worker, other],
    reads: [thread(worker), thread(other, {cwd: alias})],
  });
  await assert.rejects(checkoutSettlement(request, cwd, worker));
});

test('normalizes checkout input and permits an unrelated inactive missing checkout', async () => {
  const [request] = native({
    loaded: [worker, other],
    reads: [thread(worker), thread(other, {cwd: join(root, 'missing'), status: {type: 'notLoaded'}})],
  });
  assert.equal(await checkoutSettlement(request, alias, worker), 1);
});

test('refuses loaded activity in checkout descendants and their aliases', async () => {
  for (const candidate of [nested, nestedAlias]) {
    const [request] = native({
      loaded: [worker, other],
      reads: [thread(worker), thread(other, {cwd: candidate, status: {type: 'active'}})],
    });
    await assert.rejects(checkoutSettlement(request, cwd, worker));
  }
  const [request] = native({
    loaded: [worker, other],
    reads: [thread(worker), thread(other, {cwd: prefixSibling, status: {type: 'active'}})],
  });
  assert.equal(await checkoutSettlement(request, cwd, worker), 1);
});

test('refuses if the checkout directory changes during the native reads', async () => {
  const previous = cwd + '-previous';
  const [request] = native();
  try {
    await assert.rejects(checkoutSettlement(async (method, params) => {
      const reply = await request(method, params);
      if (method === 'thread/read' && params.includeTurns) {
        renameSync(cwd, previous);
        mkdirSync(cwd);
      }
      return reply;
    }, cwd, worker));
  } finally {
    if (existsSync(previous)) {
      rmSync(cwd, {recursive: true});
      renameSync(previous, cwd);
    }
  }
});

test('refuses if the supplied checkout alias is retargeted during native reads', async () => {
  const [request] = native({
    loaded: [worker, other],
    reads: [thread(worker), thread(other, {cwd: elsewhere, status: {type: 'active'}})],
  });
  try {
    await assert.rejects(checkoutSettlement(async (method, params) => {
      const reply = await request(method, params);
      if (method === 'thread/read' && params.includeTurns) {
        rmSync(alias);
        symlinkSync(elsewhere, alias);
      }
      return reply;
    }, alias, worker));
  } finally {
    rmSync(alias);
    symlinkSync(cwd, alias);
  }
});

test('standalone client sends only initialize, initialized and native reads', async () => {
  const { mkdtemp, writeFile, rm } = await import('node:fs/promises');
  const { join } = await import('node:path');
  const { tmpdir } = await import('node:os');
  const { spawnSync } = await import('node:child_process');
  const packagePath = await mkdtemp(join(tmpdir(), 'forge-ws-stub-'));
  try {
    await writeFile(join(packagePath, 'index.js'), `
      const { EventEmitter } = require('node:events');
      module.exports = class extends EventEmitter {
        constructor(url) {
          super();
          if (url !== 'ws+unix:///tmp/pinned:/') throw Error('wrong socket');
          queueMicrotask(() => this.emit('open'));
        }
        send(data, done) {
          const { id, method, params } = JSON.parse(data);
          let result;
          const thread = ${JSON.stringify(thread(worker))};
          switch (method) {
          case 'initialize': result = {}; break;
          case 'initialized': return;
          case 'thread/list': result = {data: params.archived ? [] : [thread], nextCursor: null}; break;
          case 'thread/loaded/list': result = {data: [thread.id], nextCursor: null}; break;
          case 'thread/read': result = {thread}; break;
          default: throw Error('mutating or unknown RPC');
          }
          if (done) done();
          queueMicrotask(() => this.emit('message', JSON.stringify({id, result})));
        }
        terminate() {}
      };
    `);
    const reader = new URL('./tmux-settlement.mjs', import.meta.url);
    const { fileURLToPath } = await import('node:url');
    const run = client => spawnSync(process.execPath, [fileURLToPath(reader), '/tmp/pinned', cwd, worker, client], {encoding:'utf8', timeout: 2000});
    const result = run(packagePath);
    assert.equal(result.status, 0, result.stderr);
    assert.deepEqual(JSON.parse(result.stdout), {settled: 1});
    assert.equal(run(join(packagePath, 'unavailable')).status, 1);
  } finally {
    await rm(packagePath, { recursive: true });
  }
});
