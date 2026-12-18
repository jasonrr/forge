# Web Home client app, stage 1: Backlog repositories

**Goal:** Web Home's Backlog can show any repository that muster has configured on the host and that has a clone there. Today Home on a relay-only host knows one repository, so the repository menu never shows, and the Backlog page has no menu at all. This is stage 1 of six in the design; stages 2 to 6 get their own plans after this one merges.

**Design:** `docs/decisions/2026-12-18-web-home-client-app.md`

**Branch:** `feat/web-home-client-app`

**Verify the whole feature:** `node --test home/*.test.js && bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests)`

Followed: `home/AGENTS.md`, `engine/AGENTS.md` ("`muster status --json` keeps API 3"), `docs/decisions/2026-11-29-forge-muster-merge.md` ("A surface that names the keys it reads is not affected by a new key", so no API number change), `docs/learnings.md` line 358 (a new key breaks exact-dict tests: every such test is named below) and line 1316 (a new popup in Home needs a picture check: the build session does it, see the last section). The per-run optional keys `ask` and `deliveries` (`engine/muster/status.py`, commit 0278e557) are the pattern for a status key that needs no API change.

Rules for every task: run pytest only through `bash scripts/test-engine.sh` from the repository root, never `pytest` directly. Use the words of `GLOSSARY.md`; `bash hooks/glossary.test.sh <path>` checks a file. Add no commit trailer and no AI attribution.

## Task 1
**`muster status --json` lists the configured repositories that have a clone**

**Exists because:** Home runs the engine only as a command and has no other way to learn muster's `repos` setting; without this key Home cannot list those repositories.

**Model:** sonnet

**Files:** `engine/muster/status.py`, `engine/tests/test_status.py`, `engine/tests/contract/status/files.json`, `engine/tests/contract/status/release.json`, `home/contract.test.js`, `docs/muster/reference.md`.

**Interface it gives:** the status object gains a last top-level key `repos`: a list of `{"repo": "<owner/name>", "path": "<absolute path of the clone>"}`, one for each entry of `config.repos()` whose clone path is an existing directory, in the order of the setting. It is always present (an empty list when none). `api` stays 3.

**Steps, test first:**
1. In `engine/tests/test_status.py`, change the list in `test_status_prints_one_object_with_the_api` to end with `"problems", "repos"]`. Add this test below it (the `home` fixture configures repositories `Radical-Candor-LLC/<name>=<tmp>/clones/<name>` for each name in `REPO_NAMES` of `engine/tests/conftest.py`, and those folders exist):

```py
def test_status_lists_each_configured_repository_that_has_a_clone(home, monkeypatch):
    found = config.repos()
    assert status.snapshot()["repos"] == [{"repo": slug, "path": str(clone)} for slug, (clone, _, _) in found.items()]
    first = next(iter(found))
    shutil.rmtree(found[first][0])
    assert first not in [r["repo"] for r in status.snapshot()["repos"]]  # no folder: not listed
    monkeypatch.setattr(Path, "is_dir", lambda self: (_ for _ in ()).throw(PermissionError("no")))
    assert status.snapshot()["repos"] == []  # a folder that cannot be read is not listed, and the status still prints
```
   If patching `Path.is_dir` for the whole snapshot breaks another part of `snapshot()` (the assertion then fails with an error from elsewhere), patch `status.is_clone` instead: assert `status.is_clone(Path("/nonexistent/x")) is False` and, with `monkeypatch.setattr(Path, "is_dir", ...)` as above, `status.is_clone(found[next(iter(config.repos()))][0]) is False`. The `monkeypatch` parameter stays. A malformed `repos` setting is not tested here: `snapshot()` already raises `ConfigError` for it through `release.archived`, before this key is built, and this plan does not change that.
   The test file imports `json`, `os`, `subprocess`, `time`, `Path` and `pytest`, and its `muster` modules in one block `from muster import (...)`: add `import shutil`, and add `config` to that block if it is not there.
2. Run `bash scripts/test-engine.sh tests/test_status.py` and see both tests fail.
3. In `engine/muster/status.py`, add `config` to the import line `from . import core, decisions, inbox, progress, runs, track` (keep alphabetical order). Add above `def snapshot`:

```py
def is_clone(path):
    try:
        return path.is_dir()
    except OSError:  # no permission, a broken mount: not listed, and the status still prints
        return False


def clones():
    """Each configured repository whose clone folder exists, for a surface that lists repositories."""
    return [{"repo": slug, "path": str(clone)} for slug, (clone, _, _) in config.repos().items() if is_clone(clone)]
```
   In `snapshot`'s return dict, add `"repos": clones()` as the last key, after `"problems": run_problems()`. Update the module docstring only if it lists the top-level keys.
