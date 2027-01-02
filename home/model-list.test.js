import { test } from "node:test";
import assert from "node:assert/strict";
import { listModels } from "./model-list.js";

test("model lists parse each harness and reject unsupported kinds", async () => {
  const run = async (kind) => kind === "pi" ? "provider model\nopenai gpt-5\n" : JSON.stringify({ models: [{ selector: "openai/gpt-5" }] });
  assert.deepEqual(await listModels("pi", { run }), ["openai/gpt-5"]);
  assert.deepEqual(await listModels("omp", { run }), ["openai/gpt-5"]);
  await assert.rejects(listModels("other", { run }));
});

test("model lists reject malformed and failed commands", async () => {
  await assert.rejects(listModels("omp", { run: async () => "not json" }));
  await assert.rejects(listModels("pi", { run: async () => { throw Error("secret"); } }));
});

test("codex rejects a nonzero exit even after a complete response", async () => {
  const { mkdtempSync, writeFileSync, rmSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const dir = mkdtempSync(join(tmpdir(), "model-fixture-")), previous = process.env.PATH;
  try {
    writeFileSync(join(dir, "codex"), `#!/usr/bin/env node\nprocess.stdin.on('data', () => {});\nconsole.log(JSON.stringify({id:1,result:{}}));\nsetTimeout(() => { console.log(JSON.stringify({id:2,result:{data:[{id:'model'}],nextCursor:null}})); process.exitCode=1; }, 20);\nsetTimeout(() => process.exit(1), 50);\n`, { mode: 0o755 });
    process.env.PATH = dir + ":" + previous;
    await assert.rejects(listModels("codex"));
  } finally { process.env.PATH = previous; rmSync(dir, { recursive: true, force: true }); }
});

test("child output is bounded and partial or failed output is refused", async () => {
  const { mkdtempSync, writeFileSync, rmSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const dir = mkdtempSync(join(tmpdir(), "model-fixture-")), previous = process.env.PATH;
  const fixture = (body) => writeFileSync(join(dir, "omp"), `#!/usr/bin/env node\n${body}\n`, { mode: 0o755 });
  try {
    process.env.PATH = dir + ":" + previous;
    fixture(`process.stdout.write('{"models":[');`);
    await assert.rejects(listModels("omp"));
    fixture(`process.stdout.write('{"models":[]}'); process.exitCode = 1;`);
    await assert.rejects(listModels("omp"));
    fixture(`process.stdout.write('x'.repeat(1100000));`);
    await assert.rejects(listModels("omp"));
    rmSync(join(dir, "omp"));
    process.env.PATH = dir;
    await assert.rejects(listModels("omp"));
  } finally { process.env.PATH = previous; rmSync(dir, { recursive: true, force: true }); }
});

test("codex refuses a repeated cursor", async () => {
  const { mkdtempSync, writeFileSync, rmSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const dir = mkdtempSync(join(tmpdir(), "model-fixture-")), previous = process.env.PATH;
  try {
    writeFileSync(join(dir, "codex"), `#!/usr/bin/env node\nprocess.stdin.on('data', () => {});\nconsole.log(JSON.stringify({id:1,result:{}}));\nconsole.log(JSON.stringify({id:2,result:{data:[],nextCursor:'again'}}));\nconsole.log(JSON.stringify({id:2,result:{data:[],nextCursor:'again'}}));\n`, { mode: 0o755 });
    process.env.PATH = dir + ":" + previous;
    await assert.rejects(listModels("codex"));
  } finally { process.env.PATH = previous; rmSync(dir, { recursive: true, force: true }); }
});

test("a stalled command reaches the total deadline", async () => {
  const { mkdtempSync, writeFileSync, rmSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const dir = mkdtempSync(join(tmpdir(), "model-fixture-")), previous = process.env.PATH;
  try {
    writeFileSync(join(dir, "omp"), "#!/usr/bin/env node\nsetInterval(() => {}, 1000);\n", { mode: 0o755 });
    process.env.PATH = dir + ":" + previous;
    await assert.rejects(listModels("omp"));
  } finally { process.env.PATH = previous; rmSync(dir, { recursive: true, force: true }); }
});

test("malformed entries fail and incompatible selectors are filtered", async () => {
  await assert.rejects(listModels("omp", { run: async () => JSON.stringify({ models: [null] }) }));
  assert.deepEqual(await listModels("omp", { run: async () => JSON.stringify({ models: [{ selector: "openrouter/~vendor/model" }, { selector: "bad model" }] }) }), ["openrouter/~vendor/model"]);
});
