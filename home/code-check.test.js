import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync, utimesSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { codeChecker } from './code-check.js';

test('source contents, additions and removals determine whether code changed', () => {
  const root = mkdtempSync(join(tmpdir(), 'install-old-code-t4-'));
  try {
    mkdirSync(join(root, 'home')); mkdirSync(join(root, 'hooks'));
    const file = join(root, 'home', 'server.js');
    writeFileSync(file, 'one'); writeFileSync(join(root, 'hooks', 'dev-loop.sh'), 'loop');
    const changed = codeChecker(root);
    assert.equal(changed(), false);
    utimesSync(file, new Date(), new Date()); writeFileSync(join(root, 'unrelated'), 'x');
    assert.equal(changed(), false);
    mkdirSync(join(root, 'home', 'docs')); writeFileSync(join(root, 'home', 'docs', 'lists.md'), 'rules');
    writeFileSync(join(root, 'home', 'AGENTS.md'), 'map');
    assert.equal(changed(), false);
    writeFileSync(join(root, 'home', 'docs', 'code.js'), 'code'); assert.equal(changed(), true);
    rmSync(join(root, 'home', 'docs', 'code.js')); assert.equal(changed(), false);
    writeFileSync(file, 'two'); assert.equal(changed(), true);
    writeFileSync(file, 'one'); assert.equal(changed(), false);
    writeFileSync(join(root, 'home', 'new.js'), 'new'); assert.equal(changed(), true);
    rmSync(join(root, 'home', 'new.js')); rmSync(file); assert.equal(changed(), true);
    writeFileSync(file, 'one'); rmSync(join(root, 'hooks', 'dev-loop.sh')); assert.equal(changed(), true);
    assert.equal(codeChecker(root)(), true);
  } finally { rmSync(root, { recursive: true, force: true }); }
});
