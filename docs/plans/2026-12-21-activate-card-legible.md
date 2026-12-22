# Make the "Make it live" row legible

**Goal:** the row that a merged Sandboxed run leaves in Home's Needs you lane (the engine's `<run>:activation` row) reads as a title in plain words, one first line that says what to do, a link to the pull request, and one line per handoff label. The engine's other person-facing words for the same state change with it.

**Design:** `docs/decisions/2026-12-21-activate-card-legible.md`

**Branch:** `feat/activate-card-legible`

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs && bash scripts/test-engine.sh tests/test_decisions.py tests/test_activation.py tests/test_progress.py tests/test_status.py tests/test_cleanup.py tests/test_carry_cards.py tests/test_cards.py && bash hooks/standards.test.sh && bash hooks/glossary.test.sh`

Followed: `docs/decisions/2026-12-11-home-shows-engine-problems.md` (a problem row prints the engine's words: Home changes only how they are drawn, never the words), `docs/decisions/2026-12-15-home-clarity-redesign.md` (`rowCard`: tone, title, reason, facts), `home/AGENTS.md` (only `Icon` and `Markdown` set HTML; the renderers in `markdown.js` let no HTML, no picture and only http(s) links through; no `style` attribute). Learnings followed, from `docs/learnings.md`: `home-clarity-redesign` (string tests never see layout: Task 3 runs the layout check with a seeded row), `web-home-client-app-2` (give the layout check a selector that must be present), `web-home-client-app-3` (run a new layout rule once with the fix taken out), `home-shows-engine-problems` (status fixtures are what the engine really prints), `muster: activation-after-merge` (regenerate goldens in the commit that changes a string they hold: this plan changes no string a golden holds).

Rules for every task: run commands from the worktree root. Never run pytest from the repository root: the engine suite is `bash scripts/test-engine.sh tests/<file>`. Words: under `engine/skills/`, `skills/coordinate/`, `docs/muster/` and the root `AGENTS.md`, never write the bare word "card" (say "row"); never write "Activate card" anywhere (`bash hooks/glossary.test.sh` fails on both).

## Task 1
**Engine: plain words for the merged, not confirmed live state**

**Exists because:** the row's title "Activate · …" and first line "Merged; activation not verified." do not say what the state is or what to do; the Merge outcome and the status line use the same unexplained words.

**Model:** sonnet

**Files:** `engine/muster/decisions.py`, `engine/muster/progress.py`, `engine/tests/test_decisions.py`, `engine/tests/test_progress.py`, `engine/tests/test_status.py`, `engine/tests/test_cleanup.py`, `docs/muster/reference.md`. Gives Task 2 nothing but text: Home reads the row's `title` and `reason` as opaque strings.

**Do not change:** the record key `activation`, the row id `<run>:activation`, the command `muster activated` and all its messages, `muster recommend`'s messages, log lines in `cleanup.py`, `"none": f"Nothing to activate: {text}."`, `" · nothing to activate"`, `engine/muster/carries.py` (its line `"unknown" if reason.startswith("Activation unknown") else "steps"` reads files an older muster left and stays), `engine/tests/test_activation.py`, `engine/tests/test_carry_cards.py`, the files under `engine/tests/golden/`.

**Steps, test first:**

1. Once: `cd engine && uv sync` (this worktree has no `engine/.venv`).
2. Change the tests to the new words (they fail until step 3). Old → new, exactly:
   - `engine/tests/test_decisions.py` near line 495: `Activation unknown: no reviewed handoff matches this merge; see its activation row under blocked.` → `Not confirmed live, and no reviewed steps: no reviewed handoff matches this merge; see its Make it live row under blocked.`
   - near line 1010: `Activation not verified: its steps and check are in its activation row under blocked.` → `Not confirmed live: its steps and check are in its Make it live row under blocked.`
   - near line 1013: `"Activate · T (PR #9)"` → `"Make it live · T (PR #9)"`
   - near lines 1014 and 1041: `Merged; activation not verified.` → `Merged. Not confirmed live. Follow the steps below.`
   - near line 1034: `assert "activation not verified" in shown.lower() and "not active" not in shown.lower()` → `assert "not confirmed live" in shown.lower() and "not active" not in shown.lower() and "not live" not in shown.lower()`
   - near lines 1074, 1098, 1120: `"Activation unknown" in` → `"no reviewed steps" in`
   - near lines 1075, 1099: `startswith("Activation unknown")` → `startswith("Merged. Not confirmed live, and no reviewed steps:")`
   - near line 1136: `"Activation not verified" in` → `"Not confirmed live" in`
   - near line 1144: `Merged into main, as reviewed. Activation not verified` → `Merged into main, as reviewed. Not confirmed live`
   - `engine/tests/test_cleanup.py` near line 1981: `Merged; activation not verified.` → `Merged. Not confirmed live. Follow the steps below.`; near line 1993: `startswith("Activation unknown")` → `startswith("Merged. Not confirmed live, and no reviewed steps:")`
   - `engine/tests/test_status.py` near line 684: `✅ PR #70 merged · activation not verified at merge; current state in its activation row` → `✅ PR #70 merged · not confirmed live at merge; current state in its Make it live row`
   - `engine/tests/test_progress.py` near lines 82-85: `activation not verified at merge; current state in its activation row` → `not confirmed live at merge; current state in its Make it live row`, and `activation unknown; current state in its activation row` → `not confirmed live, no reviewed steps; current state in its Make it live row`.
   Then `rg -n "activation not verified|Activation not verified|Activation unknown|activation unknown|activation row|Activate ·" engine/tests` must show hits only in `test_activation.py` and `test_carry_cards.py`; fix any other hit by the same mapping.
