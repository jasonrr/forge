// The Chat tab's one script: the event stream draws the chat, and the chat's forms are sent without leaving the page. Without it every form still works as a plain form.
const chat = document.getElementById("chat"), queued = document.getElementById("queued"), latest = document.getElementById("latest");
const reconnecting = document.getElementById("reconnecting"), said = document.getElementById("said");
const page = () => document.getElementById("log") ?? document.scrollingElement;

const atBottom = () => { const p = page(); return p.scrollHeight - p.scrollTop - p.clientHeight < 40; };
const toBottom = () => { const p = page(); p.scrollTop = p.scrollHeight; latest.hidden = true; };

// A known id replaces its element, empty html removes it, a new id goes at the end of #chat (a queued message, "q-", at the end of #queued).
function draw({ id, html }) {
  const old = document.getElementById(id);
  if (html === "") { if (old) old.remove(); return; }
  if (old) { const open = old.open === true; old.outerHTML = html; if (open) document.getElementById(id).open = true; return; } // a group the reader opened stays open
  const box = document.createElement("div");
  box.innerHTML = html;
  (id.startsWith("q-") ? queued : chat).append(box.firstElementChild);
}

// A terminal chat's status piece says why Send is off (data-send-off, empty when it can run); a relay's has no such attribute.
function sendOff() {
  const off = document.getElementById("status")?.dataset?.sendOff;
  if (off === undefined) return;
  const form = document.querySelector('form[action="/chat/send"]'), box = form?.querySelector("textarea"), btn = form?.querySelector("button.round");
  if (!box) return;
  box.dataset.ph ??= box.placeholder;
  box.disabled = !!off;
  if (btn) btn.disabled = !!off || held; // a post on its way keeps the button off, whatever the status says
  box.placeholder = off || box.dataset.ph;
}

let held = false; // a send's post is on its way (hold, below)
const q = new URLSearchParams(location.search);
q.set("chat", chat.dataset.chat); // the relay this page was drawn for: a newer one in the same worktree is not this chat
const events = new EventSource("/chat/events?" + q);
events.addEventListener("piece", (e) => {
  reconnecting.hidden = true;
  const stay = atBottom();
  const p = JSON.parse(e.data);
  draw(p);
  if (p.id === "status") sendOff();
  if (stay) toBottom(); else latest.hidden = false;
});
// A piece's id counts from the start of its own connection, and a terminal chat's replay starts at a later event each time (the last 200).
// So each connection draws from nothing: an id of the stream before is never a box for this one's text (#742).
events.addEventListener("open", () => { chat.replaceChildren(); queued.replaceChildren(); });
// The browser reconnects by itself, and a reconnect replays every piece. A source it closed for good (a 403, 404 or 429) does not.
events.addEventListener("error", () => { reconnecting.textContent = events.readyState === 2 ? "The chat is not connected. Load the page again." : "Reconnecting…"; reconnecting.hidden = false; });
// The relay ended: the status piece says so; asking again would only start a watch that ends at once.
// changed: a newer relay took the folder, and no piece says so: this page's forms would only be refused (#603).
events.addEventListener("gone", (e) => {
  events.close();
  const changed = JSON.parse(e.data || "{}").changed === true;
  reconnecting.textContent = changed ? "A new chat started on this track. Load the page again." : "";
  reconnecting.hidden = !changed;
});
latest.onclick = toBottom;

const sending = new WeakSet(); // the forms with a post on its way: Enter again sends nothing (#743)
// A send takes seconds (the server reads the engine first). So the form says Sending… at once, and holds the box and the button until the answer.
const posting = document.getElementById("posting");
function hold(form, on) {
  if (!form.action.endsWith("/chat/send")) return;
  held = on;
  const box = form.querySelector("textarea"), btn = form.querySelector("button.round");
  if (posting) posting.hidden = !on;
  if (box) box.readOnly = on;
  if (btn) btn.disabled = on;
  if (!on) sendOff(); // a terminal chat's Send may be off for its own reason
}
document.addEventListener("submit", async (e) => {
  const form = e.target;
  if (!form.action.includes("/chat/") || form.action.endsWith("/chat/end")) return; // End session asks first, on a page of its own
  e.preventDefault();
  if (sending.has(form)) return;
  sending.add(form);
  hold(form, true);
  said.hidden = true; // the refusal of the send before is not this one's
  let r;
  try {
    r = await (await fetch(form.action, { method: "POST", body: new URLSearchParams(new FormData(form)), headers: { accept: "application/json" } })).json();
  } catch { r = { ok: false, said: "Not sent: the connection failed." }; }
  sending.delete(form);
  hold(form, false);
  said.hidden = r.ok;
  if (r.ok && form.action.endsWith("/chat/restart")) location.reload(); // the page gets a stream again
  if (r.ok) { const box = form.querySelector("textarea"); if (box) box.value = ""; return; }
  said.textContent = r.said;
  // home.js (when it loaded) sets data-toasts and draws the toast; without it the line in #said is the message.
  if (typeof CustomEvent !== "undefined") document.dispatchEvent?.(new CustomEvent("forge-toast", { detail: { tone: "stop", title: "That did not run", text: r.said, sticky: true } }));
  said.hidden = document.documentElement?.dataset?.toasts === "1";
});

// Which key sends: Enter (Shift Enter is a new line) or Cmd/Ctrl Enter. A touch screen never sends on a key.
let mode = (typeof localStorage !== "undefined" && localStorage.getItem("forge.send")) === "mod" ? "mod" : "enter";
const showMode = () => { for (const k of document.querySelectorAll?.("[data-k]") ?? []) k.hidden = k.dataset.k !== mode; };
showMode();
document.addEventListener("click", (e) => {
  if (!e.target.closest?.("[data-send-toggle]")) return;
  mode = mode === "mod" ? "enter" : "mod";
  if (typeof localStorage !== "undefined") localStorage.setItem("forge.send", mode);
  showMode();
});
document.addEventListener("keydown", (e) => {
  const box = e.target;
  if (box.tagName !== "TEXTAREA" || e.key !== "Enter" || e.shiftKey || e.isComposing || !box.form || !box.value.trim()) return;
  if (mode === "mod" && !e.metaKey && !e.ctrlKey) return;
  if (typeof matchMedia !== "undefined" && matchMedia("(pointer:coarse)").matches) return;
  e.preventDefault();
  box.form.requestSubmit();
});
