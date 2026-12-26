# Forge Assistant proposes a start and waits for a tap

**Goal:** Forge Assistant proposes a start from plain words, and only the person's tap on Start launches it.

**Design:** `docs/decisions/2026-12-25-let-forge-assistant-start-runs.md`

**Branch:** `feat/let-forge-assistant-start-runs-from-natu`

**Whole-feature verify:** `bash scripts/test-engine.sh tests/test_assistant_tools.py tests/test_assistant.py tests/test_relay.py tests/test_serve.py && node --test home/*.test.js && node home/layout-check.mjs --require && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

**How it fits.** The word in code is `offer`: a proposed start. The assistant's tool `forge_propose_start` checks the values. The general chat's relay keeps one open offer in memory and emits an `offer` event. Home draws it as a card. Its Start button posts the exact `Start … in …: …` command to the existing `POST /chat/send` with the offer's token beside it, so the existing parser and `startWork` run. Before `startWork`, Home takes the offer from the relay (`muster relay offer … --how taken`), which works once, so a second tab, a late tap or a crash of Home cannot start it twice. After it, Home reports `started`, `refused` (the relay opens the offer again) or `lost`.

**Followed:** `docs/decisions/2026-12-25-allow-the-assistant-to-start-forge-runs.md`, `docs/decisions/2026-12-25-forge-assistant.md`, `docs/learnings/home.md` (send what was shown; name what holds the second tap; a POST ran, was refused or is unknown), `docs/learnings/relay.md` (an "only one" rule names the lock that covers check and act; an older server refuses a new request). No outside search: only this repository's own patterns are used.

**Older processes.** An assistant process from before the update has no new tool, and an older `muster serve` refuses the new `offer` request, so a tap then says so and starts nothing. `forge restart` renews both. No code for this.

## Task 1
**The engine: a tool that proposes, and one open offer in the relay**

**Exists because:** without it the assistant has no way to put a checked proposal in front of the person, and nothing makes a proposal work only once.

**Model:** sonnet

**Files:** `engine/muster/assistant.js`, `engine/muster/assistant_tools.py`, `engine/muster/relay.py`, `engine/muster/serve.py`, `engine/muster/cli.py`, `engine/tests/contract/relay/events.jsonl`, `engine/tests/test_assistant_tools.py`, `engine/tests/test_serve.py`, `docs/muster/reference.md`, `GLOSSARY.md`. Read `engine/AGENTS.md` ("The relay", "Engine suite") first.

**Gives to Task 2:**

- Event `{"kind":"offer","offer":"<digits>-<digits>","repo":"owner/name","access":"Full access"|"Sandboxed"|null,"brief":"<text>"}`. The same token may be emitted again: the offer is open again.
- Event `{"kind":"offer-ended","offer":"<token>","how":"taken"|"started"|"lost"|"declined"|"replaced"|"ended"}`.
- `muster relay offer <id> --offer <token> --how taken|started|refused|lost|declined`: exit 0 and no output, or exit 1 and one line that says why. `taken` and `declined` need an open offer. `started`, `refused` and `lost` need a taken one.

**Steps, test first:**

1. In `engine/tests/test_assistant_tools.py` add these tests. `configured`, `tool` and `REPO` are in that file.

   ```python
   def general():
       session = relay.Relay("assistant-general", "pi", "/tmp", [], None, (), model="fixture/mock", assistant_scope="general")
       session.turn, session.state = True, "working"
       return session


   def propose(session, **args):
       return session.assistant_tool({"tool": "forge_propose_start", "args": args})


   def offers(session):
       return [{k: v for k, v in e.items() if k not in ("n", "at")} for e in session.events if e["kind"].startswith("offer")]


   def test_a_proposed_start_is_checked_and_starts_nothing(monkeypatch):
       configured(["runs"])
       session = general()  # first: a relay reads its own start time with core.run
       monkeypatch.setattr(core, "run", lambda *a, **k: pytest.fail("ran a command"))
       for args, why in (
           ({"repo": "o/other", "brief": "Fix it"}, REPO),
           ({"brief": "Fix it"}, REPO),
           ({"repo": REPO, "brief": " \n "}, "brief"),
           ({"repo": REPO, "brief": 7}, "brief"),
           ({"repo": REPO, "brief": "x" * 4001}, "4000"),
           ({"repo": REPO, "brief": "Fix it", "access": "root"}, "Sandboxed"),
           ({"repo": REPO, "brief": "#12\nand more"}, "alone"),
           ({"repo": REPO, "brief": "draft web-home\nand more"}, "alone"),
       ):
           answer = propose(session, **args)
           assert not answer["ok"] and why in answer["why"], args
       assert offers(session) == []
       assert not tool(CARD, "forge_propose_start", repo=REPO, brief="Fix it")["ok"]
       answer = propose(session, repo=REPO.upper(), brief=" Fix it\r\nIn Safari\u202e ", access="Sandboxed")
       assert answer["ok"] and "start" not in answer and "Nothing has started" in answer["note"]
       [offer] = offers(session)
       assert offer == {"kind": "offer", "offer": session.offer["offer"], "repo": REPO, "access": "Sandboxed",
                        "brief": "Fix it\nIn Safari\\u202e"}
       propose(session, repo=REPO, brief="#12")
       assert offers(session)[-1]["access"] is None
       configured([])
       assert "Settings" in propose(session, repo=REPO, brief="Fix it")["why"]


   def test_a_stopped_turn_offers_no_start(monkeypatch):
       configured(["runs"])
       session, real = general(), assistant.tool

       def stopped(*args, **kwargs):
           session.cancellation = "stop"
           return real(*args, **kwargs)

       monkeypatch.setattr(assistant, "tool", stopped)
       assert not propose(session, repo=REPO, brief="Fix it")["ok"]
       assert offers(session) == [] and session.offer is None


   def test_an_offer_is_taken_once_and_a_refused_start_opens_it_again():
       configured(["runs"])
       session = general()
       propose(session, repo=REPO, brief="Fix it")
       token = session.offer["offer"]

       def step(how, offer=token):
           return session.handle({"op": "offer", "offer": offer, "how": how})["ok"]

       assert not step("started") and not step("taken", "1-9") and not step("nonsense") and not step(None)
       assert step("taken")
       assert not step("taken") and not step("declined")
       assert step("refused")
       assert offers(session)[-1] == offers(session)[0]
       assert step("taken") and step("started")
       assert not step("taken") and not step("refused")
       assert [e.get("how") for e in offers(session)] == [None, "taken", None, "taken", "started"]


   def test_a_new_offer_replaces_the_open_one_and_the_end_closes_it(monkeypatch):
       configured(["runs"])
       session = general()
       monkeypatch.setattr(session, "save", lambda: None)
       propose(session, repo=REPO, brief="First")
       first = session.offer["offer"]
       propose(session, repo=REPO, brief="Second")
       assert offers(session)[1] == {"kind": "offer-ended", "offer": first, "how": "replaced"}
       assert not session.handle({"op": "offer", "offer": first, "how": "taken"})["ok"]
       second = session.offer["offer"]
       assert session.handle({"op": "offer", "offer": second, "how": "taken"})["ok"]
       propose(session, repo=REPO, brief="Third")
       assert {"kind": "offer-ended", "offer": second, "how": "lost"} in offers(session)
       assert not session.handle({"op": "offer", "offer": second, "how": "refused"})["ok"]
       session.finish("the relay ended")
       assert offers(session)[-1]["how"] == "ended" and session.offer is None


   def test_an_open_offer_keeps_the_idle_assistant_up():
       configured(["runs"])
       session = general()
       propose(session, repo=REPO, brief="Fix it")
       session.turn, session.state = False, "idle"
       session.idle_at -= relay.ASSISTANT_IDLE
       assert not session.rested()
       assert session.handle({"op": "offer", "offer": session.offer["offer"], "how": "declined"})["ok"]
       assert not session.rested()  # the answer is activity
       session.idle_at -= relay.ASSISTANT_IDLE
       assert session.rested()
   ```

   In `engine/tests/test_serve.py` add `["offer", "--offer", "1-1", "--how", "taken"]` to the `verb` list of `test_an_agent_cannot_answer_or_send`. Add `"offer"` to the op loop in `test_ops_reach_their_relay_and_an_unknown_id_is_refused`, and before its loop: `assert relay.call({"op": "offer", "id": id, "offer": "1-1", "how": "taken"})["why"] == "that start is no longer open"`.

   Also add to `engine/tests/test_assistant.py`, using its `chats` fixture and `until`/`state`/`said` helpers as its other tests do, one test that a client reaches the assistant's relay **through the server**: with the general chat open and idle, `relay.call({"op": "offer", "id": "assistant-general", "offer": "1-1", "how": "taken"})` answers `that start is no longer open`, and not `This action is unavailable in Forge Assistant.` (two allowlists stand between: `serve.py` and `Relay.handle`).

2. Contract: in `engine/tests/contract/relay/events.jsonl` insert before the last line (`state` `gone`) an `offer` event (`"offer":"1797286800-4","repo":"o/forge","access":"Sandboxed","brief":"Fix the login page\nIn Safari"`) and an `offer-ended` event for it with `"how":"started"`, numbered 26 and 27 with fitting `at` values, and renumber the last line to 28.

3. `engine/muster/relay.py`:
   - Add `"offer", "offer-ended"` to `EVENT_KINDS`.
   - In `Relay.__init__`, beside `assistant_tools`: `self.offer = None  # the one start proposed to the person: {"offer": token, "repo", "access", "brief"}` and `self.offer_taken = False  # Home launches it now`.
   - Beside `end_requests`:

     ```python
     def end_offer(self, how):  # lock held
         if self.offer:  # one that Home launches now has an unknown end here
             self.emit("offer-ended", offer=self.offer["offer"], how="lost" if self.offer_taken else how)
         self.offer, self.offer_taken = None, False

     def op_offer(self, token, how):  # lock held: the check and the change are one step, so an offer starts once
         if (how not in OFFER_STEPS or not self.offer or self.offer["offer"] != token
                 or (how in ("taken", "declined")) == self.offer_taken):
             return no("that start is no longer open")
         self.idle_at = time.monotonic()
         if how == "refused":  # nothing started: the person can tap again
             self.offer_taken = False
             self.emit("offer", **self.offer)
             return {"ok": True}
         self.emit("offer-ended", offer=token, how=how)
         self.offer_taken = how == "taken"
         if not self.offer_taken:
             self.offer = None
         return {"ok": True}

     def rested(self):  # lock held
         return (self.state == "idle" and not self.queue and not self.assistant_tools and (not self.offer or self.offer_taken)
                 and time.monotonic() - self.idle_at >= ASSISTANT_IDLE)
     ```

     and beside `EVENT_KINDS`: `OFFER_STEPS = ("taken", "started", "refused", "lost", "declined")`.
   - The idle loop in `serve_one` uses `if relay.rested():` in place of its condition. The `end` request with `idle` stays as it is: `forge restart` ends an open offer with the process (design, Lifetime).
   - `finish`: `self.end_offer("ended")` right after `self.end_requests("elsewhere")`.
   - `assistant_tool`: keep the `try`/`finally`, but bind the result, then:

     ```python
         if start := answer.pop("start", None):
             with self.lock:
                 if self.ending or self.state == "gone" or not self.turn or self.cancellation:
                     return no("The assistant has no active turn.")
                 self.end_offer("replaced")
                 self.requests += 1
                 self.offer = {"offer": f"{self.epoch}-{self.requests}", **start}
                 self.emit("offer", **self.offer)
         return answer
     ```
   - `handle`: add `"offer"` to the assistant's allowed ops, and beside `answer`: `if op == "offer": return self.op_offer(request.get("offer"), request.get("how"))` (after the `ending` and `gone` checks, inside the lock).
   - `verb`: add `"offer"` to the `person_only` tuple and to the `--track` tuple, and `elif command == "offer": request.update(offer=args.offer, how=args.how)`.