3. `engine/muster/decisions.py`, in `merged`, replace the three values of `after` (leave `"none"`):
```python
    after = {"steps": "Not confirmed live: its steps and check are in its Make it live row under blocked.",
             "unknown": "Not confirmed live, and no reviewed steps: no reviewed handoff matches this merge; see its "
                        "Make it live row under blocked.",
             "none": f"Nothing to activate: {text}.",
             "pending": f"Not confirmed live: Muster could not record the steps yet; cleanup tries again "
                        f"when it closes the run. Steps: the pull request's Activation section, {text}"}[kind]
```
   In `activation_for`, the two `"unknown"` texts keep everything after their colon and get the new start: `f"Merged. Not confirmed live, and no reviewed steps: no reviewed handoff matches the merged commit. The agent's unreviewed Activation section is in {url}. Ask {who()} to check it."` and `f"Merged. Not confirmed live, and no reviewed steps: the reviewed handoff said 'none:' without a reason. The agent's Activation section is in {url}. Ask {who()} to check it."`. The recommended-not-merge line ends `check before you follow the steps.\n{text}` in place of `check before activating.\n{text}`. The last line becomes `return "steps", f"Merged. Not confirmed live. Follow the steps below.\n{text}", url`. Keep each source line within the file's line length (`cd engine && uv run ruff check muster tests` must pass).
   In `handoff`: `title = f"Make it live · {short(run)} ({progress.pr_name(url)})"`.
   Docstrings in these functions that quote the old words are updated to the new words.
4. `engine/muster/progress.py`, the final-status branch (near line 196):
```python
            known = "not confirmed live at merge" if kind == "steps" else "not confirmed live, no reviewed steps"
            return "merged", f"✅ {pr} merged · {known}; current state in its Make it live row", True
```
5. `docs/muster/reference.md`: near lines 363-366, 420 and 423-424 it quotes `"Activation not verified"`, `"Activation unknown"` and `"✅ PR #9 merged · activation not verified at merge; current state in its activation row"`. Replace each quote with the new string it now is (`"Not confirmed live"`, `"Not confirmed live, and no reviewed steps"`, `"✅ PR #9 merged · not confirmed live at merge; current state in its Make it live row"`). Leave `"Nothing to activate: …"`.
6. Run `cd engine && uv run ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_decisions.py tests/test_progress.py tests/test_status.py tests/test_cleanup.py tests/test_activation.py tests/test_carry_cards.py tests/test_cards.py`

## Task 2
**Home data: a problem row's text as labelled parts of safe HTML**

**Exists because:** Home sends a problem's whole text as one plain string, so the browser can only draw one paragraph; the parts and their HTML must be made on the server, where the markdown renderer lives (`home/markdown.js` is Node only).

**Model:** sonnet

