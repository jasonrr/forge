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

async function pages(request, method, params, identify) {
  const rows = new Map();
  const cursors = new Set();
  let cursor = null;
  do {
    const page = await request(method, { ...params, cursor });
    if (!Array.isArray(page.data) || (page.nextCursor !== null && typeof page.nextCursor !== 'string')) {
      throw Error('incomplete page');
    }
    for (const row of page.data) {
      const id = identify(row);
      if (typeof id !== 'string' || !id || rows.has(id)) throw Error('ambiguous listing');
      rows.set(id, row);
    }
    cursor = page.nextCursor;
    if (cursor !== null && (!cursor || cursors.has(cursor))) throw Error('incomplete pagination');
    cursors.add(cursor);
  } while (cursor !== null);
  return rows;
}

export async function checkoutSettlement(request, suppliedCwd, worker) {
  const cwd = realpathSync(suppliedCwd);
  const checkout = statSync(cwd, {bigint: true});
  if (!checkout.isDirectory()) throw Error('unknown worker checkout');
  const listed = new Map();
  for (const archived of [false, true]) {
    const rows = await pages(request, 'thread/list', { cwd, archived, sourceKinds, modelProviders: [] }, row => row.id);
    for (const [id, row] of rows) {
      if (listed.has(id) || row.cwd !== cwd || !inactive.has(row.status?.type)) {
        throw Error('uncertain checkout activity');
      }
      listed.set(id, row);
    }
  }
  if (!listed.has(worker)) throw Error('worker not listed');
  const loaded = await pages(request, 'thread/loaded/list', {}, id => id);
  for (const id of loaded.keys()) {
    const { thread } = await request('thread/read', {threadId: id, includeTurns: false});
    if (thread?.id !== id || !isAbsolute(thread.cwd)) throw Error('unknown loaded checkout');
    let location, locationPath;
    try {
      locationPath = realpathSync(thread.cwd);
      location = statSync(locationPath, {bigint: true});
    } catch (error) {
      if (thread.cwd === cwd || !inactive.has(thread.status?.type)) throw error;
      continue;
    }
    if (!location.isDirectory()) throw Error('unknown loaded checkout');
    const rel = relative(cwd, locationPath);
    const contained = rel !== '..' && !rel.startsWith('..' + sep) && !isAbsolute(rel);
    const sameDirectory = location.dev === checkout.dev && location.ino === checkout.ino;
    if ((contained || sameDirectory)
        && (!listed.has(id) || thread.cwd !== cwd || !inactive.has(thread.status?.type))) {
      throw Error('uncertain loaded checkout activity');
    }
  }
  for (const id of listed.keys()) {
    const { thread } = await request('thread/read', {threadId: id, includeTurns: true});
    if (thread?.id !== id || thread.cwd !== cwd || !inactive.has(thread.status?.type)
      || !Array.isArray(thread.turns) || !thread.turns.length
      || !thread.turns.every(turn => terminal.has(turn.status))) {
      throw Error('unsettled thread');
    }
  }
  const currentCwd = realpathSync(suppliedCwd);
  const currentCheckout = statSync(currentCwd, {bigint: true});
  if (currentCwd !== cwd || currentCheckout.dev !== checkout.dev || currentCheckout.ino !== checkout.ino) {
    throw Error('checkout changed');
  }
  return listed.size;
}

async function run(socket, cwd, worker, wsPackage) {
  if (![socket, cwd, wsPackage].every(isAbsolute)) throw Error('absolute paths required');
  // The operator supplies an existing client; neither npm nor a daemon is started.
  const require = createRequire(import.meta.url);
  const WebSocket = require(wsPackage);
  const ws = new WebSocket('ws+unix://' + socket + ':/', { handshakeTimeout: 2000 });
  let nextId = 0;
  try {
    await once(ws, 'open');
    async function request(method, params) {
      const id = ++nextId;
      return new Promise((resolve, reject) => {
        const onMessage = data => {
          try {
            const reply = JSON.parse(data.toString());
            if (reply.id !== id) {
              // Native notifications carry a method and no request ID.
              if (reply.id === undefined && typeof reply.method === 'string') return;
              throw Error('unexpected reply');
            }
            ws.off('message', onMessage);
            if (reply.error || !reply.result) throw Error('native read refused');
            resolve(reply.result);
          } catch (error) {
            ws.off('message', onMessage);
            reject(error);
          }
        };
        ws.on('message', onMessage);
        ws.send(JSON.stringify({id, method, params}), error => {
          if (error) reject(error);
        });
      });
    }
    await request('initialize', {clientInfo: {name: 'forge-settlement', title: null, version: '1'}, capabilities: null});
    ws.send(JSON.stringify({method: 'initialized'}));
    return await checkoutSettlement(request, cwd, worker);
  } finally {
    ws.terminate();
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  // The parent bounds the entire RPC sequence; no partial or private responses are printed.
  try {
    const count = await run(...process.argv.slice(2));
    console.log(JSON.stringify({ settled: count }));
  } catch {
    process.exitCode = 1;
  }
}