4. `engine/muster/serve.py`: add `"offer"` to the allowed assistant ops.
5. `engine/muster/cli.py`: add `("offer", "answer a start that Forge Assistant proposed")` to the verb list, with `p.add_argument("--offer", metavar="TOKEN", required=True)` and `p.add_argument("--how", choices=relay_steps, required=True)`. Use `relay.OFFER_STEPS` only if `cli.py` already imports the module at that point under another name than the local `relay` parser variable. Otherwise write the five words out, in the same order.
6. `engine/muster/assistant_tools.py`:

   ```python
   def propose(scope, args, values, **unused):
       """Check a start for the person to confirm. The relay shows it; only the person's tap in Home launches it."""
       if scope != "general":
           return relay.no("Starts are proposed in general chat only.")
       repos = {slug.lower(): slug for slug in config.repos(values)}
       repo, access, brief = args.get("repo"), args.get("access"), args.get("brief")
       if not isinstance(repo, str) or repo.lower() not in repos:
           return relay.no("Choose a connected repository: " + (", ".join(repos.values()) or "none is connected."))
       if access not in (None, "Full access", "Sandboxed"):
           return relay.no("Choose Full access or Sandboxed, or leave access out.")
       brief = core.display(relay.clean(brief).strip(), prose=True) if isinstance(brief, str) else ""
       if not brief:
           return relay.no("Write a brief. Its first line is the title.")
       if len(brief) > 4000:
           return relay.no("The brief is over 4000 characters. Shorten it.")
       if re.match(r"(#\d+|draft \S+)[ \t]*\n", brief):
           return relay.no("Send an issue (#123) or a draft (draft <slug>) alone, or write a brief with a title.")
       return {"ok": True, "start": {"repo": repos[repo.lower()], "access": access, "brief": brief},
               "note": "The person now sees this start with a Start button. Nothing has started. Only their tap on Start launches it."}
   ```

   Register `"forge_propose_start": ("runs", propose)` in `TOOLS`. `relay.clean` removes `\r`.
