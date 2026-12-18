# A pi role runs on a pi login

**Goal:** a muster role on pi starts when its model's provider has only a pi login. Outside the lock muster has pi
renew the login, then gives the session an entry with the access token and an empty refresh token. Issue
https://github.com/jasonrr/forge/issues/146.

**Design:** `docs/decisions/2026-12-18-pi-role-login.md`

**Branch:** `feat/p3-pi-roles-carry-a-pi-login-into-a-shut` (it exists; this worktree has it checked out).

**Verify the whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests)`

Followed: `engine/muster/omp.py` `carry`, `carried`, `omp_run` and `expires` (the same job for omp);
`docs/decisions/2026-11-29-agent-kinds.md` (point 5 and its 2026-11-30 note); `engine/AGENTS.md` ("prefer the host's
native feature": pi's own `pi auth print-bearer-token`); `docs/learnings.md` line 1334 (a live proof for pi needs a
real run). Rules for every task: run engine tests only with `bash scripts/test-engine.sh <files>` from the worktree
root, never pytest from the root; no AI attribution in a commit; engine paths below are relative to the worktree root.

Facts every task may need (measured 2026-12-18, pi 1.10.0):

- `pi auth print-bearer-token --provider <p> --min-expiry 60m` renews the login in the user's own `auth.json` when
  under 60 minutes are left, saves it, prints the access token and exits 0. It took 0.14 s with nothing to renew. For a
  provider with no login it prints `Error: Provider "<p>" is not configured with an OAuth bearer token` and exits 1.
- A pi login entry is `{"type": "oauth", "access": str, "refresh": str, "expires": <milliseconds since the epoch>}`
  plus, by provider, `accountId` (openai-codex), `enterpriseUrl` (github-copilot), `clientId`, `scopes`, `dpopKey`.
  A request reads only `access` and `enterpriseUrl`. pi accepts an entry whose `refresh` is `""`.
- Inside a session pi uses `access` as it is while more than 5 minutes are left. Under 5 minutes it tries a refresh,
  which fails with an empty `refresh`, and the request fails. So a role works until 5 minutes before the token runs
  out. That is why muster asks for 60 minutes at a start (omp's own `MIN_LEFT` of 10 minutes is not shared).
- An openrouter login is a key that never runs out (`refresh` is `""`, `expires` is the largest integer).
- `pi auth check --provider <p>` prints `ready` and exits 0 for a login that works. `jq` is on this machine.
- `core.run(argv, env=None, timeout=300)` is the one subprocess seam. On a non-zero exit it raises
  `core.CommandError` whose first line is `<first three argv words>: exit <n>`; on a timeout the line is
  `<first three argv words>: no answer in <timeout> s`.

## Task 1
**pi.write carries a login as an access token with an empty refresh token**

**Exists because:** without it a person whose pi holds only logins cannot start a run with pi (`need_credential`
refuses), and a login copied whole (what `write` does for an API key) would put the refresh token inside the lock.

**Model:** sonnet

**Files:** `engine/muster/pi.py`, `engine/muster/omp.py`, `engine/tests/test_kinds.py`,
`engine/tests/test_role_runs.py`.

**Interfaces:** gives `pi.MIN_LEFT`, `pi.PI_TIMEOUT`, `pi.LOGIN_FIELDS`, `pi.expires(entry)` and
`pi.carried(exe, head, entry)`. `omp.py` takes `expires` from `pi` (it already imports from `.pi`) and keeps its own
`MIN_LEFT`.
`pi.PI_LOGIN_ISSUE` is deleted. `pi.write`'s and `pi.check_role`'s signatures do not change.

**Steps, test first:**

1. In `engine/tests/test_kinds.py`, fixture `harness` (near line 389):
   - Replace the store's `"anthropic"` entry with
     `{"type": "oauth", "access": "a", "refresh": "r-pi", "expires": LATER, "accountId": "acct", "enterpriseUrl": "ghe.example.com", "clientId": "client", "scopes": ["x"], "dpopKey": {"d": "private"}}`.
   - Add `renew = []` beside `sessions, calls, processes`. In `fake_run`, before the `pytest.fail` line, add:

     ```python
             if argv[1:3] == ["auth", "print-bearer-token"] and on is None:
                 assert argv[0] == str(folder / "pi") and argv[3:] == ["--provider", "anthropic", "--min-expiry", "60m"], argv
                 for change in renew:
                     change()
                 return "a\n"  # printed by pi, never read by muster
     ```
   - Add `"renew": renew` to the dict the fixture returns. Extend the fixture's docstring by one sentence: every pi
     command is recorded the same way, and each callable in `renew` runs when pi renews a login.
2. In the same file, delete `test_a_pi_role_on_a_pi_login_is_refused_naming_where_carrying_one_is_tracked` and put
   these in its place:

   ```python
   def pi_login(tmp_path, **changes):
       """Changes the anthropic login in pi's own store; a None value removes that field."""
       path = tmp_path / "pi-store" / "auth.json"
       data = json.loads(path.read_text())
       data["anthropic"] = {k: v for k, v in {**data["anthropic"], **changes}.items() if v is not None}
       path.write_text(json.dumps(data))


   def test_a_pi_role_on_a_pi_login_gets_the_renewed_access_token_and_never_the_refresh_token(harness, tmp_path):
       harness["renew"].append(lambda: pi_login(tmp_path, access="a-renewed"))
       pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
       auth = tmp_path / "run" / "pi-agent-1" / "auth.json"
       assert json.loads(auth.read_text()) == {"anthropic": {
           "type": "oauth", "access": "a-renewed", "expires": LATER, "accountId": "acct",
           "enterpriseUrl": "ghe.example.com", "refresh": ""}}
       assert auth.stat().st_mode & 0o777 == 0o600
       assert harness["calls"] == [(["auth", "print-bearer-token"], None, pi.PI_TIMEOUT)]
       for file in (tmp_path / "run").rglob("*"):
           assert not file.is_file() or "r-pi" not in file.read_text(errors="replace")
       assert json.loads((tmp_path / "pi-store" / "auth.json").read_text())["anthropic"]["refresh"] == "r-pi"


   @pytest.mark.parametrize("renewed, match", [
       ({"expires": int((time.time() + 1800) * 1000)}, "runs out in less than 60 minutes.*pi auth login anthropic"),
       ({"expires": None}, "runs out in less than 60 minutes"),
       ({"expires": True}, "runs out in less than 60 minutes"),
       ({"type": "api_key", "key": "sk-new"}, "no longer holds the anthropic login"),
       ({"type": "api_key", "key": "!security find-generic-password"}, "no longer holds the anthropic login"),
       ({"accountId": "x-r-pi-x"}, "would carry its refresh token"),
   ])
   def test_a_pi_login_that_cannot_be_carried_is_refused_and_no_agent_dir_is_made(harness, tmp_path, renewed, match):
       harness["renew"].append(lambda: pi_login(tmp_path, **renewed))
       with pytest.raises(core.LaunchError, match=match):
           pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
       assert not (tmp_path / "run" / "pi-agent-1").exists()


   @pytest.mark.parametrize("line, status", [("pi auth print-bearer-token: exit 1\nError: r-pi a-secret", "exit 1"),
                                             ("pi auth print-bearer-token: no answer in 30 s", "no answer in 30 s")])
   def test_a_failed_pi_renewal_names_only_its_status_and_leaves_no_agent_dir(harness, tmp_path, line, status):
       def failing():
           raise core.CommandError(line, stdout="a-secret", stderr="Error: r-pi a-secret")
       harness["renew"].append(failing)
       with pytest.raises(core.LaunchError) as refused:
           pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
       said = str(refused.value)
       assert f"pi auth print-bearer-token failed ({status})" in said and "pi auth login anthropic" in said
       assert "r-pi" not in said and "a-secret" not in said
       assert not (tmp_path / "run" / "pi-agent-1").exists()


   def test_a_pi_role_on_an_api_key_runs_no_pi_command(harness, tmp_path):
       pi.write(HOOK, session(tmp_path), PI_CONTRACT)
       assert harness["calls"] == []
   ```
3. In the same file, in the parametrize list above
   `test_a_pi_role_without_a_provider_or_its_api_key_is_refused_and_no_key_is_written`, change the three matches
   `"no API key for mistral"`, `"no API key for local"`, `"no API key for groq"` to `"no login or API key for mistral"`,
   `"no login or API key for local"`, `"no login or API key for groq"`.
4. In `engine/tests/test_role_runs.py` (near line 750), in the parametrize list of
   `test_a_pi_or_omp_role_with_no_usable_credential_for_its_provider_is_refused_before_any_card`: delete the row
   `("pi", "anthropic/claude-haiku-4-5", "a pi login is not carried")` and change `"no API key for mistral"` to
   `"no login or API key for mistral"` in the pi row. Leave the omp row.
5. Run `bash scripts/test-engine.sh tests/test_kinds.py tests/test_role_runs.py` and see the new tests fail.
6. In `engine/muster/pi.py`:
   - Add `import time` on the line after `import shutil`.
   - Delete the comment `# Where carrying a pi login into a role is tracked.` and the `PI_LOGIN_ISSUE` line. In their
     place:

     ```python
     MIN_LEFT = 60 * 60  # seconds a login's access token must still have at a start: pi stops using it 5 minutes before it runs out
     PI_TIMEOUT = 30  # seconds for pi auth print-bearer-token: pi gives a refresh 15 s of its own (measured: 0.14 s with nothing to renew)
     # The fields of a pi login a role's pi may get, each only when present; "refresh" is added empty. A request reads
     # only access and enterpriseUrl (pi-ai's dist/auth/oauth/*.js toAuth, pi 1.10); clientId, scopes and dpopKey are
     # read only by a refresh, which a role never does.
     LOGIN_FIELDS = ("type", "access", "expires", "accountId", "enterpriseUrl")
     ```
   - In `need_credential`: the pi message for a missing entry becomes
     ``f"this pi role has no login or API key for {head}: sign in with `pi auth login {head}`"``. Delete the whole
     `if kind == "pi" and entry.get("type") == "oauth":` block. Its docstring stays true.
   - `credentials`' docstring becomes: `{provider: entry} of the user's pi auth.json: each API key that works inside
     the lock (literal), and each login (type "oauth"), which write carries as carried says.`
   - Add after `credentials`:

     ```python
     def expires(entry):
         """A login's expiry in seconds since the epoch (pi and omp write milliseconds); 0 when it names none."""
         value = entry.get("expires")
         return value / 1000 if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


     def carried(exe, head, entry):
         """What of the provider's entry goes into a session's auth.json, outside the lock: an API key entry as it is.
         A login is renewed first: `pi auth print-bearer-token` (pi renews the access token in the user's own store,
         under its own store lock, when under MIN_LEFT is left; its output is discarded), then the entry is read again,
         refused when it is no longer a login or has under MIN_LEFT left, and rebuilt from LOGIN_FIELDS with an empty
         refresh: built, never copied. Refused if the login's refresh token appears anywhere in what was built. A failed
         command names only its status, never what pi printed.

         Cut test: without it a person whose pi holds only logins cannot start a run with pi at all. What goes inside
         the lock is an access token that expires and no refresh token, so the agent can never renew it, and a copy can
         never sign the user out. pi uses the token as it is until 5 minutes before it expires (pi-ai's
         dist/auth/resolve.js, pi 1.10); a request after that fails, and nothing refreshes it. An openrouter login
         is a key that never expires, with no refresh token: it goes in as it is, like an API key."""
         if entry.get("type") != "oauth":
             return entry
         args = ["auth", "print-bearer-token", "--provider", head, "--min-expiry", f"{MIN_LEFT // 60}m"]
         again = f"run `pi auth login {head}`, then start again"
         try:
             core.run([exe, *args], timeout=PI_TIMEOUT)
         except core.CommandError as error:
             status = str(error).splitlines()[0].rsplit(": ", 1)[-1]
             raise core.LaunchError(f"pi {' '.join(args[:2])} failed ({status}), so this role has no credential: "
                                    f"{again}") from None
         entry = credentials().get(head)
         if not entry or entry.get("type") != "oauth":
             raise core.LaunchError(f"pi's store no longer holds the {head} login: start again")
         if expires(entry) - time.time() < MIN_LEFT:
             raise core.LaunchError(f"pi's {head} login runs out in less than {MIN_LEFT // 60} minutes even after pi "
                                    f"renewed it: {again}")
         built = {**{k: entry[k] for k in LOGIN_FIELDS if k in entry}, "refresh": ""}
         refresh = entry.get("refresh")
         if isinstance(refresh, str) and refresh and refresh in json.dumps(built):
             raise core.LaunchError(f"pi's {head} login would carry its refresh token into the role: refused")
         return built
     ```
   - In `write`, between the `head = need_credential(...)` line and the `agent = fresh(...)` line add
     `entry = carried(exe, head, found[head])  # before fresh: a refusal leaves no directory`, and change the
     `secret(...)` line to `secret(agent / "auth.json", json.dumps({head: entry}))`. In `write`'s docstring change
     "with its one key" to "with its one key or its login's access token (carried)".
   - In the module docstring (line 10) change "holds only its model's provider's API key" to "holds only its model's
     provider's API key or login access token".
