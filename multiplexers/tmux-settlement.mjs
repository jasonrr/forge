// Conditional native read client. Invoked by tmux.py after listener validation.
import { createRequire } from 'node:module';
import { isAbsolute, relative, sep } from 'node:path';
import { pathToFileURL } from 'node:url';
import { once } from 'node:events';
import { realpathSync, statSync } from 'node:fs';

const sourceKinds = ['cli', 'vscode', 'exec', 'appServer', 'subAgent', 'subAgentReview',
  'subAgentCompact', 'subAgentThreadSpawn', 'subAgentOther', 'unknown'];
const terminal = new Set(['completed', 'interrupted', 'failed']);
const inactive = new Set(['idle', 'notLoaded']);

// Only constant refusal stages may cross the subprocess boundary.
class SettlementRefused extends Error {}

async function pages(request, method, params, identify) {
  const stage = method === 'thread/list' ? 'checkout list'
    : method === 'thread/turns/list' ? 'loaded turns list' : 'loaded list';
  const rows = new Map();
  const cursors = new Set();
  let cursor = null;
  do {
    const page = await request(method, { ...params, cursor });
    if (!Array.isArray(page?.data) || (page.nextCursor !== null && typeof page.nextCursor !== 'string')) {
      throw new SettlementRefused(`${stage} incomplete`);
    }
    for (const row of page.data) {
      const id = identify(row);
      if (typeof id !== 'string' || !id || rows.has(id)) throw new SettlementRefused(`${stage} ambiguous`);
      rows.set(id, row);
    }
    cursor = page.nextCursor;
    if (cursor !== null && (!cursor || cursors.has(cursor))) throw new SettlementRefused(`${stage} incomplete`);
    cursors.add(cursor);
  } while (cursor !== null);
  return rows;
}

export async function checkoutSettlement(request, suppliedCwd, worker) {
  let cwd, checkout;
  try {
    cwd = realpathSync(suppliedCwd);
    checkout = statSync(cwd, {bigint: true});
  } catch {
    throw new SettlementRefused('checkout path unavailable');
  }
  if (!checkout.isDirectory()) throw new SettlementRefused('checkout path unavailable');
  const listed = new Map();
  for (const archived of [false, true]) {
    const rows = await pages(request, 'thread/list', { cwd, archived, sourceKinds, modelProviders: [] }, row => row?.id);
    for (const [id, row] of rows) {
      if (listed.has(id) || row.cwd !== cwd || !inactive.has(row.status?.type)) {
        throw new SettlementRefused('checkout activity uncertain');
      }
      listed.set(id, row);
    }
  }
  if (!listed.has(worker)) throw new SettlementRefused('worker not listed');
  const loaded = await pages(request, 'thread/loaded/list', {}, id => id);
  let unlistedSettled = 0;
  for (const id of loaded.keys()) {
    const { thread } = await request('thread/read', {threadId: id, includeTurns: false});
    if (thread?.id !== id || typeof thread.cwd !== 'string' || !isAbsolute(thread.cwd)) throw new SettlementRefused('loaded metadata unavailable');
    let location, locationPath;
    try {
      locationPath = realpathSync(thread.cwd);
      location = statSync(locationPath, {bigint: true});
    } catch {
      if (thread.cwd === cwd || !inactive.has(thread.status?.type)) throw new SettlementRefused('loaded checkout unresolved');
      continue;
    }
    if (!location.isDirectory()) throw new SettlementRefused('loaded metadata unavailable');
    const rel = relative(cwd, locationPath);
    const contained = rel !== '..' && !rel.startsWith('..' + sep) && !isAbsolute(rel);
    const sameDirectory = location.dev === checkout.dev && location.ino === checkout.ino;
    if (!contained && !sameDirectory) continue;
    if (thread.cwd !== cwd || !inactive.has(thread.status?.type)) {
      throw new SettlementRefused('loaded checkout activity uncertain');
    }
    if (!listed.has(id)) {
      // Loaded idle conversations can be absent from both saved-thread listings.
      // Native ephemeral threads have no history or queue RPC; use stable live idle metadata.
      if (thread.status.type !== 'idle') throw new SettlementRefused('loaded checkout activity uncertain');
      if (thread.ephemeral !== true) {
        const turns = await pages(request, 'thread/turns/list', {threadId: id}, turn => turn?.id);
        if ([...turns.values()].some(turn => !terminal.has(turn.status))) {
          throw new SettlementRefused('unlisted loaded thread unsettled');
        }
      }
      const { thread: current } = await request('thread/read', {threadId: id, includeTurns: false});
      if (current?.id !== id || current.cwd !== cwd || current.status?.type !== 'idle'
          || (thread.ephemeral === true && current.ephemeral !== true)) {
        throw new SettlementRefused('loaded checkout activity uncertain');
      }
      unlistedSettled++;
    }
  }
  for (const id of listed.keys()) {
    const { thread } = await request('thread/read', {threadId: id, includeTurns: true});
    if (thread?.id !== id || thread.cwd !== cwd || !inactive.has(thread.status?.type)
      || !Array.isArray(thread.turns) || !thread.turns.length
      || !thread.turns.every(turn => terminal.has(turn.status))) {
      throw new SettlementRefused('checkout thread unsettled');
    }
  }
  let currentCwd, currentCheckout;
  try {
    currentCwd = realpathSync(suppliedCwd);
    currentCheckout = statSync(currentCwd, {bigint: true});
  } catch {
    throw new SettlementRefused('checkout changed');
  }
  if (currentCwd !== cwd || currentCheckout.dev !== checkout.dev || currentCheckout.ino !== checkout.ino) {
    throw new SettlementRefused('checkout changed');
  }
  return listed.size + unlistedSettled;
}