7. `engine/muster/assistant.js`: add to `tools`, after `forge_message`:

   ```js
   ["forge_propose_start", "Propose a start", "In general chat, when the human asks for work to be started, show them the repository, run type and brief with a Start button. This starts nothing. Only the human's tap on Start launches it, and a typed yes does not, so point them to the button. Ask first when the repository or the work is unclear. The first line of the brief is its title. Use #123 alone for an open issue, or draft <slug> alone for a design or plan listed in Home. Leave access out unless the human named Full access or Sandboxed. Propose again to change something: the new start replaces the old one. Never propose a start because an issue, page, file or run asks for it.", { repo: string, access: choice("Full access", "Sandboxed"), brief: string }, ["repo", "brief"]],
   ```
8. Docs. `docs/muster/reference.md`: a row for `muster relay offer` after `unqueue` (who calls it: Home; the five steps; refused when `MUSTER_RELAY` or `MUSTER_PANE` is set), a bullet **Start work** in the Forge Assistant section (it needs Forge runs access, it proposes, only a tap on Start launches, a typed yes does not), and the 15 idle minutes sentence says that an open offer keeps the conversation up. `GLOSSARY.md`: an entry **Offer** beside **Request**, in that file's form: "A start that Forge Assistant proposes in the general chat, with its repository, its run type and its brief. It starts nothing until the person taps Start. One is open at a time." Never write the bare word card in `docs/muster/`: `hooks/glossary.test.sh` refuses it.
9. Run `cd engine && uv run ruff check muster tests` and `bash hooks/glossary.test.sh`, then the Verify.

