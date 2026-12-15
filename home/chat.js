// The Chat tab's one script: the event stream draws the chat, and the chat's forms are sent without leaving the page. Without it every form still works as a plain form.
const chat = document.getElementById("chat"), queued = document.getElementById("queued"), latest = document.getElementById("latest");
const reconnecting = document.getElementById("reconnecting"), said = document.getElementById("said"), page = document.scrollingElement;

const atBottom = () => page.scrollHeight - page.scrollTop - page.clientHeight < 40;
const toBottom = () => { page.scrollTop = page.scrollHeight; latest.hidden = true; };

// A known id replaces its element, empty html removes it, a new id goes at the end of #chat (a queued message, "q-", at the end of #queued).
function draw({ id, html }) {
  const old = document.getElementById(id);
  if (html === "") { if (old) old.remove(); return; }
  if (old) { old.outerHTML = html; return; }
  const box = document.createElement("div");
  box.innerHTML = html;
  (id.startsWith("q-") ? queued : chat).append(box.firstElementChild);
}

const events = new EventSource("/chat/events" + location.search);
events.addEventListener("piece", (e) => {
  reconnecting.hidden = true;
  const stay = atBottom();
  draw(JSON.parse(e.data));
  if (stay) toBottom(); else latest.hidden = false;
});
// The browser reconnects by itself, and a reconnect replays every piece (a piece replaces the element with its id). A source it closed for good (a 403, 404 or 429) does not.
events.addEventListener("error", () => { reconnecting.textContent = events.readyState === 2 ? "The chat is not connected. Load the page again." : "Reconnecting…"; reconnecting.hidden = false; });
events.addEventListener("gone", () => { events.close(); reconnecting.hidden = true; }); // the relay ended: the status piece says so; asking again would only start a watch that ends at once
latest.onclick = toBottom;

document.addEventListener("submit", async (e) => {
  const form = e.target;
  if (!form.action.includes("/chat/") || form.action.endsWith("/chat/end")) return; // End session asks first, on a page of its own
  e.preventDefault();
  let r;
  try {
    r = await (await fetch(form.action, { method: "POST", body: new URLSearchParams(new FormData(form)), headers: { accept: "application/json" } })).json();
  } catch { r = { ok: false, said: "Not sent: the connection failed." }; }
  said.hidden = r.ok;
  if (r.ok && form.action.endsWith("/chat/restart")) location.reload(); // the page gets a stream again
  if (r.ok) { const box = form.querySelector("textarea"); if (box) box.value = ""; return; }
  said.textContent = r.said;
  // home.js (when it loaded) sets data-toasts and draws the toast; without it the line in #said is the message.
  if (typeof CustomEvent !== "undefined") document.dispatchEvent?.(new CustomEvent("forge-toast", { detail: { tone: "stop", title: "That did not run", text: r.said, sticky: true } }));
  said.hidden = document.documentElement?.dataset?.toasts === "1";
});