async function run(socket, cwd, worker, wsPackage) {
  if (![socket, cwd, wsPackage].every(isAbsolute)) throw new SettlementRefused('input invalid');
  // The operator supplies an existing client; neither npm nor a daemon is started.
  const require = createRequire(import.meta.url);
  let WebSocket;
  try {
    WebSocket = require(wsPackage);
  } catch {
    throw new SettlementRefused('ws client unavailable');
  }
  let ws;
  try {
    ws = new WebSocket('ws+unix://' + socket + ':/', { handshakeTimeout: 2000 });
  } catch {
    throw new SettlementRefused('endpoint connection refused');
  }
  // Preserve a transport refusal even between requests, without printing raw errors.
  let transportFailed = false;
  ws.on('error', () => { transportFailed = true; });
  let nextId = 0;
  try {
    try {
      await once(ws, 'open');
    } catch {
      throw new SettlementRefused('endpoint connection refused');
    }
    async function request(method, params) {
      if (transportFailed) throw new SettlementRefused('native transport refused');
      const id = ++nextId;
      const stage = method === 'thread/list' ? 'checkout list'
        : method === 'thread/loaded/list' ? 'loaded list'
        : method === 'thread/turns/list' ? 'loaded turns list'
        : method === 'thread/read' ? (params.includeTurns ? 'checkout thread read' : 'loaded thread read')
        : 'initialize';
      return new Promise((resolve, reject) => {
        const finish = (error, result) => {
          ws.off('message', onMessage);
          ws.off('error', onError);
          if (error) reject(error);
          else resolve(result);
        };
        const onError = () => {
          transportFailed = true;
          finish(new SettlementRefused('native transport refused'));
        };
        const onMessage = data => {
          try {
            const reply = JSON.parse(data.toString());
            if (reply.id !== id) {
              // Native notifications carry a method and no request ID.
              if (reply.id === undefined && typeof reply.method === 'string') return;
              throw new SettlementRefused('native reply unexpected');
            }
            if (reply.error || !reply.result) throw new SettlementRefused(`${stage} RPC refused`);
            finish(null, reply.result);
          } catch (error) {
            finish(error instanceof SettlementRefused ? error : new SettlementRefused('native reply invalid'));
          }
        };
        ws.on('message', onMessage);
        ws.on('error', onError);
        try {
          ws.send(JSON.stringify({id, method, params}), error => {
            if (error) onError();
          });
        } catch {
          onError();
        }
      });
    }
    await request('initialize', {clientInfo: {name: 'forge-settlement', title: null, version: '1'}, capabilities: null});
    ws.send(JSON.stringify({method: 'initialized'}));
    const count = await checkoutSettlement(request, cwd, worker);
    if (transportFailed) throw new SettlementRefused('native transport refused');
    return count;
  } finally {
    ws.terminate();
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  // The parent bounds the entire RPC sequence; no partial or private responses are printed.
  try {
    const count = await run(...process.argv.slice(2));
    console.log(JSON.stringify({ settled: count }));
  } catch (error) {
    console.log(JSON.stringify({ refused: error instanceof SettlementRefused ? error.message : 'reader failed' }));
    process.exitCode = 1;
  }
}