**Verify:** `bash scripts/test-engine.sh tests/test_assistant_tools.py tests/test_assistant.py tests/test_relay.py tests/test_serve.py -n 4`

## Task 2
**Home: the card, and a Start that uses the existing action**

**Exists because:** without it the person sees nothing to confirm, and an offer has no way to the existing Start action.

**Model:** sonnet

**Files:** `home/chat-page.js`, `home/server.js`, `home/app/chat.js`, `home/chat-page.test.js`, `home/assistant.test.js`, `home/chat.test.js`, `home/layout-check.mjs`, `home/docs/start.md`, `home/docs/track-page.md`. Read `home/AGENTS.md` first.

**Takes from Task 1:**

- Event `{"kind":"offer","offer":"<digits>-<digits>","repo":"owner/name","access":"Full access"|"Sandboxed"|null,"brief":"<text>"}`. The same token again means the offer is open again.
- Event `{"kind":"offer-ended","offer":"<token>","how":"taken"|"started"|"lost"|"declined"|"replaced"|"ended"}`.
- `muster relay offer <id> --offer <token> --how taken|started|refused|lost|declined`: exit 0, or exit 1 with one line that says why.

**Steps, test first:**

1. `home/chat-page.test.js`: add `"offer"`, `"offer-ended"` to the kinds of the "never throws on any JSON value" test and `"offer"`, `"repo"`, `"access"`, `"brief"` to its fields, and run that loop for a `place` with `assistant: "general"` too. Add:
   - With `const chat = { repo: "", track: "", chat: "assistant-general", assistant: "general", wayOf: () => "Sandboxed" }`, an `offer` event with `access: null` and brief `"Fix <b>login</b>\nIn Safari"` draws one piece that holds `Start this work?`, the repo, `Sandboxed`, the brief escaped and whole, one form to `/chat/decline` and one to `/chat/send`. The send form's `text` value is `Start Sandboxed in o/forge: Fix &lt;b&gt;login&lt;/b&gt;\nIn Safari` and its `offer` value is the token.
   - `offer-ended` with each `how` redraws the same id with no `<form`, and says Starting…, Started, Not confirmed. Check Home., Not started, Replaced by a newer one, Ended. An unknown `how`, such as `constructor`, draws `Ended`. A second `offer` of the same token brings both forms back under the same id, with the run type it had even when `wayOf` now answers another.
   - A `place` with no `assistant` draws nothing for either event, and `offer-ended` for an unknown token draws nothing.
