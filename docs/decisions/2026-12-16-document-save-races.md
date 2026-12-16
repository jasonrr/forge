# Web Home document saves preserve the file and both edits

## Problem

Issues #638, #639, #641, #652 and #653 expose saves to a changed document identity, hidden I/O errors, oversized form loss, symlink replacement and an agent write between compare and rename. Reproduced the wrong-file write, masked permission error, symlink replacement and intervening-write loss. The body limit applies to all POST routes. Follow `2026-12-15-web-home-live-and-edit.md`, its shared loader and refusal form, and the save-race lessons in `docs/learnings.md`.

## Chosen approach

Approved by Jason on 2026-12-16. Web Home only; native Home is being removed and receives no editor changes.

- Carry the edited relative filename through the form and compare it with the server's own current track file. It is an identity check, never a trusted write path. Refusals keep text, base and original identity.
- Web's adapter distinguishes stale content from other errors. Shared loader hooks keep native callers compatible; only stale content permits a merge, including on the second write.
- Restore 64 KiB for ordinary POSTs. Give `/doc` a separate transport limit with room for URL encoding both copies of a 1 MiB document. Over the document size limit, render a refusal with the edit intact. Browser submission retains the current editor on transport errors, including 413. No-script submissions above the transport cap cannot recover bytes the server never accepted; show this bound before submission.
- Resolve symlinks before queuing and writing, including parent directories for a new file. Saves through a link keep it a link.
- Replace the lossy rename with the OS atomic exchange (macOS `renamex_np(RENAME_SWAP)`, Linux `renameat2(RENAME_EXCHANGE)`), reached by a small standard-library Python helper. Each save has a private random directory beside the target, keeping the displaced inode for recovery. Atomic new-file creation refuses an existing destination. Unsupported exchange refuses without a lossy fallback. Do not swap back on races. Report a detected concurrent version and its recovery path as a completed save needing attention; keep every displaced version because an already-open agent file descriptor may write it later. No automatic cleanup or process-id ownership guesses. This prevents silent destruction, not arbitrary future edits by an agent.

Existing editor layout stays; a save's toast gains recovery information:

```
Design                                      [Cancel] [Save]
[# Web Home ...                                  ]
Saved. Previous version kept at /work/.../previous.md.
```

## Cut and why

No native editor work, new dependency, lock protocol for agents, daemon, blind rollback or automatic recovery-file cleanup. Locks cannot control an agent that does not take them. Retained files and a helper are the approved cost of preserving the displaced version.

## Open questions

None. Recovery consumes disk until the person removes it; unsupported filesystems refuse saving. Arbitrary future writes to an old open inode remain recoverable, but cannot be detected in advance.

## Deviations

- T1 commits 09d3d9fb, c01a0814 — deviation: preserves web read errors after stale too, because they must not masquerade as a missing file; native retains its legacy adapter behavior — not fixed: none
- T2 commits cccf20e4, 29f922ad — deviation: verify published bytes as well as the displaced file; uncertain syscall outcomes retain their directory too, because a reported error need not mean no publication — not fixed: none
- T1 integration commit 51faa884 — deviation: reject changed merge scratch inputs before git runs, and describe concurrent creation without claiming a prior version exists — not fixed: none
- T3 commits 116b58b0, 49f728c0 — deviation: keep the editor after a completed save needing attention too; normalize track query encoding and return recovery details when newer typing prevents navigation — not fixed: none
- review commits 55fee09f, 8f1e6e8e — deviation: a removed track gets an escaped recovery page that retains repository selection; confirmed saves with newer typing advance the common ancestor to the submitted text, and concurrent conflicting saves explicitly report their markers — not fixed: none