7. In `engine/muster/omp.py`: delete the whole `def expires(cred):` function (its docstring too) and change the
   import line to exactly
   `from .pi import DIALOG, EXTENSION, PROVIDER_MODELS, expires  # noqa: F401 - part of the adapter contract (core.adapter)`.
   Change nothing else there: `MIN_LEFT`, `import time` and every call of `expires(...)` in `omp.py` stay as written.
8. Run `bash scripts/test-engine.sh tests/test_kinds.py tests/test_role_runs.py` until it passes, then
   `cd engine && uv run ruff check muster tests`. If another test in those two files fails only because the
   `anthropic` entry of pi's store gained fields, fix that test's expected value; change no behaviour for it.

**Verify:** `bash scripts/test-engine.sh tests/test_kinds.py tests/test_role_runs.py`

## Task 2
**The manual says a pi role runs on a login**

**Exists because:** `docs/muster/setup.md` and `docs/muster/reference.md` still tell a person that a pi login is not
carried and send them to issue 146, which Task 1 made false.

**Model:** sonnet

**Files:** `docs/muster/setup.md`, `docs/muster/reference.md`, `engine/tests/test_kinds_live.py` (its module
docstring only).

**Interfaces:** none. Task 1 is already done when this task starts. The behaviour it describes is Task 1's
`pi.carried` in `engine/muster/pi.py`: read that function first.

