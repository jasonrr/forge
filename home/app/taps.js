// What the page must not lose when it draws a form anew: the look of a pressed button (tapsOf) and what a person typed or picked (typedOf).
// The taps on their way: what a pressed button shows from the tap until its answer. main.js begins, steps and ends them, and draws them again after each draw. No fetch and no state of the page: a test gives it plain objects.
import { doing } from "./logic.js";

// A form's own name, to find it again when its row was drawn anew (another lane, another grouping): the row, the action and the hidden fields. Text a person typed is not in it, nor `repo`: that is where the tap comes back to, and the filter changes it.
export const nameOf = (form) => JSON.stringify([form.closest("[data-row]")?.dataset.row ?? null, form.getAttribute("action"), ...[...form.querySelectorAll("input[type=hidden]")].filter((f) => f.name !== "repo").map((f) => [f.name, f.value])]);
const wordsOf = (button) => (button.firstChild?.nodeType === 3 ? button.firstChild : null); // the text node is Preact's own: it stays. An icon has none

export const fieldsOf = (el) => [...el.querySelectorAll("input:not([type=hidden]), textarea")];

// What a person typed or picked in the open part of a row. The part goes when the row closes, moves to another group or is filtered away, so each value is kept here by its form's name and its own, and put back after each draw.
// It lasts until its form's POST ran, or the page is loaded again.
export function typedOf(root) {
  const kept = new Map(), box = (f) => f.type === "radio" || f.type === "checkbox", keyIn = (name, f) => JSON.stringify([name, f.name, box(f) ? f.value : null]), keyOf = (form, f) => keyIn(nameOf(form), f);
  return {
    note(field) { const form = field.closest(".hopen form"); if (form) for (const f of fieldsOf(form)) kept.set(keyOf(form, f), box(f) ? f.checked : f.value); }, // all of them: a radio that is picked takes the pick from another
    draw() { if (kept.size) for (const form of root.querySelectorAll(".hopen form")) for (const f of fieldsOf(form)) { const v = kept.get(keyOf(form, f)), at = box(f) ? "checked" : "value"; if (v !== undefined && f[at] !== v) f[at] = v; } },
    // name: the form's name when it was sent; closed since, it has no row to be named by. sent: [field, value, checked] of that moment. What the person typed after it, in the row drawn anew, stays.
    forget(name, sent) { for (const [f, value, checked] of sent) if (kept.get(keyIn(name, f)) === (box(f) ? checked : value)) kept.delete(keyIn(name, f)); },
    // The form of that name on the screen now: the one that was sent, or the one that took its place. Null when there is none.
    find(name, sent) { const keys = (fields) => fields.map((f) => keyIn(name, f)).join(); return [...root.querySelectorAll(".hopen form")].find((f) => nameOf(f) === name && keys(fieldsOf(f)) === keys(sent.map(([f]) => f))) ?? null; },
  };
}

export function tapsOf(root) {
  const taps = new Map(); // tap id -> { form, by, buttons, name, label, shown, text }: label is what the button says without the tap, shown what the tap wrote last, text what it says now
  const hold = (t) => { t.buttons = [...t.form.querySelectorAll("button:not(:disabled)")]; for (const b of t.buttons) b.disabled = true; };
  const paint = (t) => {
    if (!t.by) return;
    if (!t.by.isConnected) {
      if (t.form.getAttribute("action") === "/start") return; // a Start form drawn anew is a new one, maybe for other work: it takes no tap's look
      const { name, value } = t.by, same = (b) => b.name === name && b.value === value && (name || (wordsOf(b)?.data ?? null) === t.label); // a button with no name is known by its label: one row can have two forms with the same fields
      const form = [...root.querySelectorAll("form")].find((f) => nameOf(f) === t.name && [...f.querySelectorAll("button")].some(same));
      if (!form) return; // the row is gone, or the button is not offered now
      t.form = form; t.by = [...form.querySelectorAll("button")].find(same); t.shown = null;
      hold(t);
    }
    const words = wordsOf(t.by);
    if (words) {
      if (words.data !== t.shown) t.label = words.data; // new, or a draw wrote the label since
      t.text ??= t.by.name === "pick" && t.form.getAttribute("action") !== "/answer" ? "Starting…" : doing(t.label); // a pick is a model of the agent menu, which starts an agent; in an answer it is the choice
      words.data = t.shown = t.text;
    }
    t.by.classList.add("going");
    t.by.setAttribute("aria-busy", "true");
  };
  return {
    // by: the button that was pressed, or null when the browser names none. Every button of the form is off until end.
    begin(id, form, by) { const t = { form, by: by ?? null, name: nameOf(form), label: null, shown: null, text: null }; taps.set(id, t); hold(t); paint(t); },
    // The step of a tap. Gives its form, or null for a tap that is not this page's or has its answer.
    step(id, text) { const t = taps.get(id); if (!t) return null; t.text = text; paint(t); return t.form; },
    draw() { for (const t of taps.values()) paint(t); },
    end(id) {
      const t = taps.get(id);
      if (!t) return;
      taps.delete(id);
      for (const b of t.buttons) b.disabled = false;
      if (!t.by) return;
      const words = wordsOf(t.by);
      if (words && words.data === t.shown) words.data = t.label;
      t.by.classList.remove("going");
      t.by.removeAttribute("aria-busy");
    },
  };
}
