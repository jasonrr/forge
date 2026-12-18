# A pi role runs on a pi login

Issue: https://github.com/jasonrr/forge/issues/146. Follows `docs/decisions/2026-11-29-agent-kinds.md` (point 5 and the
2026-11-30 note: an omp role may run on a login) and does for pi what `muster/omp.py` `carry` does for omp. Paths are
relative to `engine/`.

## Problem

A pi role whose model's provider has only a login (a `type: oauth` entry in `~/.pi/agent/auth.json`) is refused before
any card (`muster/pi.py` `need_credential`). A person whose pi holds only logins cannot start a run with pi.

The issue said pi has no command that renews a login from outside the lock. That is no longer true. pi 1.7.0 and
1.10.0 both ship `pi auth print-bearer-token --provider <p> --min-expiry <duration>`: it renews the login in the
user's own store, under pi's own store lock, when less than the duration is left, saves it, and prints the access token.

Read in pi 1.10.0's source (not yet run live, see Open questions):

- `dist/core/auth-storage.js` accepts an `oauth` entry when `access` and `refresh` are strings and `expires` is a
  number. An empty `refresh` passes.
- `pi-ai/dist/auth/resolve.js` uses `access` as it is while more than 5 minutes are left. Under 5 minutes it calls the
  provider's refresh, and a failed refresh fails the request. Nothing falls back to another credential.
- Each provider's `toAuth` reads only `access`, and github-copilot also `enterpriseUrl`. `dpopKey` (google-ai-ultra)
  and `clientId` (openai-chatgpt) are read only by the refresh.

## Chosen approach

One approach is sane: the omp one, with pi's own command. No menu.

At a role start, outside the lock, in `pi.write`, when the provider's entry is a login:

1. Run `pi auth print-bearer-token --provider <head> --min-expiry 60m` on the user's own store and discard what it
   prints. pi's own `MIN_LEFT` is 60 minutes, not omp's 10: inside a session pi stops using a token 5 minutes before
   it runs out, so 10 minutes would promise a role only 5. (Changed after approval, by the plan's review.)
2. Read `auth.json` again. Refuse when the entry is gone, is no longer a login, or has under `MIN_LEFT` left: "run
   `pi auth login <head>` again, then start again".
3. Build the session's entry from a fixed list of fields, never a copy: `type`, `access`, `expires`, and `accountId`
   and `enterpriseUrl` when present; `refresh` is the empty string. Refuse when the user's refresh token text appears
   anywhere in the built entry.
4. Write it as the session's own `auth.json` with the existing `secret` call. An API key entry goes in as today.

`need_credential` no longer refuses a pi login, so `check_role` passes it; `PI_LOGIN_ISSUE` and its message go. A
failed `pi auth print-bearer-token` (signed out, no network) is a `LaunchError` that names only its status (`exit 1`,
`no answer in 30 s`) and `pi auth login <head>`, never what pi printed, as `omp_run` does for omp.

Cut test for the whole: without it a person whose pi holds only logins cannot start a run with pi. What goes inside the
lock is an access token that runs out and no refresh token, so the role can never renew it or sign the person out.

Also change: `docs/muster/setup.md` (the pi credential line), `docs/muster/reference.md` (the Agent line and the line
about what a pi or omp role can read), the docstrings in `muster/pi.py`, and the two tests that expect the refusal
(`tests/test_kinds.py`, `tests/test_role_runs.py`). New tests use a stand-in `pi` command; no test needs a real login.

The plan must hold one live proof on a machine with a pi login, and write its result into this file: one shut-in pi
role turn is answered from a session `auth.json` with an empty `refresh`; afterwards the user's own `auth.json` still
holds its refresh token and `pi auth check --provider <head>` prints `ready`. Record the token's lifetime for that
provider.

## Cut and why

- **Renewing the token while a session runs.** A request in the token's last 5 minutes fails. Nothing breaks today
  that omp does not already accept (omp measured anthropic at 8 hours).
- **Our own call to a provider's refresh endpoint.** pi's command does it, under pi's lock.
- **Taking the token from the command's output.** It prints no expiry, and the check needs one; the store has both.
- **A refusal for providers whose login holds other fields.** The other fields are read only by the refresh, which a
  role never does.

## Open questions

- Not measured: every other provider, and a session that runs past 5 minutes before its token runs out. A login whose tokens last under 60 minutes (github-copilot, about 30 minutes) is refused at every start.

## Measured

2026-12-18, pi 1.10.0, `tests/test_kinds_live.py::test_a_walled_pi_or_omp_role_writes_its_worktree_and_nothing_else[pi]` on the human's own logins:

- `anthropic/claude-haiku-4-5`: passed. The shut-in pi answered a turn from an entry with `refresh` set to `""`. Hours left on that login: 7.
- `openai-codex/gpt-5.6-luna`: passed. Hours left on that login: 239.
- After each run the user's own entry still had its refresh token and `pi auth check` printed `ready` (the test asserts both).

## Deviations

- T1 commit adb915af — deviation: the coder ran the tests once, after the code, not first to see them fail; a reviewer's p3 on the openrouter sentence of `carried`'s docstring is fixed in the next commit — not fixed: none
- T2 commit cdbeda53 — deviation: none — not fixed: none
- T3 commits 61f89b13, cadaed30 — deviation: two commits, because the first put the after-run check in another test's function (ruff caught it) and the second moved it; T2 and T3 had no reviewer of their own, the whole-branch review reads them — not fixed: none
- review commit bde856c0 — deviation: `check_role` now runs the renewal and the checks of `carried` for a login, so a login pi cannot renew is refused before any card (the plan left `check_role` alone); a login with no access token is refused; the missing-credential message names no command; the openrouter sentence left the manual — not fixed: https://github.com/jasonrr/forge/issues/777 https://github.com/jasonrr/forge/issues/778
