// The one place that decides what a picture is and which file may be read as one.
import { constants, promises as fs } from "node:fs";
import { execFile } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { basename, isAbsolute, join, sep } from "node:path";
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
    return info?.isFile() ? { path, mtime: info.mtimeMs, mode: info.mode } : null;
  }));
  return files.filter(Boolean).sort((a, b) => a.mtime - b.mtime);
}
const remove = (files) => Promise.all(files.map((f) => fs.rm(f.path, { force: true })));

const MAX_TEXT = 65536;
export const attachmentBlock = (name, text) => `\n\nAttachment: ${name}\n${text}\nEnd of attachment`;
const prefix = (chat) => createHash("sha256").update(chat).digest("hex").slice(0, 12);
const documentText = async (buf, pdf) => {
  if (pdf) buf = await new Promise((resolve, reject) => {
    const child = execFile("pdftotext", ["-enc", "UTF-8", "-", "-"], { encoding: "buffer", maxBuffer: MAX_TEXT, timeout: 10000 }, (error, data) => {
      if (!error) resolve(data);
      else reject(new Error(error.code === "ENOENT" ? "Install pdftotext on the Home machine to read PDFs." :
        error.code === "ERR_CHILD_PROCESS_STDIO_MAXBUFFER" ? "PDF text exceeds 64 KiB." : "Could not read this PDF. Try an unlocked PDF with selectable text."));
    });
    child.stdin?.on("error", () => {}).end(buf); // the extractor can stop before consuming all input
  });
  if (buf.length > MAX_TEXT) throw new Error("Text files are limited to 64 KiB.");
  let text;
  try { text = new TextDecoder("utf-8", { fatal: true }).decode(buf); } catch { /* binary file */ }
  if (!text || !text.trim()) throw new Error(pdf ? "This PDF has no readable text. Try a screenshot." : "Choose nonempty UTF-8 text, a PDF or a picture.");
  if (/[\0-\x08\x0b\x0e-\x1f]/.test(text)) throw new Error("Binary files are not supported.");
  return text;
};

export async function save(dir, buf, maxFiles = MAX_FILES, chat = "", name = "") {
  if (buf.length > MAX_PICTURE) return { refused: "A picture is at most 7 MiB." };
  let kind = kindOf(buf);
  if (chat && name) {
    if (/[\p{C}\\/]/u.test(name) || Buffer.byteLength(name) > 144) return { refused: "Choose a shorter filename without control characters or slashes." };
    if (!kind) {
      const pdf = buf.subarray(0, 5).toString() === "%PDF-";
      if (!pdf && /\.(pdf|png|jpe?g|gif|webp|svg)$/i.test(name)) return { refused: "The file is not a supported picture or PDF." };
      try { buf = Buffer.from(await documentText(buf, pdf)); } catch (error) { return { refused: error.message }; }
      kind = { ext: pdf ? "pdf" : "txt" };
    }
  }
  if (!kind) return { refused: "Not a PNG, JPEG, GIF or WebP picture (SVG is not accepted)." };
  // ponytail: a count cap, not bytes; 200 x the limit is the ceiling. A picture that waits in a relay's queue can be
  // deleted here; the engine then says "(the file is gone)". Saves at the same moment can pass the cap; the next save deletes the excess.
  const files = await filesOf(dir);
  await remove(files.slice(0, Math.max(0, files.length - maxFiles + 1)));
  // Include the chat in the stored name: a changed scope or filename no longer names the uploaded file.
  const uuid = randomUUID(), token = chat ? uuid.slice(0, 24) + prefix(chat) : uuid;
  const id = token + (name ? "." + Buffer.from(name).toString("base64url") : "") + "." + kind.ext;
  await fs.writeFile(join(dir, id), buf, { flag: "wx", mode: 0o600 });
  if (!name) return { id };
  if (kind.mime) return { id, name, kind: "image" };
  return { id, name, kind: kind.ext === "pdf" ? "pdf" : "text", block: attachmentBlock(name, buf.toString()) };
}

function metadata(id, chat) {
  const match = /^([0-9a-f-]{36})(?:\.([a-zA-Z0-9_-]{1,192}))?\.(png|jpg|gif|webp|txt|pdf)$/.exec(id);
  if (!match || !match[1].endsWith(prefix(chat))) return null;
  const name = match[2] ? Buffer.from(match[2], "base64url").toString() : id;
  return { id, name, kind: match[3] === "txt" ? "text" : match[3] === "pdf" ? "pdf" : "image" };
}

// Make accepted uploads read-only. Fresh clients can offer these without including unsent drafts.
export async function markSent({ path }) {
  const file = await fs.open(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try { await file.chmod(0o400); } finally { await file.close(); }
}

export async function sentFiles(dir, chat) {
  if (!dir) return [];
  return (await filesOf(dir)).reverse().filter((f) => !(f.mode & 0o200)).map((f) => metadata(basename(f.path), chat)).filter(Boolean);
}

export async function attachment(dir, id, chat) {
  const file = metadata(id, chat);
  if (!file) return null;
  const path = join(dir, id);
  if (!(await fs.lstat(path).catch(() => null))?.isFile()) return null;
  if (file.kind === "image") return { ...file, path };
  const text = await fs.readFile(path, { encoding: "utf8", flag: constants.O_RDONLY | constants.O_NOFOLLOW }).catch(() => null);
  return text ? { ...file, path, text } : null;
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
