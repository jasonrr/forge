# Hide secrets before shortening agent text

In #941 a finding or blocked note reached the channel with a password prefix visible. Moving a five-character password across each cut reproduced five leaks at each limit. The cut removed the trailing `@` that identifies a password in a URL. The earlier GitHub token check missed it.

Use muster's existing `redact.secrets` on complete bounded text before shortening it, as for failed checks. Keep the channel's display pass for hidden characters. Read both forms of a blocked note through the same bounded regular-file reader so neither sees a partial secret. An oversized note still blocks and reports the size limit.

## Deviations

- T1 commit 5f6c6bb0 — deviation: none — not fixed: none
