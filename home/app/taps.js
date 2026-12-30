// What the page must not lose when it draws a form anew: the look of a pressed button (tapsOf) and what a person typed or picked (typedOf).
// The taps on their way: what a pressed button shows from the tap until its answer. main.js begins, steps and ends them, and draws them again after each draw. No fetch and no state of the page: a test gives it plain objects.
import { doing } from "./logic.js";

// A form's own name, to find it again when it was drawn anew (another lane, another grouping, another tab of its track): the row, the action and the hidden fields. Text a person typed is not in it, nor `repo` and `tab`: they say where the tap comes back to.
// A document's form is its track and its tab: its text, its base, its branch and its file belong together and are kept together, so the server still sees when one of them is not the file's any more.
const DOC = "/doc", hiddenOf = (form) => [...form.querySelectorAll("input[type=hidden]")], isDoc = (form) => form.getAttribute("action") === DOC;
export const nameOf = (form) => JSON.stringify([form.closest("[data-row]")?.dataset.row ?? null, form.getAttribute("action"), ...hiddenOf(form).filter((f) => (isDoc(form) ? ["track", "tab"].includes(f.name) : f.name !== "repo" && f.name !== "tab")).map((f) => [f.name, f.value])]);
const wordsOf = (button) => (button.firstChild?.nodeType === 3 ? button.firstChild : null); // the text node is Preact's own: it stays. An icon has none

export const fieldsOf = (el) => [...el.querySelectorAll("input:not([type=hidden]), textarea")].filter((f) => f.type !== "file");
const partsOf = (form) => [...fieldsOf(form), ...(isDoc(form) ? hiddenOf(form).filter((f) => ["base", "branch", "file"].includes(f.name)) : [])];
// What a form holds at the moment it is sent, as [field, value, checked] of each field: typedOf's forget and find take it.
export const sentOf = (form) => partsOf(form).map((f) => [f, f.value, f.checked]);

// A Map of texts that a reload of the page keeps (sessionStorage: this tab's). With no storage, or no room in it, it lasts until the next load.
export function savedMap(key, store = () => sessionStorage) {
  let map;
  try { map = new Map(JSON.parse(store().getItem(key))); } catch { map = new Map(); }
  const save = () => { try { store().setItem(key, JSON.stringify([...map])); } catch { /* storage refused */ } };
  return { get: (k) => map.get(k), has: (k) => map.has(k), keys: () => [...map.keys()], set(k, v) { map.set(k, v); save(); }, delete(k) { if (map.delete(k)) save(); } };
}

// The markup of the chats this browser drew last, by address. The Cache API: a long chat is about 1 MB, more than sessionStorage has room for. Refused, missing or full: nothing is saved, and a chat loads from its stream alone.
export function savedChats(open = () => caches.open("forge.chats"), limit = 20) {
  return {
    async get(key) { try { return (await (await (await open()).match(key))?.text()) ?? null; } catch { return null; } },
    async set(key, text) {
      try {
        const cache = await open();
        await cache.delete(key); // so keys() is in the order of saving
        await cache.put(key, new Response(text));
        for (const old of (await cache.keys()).slice(0, -limit)) await cache.delete(old);
      } catch { /* storage refused or full: the next load reads the stream alone */ }
    },
  };
}

// What a person typed or picked in the open part of a row and on a track. The form goes when the row closes, moves to another group or is filtered away, and when another tab or another track is shown. So each value is kept here by its form's name and its own, and put back after each draw.
// It lasts until its form's POST ran, or Cancel for a document. kept: savedMap's, so a reload keeps it too. The chat's box has its own (chat.js), and the Start dialog too (startDrafts).
const HOLDS = ".hopen form, .track form:not(.chatbox form), .track #decision form, .track #answer form";
export function typedOf(root, kept = savedMap("forge.typed")) {
  const box = (f) => f.type === "radio" || f.type === "checkbox", keyIn = (name, f) => JSON.stringify([name, f.name, box(f) ? f.value : null]), keyOf = (form, f) => keyIn(nameOf(form), f);
  return {
    note(field) { const form = field.closest(HOLDS); if (form) for (const f of partsOf(form)) kept.set(keyOf(form, f), box(f) ? f.checked : f.value); }, // all of them: a radio that is picked takes the pick from another
    draw() {
      for (const form of root.querySelectorAll(HOLDS)) {
        for (const f of partsOf(form)) {
          const v = kept.get(keyOf(form, f)), at = box(f) ? "checked" : "value";
          if (v !== undefined && f[at] !== v) f[at] = v;
        }
        form.refreshReply?.();
      }
    },
    // name: the form's name when it was sent; closed since, it has no row to be named by. sent: sentOf's of that moment. What the person typed after it, in the form drawn anew, stays; in a document it stays with its branch and its file, and the text that was saved is its base.
    forget(name, sent) {
      const [text, base] = ["text", "base"].map((n) => sent.find(([f]) => f.name === n));
      if (base && kept.has(keyIn(name, text[0])) && kept.get(keyIn(name, text[0])) !== text[1]) return kept.set(keyIn(name, base[0]), text[1]);
      for (const [f, value, checked] of sent) if (kept.get(keyIn(name, f)) === (box(f) ? checked : value)) kept.delete(keyIn(name, f));
    },
    // The form of that name on the screen now: the one that was sent, or the one that took its place. Null when there is none.
    find(name, sent) { const keys = (fields) => fields.map((f) => keyIn(name, f)).join(); return [...root.querySelectorAll(HOLDS)].find((f) => nameOf(f) === name && keys(partsOf(f)) === keys(sent.map(([f]) => f))) ?? null; },
    // The texts that a person typed on a track, for the page that says it is gone: not the fields that only go with them.
    of: (track) => kept.keys().filter((k) => { const [form, name, picked] = JSON.parse(k); return picked === null && !["base", "branch", "file"].includes(name) && JSON.parse(form).some((p) => p?.[0] === "track" && p[1] === track); }).map((k) => kept.get(k)).filter((v) => v.trim()),
    // True when an edit of this document that was not saved is kept: its editor then opens again by itself (main.js).
    edits: (track, tab) => kept.has(JSON.stringify([JSON.stringify([null, DOC, ["track", track], ["tab", tab]]), "text", null])),
  };
}

