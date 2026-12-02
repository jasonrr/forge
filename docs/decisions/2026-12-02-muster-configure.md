# muster configure

Date: 2026-12-02. Status: approved (Jason, 2026-12-02: "Approved design on muster configure").

## Problem

Standalone muster reads `~/.muster/config.toml` (`config.load_file`, about 40 keys) and nothing helps a person write it. On 2026-12-02 a hand-off stopped with "model_tiers has no haiku entry" and the fix was hand-written TOML. Under Hermes the same settings already have a screen: Hermes's Desktop and TUI Plugins hub draws fields from `engine/plugin.yaml`'s `config_schema` (`hermes_cli/plugins_settings.py`).

## Design

1. **`muster configure`, standalone only.** It is added in `cli.standalone`, not in the shared `cli.setup`, so `hermes muster` never shows it; Hermes users use the Plugins hub. It runs before `config.load_file`, so it works with no `config.toml` yet.
2. **Two packages:** `questionary` (arrow-key menus, text and yes/no questions) and `tomlkit` (writes TOML and keeps the file's comments and line order). Added to `engine/pyproject.toml` `dependencies`. Imported only inside the command, so nothing else in muster loads them. Jason, 2026-12-02: packages are fine; a hard tie to one vendor's platform is not.
3. **The questions, in this order.** Each shows the current value; Enter keeps it.
   - `approver_login` and `approver_id`: offered from `gh api user` when gh is logged in, else typed.
   - `repos`: the list, one `owner/name` (or `owner/name=/path`) per line, edited as text.
   - `host`: a menu of herdr, orca, herdr-core.
   - `agent_kind`: a menu of claude, codex, pi, omp. `agent_model`: text, blank for the agent's default.
   - `model_tiers`: for each of codex, pi and omp, a yes/no "Set models for <agent>?" and then haiku, sonnet, opus as text. Written in the per-agent form (`codex:sonnet=gpt-6.1-terra`). pi and omp answers need `provider/model`. Entries with no agent are kept as they are.
   Every other key stays as it is in the file; a person edits those by hand.
4. **Check before writing.** The new values go through `config.require()` on a copy of the settings. When it refuses, the command prints why and asks "Save anyway?" (default no). It writes the file only after a final yes, and keeps a copy of the old file as `config.toml.bak-<date>-<time>`, one per run, so none is overwritten.
5. **No terminal, no questions.** When stdin is not a terminal, it prints that `muster configure` needs one and exits 2.

## Cut and why

- **Our own menus on curses** (as Hermes does): `questionary` already does it.
- **A `hermes muster configure`:** Hermes's Plugins hub is the native screen for that backend (`engine/AGENTS.md`: use Hermes's surfaces).
- **Questions for every key:** the five above are what a first run and a new agent need. Add more when someone asks for one.
- **`/forge:setup` writing muster's settings:** the command covers it, from any terminal.

## Deviations

- T1 commit a92c72c — deviation: none — parked: none
- T2 commit fa7d1e7 — deviation: none (a follow-up commit trims an extra blank line, review p3) — parked: none
- T3 commit a32d20a — deviation: none — parked: none
- review commit e83dbc3 — deviation: problem() also sets config.standalone and refuses unknown keys; the gh approver confirm defaults to no when an approver is set; approver_login is stripped; kept models are not rewritten; a missing package or an unreadable file exits 2 with one line (setup.md names the reinstall command) — parked: https://github.com/jasonrr/forge/issues/213, https://github.com/jasonrr/forge/issues/214, https://github.com/jasonrr/forge/issues/215, https://github.com/jasonrr/forge/issues/216
- review commit 27e0d6e — deviation: check=False on the gh call, for ruff — parked: none
