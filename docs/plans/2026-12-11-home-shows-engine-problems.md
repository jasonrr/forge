# Both Homes show the engine's problems: plan

Goal: each entry of `muster status --json`'s top-level `problems` list is one row under Needs you in both Homes, in the engine's words.

**Design:** `docs/decisions/2026-12-11-home-shows-engine-problems.md`

Branch: `feat/home-shows-engine-problems`

Whole-feature verify: `node --test herdr/mods/forge/*.test.js home/*.test.js`

Followed: the `needed` row in `herdr/mods/forge/model.js` (`runs()` builds `needed` from `status.reviews`; `musterView` joins it; `homeGroups` pushes `{ needed: v, ... }` to `items.needs`; `homeRow` draws `it.needed` first). Rules: `herdr/mods/forge/AGENTS.md`, `home/AGENTS.md`. Walk: `herdr/mods/forge/engine-answer.test.js`.

## Task 1

**A problem row under Needs you**

**Exists because:** `runs()` drops `status.problems`, so neither Home shows a failure the engine reports.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/engine-answer.test.js`, `herdr/mods/forge/model.test.js`, `engine/tests/contract/status/files.json`, and `herdr/mods/forge/main.js` / `home/server.js` / `home/page.js` only if a row with no run and no track breaks their drawing or action code (read how they handle an `it.needed` row and do the same: no action, or open its url).

**Interfaces:** status entry `{ card, kind, text, at }` (engine `status.snapshot`, top-level `problems`).

**Steps, test first:**

1. `engine/tests/contract/status/files.json`: put one entry in the top-level `"problems": []`: `{"card": "t_ad4cb79d", "kind": "failing", "text": "gh tick keeps failing: HTTP 502; check \`gh auth status\` and GitHub; muster tries again each hour", "at": 1796029000}` (use that file's existing run card t_ad4cb79d; read the file first and keep its JSON valid). Run `bash scripts/test-engine.sh tests/test_status.py` to be sure no engine test pins that list empty; if one does, report it and stop.
2. `engine-answer.test.js`: add one hand case (keep the "at most 17 cases" test true by raising it to 18, and add a Table 1 line): a run `t_h11` (`run_state: "working"`, `actor: "engine"`, `title: "Change 66"`, `pr: pr(66).url`, branch `feat/problem`, `worktree: true`, `prs: [pr(66, { headRefName: "feat/problem" })]`) and a top-level problem for its card; check: an item under Needs you has `problem`, its row's `meta` holds the engine's `text` word for word, and its title is the run's title. Pass the problem through `status.problems` (the `hand()` helper builds `status`; add a `problems` option beside `requests`). The run's own row stays where its actor puts it (not Needs you).
3. `model.test.js`: one test that `runs()` keeps a well-formed problem (`card` and `text` non-empty strings) as `{ backend, card, kind, text, at }` and drops a malformed one (no card, or text not a string) — the same input check `needed` does, nothing more.
4. `model.js`:
   - `runs()`: `const problems = list(status.problems).filter((p) => p && str(p.card) && str(p.text)).map((p) => ({ backend, card: p.card, kind: str(p.kind), text: p.text, at: Number(p.at) || 0 }));` and return it beside `needed`.
   - `musterView`: `problems: ok.flatMap((b) => entry[b].problems ?? [])`.
   - `homeGroups`: after the `needed` loop, `for (const [m, st] of Object.entries(muster ?? {})) for (const p of st?.problems ?? [])`: find the run of that card in `st.runs` (may be none: an orphan); push `{ problem: p, run: undefined, title: run?.title ?? null, repo: (run?.repo ?? "").split("/").pop() || null, root: <the repo whose root is run.clone, else null>, on: m || null, agents: [], issues: [], at: p.at }` to `items.needs`. Do NOT set `run` on the item (the walk finds a run's row by `it.run?.card`). No filter.
   - `homeRow`: right after the `it.needed` line: `if (it.problem) return { key: \`problem:${it.on ?? ""}:${it.problem.card}:${it.problem.kind}:${it.problem.at}\`, lane, dense: false, tone: "blocked", icon: "circle-help", ref: null, title: it.title || it.problem.card, meta: meta(it.problem.text), url: null };` (`meta` adds the repo first, as for every row; when `it.repo` is null it is filtered out).
5. Read `main.js` and `home/server.js`/`home/page.js` where they branch on `it.needed` or call `nextStep`/actions on an item: make sure an `it.problem` item draws and has no action that would throw (e.g. `nextStep` on an item with no agents and no run). Add the smallest guard only if needed, with a test in `home/*.test.js` when web Home needed one.

**Verify:** `node --test herdr/mods/forge/*.test.js home/*.test.js`