// What a form answers: its action and the id, the card or the key that it names, or null for a form with none of them. One thing can be drawn in two places (a row, its open part, the track beside it), and the server runs one answer to it at a time (guard in server.js).
const thingOf = (form) => { const f = ["id", "card", "key"].map((n) => hiddenOf(form).find((h) => h.name === n)).find(Boolean); return f ? JSON.stringify([form.getAttribute("action"), f.name, f.value]) : null; };

// The question that a Reply form answers: its run and the id of the question, or null for another form and for a Reply to no question.
const questionOf = (form) => { if (form.getAttribute("action") !== "/reply") return null; const [card, ask] = ["card", "expectAsk"].map((n) => hiddenOf(form).find((f) => f.name === n)?.value); return ask ? JSON.stringify([card, ask]) : null; };

// A tap holds a button with a mark of its own, aria-disabled, and never with `disabled`: that one is Preact's, which writes it when new data turns a button off or on. With one mark for both, the end of a tap could not see what Home wrote meanwhile (#853).
// The browser still submits a form by a held button, so onSubmit in main.js refuses it. OFF in page.js gives both marks one look.
const HELD = "aria-disabled";
export const held = (button) => button?.getAttribute(HELD) === "true";

export function tapsOf(root) {
  const delivered = new Set(); // the questions (questionOf) whose answer was delivered: the page can show one on old data for as long as no new data is drawn. An id is of one occurrence, so a question that is asked again is another one
  const taps = new Map(); // tap id -> { form, by, name, thing, label, text, mine, looks }: label is what the pressed button says without the tap, text what it says now, mine each button that the tap holds, looks each button that has its look -> { label, wrote }
  const buttons = (form) => (form.elements ? [...form.elements].filter((e) => e.tagName === "BUTTON") : [...form.querySelectorAll("button")]); // elements: also a button that names the form from outside it (Open agent in the chat's box)
  const look = (t, b) => {
    const words = wordsOf(b), was = t.looks.get(b), label = words && (words.data === was?.wrote ? was.label : words.data); // else new, or a draw wrote the label since
    if (words) {
      if (b === t.by) t.label = label;
      t.text ??= b.name === "pick" && t.form.getAttribute("action") !== "/answer" ? "Starting…" : doing(label); // a pick is a model of the agent menu, which starts an agent; in an answer it is the choice
      words.data = t.text;
    }
    t.looks.set(b, { label, wrote: words && t.text });
    b.classList.add("going");
    b.setAttribute("aria-busy", "true");
  };
  const settle = () => { if (delivered.size) for (const form of root.querySelectorAll("form")) if (delivered.has(questionOf(form))) form.inert = true; };
  // Every form that answers the same thing is off, and the same button in each of them has the tap's look: also one that was drawn since.
  const paint = (t) => {
    const all = [...root.querySelectorAll("form")], same = (b) => !!t.by && b.name === t.by.name && b.value === t.by.value && (!!b.name || (t.looks.get(b)?.label ?? wordsOf(b)?.data ?? null) === t.label); // a button with no name is known by its label: one row can have two forms with the same fields
    if (t.by && !t.by.isConnected && t.form.getAttribute("action") !== "/start") { // a Start form drawn anew is a new one, maybe for other work: it takes no tap's look
      const form = all.find((f) => nameOf(f) === t.name && buttons(f).some(same)); // none: the row is gone, or the button is not offered now
      if (form) { t.form = form; t.by = buttons(form).find(same); }
    }
    for (const form of new Set([t.form, ...(t.thing ? all.filter((f) => thingOf(f) === t.thing) : [])])) {
      if (questionOf(form)) {
        form.inert = true;
        t.answers.add(form);
      }
      for (const b of buttons(form)) if (!held(b)) { b.setAttribute(HELD, "true"); t.mine.add(b); }
      const b = form === t.form ? t.by : buttons(form).find(same);
      if (b) look(t, b);
    }
  };
  return {
    // by: the button that was pressed, or null when the browser names none.
    begin(id, form, by) { const t = { form, by: by ?? null, name: nameOf(form), thing: thingOf(form), question: questionOf(form), label: null, text: null, mine: new Set(), answers: new Set(), looks: new Map() }; taps.set(id, t); paint(t); },
    // The step of a tap. Gives its form, or null for a tap that is not this page's or has its answer.
    step(id, text) { const t = taps.get(id); if (!t) return null; t.text = text; paint(t); return t.form; },
    draw() { for (const t of taps.values()) paint(t); settle(); },
    // ok: the POST ran. A question that it answered stays off, with no look of a tap, wherever the page still draws it.
    end(id, ok = false) {
      const t = taps.get(id);
      if (!t) return;
      taps.delete(id);
      if (ok && t.question) delivered.add(t.question);
      for (const form of t.answers) form.inert = false;
      settle();
      for (const b of t.mine) b.removeAttribute(HELD);
      for (const [b, { label, wrote }] of t.looks) {
        const words = wordsOf(b);
        if (words && words.data === wrote) words.data = label;
        b.classList.remove("going");
        b.removeAttribute("aria-busy");
      }
    },
  };
}