4. In both `engine/tests/contract/status/files.json` and `engine/tests/contract/status/release.json`, add a last top-level key `"repos"` after `"releases"`: one object for each name in `REPO_NAMES`, in that order, of the form `{"repo": "Radical-Candor-LLC/<name>", "path": "/clones/<name>"}`. `engine/tests/test_contract.py` compares only shapes and list lengths, so the count must equal `len(REPO_NAMES)`.
5. In `home/contract.test.js`, in the test "status: the fixtures carry the version and the keys Home reads", change the expected top-level key list to end with `"problems", "releases", "repos"]`.
6. In `docs/muster/reference.md`, in the sentence near line 600 that starts "The top-level keys are `api`, `backend`" (it runs over a line break), add `repos` to the list and add this sentence right after that list sentence: "`repos` lists each repository of the `repos` setting whose clone folder exists, as `{"repo", "path"}`; a surface uses it to offer those repositories."
7. Run `cd engine && uv run ruff check muster tests` and fix what it reports in the files you changed.

**Verify:** `bash scripts/test-engine.sh tests/test_status.py tests/test_contract.py && node --test home/contract.test.js`

## Task 2
**Home finds the repositories the engine lists**

**Exists because:** Home's `runs()` in `home/model.js` keeps only the status keys it names, and discovery (`discoverRepos` in `home/load.js`) reads only the adapter's folders; without this task the new `repos` key is dropped and no repository is added.

**Model:** sonnet

**Files:** `home/model.js`, `home/load.js`, `home/model.test.js`, `home/load.test.js`.

**Interface it takes:** the status object's top-level `repos`: a list of `{"repo": string, "path": string}` (it may be missing on an older engine). **Interface it gives:** after a refresh, `core.repos` (the loader's list of `{root, on, data, error}`) also holds each listed clone that is a git repository.

**Steps, test first:**
1. `home/model.test.js`: add a test beside the existing `runs({ api: 3, runs: [], requests: [] }, "files")` tests (near "problems" and "needed"):

```js
test("runs: keeps the clone folders the engine lists, and adds no key when it lists none", () => {
  const base = { api: 3, runs: [], requests: [] };
  assert.deepEqual(runs({ ...base, repos: [{ repo: "o/a", path: "/c/a" }, { repo: "o/b" }, null, { repo: "o/c", path: "" }, { path: "/c/d" }] }, "files").clones, ["/c/a", "/c/d"]);
  assert.equal("clones" in runs(base, "files"), false);
  assert.equal("clones" in runs({ ...base, repos: "x" }, "files"), false);
});
```
   Use the test file's own way of calling `runs` (it may be `model.runs`).
