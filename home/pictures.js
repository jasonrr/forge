// The one place that decides what a picture is and which file may be read as one.
import { constants, promises as fs } from "node:fs";
import { randomUUID } from "node:crypto";
import { isAbsolute, join, sep } from "node:path";
import { tmpdir } from "node:os";

export const MAX_PICTURE = 7 * 1024 * 1024; // a person's picture: as base64 9.8 MB, under the 10 MB a model takes (#798)
export const MAX_SERVED = 10 * 1024 * 1024; // the engine's cap for an agent's picture (MAX_BYTES in engine/muster/pictures.py)
export const MAX_FILES = 200;
export const KEEP_MS = 7 * 24 * 60 * 60 * 1000;
export const ID = /^[0-9a-f-]{36}\.(png|jpg|gif|webp)$/;

// The same rules as `kind` in engine/muster/pictures.py. The name of a file says nothing.
export function kindOf(buf) {
  const head = buf.toString("latin1", 0, 12);
  if (head.startsWith("\x89PNG\r\n\x1a\n")) return { mime: "image/png", ext: "png" };
  if (head.startsWith("\xff\xd8\xff")) return { mime: "image/jpeg", ext: "jpg" };
  if (/^GIF8[79]a/.test(head)) return { mime: "image/gif", ext: "gif" };
  if (head.startsWith("RIFF") && head.slice(8) === "WEBP") return { mime: "image/webp", ext: "webp" };
  return null;
}

// Home's own folder for a person's pictures. Another user of the machine can plant something at this name first.
export async function uploadsDir(tmp = tmpdir()) {
  let dir = join(tmp, "forge-chat-pictures");
  try {
    dir = join(await fs.realpath(tmp), "forge-chat-pictures");
    // the engine refuses such a path (`checked` in engine/muster/pictures.py: white space, or a character that does not print)
    if (/[\p{C}\p{Z}]/u.test(dir)) return { off: `Pictures are off: Home's temporary folder has a space in its path (${dir}).` };
    await fs.mkdir(dir, { mode: 0o700 }).catch((e) => { if (e.code !== "EEXIST") throw e; });
    const info = await fs.lstat(dir);
    if (info.isDirectory() && info.uid === process.getuid()) {
      if (info.mode & 0o077) await fs.chmod(dir, 0o700); // an older folder that others can open
      return { dir };
    }
  } catch { /* not a folder Home can use */ }
  return { off: `Pictures are off: Home's picture folder is not its own (${dir}).` };
}

// The files of the folder, the oldest first. One that goes meanwhile is left out.
async function filesOf(dir) {
  const files = await Promise.all((await fs.readdir(dir)).map(async (name) => {
    const path = join(dir, name);
    const info = await fs.lstat(path).catch(() => null);
    return info?.isFile() ? { path, mtime: info.mtimeMs } : null;
  }));
  return files.filter(Boolean).sort((a, b) => a.mtime - b.mtime);
}
const remove = (files) => Promise.all(files.map((f) => fs.rm(f.path, { force: true })));

export async function save(dir, buf, maxFiles = MAX_FILES) {
  if (buf.length > MAX_PICTURE) return { refused: "A picture is at most 7 MiB." };
  const kind = kindOf(buf);
  if (!kind) return { refused: "Not a PNG, JPEG, GIF or WebP picture (SVG is not accepted)." };
  // ponytail: a count cap, not bytes; 200 x the limit is the ceiling. A picture that waits in a relay's queue can be
  // deleted here; the engine then says "(the file is gone)". Saves at the same moment can pass the cap; the next save deletes the excess.
  const files = await filesOf(dir);
  await remove(files.slice(0, Math.max(0, files.length - maxFiles + 1)));
  const id = `${randomUUID()}.${kind.ext}`;
  await fs.writeFile(join(dir, id), buf, { flag: "wx", mode: 0o600 });
  return { id };
}

// The path of a saved picture, or null. An id is never a path.
export async function pathOf(dir, id) {
  if (typeof id !== "string" || !ID.test(id)) return null;
  const path = join(dir, id);
  return (await fs.lstat(path).catch(() => null))?.isFile() ? path : null;
}

async function inside(real, roots) {
  for (const root of roots) {
    const top = await fs.realpath(root).catch(() => null);
    if (top && real.startsWith(top + sep)) return true;
  }
  return false;
}

// A picture that an agent named, only from under one of `roots`. Threat: an agent names ~/.ssh/id_rsa as a picture.
export async function read(file, roots) {
  let handle;
  try {
    if (typeof file !== "string" || !isAbsolute(file) || file.length > 4096 || file.includes("\0")) return null;
    const real = await fs.realpath(file);
    if (!await inside(real, roots)) return null;
    // NONBLOCK: a named pipe must not hang the open
    handle = await fs.open(real, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
    const info = await handle.stat();
    if (!info.isFile() || info.size > MAX_SERVED) return null;
    const chunks = [];
    for await (const chunk of handle.createReadStream({ end: MAX_SERVED, autoClose: false })) chunks.push(chunk); // `end` is included: one byte over the cap
    const data = Buffer.concat(chunks);
    if (data.length > MAX_SERVED) return null; // it grew while it was read
    const kind = kindOf(data);
    // The second realpath narrows a swap of a folder on the way during the read; it does not close it. The bytes must
    // still be a picture.
    if (!kind || await fs.realpath(real) !== real) return null;
    return { mime: kind.mime, data };
  } catch {
    return null;
  } finally {
    await handle?.close().catch(() => {});
  }
}

export async function sweep(dir, now = Date.now()) {
  await remove((await filesOf(dir)).filter((f) => now - f.mtime > KEEP_MS));
}
