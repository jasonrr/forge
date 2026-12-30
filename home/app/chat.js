// The chat of a track: mountChat runs the markup the server drew (chatTab in chat-page.js), and Chat is its component, the one outside main.js with hooks.
// The event stream draws the log piece by piece; the app never draws it again. The rules of the message shown at once are settle's, in logic.js.
import { html, render, useEffect, useLayoutEffect, useRef } from "../vendor/htm-preact.mjs";
import { settle, unanswered, sendable, takeable } from "./logic.js";
import { savedMap, savedChats } from "./taps.js";

const WAIT = 5000; // ms between two reopenings of the stream by itself
const AGAIN = 1500; // ms before a picture that failed is asked for once more
const SAVE = 3000; // ms between two savings of a chat that changes
export const visibleLogHeight = (log) => log.clientHeight - (parseFloat(log.parentElement?.style.getPropertyValue("--chat-controls")) || 0);
const questionTop = (log) => { const slot = log.querySelector("#decision"); return slot?.firstElementChild && slot.offsetHeight > visibleLogHeight(log) ? slot.getBoundingClientRect().top - log.getBoundingClientRect().top + log.scrollTop : null; };
// Allow fractional pixels, but respect even a short scroll into history or a question.
const atEnd = (log) => {
  if (log.scrollHeight - log.scrollTop - log.clientHeight <= 1) return true;
  const question = questionTop(log);
  return question !== null && Math.abs(log.scrollTop - question) <= 1;
};
const places = new Map(); // Same lifetime as this page, keyed like the transcript.

// Text a person typed outlives its chat (another agent took the track, the engine did not answer once, the person left) and a reload of the page: what is in the box is always here too, for the track's next one.
// A person's picture to web Home, for a chat or a start. { ok, id, said }: said is why it was not added.
export const uploadPicture = async (address, file) => {
  let status;
  try {
    const answer = await fetch(address, { method: "POST", headers: { accept: "application/json", "content-type": "application/octet-stream" }, body: file });
    status = answer.status;
    return await answer.json();
  } catch { // no JSON
    return { said: status === 413 ? "A picture is at most 7 MiB." : status >= 400 ? `Not added: the server refused it (${status}).` : "No answer came from web Home." };
  }
};
// What a paste holds for a chat or a start: null when none of its files is a picture. One that is too big or of another kind is given too, so takeable says why it is refused. only: its text is nothing but the names of the files (Finder puts them there), so it does not go into the box.
export const pastedFrom = (data, documents = false) => {
  const files = [...data.files];
  if (!files.length || (!documents && !files.some((f) => f.type.startsWith("image/")))) return null;
  return { files, only: data.getData("text/plain").split("\n").map((l) => l.trim()).filter(Boolean).every((l) => files.some((f) => f.name === l)) };
};

export const drafts = savedMap("forge.chat"), boxes = new Map(); // the track -> the text; the track -> what puts text back in the box on screen
const saved = savedChats();
const giveBack = (track, text) => { if (!text) return; const put = boxes.get(track); if (put) put(text); else drafts.set(track, text + (drafts.has(track) ? "\n" + drafts.get(track) : "")); };

// The text of each message whose POST has no answer yet, by its track and its number: another chat on the same track can send while the message before is still on its way. A page that is loaded again gets no answer any more, so the text is a draft again: it may have been sent, and the chat above the box shows that.
const flying = savedMap("forge.flying");
const posting = new Map(); // a chat can leave the screen and return before its Send or Stop settles
const sending = new Map(); // form -> answer, even after the chat leaves the screen
// A restart must wait until Send clears the saved text or restores the draft and pictures.
export async function waitForChatPosts(onToast) {
  if (!sending.size) return;
  const close = onToast({ title: "Home restarted.", text: "Waiting for a chat response before reloading.", sticky: true, pageOnly: true });
  while (sending.size) await Promise.all(sending.values());
  close();
}
let flights = 0;
for (const key of flying.keys().reverse()) { giveBack(JSON.parse(key)[0], flying.get(key)); flying.delete(key); } // the oldest last: giveBack puts a text above the others

const historyFiles = new Map();
export const recentFiles = (chatId) => historyFiles.get(chatId) ?? [];
const imgOf = (t) => {
  if (!t.url) { const name = document.createElement("span"); name.textContent = t.file.name; return name; }
  const img = document.createElement("img"); img.src = t.url; img.alt = t.file.name; return img;
};
const KEY = "forge.send";
let mode = "enter";
try { if (localStorage.getItem(KEY) === "mod") mode = "mod"; } catch { /* storage refused */ }