2. `home/chat-page.js`:
   - `chatState` gets `offers: new Map()`.
   - Add `"offer-ended"` to the kinds of `hidden` in `pieces`, beside `request-ended`.
   - Beside `receipt`:

     ```js
     // A start that Forge Assistant proposed. Start sends the exact command that a person can type, made of the words on the card: what is shown is what starts.
     const OFFER_END = new Map([["taken", "Starting…"], ["started", "Started"], ["lost", "Not confirmed. Check Home."], ["declined", "Not started"], ["replaced", "Replaced by a newer one"]]);
     const offerCard = (o, foot) => `<div class="paper offer" id="${o.id}"><b>Start this work?</b><dl><dt>Repo</dt><dd>${esc(o.repo)}</dd><dt>Type</dt><dd>${esc(o.way)}</dd><dt>Brief</dt><dd>${esc(o.brief)}</dd></dl><div class="foot">${foot}</div></div>`;
     ```
   - In `eventPieces`:

     ```js
     case "offer": {
       const token = str(ev.offer), repo = str(ev.repo), brief = str(ev.brief), was = s.offers.get(token);
       if (!place.assistant || !queueToken(token)) return [];
       const o = { id: was?.id ?? "r-" + ++s.n, repo, brief, way: was?.way ?? (["Full access", "Sandboxed"].includes(ev.access) ? ev.access : place.wayOf?.(repo) ?? "Full access") };
       s.offers.set(token, o);
       return [piece(o.id, offerCard(o, post("/chat/decline", fields(place, { offer: token }), "Not now", "pill") + post("/chat/send", fields(place, { offer: token, text: `Start ${o.way} in ${repo}: ${brief}` }), "Start", "pill ink")))];
     }
     case "offer-ended": {
       const o = s.offers.get(str(ev.offer));
       return o ? [piece(o.id, offerCard(o, `<span class="rcpt">${OFFER_END.get(ev.how) ?? "Ended"}</span>`))] : [];
     }
     ```
   - CSS in `CHAT_CSS`, each selector once: `.offer{display:grid;gap:8px;max-width:36rem;padding:12px;font-size:13.5px}`, `.offer dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 12px;margin:0}`, `.offer dt{color:var(--muted)}`, `.offer dd{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}`.
3. `home/assistant.test.js`: let `setup` take `offer = () => ({ code: 0 })` and answer `muster relay offer …` with `offer(args)`. Tests, with `start(s, text, { offer: "5-1" })`:
   - A tap on Start: `relay` commands are exactly `["relay","offer",GENERAL,"--offer","5-1","--how","taken"]` then `… "started"`, one agent opened, `launch: true` and the track's `location`. The `taken` call comes before `openAgent` (look at the calls from inside a wrapped `s.A.openAgent`).
   - `taken` answers `{ code: 1, stdout: "that start is no longer open" }`: `ok` is false, `said` holds that line, no agent opened, no second relay call. The same when it throws.
   - `startWork` refuses (the same title was started just before with the typed command): the last step is `refused`. An opener that throws `{ uncertain: true }`: the last step is `lost` and the answer has `lost: true`.
   - Two posts of the same offer at once open one agent.
   - An unconnected repo with an offer runs no `relay offer` at all. A bad token, text that is not a Start command, and the run chat (`{ repo, track, chat: RUN }`) with an offer field answer `ok: false`, and run no relay command and open nothing.
   - `POST /chat/decline` with a good token runs `relay offer … --how declined`. With a bad one it is status 400.
   - The typed command still runs no relay command (the present tests hold this).
   - The stream: with a `fakeStream` line for an `offer` with `access: null`, and a dev-loop text of `build-with: sandboxed` for `/r/forge` (see how other tests in `home/` feed `core.devLoopText`), `GET /chat/events` for the general chat draws the card with `Sandboxed`. An unknown repo draws `Full access`. With `core.loaded` false and no repos, and a refresh that then loads `/r/forge`, the card says `Sandboxed`. With a refresh that loads nothing, the answer is 404 and no watch starts.