**Steps:**

1. `docs/muster/setup.md`, the bullet that starts `- pi: an \`api_key\` entry of pi's` (near line 130). Replace it with
   two bullets at the same indent, in the style of the two omp bullets above it:
   - `- pi with a login for that provider (\`pi auth login <provider>\`): at each session start, outside the lock, muster runs \`pi auth print-bearer-token --provider <provider> --min-expiry 60m\` (so pi renews the access token in your own \`~/.pi/agent/auth.json\` when it has less than 60 minutes left), reads the entry again (refused when it still has less than 60 minutes left: run \`pi auth login <provider>\` again), and rebuilds it from a fixed list of fields with an empty refresh token as the session's own \`auth.json\`. The refresh token never goes into a role, so a role cannot renew the login or sign you out. pi stops using the access token 5 minutes before it runs out, and the role's requests fail from then on. An openrouter login is a key that never runs out and goes in as it is.`
   - `- pi with an API key for that provider: the \`api_key\` entry of pi's \`~/.pi/agent/auth.json\` (a \`!command\` key or an env-var name does not count).`
2. `docs/muster/reference.md`, the **Agent** bullet (near line 106): change `(omp: a login or an API key; pi: an API key)`
   to `(a login or an API key)`.
3. `docs/muster/reference.md` (near line 173): change `an omp login's access token, which expires and cannot be renewed
   from inside, or an API key` to `a pi or omp login's access token, which expires and cannot be renewed from inside,
   or an API key`.