2. `home/load.test.js`: add a test next to the existing `discoverRepos` test (it builds `fake(gitAt({...}), { folders: async () => ({ groups: [...], machines: [], ready: true }) })` and calls `createLoader(f.A).discoverRepos()`; copy that test's setup). The new test: `folders` gives one group for `/r/forge`; `gitAt` answers for `/r/forge` and `/c/rcai` (each its own git common dir) and not for `/c/gone`; before `discoverRepos()`, set `f.A.cache.set(load.MUSTER, { files: { ok: true, runs: [], requests: [], clones: ["/c/rcai", "/c/gone", "/r/forge"] }, at: Date.now() })`. Assert the returned `repos` deep-equal `[{ root: "/r/forge", on: null }, { root: "/c/rcai", on: null }]` (use the roots your `gitAt` map gives). Add an ordering test: `folders` gives `/r/forge`, the cached `clones` are `["/c/RC-Data-Tools", "/c/aaa"]` (both git repositories): the result order is `/r/forge`, then `/c/aaa`, then `/c/RC-Data-Tools` — a repository the adapter's folders named stays before every repository known only from the engine's list, whatever its name, because `hereOf` in `home/server.js` opens Home on `core.repos[0]`. Add a test of the early read: with an empty cache and a fake `exec` that answers a call with `cmd === "sh" && args[1] === model.MUSTER_SCRIPT` by `{ code: 0, stdout: "@@files 0\n" + JSON.stringify({ api: 3, runs: [], requests: [], repos: [{ repo: "o/rcai", path: "/c/rcai" }] }) + "\n", stderr: "" }` (the format `musterEntry` reads; `load.test.js` line 102 has the same form) and answers git for `/c/rcai`: after one `await L.refreshHome(call, null)` (build `call` as the nearest existing `refreshHome` test does), the index in `f.calls` of the first MUSTER_SCRIPT call is lower than the index of the first call with `cmd === "git"`, and `L.repos` contains root `/c/rcai`. Then make the fake answer MUSTER_SCRIPT with `{ code: 0, stdout: "", stderr: "" }` (no engine) on a new loader: two `refreshHome` calls in a row make the early read once, not twice (count MUSTER_SCRIPT calls that come before the first git call of each refresh, or assert the total MUSTER_SCRIPT count after the second refresh is at most one more than after the first).
3. Run `node --test home/model.test.js home/load.test.js` and see the new tests fail.
4. `home/model.js`, function `runs`: before its `return`, add
   `const clones = list(status.repos).map((r) => str(r?.path)).filter(Boolean);`
   and add `...(clones.length ? { clones } : {})` to the returned object, after the `omitted` spread. The key is absent when empty so the existing exact comparisons of `runs()` results hold.
5. `home/load.js`, `discoverRepos`: the first line is `const { groups, machines, ready } = await A.folders();`. Right after it add:
   `for (const p of A.cache.get(MUSTER)?.files?.clones ?? []) groups.push({ on: null, paths: [p] }); // the engine's configured repositories that have a clone on this computer`
   Do not add them to `groups`. Instead, after the existing `await Promise.all([...])` that walks the groups and before the `const name = ...` line, add:
   `const own = new Set(seen.keys()); // named by the adapter's folders: these stay first`
   `for (const p of A.cache.get(MUSTER)?.files?.clones ?? []) await add(p, null); // the engine's configured repositories that have a clone on this computer`
   and change the sort in the `return` to put the others after: `const late = (r) => (own.has(\`${r.on ?? ""}\n${r.root}\`) ? 0 : 1);` and `repos: [...seen.values()].sort((a, b) => late(a) - late(b) || (name(a) < name(b) ? -1 : 1))`. (`seen`'s keys are exactly `\`${on ?? ""}\n${root}\``; `add` skips a path it already tried and a root already seen keeps its first place.) `MUSTER` is the constant `"forge.muster."` already exported at the top of `load.js`; the entry for this computer is stored under exactly that key, and its `files` is the result of `runs()`. Do not change `A.folders()` or the adapter.
6. `home/load.js`, `refreshHome`: inside the `try`, immediately before `const found = await this.discoverRepos()`, add:
   `if (!A.cache.get(MUSTER) && !this.askedMuster) { this.askedMuster = true; await this.loadMuster(null, call); } // once for each start: the first discovery needs the engine's repository list; a host with no engine, or an engine that does not answer, is not asked early again`
   Add `askedMuster: false` to the loader object's initial fields (the object literal that holds `repos: [], found: {...}, ... loaded: false, refreshing: false`). `loadMuster` catches a failed exec and is safe when no engine is installed; its own timeout is 20 s, which this early read can cost once.
7. Run `node --test home/*.test.js`. If an existing test fails only because it counts or orders `exec` calls and now sees the one earlier status read, update that test's expectation and say so in your report; change no other behavior.

**Verify:** `node --test home/model.test.js home/load.test.js home/contract.test.js home/engine-answer.test.js`

## Task 3
**The repository menu shows on the Backlog page, and both menus are tested**

**Exists because:** the Backlog page (`GET /backlog`) names its repository as plain text, so a person there cannot change repository; and the menu on Home's Backlog line has no test, which is how it stayed broken unseen.

**Model:** sonnet

**Files:** `home/page.js`, `home/server.js`, `home/backlog.test.js`, `home/server.test.js`, `home/AGENTS.md`.

**Interface it takes:** `core.repos` (list of `{root, on, ...}`), which Task 2 fills. **Interface it gives:** `backlogPage` takes a new optional `repos` (default `[]`).

**Steps, test first:**
1. `home/backlog.test.js`: its tests set `f.core.repos = [{ root: "/r/forge", on: null, error: null, data: { ...emptyData(), nwo: "o/forge" } }]` and call `await setup()(GET("repo=/r/forge"))`. Add two tests with the same setup:
   - one repository: the body has no `<details class="menu">` and still includes `Backlog · forge` (the title) and `<span class="sub">forge</span>`;
   - two repositories (`/r/forge` and `/c/rcai`, the second built the same way with `nwo: "o/rcai"`): the body includes `<details class="menu">`, `title="Show another repository's backlog"`, a link `href="/backlog?repo=%2Fc%2Frcai"` with class `opt`, and a link `href="/backlog?repo=%2Fr%2Fforge"` with class `opt on`; and `GET("repo=/c/rcai")` answers 200 with `Backlog · rcai` in the body (`setup()` primes issues only for `/r/forge`, so this page may carry the "gh unavailable" note: that is fine, assert only the status and the title).
2. `home/server.test.js`: add a test that calls `homePage` directly, as the test "the first button of a card whose tone is you is yellow, and no other card's" does (near line 148): `homePage({ lanes: [{ key: "backlog", title: "Backlog · forge", count: 0, rows: [] }], errs: [], musterErrs: [], repos, here: { root: "/r/forge", on: null }, loaded: true, refreshing: false, up: true, said: null, actions: () => "" })`. With `repos = [{ root: "/r/forge", on: null }, { root: "/c/rcai", on: null }]` the HTML includes `title="Show another repository's backlog"` and `href="/?repo=%2Fc%2Frcai"`; with only the first repository it does not include that title and includes `Backlog · forge`. If `homePage` needs another field to draw an empty Backlog lane, copy it from that neighbouring test.
3. Run `node --test home/backlog.test.js home/server.test.js` and see the new tests fail (the Home test may pass already: that menu exists; keep the test).
4. `home/page.js`: above `laneHtml`'s use (the code near the comment "The backlog's line names its repository as a menu"), add one exported helper and use it in both places:

```js
// The repository as a menu: picking another one shows that repository's backlog. hrefOf(root) is the link of one repository. "" with one repository or none.
export const repoMenu = (here, repos, hrefOf) => {
  const short = (r) => r.root.split("/").pop();
  return (repos ?? []).length > 1 ? `<details class="menu"><summary class="btn" title="Show another repository's backlog">${esc(short(here))}${icon("chevron-down")}</summary><div class="pop down">${repos.map((r) => link(hrefOf(r.root), short(r), r.root === here.root ? "opt on" : "opt")).join("")}</div></details>` : "";
};
```
   Replace the existing inline menu in the lane head so the produced HTML is unchanged: `const menu = backlog && view.here ? repoMenu(view.here, view.repos, (root) => "/?repo=" + encodeURIComponent(root)) : "";` and `const title = menu ? `<span>Backlog ·</span>${menu}` : `<span>${esc(lane.title)}</span>`;` (remove the now unused `others` and `short`).
5. `home/page.js`, `dialog`: its header draws `${sub ? `<span class="sub">${esc(sub)}</span>` : ""}`. Change only that part to `${sub ? `<span class="sub">${sub.html ?? esc(sub)}</span>` : ""}`, so a caller may pass `{ html }` that it has already escaped. Every existing caller passes a string and is unchanged. The CSS is the inline `<style>` in `home/page.js` (line 33: `.sub{font:11px ui-monospace,...;color:var(--muted)}`; `.bar` is `display:flex;flex-wrap:wrap`): neither hides overflow, so the popup is not cut by them. Add one rule next to `.sub`: `.bar .sub .menu .btn{font:inherit;color:inherit}`.
6. `home/page.js`, `backlogPage`: add `repos = []` to its parameter object. Before the `return dialog(...)`, add `const menu = repoMenu(here, repos, (root) => "/backlog?repo=" + encodeURIComponent(root));` and pass `menu ? { html: menu } : name` as `dialog`'s third argument (where `name` is passed now). The menu links carry only `repo`: labels and the search belong to one repository.
7. `home/server.js`, route `GET /backlog`: add `repos: core.repos` to the object given to `backlogPage`.
8. `home/AGENTS.md`: at the end of the paragraph that describes Backlog (it contains "Backlog always has its search box"), append: " The repository menu (`repoMenu` in `page.js`) is on Home's Backlog line and in the Backlog page's bar whenever Home knows more than one repository; Home also learns repositories from the `repos` key of `muster status --json` (each configured repository with a clone on the host). Each of those repositories is loaded on every refresh like any other (worktrees, pull requests, issues), its tracks show in Home's lanes, and Start can open an agent in that clone. Repositories that the multiplexer or the folder lists name stay first, so Home still opens on one of them; with more than one repository, Start with no `repo` asks which." Then run `node --test home/load.test.js`: it compares some sentences of this file word for word; if it fails, restore the sentence it names and put the new text elsewhere in the same paragraph.
9. Run `node --test home/*.test.js` and `bash hooks/glossary.test.sh home/AGENTS.md`.

**Verify:** `node --test home/backlog.test.js home/server.test.js home/load.test.js home/start.test.js`

## Not in this plan

- Stages 2 to 6 of the design (the CSS file, CSP and layout; the Release origin; the JSON routes and the Preact app; Track and Chat; pictures). Each gets its own plan from the same design.
- Changing the list "in place" with no page load: that arrives with the app in stage 4. In this stage a pick is a link.
- Picture check (learnings line 1316), done by the build session after Task 3, not by a coder: start `node home/server.js --port 8811 --multiplexer relay` from the worktree, open `/backlog` at 1280 px and at 390 px wide in headless Chrome, open the menu, and confirm every repository name is visible and none is cut off by the dialog.
