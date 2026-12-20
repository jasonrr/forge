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

test('distinguishes loaded alias activity from unresolved loaded checkout metadata', async () => {
  for (const [candidate, expected] of [[alias, 'loaded checkout activity uncertain'], [join(root, 'missing'), 'loaded checkout unresolved']]) {
    const [request] = native({
      loaded: [worker, other],
      reads: [thread(worker), thread(other, {cwd: candidate, status: {type: 'active'}})],
    });
    await assert.rejects(checkoutSettlement(request, cwd, worker), {message: expected});
  }
  const [request] = native({
    loaded: [worker, other],
    reads: [thread(worker), thread(other, {cwd: alias})],
  });
  await assert.rejects(checkoutSettlement(request, cwd, worker), {message: 'loaded checkout activity uncertain'});
});

test('recorded earlier native shape settles, while unmaterialized loaded metadata refuses despite an idle worker', async () => {
  const peer = '12345678-1234-1234-1234-123456789abe';
  const rows = [thread(worker), thread(other, {cwd: elsewhere, status: {type: 'active'}}), thread(peer, {cwd: elsewhere})];
  const [request] = native({loaded: [worker, other, peer], reads: rows});
  assert.equal(await checkoutSettlement(request, cwd, worker), 1);
  const [incomplete] = native({loaded: [worker, other, peer], reads: [...rows.slice(0, 2), {id: peer, cwd: null, status: {type: 'notLoaded'}}]});
  await assert.rejects(checkoutSettlement(incomplete, cwd, worker), {message: 'loaded metadata unavailable'});
});

test('directly settles an exact checkout idle loaded thread missing from both lists', async () => {
  const original = '12345678-1234-1234-1234-123456789abc-original';
  const peer = '12345678-1234-1234-1234-123456789abc-peer';
  // Same-invocation live shape: one listed worker, four loaded threads, the last idle at exact cwd.
  const reads = [thread(worker), thread(original, {cwd: elsewhere}), thread(peer, {cwd: elsewhere}),
    thread(other, {turns: []})];
  const [base, calls] = native({loaded: [original, peer, worker, other], reads});
  const inspected = [];
  const read = async (method, params) => {
    if (method === 'thread/turns/list') {
      inspected.push(params);
      assert.equal(params.threadId, other);
      return {data: [], nextCursor: null};
    }
    return base(method, params);
  };
  assert.equal(await checkoutSettlement(read, cwd, worker), 2);
  assert.deepEqual(inspected, [{threadId: other, cursor: null}]);
  assert.equal(calls.filter(([method, params]) => method === 'thread/read' && params.threadId === other && !params.includeTurns).length, 2);
});

test('settles only stable exact idle ephemeral metadata for an unlisted thread', async () => {
  const ephemeral = thread(other, {ephemeral: true, turns: []});
  for (const changed of [null, {}, {id: worker}, {cwd: alias}, {cwd: nested},
    {ephemeral: false}, {ephemeral: undefined}, {status: {type: 'active'}},
    {status: {type: 'notLoaded'}}, {status: {type: 'systemError'}}]) {
    const [base] = native({loaded: [worker, other], reads: [thread(worker), ephemeral]});
    let count = 0;
    const request = async (method, params) => {
      assert.notEqual(method, 'thread/turns/list');
      if (method === 'thread/read' && params.threadId === other) {
        assert.equal(params.includeTurns, false);
        if (++count === 2 && changed !== null) return {thread: Object.keys(changed).length ? {...ephemeral, ...changed} : undefined};
      }
      return base(method, params);
    };
    if (changed === null) {
      assert.equal(await checkoutSettlement(request, cwd, worker), 2);
      assert.equal(count, 2);
    } else await assert.rejects(checkoutSettlement(request, cwd, worker));
  }
  const [workerWithoutHistory] = native({reads: [thread(worker, {ephemeral: true, turns: []})]});
  await assert.rejects(checkoutSettlement(workerWithoutHistory, cwd, worker));
});