4. `engine/tests/test_kinds_live.py`, module docstring: change `an API key in pi's \`auth.json\` (or, for an openai pi
   model only,` to `a login or an API key in pi's \`auth.json\` (a login is renewed with \`pi auth print-bearer-token\`
   and carried with an empty refresh token, as for a role; or, for an openai pi model only,`.
5. Run `bash hooks/glossary.test.sh docs/muster` and fix any word it names.

**Verify:** `bash -c '! grep -rn --include=*.py --include=*.md "issues/146\|not carried into a role yet\|pi: an API key" docs/muster engine/muster engine/tests && bash hooks/glossary.test.sh docs/muster'`

## Task 3
**One live shut-in pi turn on a real login, written into the design**

**Exists because:** everything in the design was read in pi's source and nothing was run; the design's Open question
requires one live proof that a shut-in pi answers a turn from an entry with an empty refresh token and that the
user's own login still works afterwards.

**Model:** sonnet

**Files:** `engine/tests/test_kinds_live.py`, `docs/decisions/2026-12-18-pi-role-login.md`.

**Interfaces:** takes Task 1's `pi.write` and `pi.credentials`. This machine has pi logins for `anthropic` and
`openai-codex` (the human signed in on 2026-12-18), `srt` and network access. Never print, log or commit a token.

