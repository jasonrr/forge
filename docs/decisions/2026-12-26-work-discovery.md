# Report existing work from an agent and install Forge without a checkout

## Problem

A developer can have edits in the primary checkout, old branches whose changes were squash merged, and an open pull request without any local branch. Home tracks use linked worktrees. Seeing the rest should not require changing how agents start.

## Chosen approach

Run report explicitly in the current conversation. Use the Python standard library and Git for the local inventory. Use the existing gh login for small pages of pull requests and selected discussions. Follow the helper worktree lesson in docs/learnings/home.md, the reused-branch decision of December 11 and the limited queries in home/model.js. Keep different forks, newer edits, a reported deployment and verified integration distinct. An unavailable source stays unknown.

The native plugins carry the skill. Full Mac setup makes terminal integrations optional and offers the existing relay for Full access. Preserve saved destinations and unrelated Herdr entries. Follow the December 14 installer and ACP relay decisions. Package production at its commit ID in a stable app folder separate from the updater's own files. Use the same launcher, prompts, editable engine and Home paths across updates. Stage the archive before replacing anything and preserve previous files in case they include local edits. The December 16 checkout updater still handles developer installs.

## Cut and why

No report store, schedule, permanent project registration or terminal migration. The evidence comes from each requested project at invocation. No change to release gates or plugin channels.

## Open questions

How many of the suggested decisions help a maintainer on an unfamiliar project? Measure this with people before adding periodic reports.

## Deviations

- review commit b33450da — deviation: require the person to confirm a GitHub Enterprise hostname before sending branch names to a host named by the project. — not fixed: none
- review commit b33450da — deviation: reuse Home's atomic exchange for package updates so an interrupted update leaves the launcher available. — not fixed: none
- review commit ced2bc8b — deviation: extend the installed plugin checks to include the reader alongside the new skill. — not fixed: none