**Files:** `home/markdown.js`, `home/model.js`, `home/page.js`, `home/server.js`, `home/model.test.js`, `home/markdown.test.js`, `home/api.test.js`. Gives Task 3: in `GET /api/home`, a problem row's `card` has `parts`, an array of `{ label: string | null, html: string }`, and `card.text` is the row's repository label or `null`. Every other row's `card` is unchanged and has no `parts`.

**Do not change:** `home/actions.js` (the confirm digest of `POST /activated` is `JSON.stringify([p.card, p.run, p.text])` over the engine's text and stays), `homeRow`'s `meta` for a problem row (`home/engine-answer.test.js` reads the text there), the behaviour of `markdown`, `markdownLines` and `chatMarkdown`.

**Why a third renderer:** a problem's text is the engine's own words and often holds commands. `markdownLines` would draw `rm build/*.o and dist/*.whl` with the stars gone (emphasis), `pkg.__main__` as bold, `# of errors` as a heading and `[error]: https://x` as nothing (a link definition), and it makes no link of a bare address. `markdownPlain` keeps the words: only code, lists, links and line breaks are drawn (checked with the vendored markdown-it 14.3.3: the outputs in the test below are real).

**Steps, test first:**

1. `home/markdown.test.js`: add `markdownPlain` to the import from `./markdown.js`, and add:
```js
test("markdownPlain keeps a command's words, links a bare http address, and lets no HTML or other link through", () => {
  assert.equal(markdownPlain("rm build/*.o and dist/*.whl then python -m pkg.__main__"), "<p>rm build/*.o and dist/*.whl then python -m pkg.__main__</p>\n");
  assert.equal(markdownPlain("# of errors is 0"), "<p># of errors is 0</p>\n");
  assert.ok(markdownPlain("[error]: https://example.com/x").includes("[error]: <a href=\"https://example.com/x\""));
  const links = markdownPlain("see https://github.com/o/r/pull/7. Ask www.x.com a@b.co ftp://x.y/z mailto:a@b.co");
  assert.equal(links.match(/<a /g).length, 1);
  assert.ok(links.includes('<a href="https://github.com/o/r/pull/7" target="_blank" rel="noreferrer">https://github.com/o/r/pull/7</a>.'), links);
  const hostile = markdownPlain("run `curl https://a.b` <script>x</script> <img src=x onerror=y> [a](javascript:alert(1)) ![p](https://a.b/p.png)\none\ntwo");
  assert.ok(hostile.includes("<code>curl https://a.b</code>") && hostile.includes("&lt;script&gt;") && hostile.includes("<br>"), hostile);
  assert.ok(!/<script|<img|href="javascript:/.test(hostile), hostile);
  assert.ok(markdownPlain("1. one\n2. two").includes("<ol>"));
});
```
2. `home/markdown.js`: `instance` takes a second argument. Its first line `const m = new MarkdownIt({ html: false, breaks }).disable("image");` becomes:
```js
const instance = (breaks, plain = false) => {
  const m = new MarkdownIt({ html: false, breaks, linkify: plain }).disable("image");
  // plain: the engine's own words, often with commands in them. Only code, lists, links and line breaks are drawn, so a * or a _ stays as written,
  // a line that starts with # is no heading and "[x]: address" is no link definition; a bare http(s) address is a link (validateLink below refuses every other kind).
  if (plain) { m.disable(["emphasis", "heading", "lheading", "reference", "hr", "blockquote", "code", "table"]); m.linkify.set({ fuzzyLink: false, fuzzyEmail: false, fuzzyIP: false }); }
```
   (the rest of `instance` is unchanged). After the line `const mdLines = instance(true);` add `const mdPlain = instance(true, true);`, and beside the export of `markdownLines` add `export const markdownPlain = (text) => mdPlain.render(String(text ?? ""));`. Update the file's first comment to say the file also draws a problem row's text on Home.
3. `home/model.test.js`: add `handoffParts` to the import from `./model.js` and add these tests.
```js
test("handoffParts: one part per handoff label, on lines or after the end of a sentence", () => {
  const lines = "Merged. Not confirmed live. Follow the steps below.\nhttps://github.com/o/r/pull/7\nMerge triggers: nothing.\nSteps:\n1. restart\n2. check\nWho: Jason\nVerify live: `curl x`\nRollback: revert.";
  assert.deepEqual(handoffParts(lines), [
    { label: null, text: "Merged. Not confirmed live. Follow the steps below.\nhttps://github.com/o/r/pull/7" },
    { label: "Merge triggers", text: "nothing." }, { label: "Steps", text: "1. restart\n2. check" }, { label: "Who", text: "Jason" },
    { label: "Verify live", text: "`curl x`" }, { label: "Rollback", text: "revert." }]);
  const run = "Merged; activation not verified.\nhttps://github.com/o/r/pull/7\nMerge triggers: nothing. Verified: a.yml runs on a tag. Steps: 1) Deploy as usual. No new setting (verified). Who: Jason (or whoever deploys). Verify live: `gcloud run revisions list` shows a new revision; no new events. Rollback: promote the previous revision.";
  assert.deepEqual(handoffParts(run).map((p) => p.label), [null, "Merge triggers", "Steps", "Who", "Verify live", "Rollback"]);
  assert.equal(handoffParts(run)[0].text, "Merged; activation not verified.\nhttps://github.com/o/r/pull/7");
  assert.equal(handoffParts(run)[1].text, "nothing. Verified: a.yml runs on a tag.");
  assert.equal(handoffParts(run)[2].text, "1) Deploy as usual. No new setting (verified).");
});
test("handoffParts: no label is one part; a label inside a sentence or inside code does not split; a label splits once; a bullet or bold label is taken off", () => {
  assert.deepEqual(handoffParts("failed: no such file"), [{ label: null, text: "failed: no such file" }]);
  assert.deepEqual(handoffParts(""), []);
  assert.deepEqual(handoffParts("Steps: see the Who: line and ask.\nWho: Jason. Who: not twice"), [{ label: "Steps", text: "see the Who: line and ask." }, { label: "Who", text: "Jason. Who: not twice" }]);
  assert.deepEqual(handoffParts("Verify live: `grep -c Rollback: deploy.log` prints 0\nRollback: revert"), [{ label: "Verify live", text: "`grep -c Rollback: deploy.log` prints 0" }, { label: "Rollback", text: "revert" }]);
  assert.deepEqual(handoffParts("Steps: run the Verify live: check.\nVerify live: curl x"), [{ label: "Steps", text: "run the Verify live: check." }, { label: "Verify live", text: "curl x" }]);
  assert.deepEqual(handoffParts("- Who: Jason\n- Rollback: revert\n* **Steps:** restart"), [{ label: "Who", text: "Jason" }, { label: "Rollback", text: "revert" }, { label: "Steps", text: "restart" }]);
});
```
   In the existing test `rowCard: a cleanup request, a needed issue and a problem in Needs you are your move, never Nobody is working`, add inside the `for` loop: `if (r.item.problem) { assert.equal(c.problem, r.item.problem.text); assert.ok(!String(c.text ?? "").includes(r.item.problem.text)); }`.
4. `home/model.js`: add next to `rowCard`:
```js
// The parts of a problem's text, for drawing only: text before the first handoff label, then one part per label of the coordinator's
// activation handoff (engine/skills/coordinate/SKILL.md). A label starts a part at the start of a line or after the end of a sentence
// (so a label named inside a sentence or a command does not), and only the first time it is found. A "- " or "* " bullet and ** around
// the label are taken off. No label: one part.
const HANDOFF = /(^|\n|[.;)`]\s+)(?:[-*][ \t]+)?(?:\*\*)?(Merge triggers|Steps|Who|Verify live|Rollback):(?:\*\*)?[ \t]*/g;
export function handoffParts(text) {
  const src = String(text ?? ""), seen = new Set(), cuts = [];
  for (const m of src.matchAll(HANDOFF)) if (!seen.has(m[2])) { seen.add(m[2]); cuts.push({ label: m[2], from: m.index + m[1].length, to: m.index + m[0].length }); }
  const parts = [{ label: null, text: src.slice(0, cuts[0]?.from ?? src.length).trim() }, ...cuts.map((c, i) => ({ label: c.label, text: src.slice(c.to, cuts[i + 1]?.from ?? src.length).trim() }))];
  return parts.filter((p) => p.label || p.text);
}
```
   In `homeRow`, the problem branch (the line that starts `if (it.problem) return { key: \`problem:`) gains one field: `where: meta()` (the repository label, `""` when there is none). In `rowCard`, after the line `if (phase) card.phase = phase;`, add: `if (it.problem) { card.text = row.where || null; card.problem = it.problem.text; }`. Update the comment above `rowCard` to say a problem card carries its text in `problem` for `cardParts` in `page.js`.
5. `home/markdown.test.js`: add `import { cardParts } from "./page.js";` and add:
```js
test("cardParts: a problem's text is labelled parts of safe HTML, and the pull request's own line is a short link", () => {
  const card = cardParts({ tone: "you", text: null, facts: [], problem: "Merged.\nhttps://github.com/o/r/pull/7\nSteps: run `x` <script>alert(1)</script> [a](javascript:alert(1))\nWho: Jason, see https://example.com/doc." });
  assert.equal(card.problem, undefined);
  assert.deepEqual(card.parts.map((p) => p.label), [null, "Steps", "Who"]);
  assert.ok(card.parts[0].html.includes('<a href="https://github.com/o/r/pull/7" target="_blank" rel="noreferrer">Open PR #7</a>'), card.parts[0].html);
  assert.ok(card.parts[1].html.includes("<code>x</code>") && card.parts[1].html.includes("&lt;script&gt;") && !card.parts[1].html.includes("<script") && !card.parts[1].html.includes('href="javascript:'), card.parts[1].html);
  assert.ok(card.parts[2].html.includes('<a href="https://example.com/doc"'), card.parts[2].html);
  assert.equal(cardParts({ tone: "work", text: "t", facts: [] }).parts, undefined);
  assert.equal(cardParts(null), null);
});
```
6. `home/page.js`: add `markdownPlain` to its import from `./markdown.js` and `handoffParts` to its import from `./model.js` (add that import if the file has none of that module), and export, next to `reqOf`:
```js
// A problem card for the page: its text (rowCard's `problem`) as parts whose html is markdownPlain's output (markdown.js: no HTML, only http(s) links).
// The engine puts a pull request's address on a line of its own (activation_reason in engine/muster/decisions.py): that line is drawn as a short link.
const prLine = (text) => text.replace(/^(https?:\/\/[^\s<>()\[\]]+\/pull\/(\d+))$/gm, "[Open PR #$2]($1)");
export function cardParts(card) {
  if (!card || card.problem == null) return card;
  const { problem, ...rest } = card;
  return { ...rest, parts: handoffParts(problem).map((p) => ({ label: p.label, html: markdownPlain(prLine(p.text)) })) };
}
```
   Update the comment above `reqOf` (it says html is "the one value that holds markup") to name `parts[].html` of a problem card too.
7. `home/server.js`: import `cardParts` from `./page.js` (the file already imports `askFor` from there). In `rowData` (near line 233) change `rowCard(lane, row)` to `cardParts(rowCard(lane, row))`. Run `rg -n "rowCard\(" home/server.js` and wrap every other call the same way. Update the comments near lines 203 and 222 that say only a question's html holds markup: a problem card's `parts[].html` holds it too.
8. `home/api.test.js`: (a) the test `no form and no button in the data, and markup only under html` (near line 156) sets `files.problems = [ACTIVATE]` and ends with `assert.equal(html, 2)`: the problem row now adds one `html` value, so it becomes `assert.equal(html, 3)`, and every other assertion of that test stays as it is (it is the proof that markup sits only under `html`). (b) In the test near line 99 that sets `files.problems = [ACTIVATE]` and asserts the Done act, also assert on that row: `assert.deepEqual(row.card.parts.map((p) => p.label), [null]); assert.ok(row.card.parts[0].html.includes("Merged; activation not verified."));` (use the test's own name for the row; if it has none, find it with `.find((r) => r.card?.parts)` over the lanes' rows).

**Verify:** `node --test home/model.test.js home/markdown.test.js home/api.test.js home/server.test.js home/engine-answer.test.js home/answer.test.js home/row-action.test.js`

## Task 3
**Home drawing: the parts as a label list on the card**

**Exists because:** without it the browser ignores `card.parts` and a problem card shows only its repository label.

**Model:** sonnet

**Files:** `home/app/views.js`, `home/page.js` (the `CSS` string only), `home/layout-check.mjs`, `home/app.test.js`. Takes from Task 2: `card.parts` = `[{ label: string | null, html: string }]` on a problem row's card, absent on every other card; `html` is safe (made by `markdownPlain`).

**Steps, test first:**

1. `home/layout-check.mjs`: in `build()`, after the lines that add run `c9`, add a problem row with a long handoff, and require its list in the page. `files` is the object `build()` already takes from `f.store.get("forge.muster.").files`:
```js
  const steps = "Merge triggers: nothing. Verified: .github/workflows/bot-service-deploy.yml runs on pull requests (tests) and on a `canary` tag push or manual dispatch (canary / promote-canary), not on a merge to main. Steps: 1) Deploy bot-service as usual: push the `canary` tag (or run bot-service-deploy.yml with canary), then promote-canary. No new setting, secret, migration or dependency in the diff (verified). Who: Jason (or whoever runs bot-service deploys). Verify live: `gcloud run revisions list --service bot-service-api --region us-west1` shows a new revision serving traffic after the merge; Sentry project bot_service shows no new events from load_access_token. Rollback: promote the previous revision in Cloud Run, or revert the PR and redeploy. ";
  files.problems = [...(files.problems ?? []), { backend: "files", card: "t_live:activation", kind: "needs_input", text: "Merged. Not confirmed live. Follow the steps below.\nhttps://github.com/Radical-Candor-LLC/radicalcandorai/pull/736\n" + steps.repeat(2).slice(0, 1400), title: "Make it live · DBAPIError... (PR #736)", at: 0, run: "t_live" }];
```
   In `PAGES`, the `home` entry's selector list gains `".wcard dl.hand"`. Run `node home/layout-check.mjs --require`: it must fail now (the selector is absent).
2. `home/app/views.js`, in `Row`'s card branch (the line with `<article class=${"wcard t-" + card.tone}`): directly after the `card.text` paragraph (`${card.text ? html\`<p class="why">${card.text}</p>\` : null}`) add `${card.parts ? html\`<${Parts} parts=${card.parts} />\` : null}`. Define `Parts` above `Row`; it sets HTML only through the existing `Markdown` component (`home/app.test.js` allows HTML-setting only on the `Icon` and `Markdown` lines):
```js
// A problem card's text: the parts with no label as lines, then one row per handoff label. Each html is the server's (cardParts in page.js).
const Parts = ({ parts }) => { const said = parts.filter((p) => !p.label), named = parts.filter((p) => p.label);
  return html`${said.map((p, i) => html`<${Markdown} key=${i} tag="div" cls="why q" text=${p.html} />`)}${named.length ? html`<dl class="rkv hand">${named.map((p) => html`<dt key=${"t" + p.label}>${p.label}</dt><${Markdown} key=${"d" + p.label} tag="dd" cls="q" text=${p.html} />`)}</dl>` : null}`; };
```
   Update the comment above `Icon`/`Markdown` (it says the server made a question's html safe) to name a problem card's parts too.
3. `home/page.js`, the `CSS` string: directly after the rule `.wcard .why{margin:3px 0 0;color:var(--muted)}` add `.wcard .hand{margin-top:8px;color:var(--muted)}.wcard .hand dt{color:var(--dim);white-space:nowrap}.wcard .hand dd{margin:0;min-width:0}`, and inside the existing rule `@container wcard (max-width:520px){…}` add `.wcard .hand{grid-template-columns:1fr;gap:2px}.wcard .hand dd{margin-bottom:6px}.wcard .hand dd:last-child{margin-bottom:0}`. `.rkv` already gives `display:grid;grid-template-columns:auto 1fr;gap:5px 10px;margin:0`, and `.q` already gives `overflow-wrap:anywhere`, no margins on its children and link colour. No `style` attribute anywhere.
4. `home/app.test.js`: add a test beside the other `Row` card tests (near line 453). They draw one row with the file's helper `all` (line 154) and the fixture `ROW` (line 192): `all(html\`<${Row} row=${{ ...ROW, acts: [], card }} />\`)`. Draw a row whose card is `{ tone: "you", label: "Your move", title: "Make it live · x (PR #1)", text: null, facts: [], parts: [{ label: null, html: "<p>Merged.</p>" }, { label: "Steps", html: "<p>restart</p>" }] }` and assert, with the helpers the neighbouring tests use (`byClass`, `txt`): one node of class `rkv hand` exists, it has one `dt` whose text is `Steps`, and one node of class `why q` exists; and for the same card without `parts`, no `rkv hand` node exists.
5. `home/layout-check.mjs`: the pictures show only the top of the page, so the label list gets a rule of its own. In the function the page runs for the `home` page, beside the rule for an empty gap in a card (it loops over `.wcard .wbody`), add a rule over each `.wcard dl.hand`: take its first `dt` and the `dd` after it, with `getBoundingClientRect()`; when the `.wcard` is at most 520 px wide the rule fails unless `dd.top >= dt.bottom - 1` (the label is above its value); when it is wider the rule fails unless `dd.left >= dt.right` (the label is beside its value) and unless `dd.left - dl.left < 200` (no browser indent on the value). Report it in the same way the neighbouring rule reports, with the words `a handoff label not above its value` or `a handoff label not beside its value`. Also add to the CSS (step 3's first rule) `.wcard:has(.hand) .wtop{align-items:flex-start}`, so the Done button stays at the top of a long card. Run `node home/layout-check.mjs --require` until it passes at all four sizes. Then prove the rule once: take out the `@container` addition of step 3, run it again, see `a handoff label not above its value` at 390 px, and put it back.

**Verify:** `node --test home/app.test.js home/model.test.js home/api.test.js && node home/layout-check.mjs --require`

## Task 4
**Records: the handoff's format, the glossary and Home's rules**

**Exists because:** a coordinator that writes the handoff as one paragraph gives Home's split more to guess; and `GLOSSARY.md` and `home/AGENTS.md` would name words the product no longer shows.

**Model:** sonnet

**Files:** `engine/skills/coordinate/SKILL.md`, `skills/coordinate/SKILL.md` (a byte-equal copy), `GLOSSARY.md`, `home/AGENTS.md`.

**Steps:**

1. `engine/skills/coordinate/SKILL.md`: the bullet that starts `- Write the activation handoff to a file (at most 1500 characters): Merge triggers, Steps, Who, Verify live and` becomes:
```
   - Write the activation handoff to a file (at most 1500 characters), one label per line, in this order:
     `Merge triggers:`, `Steps:`, `Who:`, `Verify live:`, `Rollback:` (Home draws each label as a line of its own),
     as checked, marking what you verified yourself apart from what the agent claims; or `none: <why>`
     only when there is nothing to run or check. Muster keeps it in the run's record when the change merges, and shows it as a `blocked` row.
```
   Near line 262 the sentence `A merge-triggered deploy is still "activation not verified" until someone checks it live.` becomes `A merge-triggered deploy is still "not confirmed live" until someone checks it live.`
   Then `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`.
2. `GLOSSARY.md`, the **Activation** entry: after its last sentence add: `Home names that row "Make it live", and the engine's words for it are "not confirmed live".`
3. `home/AGENTS.md`: `Done on an Activate row` (two places) becomes `Done on a Make it live row`. In the paragraph that says where the output of `markdown` and `markdownLines` is shown, after "which shows a request's question" add: `, and of \`markdownPlain\` (line breaks, code, lists and http(s) links only, so the engine's words and commands stay as written; a bare http(s) address is a link), which shows the parts of a problem row's text (\`cardParts\` in \`page.js\`; \`handoffParts\` in \`model.js\` splits the text at the handoff labels, for drawing only, and the confirm digest of \`POST /activated\` still covers the engine's text)`. In the same paragraph "So both let no HTML" becomes "So all three let no HTML".

**Verify:** `bash hooks/standards.test.sh && bash hooks/glossary.test.sh && grep -q "one label per line" skills/coordinate/SKILL.md && grep -q "Make it live" GLOSSARY.md && grep -q "cardParts" home/AGENTS.md && node --test home/contract.test.js`

## Not in this plan

- No rename of `activation` in code, commands, record keys or the glossary entry's name.
- `Nothing to activate: …` and ` · nothing to activate` keep their words (the design names only the not-verified state; two goldens hold them).
- A row recorded before this change keeps its stored title and first line; Home's layout applies to it at once.
- No fold for the details, no structured handoff fields in the record.