**Steps:**

1. In `engine/tests/test_kinds_live.py`, function `walled_pi_run`:
   - Directly after the line `adapter.write(["/usr/bin/true"], settings, contract, cwd=str(wt))` add:

     ```python
             login = kind == "pi" and pi.credentials().get(provider, {}).get("type") == "oauth"
             if login:  # a pi login: the session's entry has no refresh token (docs/decisions/2026-12-18-pi-role-login.md)
                 assert json.loads((pi.agent_dir(settings) / "auth.json").read_text())[provider]["refresh"] == ""
     ```
   - Directly after the `print(f"--- {kind} exit ...")` line (after the `try`/`finally`) add:

     ```python
         if login:  # the user's own login still has its refresh token and still works
             assert pi.credentials()[provider].get("refresh")
             assert subprocess.run(["pi", "auth", "check", "--provider", provider], capture_output=True,
                                   text=True).stdout.strip() == "ready"
     ```
   - Directly before the `try:  # from the first copy of a credential on` line add `login = False`, so the name
     exists when `adapter.write` raises.
   - In `walled_pi_run`'s docstring change `(an omp login as its access token, renewed with omp token first)` to
     `(a pi or omp login as its access token, renewed first with pi auth print-bearer-token or omp token)`.
2. Record the lifetime, without printing a token:
   `jq 'map_values(select(.type == "oauth") | ((.expires / 1000 - now) / 3600 | floor))' ~/.pi/agent/auth.json`
   prints the hours left for each login.
3. Run the Verify command below. Then run the same command with
   `KINDS_LIVE_MODEL_PI=openai-codex/gpt-5.6-luna` (the test already allows `chatgpt.com` for that provider;
   `KINDS_LIVE_DOMAINS` adds hosts). If the second run fails, do not change code to make it pass: write down what
   failed.
4. Add a section `## Measured` at the end of `docs/decisions/2026-12-18-pi-role-login.md` with the date, the pi
   version (`pi --version`), each provider run and whether its turn passed, the hours left that step 2 printed, and
   one line that the user's own refresh token and `pi auth check` were still good afterwards (the test asserts it).
   Replace the one bullet under `## Open questions` with: `- Not measured: every other provider, and a session
   that runs past 5 minutes before its token runs out. A login whose tokens last under 60 minutes (github-copilot,
   about 30 minutes) is refused at every start.`
5. `cd engine && uv run ruff check tests`.

**Verify:** `KINDS_LIVE=1 KINDS_LIVE_MODEL_PI=anthropic/claude-haiku-4-5 bash scripts/test-engine.sh 'tests/test_kinds_live.py::test_a_walled_pi_or_omp_role_writes_its_worktree_and_nothing_else[pi]'`

## Not in this plan

- Renewing the token while a session runs (design, Cut and why).
- Any change to omp's behaviour: `omp.py` only takes `expires` from `pi.py`.
- A catch for a pi command that cannot start at all (`OSError`): `omp_run` has none either, and `harness` found the program a moment before.