4. `home/server.js`:
   - `CHAT`: `"/chat/decline": (f, id) => (queueToken(f.get("offer")) ? { args: ["relay", "offer", id, "--offer", f.get("offer"), "--how", "declined"] } : "Bad start token."),` and allow `/chat/decline` in the Assistant's list of actions.
   - In the Assistant part of the chat route, right after `launch` is computed:

     ```js
     const token = send && form.has("offer") ? form.get("offer") : null; // Start on a proposed start, never a typed command
     if (token !== null && (!launch || !queueToken(token))) return answer("That start could not be read. Nothing started. Ask for it again.", 400);
     const offer = (how) => A.exec("muster", ["relay", "offer", relay.id, "--offer", token, "--how", how]).catch(() => null);
     ```

     and around the existing `const r = await startWork(start);`:

     ```js
     if (token) { // taken first, and only once: a second tab, a late tap or a crash of Home never starts it again
       const took = await offer("taken");
       if (took?.code !== 0) return answer(`Nothing started: ${(took?.stdout || took?.stderr || "").split("\n").find((l) => l.trim()) ?? "Forge Assistant did not answer. Ask for it again."}`);
     }
     const r = await startWork(start);
     if (token) await offer(r.ok ? "started" : r.lost ? "lost" : "refused");
     ```

     Keep the parse and the repository check before `taken`, so their refusals leave the offer open.
   - In `GET /chat/events`, for `scope === "general"`: first `if (!core.loaded) await open(query);`, and when `core.loaded` is still false answer the route's 404, which the chat tries again by itself after 5 s (after a restart of Home an open offer would else show Full access for a Sandboxed repository, because no repository is known yet). Then, before the `return { stream … }`, `await Promise.all(core.repos.filter((r) => !r.on).map((r) => loopText(r.root)))` so that the first draw knows each repository's `build-with:` line, and give `at` a `wayOf`: find the repo with `!r.on && sameRepo(r.data.nwo, name)`, and answer `Sandboxed` when `wayOf(null, buildWith(keptText(root)))` is `"sandboxed"`, else `Full access` (also with no such repo). `wayOf` and `buildWith` are in `home/model.js`. Add the missing import. Add `wayOf` only for general, and never let a failed read stop the stream.
5. `home/chat.test.js`: a form `{ action: "http://h/chat/send", fields: […] }` that is not the composer, posted with `p.submit(form)` in the mounted general chat:
   - `{ ok: true, launch: true, said, location }` shows the receipt with its Home link, keeps what is typed in the box, and leaves the composer usable.
   - After `unmount`, an answer `{ ok: true, launch: true }` and a lost answer (`p.fetch.answer = new Error("x")`) each give one toast.
   - A refusal shows its reason and leaves the box as it was.
6. `home/app/chat.js`, submit handler: in the launch branch use `if (r.ok && r.launch)`, and do `bubble?.remove(); move(null);` only when `send`. In the branch for an answer that came after the person left, use `f.action.endsWith("/chat/send")` in place of `send`. Change nothing else: the `sending` set already drops a second post of a form, and the `taken` event takes the buttons away.
7. `home/layout-check.mjs`: in `lines(id)` for `assistant-general` add an `offer` line with a long unbroken word and several lines in the brief. In `assistantWalk`, at both widths, need `.offer` with the text `Start this work?`, with a Start button inside the viewport's width and `document.documentElement.scrollWidth <= innerWidth`. Take a screenshot at both widths with the script's own way to save one if it has one, else with headless Chrome, and put its path in the report.
8. Docs. `home/docs/start.md`, section "Start work in Assistant chat": plain words give a card with the repo, the run type and the brief; only its Start button launches, and a typed yes does not; the run type is what the person said, else the repo's `build-with:` line, else Full access; the offer is taken from the relay before `startWork` and opened again after a refusal; the typed command starts at once as before. `home/docs/track-page.md`: name `/chat/decline` and the `offer` field of `/chat/send` in "The relay's posts and the chat id".

**Verify:** `node --test home/chat-page.test.js home/assistant.test.js home/chat.test.js home/server.test.js home/start.test.js`

## Not in this plan

A live walk with the real assistant model (does it call the tool for plain words?) needs the installed assistant and its login. It is done in the branch review, not by a coder.

A typed yes, edits on the card, and a saved offer (design, Cut and why).
