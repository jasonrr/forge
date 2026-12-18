import { test } from "node:test";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { basename, join } from "node:path";
import { chmod, lstat, mkdir, mkdtemp, readFile, readdir, realpath, rm, symlink, utimes, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { ID, KEEP_MS, MAX_PICTURE, MAX_SERVED, kindOf, pathOf, read, save, sweep, uploadsDir } from "./pictures.js";

const PNG = Buffer.from("\x89PNG\r\n\x1a\nrest", "latin1");
const JPEG = Buffer.from("\xff\xd8\xff\xe0rest", "latin1");
const sized = (n) => { const b = Buffer.alloc(n); PNG.copy(b); return b; };
const folder = async (t) => {
  const dir = await realpath(await mkdtemp(join(tmpdir(), "forge-pictures-")));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return dir;
};
const NOT_A_PICTURE = { refused: "Not a PNG, JPEG, GIF or WebP picture (SVG is not accepted)." };

test("kindOf: the type comes from the first bytes", () => {
  assert.deepEqual(kindOf(PNG), { mime: "image/png", ext: "png" });
  assert.deepEqual(kindOf(JPEG), { mime: "image/jpeg", ext: "jpg" });
  for (const v of ["GIF87a", "GIF89a"]) assert.deepEqual(kindOf(Buffer.from(v)), { mime: "image/gif", ext: "gif" });
  assert.deepEqual(kindOf(Buffer.from("RIFF1234WEBPVP8 ")), { mime: "image/webp", ext: "webp" });
  for (const no of ["", "<svg xmlns='http://www.w3.org/2000/svg'/>", "<!doctype html>", "GIF88a", "RIFF1234WAVE", " GIF89a", "\x89PNG"])
    assert.equal(kindOf(Buffer.from(no, "latin1")), null, no);
});

test("uploadsDir: a private folder of its own, the same one again", async (t) => {
  const tmp = await folder(t);
  const dir = join(tmp, "forge-chat-pictures");
  assert.deepEqual(await uploadsDir(tmp), { dir });
  assert.equal((await lstat(dir)).mode & 0o777, 0o700);
  await chmod(dir, 0o777);
  assert.deepEqual(await uploadsDir(tmp), { dir });
  assert.equal((await lstat(dir)).mode & 0o777, 0o700);
});

test("uploadsDir: off for a planted symlink, a file in its place, a path with a space, no temporary folder", async (t) => {
  const tmp = await folder(t);
  const dir = join(tmp, "forge-chat-pictures");
  const off = { off: `Pictures are off: Home's picture folder is not its own (${dir}).` };
  await mkdir(join(tmp, "elsewhere"));
  await symlink(join(tmp, "elsewhere"), dir);
  assert.deepEqual(await uploadsDir(tmp), off);
  await rm(dir);
  await writeFile(dir, "");
  assert.deepEqual(await uploadsDir(tmp), off);
  const spaced = join(tmp, "a b");
  await mkdir(spaced);
  assert.deepEqual(await uploadsDir(spaced), { off: `Pictures are off: Home's temporary folder has a space in its path (${join(spaced, "forge-chat-pictures")}).` });
  assert.deepEqual(await readdir(spaced), []);
  const accent = join(tmp, "café");
  await mkdir(accent);
  assert.ok((await uploadsDir(accent)).dir); // the engine takes this path
  assert.match((await uploadsDir(join(tmp, "missing"))).off, /^Pictures are off: /);
});

test("save: a private file under a name of its own", async (t) => {
  const dir = await folder(t);
  const { id } = await save(dir, JPEG);
  assert.match(id, ID);
  assert.match(id, /\.jpg$/);
  assert.deepEqual(await readFile(join(dir, id)), JPEG);
  assert.equal((await lstat(join(dir, id))).mode & 0o777, 0o600);
  assert.equal(await pathOf(dir, id), join(dir, id));
});

test("save: refuses what is not a picture, and one over 7 MiB", async (t) => {
  const dir = await folder(t);
  for (const no of ["<svg/>", "<html></html>", ""]) assert.deepEqual(await save(dir, Buffer.from(no)), NOT_A_PICTURE);
  assert.equal(MAX_PICTURE, 7 * 1024 * 1024);
  assert.deepEqual(await save(dir, sized(MAX_PICTURE + 1)), { refused: "A picture is at most 7 MiB." });
  assert.deepEqual(await readdir(dir), []);
  assert.ok((await save(dir, sized(MAX_PICTURE))).id);
});

test("save: at the file cap the oldest goes first", async (t) => {
  const dir = await folder(t);
  const ids = [];
  for (const age of [20, 30, 10]) { // the second is the oldest
    const { id } = await save(dir, PNG, 3);
    await utimes(join(dir, id), new Date(), new Date(Date.now() - age * 1000));
    ids.push(id);
  }
  const { id } = await save(dir, PNG, 3);
  assert.deepEqual((await readdir(dir)).sort(), [ids[0], ids[2], id].sort());
});

test("pathOf: an id is never a path", async (t) => {
  const dir = await folder(t);
  await writeFile(join(dir, "..", basename(dir) + ".png"), PNG);
  t.after(() => rm(dir + ".png", { force: true }));
  for (const no of [`../${basename(dir)}.png`, "../x.png", dir + ".png", "", undefined, null, "00000000-0000-4000-8000-000000000000.png", "00000000-0000-4000-8000-000000000000.svg"])
    assert.equal(await pathOf(dir, no), null, String(no));
});

test("read: a picture in a root, its type from the bytes", async (t) => {
  const tmp = await folder(t);
  const root = join(tmp, "root");
  await mkdir(root);
  await writeFile(join(root, "a.png"), PNG);
  await writeFile(join(root, "b.png"), JPEG);
  await symlink(join(root, "a.png"), join(root, "link.png"));
  await symlink(root, join(tmp, "alias"));
  assert.deepEqual(await read(join(root, "a.png"), [join(tmp, "missing"), root]), { mime: "image/png", data: PNG });
  assert.equal((await read(join(root, "b.png"), [root])).mime, "image/jpeg");
  assert.equal((await read(join(root, "link.png"), [root])).mime, "image/png");
  assert.equal((await read(join(root, "a.png"), [join(tmp, "alias")])).mime, "image/png");
  assert.equal((await read(join(tmp, "alias", "a.png"), [root])).mime, "image/png");
});

test("read: nothing outside the roots, by any way round", async (t) => {
  const tmp = await folder(t);
  const root = join(tmp, "root");
  await mkdir(root);
  await mkdir(join(tmp, "root-2"));
  await writeFile(join(tmp, "outside.png"), PNG);
  await writeFile(join(tmp, "root-2", "a.png"), PNG);
  await symlink(join(tmp, "outside.png"), join(root, "link.png"));
  await symlink(join(tmp, "root-2"), join(root, "folder"));
  for (const no of [join(tmp, "outside.png"), root + "/../outside.png", join(tmp, "root-2", "a.png"), join(root, "link.png"), join(root, "folder", "a.png")])
    assert.equal(await read(no, [root]), null, no);
  assert.equal(await read(join(tmp, "outside.png"), []), null);
});

test("read: only an absolute path to a regular picture file", async (t) => {
  const root = await folder(t);
  await writeFile(join(root, "a.png"), PNG);
  await writeFile(join(root, "text.png"), "ssh key");
  await writeFile(join(root, "a.svg"), "<svg/>");
  await writeFile(join(root, "empty.png"), "");
  await mkdir(join(root, "dir.png"));
  for (const no of ["text.png", "a.svg", "empty.png", "dir.png", "missing.png", "a.png\0"]) assert.equal(await read(join(root, no), [root]), null, no);
  for (const no of ["a.png", undefined, null, 7, [join(root, "a.png")], root, root + "/".repeat(4096) + "a.png"]) assert.equal(await read(no, [root]), null);
});

test("read: at most 10 MiB", async (t) => {
  const root = await folder(t);
  assert.equal(MAX_SERVED, 10 * 1024 * 1024);
  await writeFile(join(root, "full.png"), sized(MAX_SERVED));
  await writeFile(join(root, "over.png"), sized(MAX_SERVED + 1));
  assert.equal((await read(join(root, "full.png"), [root])).data.length, MAX_SERVED);
  assert.equal(await read(join(root, "over.png"), [root]), null);
});

test("read: a named pipe does not hang", { timeout: 2000 }, async (t) => {
  const root = await folder(t);
  await promisify(execFile)("mkfifo", [join(root, "pipe.png")]);
  assert.equal(await read(join(root, "pipe.png"), [root]), null);
});

test("sweep: deletes what is older than 7 days", async (t) => {
  const dir = await folder(t);
  const now = Date.now();
  const [old, kept] = [(await save(dir, PNG)).id, (await save(dir, PNG)).id];
  await utimes(join(dir, old), new Date(), new Date(now - KEEP_MS - 1000));
  await utimes(join(dir, kept), new Date(), new Date(now - KEEP_MS + 60_000));
  await sweep(dir, now);
  assert.deepEqual(await readdir(dir), [kept]);
});