function mountComposer(root, { form, box, chatbox, thumbRow, attach, el, over, log, toEnd, onToast, address, setBtn, off, pending }) {
  const listen = { signal: over.signal };
  // Files for the next message: { file, url, node, state: "up" | "ok" | "bad", id }. url is a blob address: it is let go when neither the row, nor the message shown at once, uses it.
  let thumbs = [], urls = [];
  const freeUrls = () => {
    const used = over.signal.aborted ? [] : [...thumbs, ...(pending() ?? [])].map((t) => t.url);
    for (const u of urls) if (!used.includes(u)) URL.revokeObjectURL(u);
    urls = urls.filter((u) => used.includes(u));
  };
  const setThumbs = (next) => {
    const stay = log?.clientHeight > 0 && atEnd(log); // the row takes its room from the log
    thumbs = next;
    thumbRow.replaceChildren(...thumbs.map((t) => t.node));
    thumbRow.hidden = !thumbs.length;
    if (stay) toEnd();
    freeUrls();
    setBtn();
  };
  const upload = async (t) => {
    const r = await uploadPicture("/chat/upload?" + new URLSearchParams({ ...address, name: t.file.name }), t.file);
    t.state = r.ok ? "ok" : "bad";
    t.id = r.id;
    t.kind = r.kind ?? "image";
    t.block = r.block;
    t.node.className = "thumb " + t.state;
    if (!r.ok) { const why = document.createElement("span"); why.className = "mono"; why.textContent = r.said; t.node.append(why); }
    setBtn();
  };
  const refuse = (title) => onToast({ tone: "stop", title, text: "", sticky: false });
  const add = (files) => {
    if (off()) return refuse(off());
    const { take, refused } = takeable(files, thumbs.length);
    refused.forEach(refuse);
    const more = take.map((file) => {
      const t = { file, url: file.type.startsWith("image/") ? URL.createObjectURL(file) : null, node: document.createElement("div"), state: "up" }, x = document.createElement("button");
      if (t.url) urls.push(t.url);
      t.node.className = "thumb up";
      t.node.setAttribute("role", "listitem");
      x.type = "button";
      x.className = "gh";
      x.textContent = "×";
      x.setAttribute("aria-label", (t.url ? "Remove picture " : "Remove file ") + file.name);
      x.onclick = () => { setThumbs(thumbs.filter((o) => o !== t)); (off() ? el("more") : attach).focus(); }; // the focus does not go with the button
      t.node.append(imgOf(t), x);
      return t;
    });
    if (more.length) setThumbs([...thumbs, ...more]);
    more.forEach(upload);
  };

  // Which key sends: Enter (Shift Enter is a new line) or Cmd/Ctrl Enter. A touch screen never sends on a key.
  const showMode = () => { for (const k of root.querySelectorAll("[data-k]")) k.hidden = k.dataset.k !== mode; };
  root.addEventListener("click", (e) => {
    if (!e.target.closest("[data-send-toggle]")) return;
    e.stopPropagation?.();
    mode = mode === "mod" ? "enter" : "mod";
    try { localStorage.setItem(KEY, mode); } catch { /* as above */ }
    showMode();
  }, listen);
  root.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && root.querySelector(":popover-open")) {
      e.stopPropagation();
      return; // native dismissal returns focus to the trigger
    }
    if (e.target !== box || e.key !== "Enter" || e.shiftKey || e.isComposing) return;
    const may = sendable(box.value, thumbs);
    if (mode === "mod" && !e.metaKey && !e.ctrlKey) return;
    if (matchMedia("(pointer:coarse)").matches) return;
    e.preventDefault();
    if (may.ok || may.why) form.requestSubmit(); // the submit handler says why a picture holds the message back
  }, listen);

  // Files come in by paste, drop and the file input.
  el("choose").onclick = () => { el("images")?.hidePopover(); el("files").click(); };
  root.addEventListener("paste", (e) => {
    const paste = e.target === box && pastedFrom(e.clipboardData, true);
    if (!paste) return;
    if (paste.only) e.preventDefault(); // else the words go into the box
    add(paste.files);
  }, listen);
  const drags = (e) => [...e.dataTransfer.types].includes("Files") && (e.preventDefault(), true); // not prevented, the browser leaves Home for the file
  root.addEventListener("dragover", (e) => { if (drags(e) && !off()) chatbox.classList.add("drag"); }, listen);
  root.addEventListener("dragleave", (e) => { if (!chatbox.contains(e.relatedTarget)) chatbox.classList.remove("drag"); }, listen);
  root.addEventListener("drop", (e) => { chatbox.classList.remove("drag"); if (drags(e)) { e.stopPropagation?.(); add([...e.dataTransfer.files]); } }, listen);
  root.addEventListener("change", (e) => {
    if (e.target.type !== "file" || (e.target.form && e.target.form !== form)) return;
    const files = [...e.target.files];
    e.target.value = ""; // the same file can be picked again
    add(files);
  }, listen);

  showMode();
  return { get thumbs() { return thumbs; }, freeUrls, setThumbs, refuse };
}

