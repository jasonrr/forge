# Claude's sandbox settings come from the shared profile

**Goal:** `claude.role_settings` builds its sandbox block from `sandbox.profile`, so one fix to the profile reaches Claude, pi and omp roles.
**Design:** `docs/decisions/2026-12-03-claude-shared-sandbox-profile.md`
**Branch:** `feat/muster-build-claude-s-sandbox-settings-f`
**Verifies the whole feature:** `bash scripts/test-engine.sh`

Follows `pi.profile` in `engine/muster/pi.py` (starts from `sandbox.profile(contract)`, adds its own keys), `docs/decisions/2026-11-28-role-contracts.md`, and "muster: srt and uv" in `docs/learnings.md`.

## Task 1
**Build Claude's sandbox block from sandbox.profile**

- **Exists because:** the two copies drifted: the #199 fix is in `sandbox.profile` only, so a Claude role's `uv` can hang on the proxy lookup (#203).
- **Model:** haiku
- **Files:** `engine/muster/claude.py`, `engine/muster/sandbox.py` (docstrings only), `engine/tests/test_claude.py`, `engine/tests/test_role_runs.py`, `docs/learnings.md`.
- **Interfaces:** takes `sandbox.profile(contract) -> dict` with the keys `network` and `filesystem` (unchanged). `claude.role_settings(hook_cmd, contract) -> dict` keeps its signature.

Steps:

1. In `engine/tests/test_claude.py`, `test_role_settings_keep_the_hooks_and_add_the_wall`, replace the line `"network": {"allowedDomains": [], "allowLocalBinding": False},` with:

   ```python
        "network": {"allowedDomains": [], "deniedDomains": [], "allowLocalBinding": False,
                    "allowMachLookup": ["com.apple.SystemConfiguration.configd"]},
   ```

   In `engine/tests/test_role_runs.py`, replace `assert settings["sandbox"]["network"] == {"allowedDomains": [], "allowLocalBinding": False}` with these two lines, at the same indent:

   ```python
    assert settings["sandbox"]["network"]["allowedDomains"] == []
    assert settings["sandbox"]["network"]["allowLocalBinding"] is False
   ```

   Run the Verify command: `test_role_settings_keep_the_hooks_and_add_the_wall` fails.

2. In `engine/muster/claude.py`, after `from pathlib import Path`, add a blank line and `from . import sandbox`. In `role_settings`, replace the whole `settings["sandbox"] = {...}` statement with:

   ```python
    # The file and network rules are the shared profile's, so a fix there reaches Claude's roles too.
    settings["sandbox"] = {
        "enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False, "autoAllowBashIfSandboxed": True,
        **sandbox.profile(contract),
    }
   ```

3. In `engine/muster/sandbox.py`, in the module docstring, replace `which take the same contract.` with `which are built from the same profile.`. Replace `profile`'s docstring with exactly:

   ```python
    """srt's settings, and the rules in Claude Code's sandbox block (the same keys): hidden paths unreadable, the
    contract's reads re-opened, writes only where it says (never where it locks), its domains only. Cut test for
    configd: without it role_prepare's `uv sync` hangs until the launch gives up; the service only reports network
    configuration, it writes nothing."""
   ```

4. In `docs/learnings.md`, in the entry that contains `` `sandbox.profile` allows that one service. ``, replace that sentence with `` `sandbox.profile` allows that one service, for srt and (since #244) for Claude Code's own sandbox, which takes the same keys. ``

5. Run the Verify command: it passes.

**Verify:** `bash scripts/test-engine.sh -q tests/test_claude.py tests/test_role_runs.py tests/test_role_sandbox.py tests/test_kinds.py`