test('requires complete terminal turns and stable idle metadata for an unlisted exact checkout', async () => {
  for (const scenario of ['two-terminal-pages', 'nonterminal', 'missing-cursor', 'duplicate-turn', 'active-after-read', 'cwd-changed-after-read', 'read-refused', 'unlisted-notLoaded']) {
    const reads = [thread(worker), thread(other, {turns: [], status: {type: scenario === 'unlisted-notLoaded' ? 'notLoaded' : 'idle'}})];
    const [base] = native({loaded: [worker, other], reads});
    let inspected = false;
    const read = async (method, params) => {
      if (method === 'thread/turns/list') {
        if (scenario === 'read-refused') throw Error('native history unavailable');
        inspected = true;
        if (scenario === 'missing-cursor') return {data: []};
        if (scenario === 'nonterminal') return {data: [{id: 'turn-1', status: 'inProgress'}], nextCursor: null};
        if (scenario === 'two-terminal-pages' || scenario === 'duplicate-turn') {
          return params.cursor
            ? {data: [{id: scenario === 'duplicate-turn' ? 'turn-1' : 'turn-2', status: 'failed'}], nextCursor: null}
            : {data: [{id: 'turn-1', status: 'completed'}], nextCursor: 'next'};
        }
        return {data: [], nextCursor: null};
      }
      const reply = await base(method, params);
      if (method === 'thread/read' && params.threadId === other && inspected) {
        if (scenario === 'active-after-read') return {thread: thread(other, {status: {type: 'active'}})};
        if (scenario === 'cwd-changed-after-read') return {thread: thread(other, {cwd: elsewhere})};
      }
      return reply;
    };
    if (scenario === 'two-terminal-pages') assert.equal(await checkoutSettlement(read, cwd, worker), 2);
    else await assert.rejects(checkoutSettlement(read, cwd, worker), scenario);
  }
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
          const extra = ${JSON.stringify(thread(other, {turns: []}))};
          const unlisted = process.env.SETTLEMENT_TEST_MODE.startsWith('unlisted-');
          if (process.env.SETTLEMENT_TEST_MODE === 'unlisted-ephemeral') extra.ephemeral = true;
          if (process.env.SETTLEMENT_TEST_MODE === 'unexpected-reply' && method === 'thread/read') {
            queueMicrotask(() => this.emit('message', JSON.stringify({id: id + 100, method: 'CANARY approval request'})));
            return;
          }
          if (process.env.SETTLEMENT_TEST_MODE === 'native-error' && method === 'thread/loaded/list') {
            queueMicrotask(() => this.emit('message', JSON.stringify({id, error: {message: 'CANARY native private path/account/payload'}})));
            return;
          }
          if (process.env.SETTLEMENT_TEST_MODE === 'unmaterialized' && method === 'thread/read' && !params.includeTurns) {
            queueMicrotask(() => this.emit('message', JSON.stringify({id, result: {thread: {id: thread.id, cwd: null, private: 'CANARY'}}})));
            return;
          }
          if (process.env.SETTLEMENT_TEST_MODE === 'missing-cursor' && method === 'thread/list') {
            queueMicrotask(() => this.emit('message', JSON.stringify({id, result: {data:[thread], private: 'CANARY'}})));
            return;
          }
          if (process.env.SETTLEMENT_TEST_MODE === 'unlisted-turns-refused' && method === 'thread/turns/list') {
            queueMicrotask(() => this.emit('message', JSON.stringify({id, error: {message: 'CANARY native turn history'}})));
            return;
          }
          switch (method) {
          case 'initialize': result = {}; break;
          case 'initialized': return;
          case 'thread/list': result = {data: params.archived ? [] : [thread], nextCursor: null}; break;
          case 'thread/loaded/list': result = {data: unlisted ? [thread.id, extra.id] : [thread.id], nextCursor: null}; break;
          case 'thread/read': result = {thread: unlisted && params.threadId === extra.id ? extra : thread}; break;
          case 'thread/turns/list':
            if (!unlisted || params.threadId !== extra.id || extra.ephemeral === true) throw Error('unexpected turns read');
            result = process.env.SETTLEMENT_TEST_MODE === 'unlisted-turns-incomplete' ? {data: []} : {data: [], nextCursor: null}; break;
          default: throw Error('mutating or unknown RPC');
          }
          const lateSend = process.env.SETTLEMENT_TEST_MODE === 'late-send-callback' && method === 'thread/read' && params.includeTurns;
          if (done && !lateSend) done();
          queueMicrotask(() => {
            this.emit('message', JSON.stringify({id, result}));
            if (process.env.SETTLEMENT_TEST_MODE === 'late-transport' && method === 'thread/read' && params.includeTurns) {
              this.emit('error', Error('CANARY late transport failure'));
            }
            if (lateSend && done) done(Error('CANARY late send failure'));
          });
        }
        terminate() {}
      };
    `);
    const reader = new URL('./tmux-settlement.mjs', import.meta.url);
    const { fileURLToPath } = await import('node:url');
    const run = (client, mode = '') => spawnSync(process.execPath, [fileURLToPath(reader), '/tmp/pinned', cwd, worker, client], {encoding:'utf8', timeout: 2000, env: {...process.env, SETTLEMENT_TEST_MODE: mode}});
    const result = run(packagePath);
    assert.equal(result.status, 0, result.stderr);
    assert.deepEqual(JSON.parse(result.stdout), {settled: 1});
    const unlisted = run(packagePath, 'unlisted-idle');
    assert.equal(unlisted.status, 0);
    assert.deepEqual(JSON.parse(unlisted.stdout), {settled: 2});
    const ephemeral = run(packagePath, 'unlisted-ephemeral');
    assert.equal(ephemeral.status, 0);
    assert.deepEqual(JSON.parse(ephemeral.stdout), {settled: 2});
    for (const [client, mode, refused] of [
      [join(packagePath, 'unavailable'), '', 'ws client unavailable'],
      [packagePath, 'native-error', 'loaded list RPC refused'],
      [packagePath, 'unmaterialized', 'loaded metadata unavailable'],
      [packagePath, 'missing-cursor', 'checkout list incomplete'],
      [packagePath, 'unexpected-reply', 'native reply unexpected'],
      [packagePath, 'late-transport', 'native transport refused'],
      [packagePath, 'late-send-callback', 'native transport refused'],
      [packagePath, 'unlisted-turns-refused', 'loaded turns list RPC refused'],
      [packagePath, 'unlisted-turns-incomplete', 'loaded turns list incomplete'],
    ]) {
      const result = run(client, mode);
      assert.equal(result.status, 1);
      assert.deepEqual(JSON.parse(result.stdout), {refused});
      assert.equal(result.stderr, '');
    }
  } finally {
    await rm(packagePath, { recursive: true });
  }
});
