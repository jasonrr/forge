# A Forge assistant for general questions and Sandboxed runs

## Problem

When the last worker on PR #985 stopped, Home said the coordinator was reviewing it. The engine had listed a review due. No conversation was listening. A person also needs somewhere to discuss issues, ask unrelated questions and run checks without opening a branch or PR.

## Chosen approach

Home adds **Assistant** after Done this week in the left rail and as the fourth item (a speech bubble) in the mobile view bar. Keep Start work (+) separate. Align the Settings, Shortcuts and Update icons and labels with the navigation columns using 18 px square icons and an 11 px gap. Hide list filters in Assistant. The run Chat tab stays inside the track under Home. One general chat can look across connected projects. Each Sandboxed track’s **Chat** opens its own conversation, including after workers finish. Keep the agent’s native session for each, resume it on a message or review, and let idle processes exit. General chat reads run records for context. It doesn’t silently combine transcripts. Full access chats stay as they are.

The assistant uses **Auto**. The existing engine sweep checks pending build reviews and wakes the matching chat, including after a restart. Reuse the active session and check the review is still due for this head and cycle before acting. Show “Waiting for review” until work starts. On failure, show why and leave the review outstanding. Publish the recommendation through the existing decision flow. Auto gives the assistant no merge or release command. Existing run and repo rules still apply, so a recommendation can enable an already authorized automatic merge. Explicit instructions to a live worker use the existing message command. Report acceptance, refusal or uncertainty and never retry an uncertain send.

Offer the assistant enabled by default in setup. Install a private, pinned Pi-Bolt build when enabled on a verified platform. Leave the person’s chosen coding agent alone. Configure the model and access in setup and Settings. Run from a clean folder with a separate agent directory and only configured credentials. Expose selected tools through a Forge extension. Enforce access when a tool runs, including after settings change. Execute requested tests in a temporary sandbox or configured browser profile. Return evidence and skipped steps in chat, without a run, commit or PR. The example switches illustrate one configuration.

Use the existing relay with Pi-Bolt’s native ACP launch for this assistant. Follow the [relay decision](2026-12-14-acp-relay.md), [terminal chat](2026-12-17-terminal-chat.md), [agent inbox](2026-12-20-agent-inbox-no-typed-input.md) and [relay lessons](../learnings/relay.md) on session ownership and restoration. Keep assistant sessions independent of worktree ownership so a chat can’t replace a worker.

**Mockups** in `2026-12-25-forge-assistant-mockup/` show [Home navigation](2026-12-25-forge-assistant-mockup/home.html), [general chat](2026-12-25-forge-assistant-mockup/general.html), [run chat and the review decision](2026-12-25-forge-assistant-mockup/run.html), [test results](2026-12-25-forge-assistant-mockup/tests.html) and [setup and access](2026-12-25-forge-assistant-mockup/setup.html). The examples are illustrative. Ship these entry points, messages, results and controls using Home’s existing responsive layout and themes.

## Cut and why

No second scheduler, transcript store, always-running agent per run, mode picker or custom Pi build. Forge already reconciles reviews and Pi saves conversations. The assistant needs no separate adapter on the tested Mac.

## Open questions

[Pi-Bolt 1.7.2](https://github.com/opensec-git/Pi-Bolt/releases/tag/pi-bolt-v1.7.2) passed a local Apple Silicon probe with a simulated provider. Five trials per path used Forge’s Relay, a single allowed extension tool and a restart. Median new session / resume / process group RSS after the first turn were 18 ms / 18 ms / 42 MiB direct, 89 ms / 88 ms / 122 MiB through pi-acp 0.0.36 and 223 ms / 224 ms / 200 MiB for stock Pi 1.11.0 through pi-acp. Stock Pi rejected native ACP. These are short local samples, separate from the [publisher’s benchmarks](https://github.com/opensec-git/Pi-Bolt/blob/pi-bolt/docs/BENCHMARKS.md). Before enabling, verify real provider login, permissions, concurrent chats, restart during review and packaging on each supported host. If unavailable, explain why in setup and leave other Forge features usable.

## Deviations

- T1 commit fac29ca6 — deviation: none. Setup also checks the exact provider and model because Pi-Bolt can silently select another model — not fixed: none
- T2 commit 3788df03 — deviation: none — not fixed: none
- T3 commit f92e90c5 — deviation: Chrome uses its own sandbox and a temporary profile with a local proxy for committed assets. The command sandbox blocked browser startup on macOS — not fixed: none
- T4 commit c04cbd34 — deviation: A Sandboxed run without a listed worktree opens Chat alone so Home can still reach it safely — not fixed: none