// Free replies keep their own /reply form, so a replaced question cannot receive an old answer.
export function mountReply(root) {
  if (!root) return;
  const el = (name) => root.querySelector("[data-part=" + name + "]"), box = root.querySelector("textarea"), form = box.form;
  const over = new AbortController(), btn = root.querySelector(".round"), note = el("note");
  const onToast = ({ title }) => { note.textContent = title; note.hidden = false; };
  const setBtn = () => { btn.disabled = !sendable(box.value, composer.thumbs).ok; };
  const composer = mountComposer(root, { box, form, chatbox: root, thumbRow: el("thumbs"), attach: el("choose"), el, over,
    onToast, address: { card: form.elements.card.value }, setBtn, off: () => false, pending: () => [] });
  box.oninput = setBtn;
  form.replyFiles = (body) => {
    const may = sendable(box.value, composer.thumbs);
    if (!may.ok) { if (may.why) composer.refuse(may.why); return false; }
    const sent = composer.thumbs;
    for (const t of sent) body.append("image", t.id);
    return () => composer.setThumbs(composer.thumbs.filter((t) => !sent.includes(t)));
  };
  form.refreshReply = setBtn;
  setBtn();
  return () => { over.abort(); composer.freeUrls(); };
}

// root holds chatTab's markup. Every listener is on root or inside it. onToast(toast): a refusal. onChanged(): the track must be read again; its promise ends when that is drawn. Gives the function that unmounts.
export function mountChat(root, { onToast, onChanged, assistant = false, view = {} }) {
  const el = (id) => root.querySelector("#" + id);
  const log = el("log"), chat = el("chat"), queued = el("queued"), latest = el("latest"), reconnecting = el("reconnecting"), said = el("said");
  const showSaid = ({ ok, said: text, location, launch }) => {
    said.textContent = text;
    said.className = ok ? "said" : "said bad";
    if (launch && /^\/(?:track)?\?repo=/.test(location ?? "")) {
      const link = document.createElement("a");
      link.href = location;
      link.textContent = "View in Home";
      said.append(document.createTextNode(" "), link);
    }
    said.hidden = false;
  };
  const form = root.querySelector('form[action="/chat/send"]'), box = form.querySelector("textarea"), btn = form.querySelector("button.round"), place = (name) => form.querySelector(`[name=${name}]`).value;
  const thumbRow = el("thumbs"), chatbox = root.querySelector(".chatbox"), attach = root.querySelector(".attach");
  const track = place("track"), draftKey = assistant ? chat.dataset.chat : track, over = new AbortController(), listen = { signal: over.signal };

  // Reuse disclosures by first appearance, including when one row gains a parent.
  // The summary itself keeps keyboard focus while its words change.
  const activity = (old, next) => {
    const focus = document.activeElement;
    const before = new Map([...old.querySelectorAll("[data-key]")].map(row => [row.dataset.key, row]));
    const parent = next.querySelector(":scope > details:not([data-key])");
    const was = old.querySelector(":scope > details:not([data-key])");
    old.hidden = next.hidden;
    if (parent && was) {
      was.firstElementChild.innerHTML = parent.firstElementChild.innerHTML;
    }
    const switching = !!parent !== !!was;
    if (parent && !was && old.querySelector("details[open]")) parent.open = true;
    const dest = parent ? (was || parent).lastElementChild : switching ? next : old;
    const incoming = [...next.querySelectorAll("[data-key]")];
    if (switching) dest.replaceChildren();
    let at = dest.firstElementChild;
    for (const row of incoming) {
      const prior = before.get(row.dataset.key);
      if (prior) {
        prior.className = row.className;
        for (const i of [0,1]) {
          const a = prior.children[i], b = row.children[i];
          if (!a.isEqualNode(b)) a.innerHTML = b.innerHTML;
        }
        before.delete(row.dataset.key);
      }
      const node = prior ?? row;
      if (node !== at) dest.insertBefore(node, at);
      at = node.nextElementSibling;
    }
    if (switching) old.replaceChildren(...next.children);
    else for (const row of before.values()) row.remove();
    if (focus?.isConnected && document.activeElement !== focus) focus.focus({ preventScroll:true });
  };
  const shareFiles = (row) => {
    if (row?.classList?.contains("issues")) {
      for (const slot of row.querySelectorAll(".share-files")) {
        for (const file of recentFiles(chat.dataset.chat)) {
          if (file.kind !== "image" || [...slot.querySelectorAll("input")].some((box) => box.value === file.id)) continue;
          const label = document.createElement("label"), check = document.createElement("input");
          check.type = "checkbox";
          check.value = file.id;
          label.append(check, document.createTextNode(" Include " + file.name + " on GitHub"));
          slot.append(label);
        }
      }
      return;
    }
    const slot = row?.querySelector?.(".share-files");
    if (!slot) return;
    const files = recentFiles(chat.dataset.chat), start = row.querySelector('form[action="/chat/send"]');
    if (!start || !files.length) return;
    if (!slot.childElementCount) slot.textContent = "Share with the agent";
    for (const file of files) {
      if ([...slot.querySelectorAll("input")].some((box) => box.value === file.id)) continue;
      const label = document.createElement("label"), box = document.createElement("input"), preview = document.createElement("pre");
      box.type = "checkbox";
      box.value = file.id;
      label.append(box, document.createTextNode(" " + file.name));
      preview.hidden = true;
      slot.append(label, preview);
      box.onchange = async () => {
        preview.hidden = !box.checked || file.kind === "image";
        if (preview.hidden || box.dataset.ready) return;
        preview.textContent = "Reading file…";
        box.disabled = true;
        try {
          const body = new URLSearchParams({ repo: place("repo"), track, chat: chat.dataset.chat, image: file.id });
          const r = await (await fetch("/chat/preview", { method: "POST", body })).json();
          if (!r.block) throw new Error();
          preview.textContent = r.block;
          box.dataset.ready = "yes";
        } catch {
          preview.textContent = "File unavailable. Send it again before sharing.";
          box.checked = false;
        } finally { box.disabled = false; }
      };
    }
  };
  // A known id replaces its element, empty html removes it, a new id goes at the end of #chat (a queued message, "q-", at the end of #queued).
  const draw = ({ id, html: text }, old) => {
    if (text === "") { old?.remove(); return; }
    if (old && old.classList?.contains("tools")) {
      const div = document.createElement("div");
      div.innerHTML = text;
      activity(old, div.firstElementChild);
      return;
    }
    if (old) { const open = old.open === true; old.outerHTML = text; if (open) el(id).open = true; return; } // a group the reader opened stays open
    const div = document.createElement("div");
    div.innerHTML = text;
    (id.startsWith("q-") ? queued : chat).append(div.firstElementChild);
  };

  const compose = root.querySelector(".track:not(.assistant-page) .compose");
  const measure = () => {
    if (!compose?.offsetHeight) return;
    const covered = log.getBoundingClientRect().bottom - compose.getBoundingClientRect().top;
    chatbox.style.setProperty("--chat-controls", covered + "px");
  };
  measure(); // The first question can arrive before ResizeObserver runs.
  const toEnd = () => { if (restoring) return; log.scrollTop = questionTop(log) ?? log.scrollHeight; latest.hidden = true; };
  // A reader at the end of the log stays there when a picture loads late. Asked after the load, the log is taller and nobody is at its end, so the scroll keeps it: only a move up leaves the end.
  let ended = atEnd(log), top = log.scrollTop;
  log.tabIndex = -1; // a click in the log gives it the keys that scroll
  const showLatest = (edge) => {
    const slot = el("decision");
    if (edge || !slot?.firstElementChild) { latest.hidden = edge; return; }
    const r = slot.getBoundingClientRect(), rect = log.getBoundingClientRect();
    latest.hidden = r.top < rect.top + visibleLogHeight(log) && r.bottom > rect.top;
  };
  log.onscroll = () => {
    if (!log.clientHeight || view.hidden) return;
    if (restoring && log.scrollTop === top) return;
    if (restoring) finishRestore();
    const edge = atEnd(log);
    ended = edge || (questionTop(log) === null && ended && log.scrollTop >= top);
    top = log.scrollTop;
    showLatest(edge);
    places.delete(key);
    if (!ended) { // not edge: text that came after a scroll to the end is no move of the reader
      places.set(key, { top, compact: log.closest?.(".track")?.classList.contains("compact") });
      if (places.size > 20) places.delete(places.keys().next().value);
    }
  };

  // A stream can deliver many pieces between paints. Read the position before
  // the first change and follow once, unless the reader moved in the meantime.
  let frame = null;
  const follow = (start, bottom) => {
    const finish = () => {
      frame = null;
      if (over.signal.aborted || view.hidden || !log.clientHeight) return;
      // Only a move up, or one inside a long question, is the reader's: typing, a picture and scroll anchoring move the log down.
      if (log.scrollTop < start || (log.scrollTop !== start && questionTop(log) !== null)) return;
      // Someone at the bottom of a long question has already read its start.
      if (bottom) log.scrollTop = log.scrollHeight;
      else { ended = true; toEnd(); }
    };
    if (typeof requestAnimationFrame === "function") frame = requestAnimationFrame(finish);
    else finish();
  };

  // Keep a reader at the end as the composer or the window changes.
  let high = log.clientHeight;
  const sized = typeof ResizeObserver === "function" ? new ResizeObserver(() => {
    const atTail = Math.abs(log.scrollHeight - log.scrollTop - high) <= 1;
    high = log.clientHeight;
    measure();
    if (high && !restoring && atTail) log.scrollTop = log.scrollHeight;
  }) : null;
  sized?.observe(log);
  if (compose) sized?.observe(compose);

  view.drawCard = (card) => {
    const slot = el("decision"), before = slot.textContent;
    const stay = !view.hidden && log.clientHeight && atEnd(log);
    render(view.hidden ? null : card, slot);
    if (view.hidden || before === slot.textContent || !log.clientHeight) return;
    if (stay) toEnd();
    else showLatest(atEnd(log));
  };

  const keep = () => { if (box.value.trim()) drafts.set(draftKey, box.value); else drafts.delete(draftKey); }; // after each change of the box
  root.addEventListener("input", (e) => { if (e.target === box) { keep(); setBtn(); if (ended && log.clientHeight) toEnd(); } }, listen);

  // The copy: the chat as this browser drew it last, or as it was when the stream was lost. It shows while the stream draws #chat out of sight, and ready swaps the two.
  // inert: an old Allow, link or form in it acts on nothing. Its ids go, because a piece is found by its id and an id belongs to one connection (#742).
  let copy = null, caught = false, saving = null, bubble = null;
  const key = "/saved-chat?" + new URLSearchParams({ repo: place("repo"), path: track, chat: chat.dataset.chat });
  let restoring = places.has(key);
  // Otherwise a picture growing above the reader sends the same scroll as a move by hand.
  if (restoring) log.style.overflowAnchor = "none";
  const finishRestore = () => { restoring = false; log.style.overflowAnchor = ""; };
  const jump = () => { finishRestore(); places.delete(key); ended = true; toEnd(); };
  view.restore = () => {
    if (view.hidden || !log.clientHeight) return;
    const place = places.get(key);
    if (place) {
      log.scrollTop = place.top;
      if (place.compact && log.scrollTop >= place.top - 1) { // at the end of a short log the header would open again, and scroll
        log.closest?.(".track")?.classList.add("compact");
        log.scrollTop = place.top;
      }
    } else toEnd();
    top = log.scrollTop;
    if (restoring && (copy || caught)) {
      const bottom = log.getBoundingClientRect().bottom;
      // Lazy pictures below the view may never load.
      const waiting = [...(copy ?? chat).querySelectorAll(".pic img")].find((img) =>
        img.naturalWidth === 0 && img.getClientRects().length && img.getBoundingClientRect().top <= bottom);
      if (waiting && !waiting.complete) {
        // Start even a distant picture above the reader. Keep the saved markup lazy.
        Promise.resolve().then(() => {
          waiting.loading = "eager";
          waiting.loading = "lazy";
        });
      }
      if (!waiting && caught) finishRestore();
    }
    ended = atEnd(log);
    showLatest(ended);
  };
  const catching = () => { reconnecting.textContent = "Catching up…"; reconnecting.hidden = false; };
  const hold = (fill) => {
    copy = document.createElement("div");
    copy.className = "chat";
    copy.inert = true;
    chat.before(copy);
    fill(copy);
    for (const n of copy.querySelectorAll("[id]")) n.removeAttribute("id");
    chat.hidden = true;
  };
  const rows = () => [...chat.children].filter((n) => n !== bubble);
  const keepChat = () => {
    clearTimeout(saving);
    saving = null;
    if (caught && rows().length) saved.set(key, rows().map((n) => n.outerHTML).join(""));
  };
  saved.get(key).then((old) => {
    if (!old || copy || caught || over.signal.aborted) return;
    hold((c) => { c.innerHTML = old; });
    if (bubble) copy.append(bubble);
    catching();
    view.restore();
  });

  // The message shown at once: settle says what becomes of it, and it is always the last child of #chat, or of the copy while that shows.
  let pending = null, lostToast = null; // lostToast: closes the toast of a send with no answer
  const move = (next) => {
    const shown = copy ?? chat;
    if (next === pending) { if (bubble && shown.lastElementChild !== bubble) shown.append(bubble); return; }
    pending = next;
    if (next || !copy) bubble?.remove(); // else the stream has it, out of sight: the bubble stays in the copy and goes with it
    bubble = null;
    freeUrls();
    if (!pending) return;
    const text = document.createElement("div"), line = document.createElement("span");
    bubble = document.createElement("div");
    bubble.className = "user " + (pending.state === "failed" ? "failed" : "pend");
    text.textContent = pending.text;
    if (pending.text || !pending.pics.length) bubble.append(text);
    if (pending.pics.length) { const pics = document.createElement("span"); pics.className = "pics"; pics.append(...pending.pics.map(imgOf)); bubble.append(pics); }
    line.className = "mono";
    line.textContent = { sending: "Sending…", sent: "", failed: pending.why }[pending.state];
    if (line.textContent) bubble.append(line);
    shown.append(bubble);
  };

  const stop = el("stop"), stopDraft = el("stopDraft"), options = el("options"), images = el("images");
  const id = JSON.stringify([track, chat.dataset.chat]), post = posting.get(id) ?? { held: false };
  const update = () => {
    post.refresh?.();
    if (!post.held && !post.guard && !post.refresh) posting.delete(id);
  };
  let off;
  const composer = mountComposer(root, { box, form, chatbox, thumbRow, attach, el, over, log, toEnd, onToast,
    address: { repo: place("repo"), track, chat: place("chat") }, setBtn: () => setBtn(), off: () => off, pending: () => pending?.pics });
  const { setThumbs, freeUrls, refuse } = composer;
  const forceDisabled = () => !caught || el("status")?.dataset.working === undefined || post.held || !!post.guard || !!el("status")?.dataset.stopOff;
  const setBtn = () => {
    chat.dataset.ready = String(caught);
    const status = el("status")?.dataset;
    const working = status?.working !== undefined, draft = !!box.value.trim() || composer.thumbs.length > 0;
    const noStop = !working || post.held || !!post.guard || !!status?.stopOff;
    if (document.activeElement === stopDraft && (!draft || noStop)) {
      options.hidePopover();
      el("more").focus();
    }
    stop.hidden = !working || draft;
    stopDraft.hidden = !working || !draft;
    stop.disabled = stopDraft.disabled = noStop;
    for (const button of queued.querySelectorAll('form[action="/chat/force"] button')) button.disabled = forceDisabled();
    stop.title = stopDraft.title = status?.stopOff || "Stop";
    btn.hidden = !stop.hidden;
    btn.disabled = post.held || !!off || !sendable(box.value, composer.thumbs).ok;
    btn.title = off || "Send";
  };
  const sendOff = () => {
    off = el("status")?.dataset.sendOff ?? off;
    box.dataset.ph ??= box.placeholder;
    box.disabled = attach.hidden = !!off;
    if (off && images.matches(":popover-open")) { images.hidePopover(); el("more").focus(); }
    box.placeholder = off || box.dataset.ph;
    setBtn();
  };

  let events;
  const connect = () => {
    events?.close(); // the server gives a chat at most 4 streams
    const on = events = new EventSource("/chat/events?" + new URLSearchParams({ repo: place("repo"), path: track, tab: "chat", chat: chat.dataset.chat })); // chat: the relay this was drawn for; a newer one in the same worktree is not this chat
    const current = () => events === on && !over.signal.aborted;
    on.addEventListener("piece", (e) => {
      if (!current() || on.readyState === 2) return;
      if (!copy) reconnecting.hidden = true;
      const check = !copy && !restoring && frame === null;
      const stay = check && log.clientHeight > 0 && atEnd(log);
      const start = stay && log.scrollTop;
      const bottom = stay && questionTop(log) !== null && log.scrollHeight - start - log.clientHeight <= 1;
      const p = JSON.parse(e.data), old = el(p.id);
      draw(p, old);
      if (assistant && p.html.includes("share-files")) shareFiles(el(p.id));
      const was = pending;
      move(settle(was, { piece: { ...p, known: !!old } }));
      if (was?.lost && !pending) { // the answer was lost, but the message was sent: its text must not go twice. Anything typed since stays.
        if (box.value === was.text) box.value = "";
        else if (was.text && box.value.startsWith(was.text + "\n")) box.value = box.value.slice(was.text.length + 1); // what giveBack put in front of it
        keep();
        setThumbs(composer.thumbs.filter((t) => !was.pics.includes(t)));
        if (said.textContent === was.why) said.hidden = true;
        lostToast?.();
        lostToast = null;
      }
      if (p.id === "status") sendOff();
      else if (p.id.startsWith("q-") || p.id.startsWith("r-")) setBtn();
      if (stay) follow(Math.min(start, log.scrollTop), bottom); else if (check) showLatest(false);
      if (caught) saving ??= setTimeout(keepChat, SAVE);
    });
    // A piece's id counts from the start of its own connection, and a terminal chat's replay starts at a later event each time (the last 200).
    // So each connection draws from nothing: an id of the stream before is never a box for this one's text (#742).
    // The chat on screen becomes the copy.
    on.addEventListener("open", () => {
      if (!current()) return;
      if (saving) keepChat(); // the change that waits: the rows are still here
      caught = false;
      setBtn();
      reconnecting.hidden = true;
      if (!copy && rows().length) hold((c) => c.append(...chat.children)); // a sent message goes with it: the replay has it
      chat.replaceChildren();
      queued.replaceChildren();
      el("live").hidden = true;
      if (copy) { copy.inert = true; catching(); }
      move(settle(pending, { open: true }));
    });
    on.addEventListener("ready", () => {
      if (!current()) return;
      caught = true;
      setBtn();
      if (copy) {
        const seen = log.clientHeight > 0, stay = atEnd(log), at = log.scrollTop, old = copy; // read before the log changes
        copy = null;
        chat.hidden = false;
        if (bubble) chat.append(bubble);
        old.remove();
        reconnecting.hidden = true;
        if (seen && stay) toEnd();
        else { if (seen) log.scrollTop = at; latest.hidden = false; } // hidden by another tab: Chat's toEnd on return takes the button away for a reader who was at the end
      }
      if (restoring) view.restore();
      move(settle(pending, { ready: true }));
      keepChat();
    });
    // The browser reconnects by itself, and a reconnect replays every piece. A source it closed for good (a 403, 404 or 429) does not.
    // After a Home restart the first answer can be a 404 (its data is not loaded): the chat reads the track and tries again after 5 s.
    on.addEventListener("error", () => { if (!current()) return; caught = false; setBtn(); reconnecting.textContent = "Reconnecting…"; reconnecting.hidden = false; if (on.readyState === 2) reopen(WAIT); });
    // The relay ended: the status piece says so, except for an assistant that ended normally; asking again would only start a watch that ends at once.
    // changed: the chat of this track is another one now, and no piece says so: this chat's forms would only be refused (#603).
    on.addEventListener("gone", (e) => {
      if (!current()) return;
      on.close();
      caught = false; setBtn();
      el("live").hidden = true;
      const changed = JSON.parse(e.data || "{}").changed === true;
      reconnecting.textContent = "Reconnecting…";
      reconnecting.hidden = !changed;
      if (changed) reopen(0);
      else if (copy) { // no ready came and none will: the copy stays, to read. Its forms go: what they answer ended with the agent.
        for (const f of copy.querySelectorAll("form")) f.remove();
        copy.inert = false;
      }
      if (assistant && !changed) reopen(WAIT);
    });
  };
  // The app reads the track: another chat id mounts another chat, and this one is over. Still here: it is the same chat (a relay that was restarted keeps its id), so its stream opens again.
  // One rule for the reopening: the first after a gone is at once, a later one no sooner than 5 s after the last (a chat that /api/track still names would loop), and there is never more than one timer.
  let last = -Infinity, timer = null;
  const again = async () => { clearTimeout(timer); timer = null; last = Date.now(); await onChanged(); if (!over.signal.aborted) connect(); };
  const reopen = (least) => {
    if (timer) return;
    const wait = Math.max(least, last + WAIT - Date.now());
    if (wait <= 0) again(); else timer = setTimeout(again, wait);
  };
  latest.onclick = jump;

  if (assistant) root.addEventListener("click", (e) => {
    const prompt = e.target.closest(".issues [data-prompt]")?.dataset.prompt;
    if (!prompt) return;
    box.value = prompt + (box.value ? "\n" + box.value : "");
    box.dispatchEvent(new Event("input", { bubbles: true }));
    box.focus();
  }, listen);
  if (assistant) root.addEventListener("change", (e) => {
    if (e.target.name !== "change") return;
    const card = e.target.closest(".issues");
    if (!card) return;
    const count = card.querySelectorAll("[name=change]:checked").length, apply = card.querySelector(".primary");
    apply.disabled = !count;
    if (card.querySelectorAll("[name=change]").length > 1) apply.textContent = `Apply ${count} change${count === 1 ? "" : "s"}`;
    for (const image of e.target.closest(".change").querySelectorAll(".share-files input")) image.disabled = !e.target.checked;
  }, listen);
  root.addEventListener("submit", async (e) => {
    const f = e.target, send = f === form, text = send ? box.value : "";
    if (!f.action.includes("/chat/")) return;
    const forcing = f.action.endsWith("/chat/force"), stopping = f.action.endsWith("/chat/stop"), end = f.action.endsWith("/chat/end");
    if ((stopping || end) && options.matches(":popover-open")) options.hidePopover();
    if (end) return; // main.js posts it: it asks first, in the app's dialog
    e.preventDefault();
    if (sending.has(f) || (send && (post.held || off)) || (stopping && stop.disabled) || (forcing && forceDisabled())) return;
    const may = send ? sendable(text, composer.thumbs) : { ok: true }, pics = send ? composer.thumbs : [], flight = JSON.stringify([draftKey, ++flights]);
    if (!may.ok) { if (may.why) refuse(may.why); return; }
    const body = new URLSearchParams(new FormData(f));
    const batch = f.closest?.(".issues");
    if (batch && body.get("answer") === "allow") {
      for (const pick of batch.querySelectorAll("[name=change]:checked")) {
        body.append("change", pick.value);
        for (const image of pick.closest(".change").querySelectorAll(".share-files input:checked")) body.append("image" + pick.value, image.value);
      }
      if (!body.has("change")) return refuse("Choose at least one issue change.");
    }
    if (body.has("offer") && f.action.endsWith("/chat/send")) {
      for (const field of f.closest?.(".offer")?.querySelectorAll(".share-files input:checked") ?? []) {
        if (field.disabled) return refuse("Wait for the selected file preview.");
        body.append("image", field.value);
      }
    }
    for (const t of pics) body.append("image", t.id);
    let answered;
    sending.set(f, new Promise((resolve) => { answered = resolve; }));
    said.hidden = true; // the refusal of the send before is not this one's
    if (stopping || forcing || send) { post.held = true; setBtn(); }
    if (send) {
      // A quick second tap in the same slot must not interrupt the new turn.
      clearTimeout(post.guard);
      post.guard = setTimeout(() => { post.guard = null; update(); }, 450);
      if (text) flying.set(flight, text);
      box.value = ""; // it stays usable: what is typed now is the next message
      keep();
      move({ text, pics, state: "sending", why: null, ...(copy ? { replay: true } : {}) }); // an older message of the same words in the replay must not take it
      setThumbs([]);
      jump();
    }
    let r, status;
    try {
      const answer = await fetch(f.action, { method: "POST", body, headers: { accept: "application/json" } });
      status = answer.status;
      r = await answer.json();
    } catch { // no JSON: a 4xx ran nothing; a 5xx, or no answer, can be a post that ran
      r = status === 413 ? { said: unanswered(status).toast.title } : status >= 400 && status < 500 ? { said: `Nothing ran: the server refused it (${status}). Load the page again.` }
        : { lost: true, said: assistant && !track ? "No answer came. Check Home or this chat before trying again." : "No answer came: it may have been sent. Look at the chat before you try again." };
    }
    sending.delete(f);
    answered();
    flying.delete(flight); // the answer came: it ran, or the text goes back into the box below
    const echoed = send && !pending && !r.launch; // the stream has shown the message already
    if (send || stopping || forcing) { post.held = false; update(); }
    if (r.ok && r.launch) {
      if (send) { bubble?.remove(); move(null); } // the relay has no copy of a Start request, even during replay
      if (over.signal.aborted) onToast({ tone: "done", title: r.said });
      else showSaid(r);
      return;
    }
    if (r.ok || (r.lost && echoed)) {
      if (send && pics.length && assistant) {
        const sent = pics.map((t) => ({ id: t.id, name: t.file.name, kind: t.kind }));
        historyFiles.set(chat.dataset.chat, [...sent, ...recentFiles(chat.dataset.chat)].slice(0, 200));
        for (const row of root.querySelectorAll(".offer, .issues")) shareFiles(row);
      }
      if (send) move(settle(pending, { ok: true }));
      if (!over.signal.aborted) {
        if (f.action.endsWith("/chat/restart") || (assistant && (send || f.action.endsWith("/chat/retry-review")) && events.readyState === 2)) await again();
        else if (assistant && f.action.endsWith("/chat/retry-review")) await onChanged();
      }
      return;
    }
    const stay = log.clientHeight > 0 && atEnd(log); // before the reason and the line below take room
    if (send && !echoed) { move(settle(pending, { refused: r.said, lost: r.lost })); giveBack(draftKey, text); if (!over.signal.aborted) setThumbs([...pics, ...composer.thumbs]); }
    if (assistant && over.signal.aborted) {
      if (!r.launch && !(f.action.endsWith("/chat/send") && !track && r.lost)) return;
    } else {
      showSaid(r);
      if (stay) toEnd();
    }
    const close = onToast({ tone: "stop", title: r.lost ? "That may have been sent" : "That did not run", text: r.said, sticky: true });
    if (r.lost && send && !echoed) lostToast = close;
  }, listen);

  // load and error do not bubble, so both are caught on their way down.
  root.addEventListener("load", () => {
    if (restoring) view.restore();
    else if (ended && log.clientHeight > 0) toEnd();
  }, { ...listen, capture: true });
  // The first picture an agent sends in a chat can be a 404 for about a second, until Home has read the relay's record.
  root.addEventListener("error", (e) => {
    const img = e.target;
    if (!img.matches?.(".pic img")) return;
    if (img.dataset.again) { img.closest("a.pic")?.replaceWith(document.createTextNode(img.alt)); if (restoring) view.restore(); return; } // a name in a sentence that is no file: its words stay
    img.dataset.again = "1";
    const timer = setTimeout(() => { if (img.isConnected) img.src = img.src; }, AGAIN); // the same address set again is fetched again
    over.signal.addEventListener("abort", () => clearTimeout(timer), { once: true });
  }, { ...listen, capture: true });

  const put = (text) => { box.value = text + (box.value ? "\n" + box.value : ""); keep(); setBtn(); };
  posting.set(id, post);
  post.refresh = setBtn;
  boxes.set(draftKey, put);
  if (drafts.has(draftKey)) put(drafts.get(draftKey));
  sendOff();
  connect();
  return () => {
    if (saving) keepChat();
    sized?.disconnect();
    over.abort();
    if (post.refresh === setBtn) { post.refresh = null; update(); }
    clearTimeout(timer);
    events.close();
    freeUrls();
    if (boxes.get(draftKey) === put) { boxes.delete(draftKey); keep(); } else giveBack(draftKey, box.value.trim() && box.value); // the next chat can be there already
  };
}

