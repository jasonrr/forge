---
name: update
description: Check or update this machine's installed Forge integrations without publishing a release. Use when the user asks to update Forge here or see what would change.
---

# Update Forge

Use only the installed Forge launcher at `$HOME/.local/bin/forge`. Before running it, verify all of the following:

- It is a symlink; `readlink` returns an absolute target ending in `/scripts/forge`.
- That target is an executable regular file, not another symlink, and contains the exact line `# forge-updater: jasonrr/forge`.

If any check fails, give instructions only. From a known Forge checkout the user can preview with `bash <Forge checkout>/scripts/forge update --check` (quote the actual path). To install the launcher, update the Forge main checkout first, then run `bash scripts/install.sh` from that checkout. Never invoke bare `forge`, even for help: Foundry's `forge update` is unrelated and changes files.

Run `"$HOME/.local/bin/forge" update --check` for a preview, or `"$HOME/.local/bin/forge" update` when the user asks to apply updates. Report what changed or could not be checked or updated, and any manual reloads the command lists. When web Home or `muster serve` still runs old code and the user asks for a restart, run `"$HOME/.local/bin/forge" restart` (`home` or `relay` for one; `relay` also renews an idle Forge Assistant); add `--agents` only when the user asks to restart relay agents, and never from inside a relay agent. Do not restart terminal runtimes: restarting Orca's service ends its terminals. This updates only this machine; it is not **Release now**.
