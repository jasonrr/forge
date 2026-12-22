// The taps on their way: what a pressed button shows from the tap until its answer. main.js begins, steps and ends them, and draws them again after each draw. No fetch and no state of the page: a test gives it plain objects.
import { doing } from "./logic.js";

// A form's own name, to find it again when its row was drawn anew (another lane): the row, the action and the hidden fields. Text a person typed is not in it.
const nameOf = (form) => JSON.stringify([form.closest("[data-row]")?.dataset.row ?? null, form.getAttribute("action"), ...[...form.querySelectorAll("input[type=hidden]")].map((f) => [f.name, f.value])]);
const wordsOf = (button) => (button.firstChild?.nodeType === 3 ? button.firstChild : null); // the text node is Preact's own: it stays. An icon has none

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