// chat: { id, html } of GET /api/track. The parent keys it by the id, so its markup goes in once and a later html is never drawn: the stream has what is newer. hidden: another tab of the track shows.
export function Chat({ chat, hidden, agent, card, answer, onToast, onChanged }) {
  if (chat.files) historyFiles.set(chat.id, chat.files);
  const root = useRef(null), view = useRef({}), el = (id) => root.current?.querySelector("#" + id);
  // The parent may already have changed layout by the time this tab hides.
  // Use the last visible scroll event, not the now collapsed log.
  view.current.hidden = hidden;
  useLayoutEffect(() => { root.current.innerHTML = chat.html; const slot = el("decision"), reply = el("answer"), dispose = mountChat(root.current, { onToast, onChanged, assistant: chat.assistant, view: view.current }); return () => { render(null, slot); render(null, reply); dispose(); }; }, []);
  useLayoutEffect(() => { view.current.drawCard(card); });
  useLayoutEffect(() => { render(answer, el("answer")); });
  const there = !!agent, off = agent?.off ?? null;
  useEffect(() => { const b = root.current.querySelector(".toagent"); b.hidden = !there; b.disabled = off !== null; b.title = off ?? ""; const why = root.current.querySelector(".whyoff"); why.hidden = off === null; why.textContent = off ?? ""; }, [there, off]); // the markup is drawn once, and the button comes and goes with the agent
  useLayoutEffect(() => { if (!hidden) view.current.restore(); }, [hidden]);
  return html`<div class=${"tpane chatpane" + (hidden ? " chatheld" : "")} tabindex="-1" inert=${hidden || null} ref=${root}></div>`;
}
