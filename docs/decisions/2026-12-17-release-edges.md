# Release edges (#419, #563, #139, #628)

## Problem

Declining a release leaves no path for a later ship request. Release records omit long CI waits, stopped rollbacks and archived-run outcomes. Phase 9 left recovery and rollback faults, some since superseded. Broken release codes read as unset.

## Chosen approach

Follow the existing release record, tick lock, run moves and GitHub compare patterns, and the one-run-record decision (2026-12-12). Jason chose reopening a Release request for #419 and authorized another fix attempt for #139 (2026-12-17). Add `muster release <repo>` to reopen declined changes through the ordinary held request; it moves no branch. Shipping instructions use it when no Release request is open. Expose CI-wait and rollback-stop details in `release.public`, and retain archived release outcomes in status without recreating active runs. Deploys now record `change_shas`, the exact PR commits they carry; takeover, late enrollment and rollback preserve that membership. Jason approved this fourth projection fix on 2026-12-17, with no fifth attempt without his decision. Older ambiguous records keep unproven deploy links unknown. Fix applicable #139 findings at their shared sources with failing regressions first; document each already-fixed finding in the PR. Keep rollback intent limited to the release the person approved; if a recovered newer deploy supersedes it, record the stop explicitly. #628 distinguishes unreadable from unset code through CLI and Home.

## Cut and why

No notice cards, new release service, alternate publish path or duplicated release store. Existing records, requests, locks and run moves already own these operations.

## Open questions

Jason approved this design as written on 2026-12-17. No change to production is authorized by reopening a request.

## Deviations

- T1 commit 7321613b — deviation: executing merge errors stay unconfirmed for read-back rather than immediately posting a fresh request, preserving uncertainty after a possible merge — not fixed: none
- T2 commit 824e08ae — deviation: use first-parent landed PR history for both initial and later base-branch releases, and git revert -m 1 for ordinary and merge commits; paginated association review fix included in T3 — not fixed: none
- T3 commit 723ccd44 — deviation: exact archived PR projection corrected in follow-up, without recreating active rows — not fixed: none
- review commit 0f77e7e5 — deviation: Jason approved exact PR membership in the existing deploy record after three projection rounds; legacy ambiguous links remain unknown — not fixed: none
- review commit b862a624 — deviation: recovery uses neutral merge attribution even at the reviewed head, since it made no merge call — not fixed: none
