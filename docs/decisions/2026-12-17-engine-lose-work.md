# Preserve work in engine launch, publication, configuration and cleanup

## Problem

Batch: #262, #257, #93, #92, #90, #113. All six issue bodies and comments were read on 2026-12-17. `adhoc.read_design` and launch's plan read use unrestricted `read_text`. `pipeline.commit_plan` overwrites live documents and keeps edits only in memory until its finally block; process death loses them. `record` decodes live documents without converting invalid UTF-8 into a human decision. `configure` replaces arrays wholesale, carries a model across agent changes, and removes unknown per-agent model names when known names change. Cleanup writes dry-run clocks, lists vanished worktrees through the configured multiplexer, and herdr-core checks only known terminal trees.

## Chosen approach

Use native Git publication without rewriting the session's live documents for the initial plan commit: stage the launch copies through a temporary Git index, then use the existing guarded publication path. Preserve existing Git error handling, branch checks and draft-PR behavior. The temporary index is disposable staging, not a second durable record. Audit stage/publish callers before choosing the exact integration. This replaces the destructive overwrite/restore sequence; no recovery journal or saved second copy of session edits. A test must interrupt publication and prove the live bytes survive, including invalid UTF-8 and linked entries.

For launch documents, reuse the existing bounded, regular-file, no-symlink reading rules in pipeline; constrain plan/design paths to the clone and report refused inputs as LaunchError before creating a run. Keep bug reports' existing shell-relative semantics explicit rather than silently changing their contract. Route unreadable pipeline documents to the existing human-blocking path. Cover parent links, FIFOs and invalid encoding without blocking tests.

Keep configuration's existing tomlkit dependency and question flow (2026-12-02-muster-configure.md). Preserve comments and unknown model-name entries while changing only named answers; default the model to blank when agent_kind changes; validate untouched values before question defaults can crash. The renamed model_names field still has the reported unknown-name loss path. Show a controlled refusal for malformed untouched settings.

Make cleanup dry runs read-only for clocks. Resolve vanished worktrees using the run's multiplexer. Extend herdr-core quiet evidence with Orca's existing cwd-process scan behavior, including when there are no hc terminals, and fail closed on unavailable evidence. Audit the equivalent terminal cleanup paths for the same work-loss fault.

For #113, first complete the Claude next-session probe with cache replaced by a link and attempts via Bash and Edit/Write, plus cache/tmp and scratch coverage. A direct srt probe on 2026-12-17 refused the write (exit 1, Operation not permitted, target untouched; scratch evidence /var/folders/kv/r7c7nfkn4cx68pvddvrnr64c0000gn/T/muster-113-dci5fl_n). This alone does not settle Claude. If Claude refuses too, close with that proof; if it follows, refuse linked writable paths at the shared role_prepare boundary and test each agent kind. Do not alter the wall speculatively.

Each retained fix gets a regression test observed failing first. Check related decisions and all callers before edits; fix same-kind faults in touched files. Run engine suite and lint, review the branch, rebase on origin/main, then merge one PR with a Closes line per fixed issue.

## Cut and why

No new dependencies, durable state, sandbox attestation, or cleanup policy. Existing file checks and native Git staging cover the concrete faults. Follow docs/learnings.md's rule against reading agent-written text through symlinks. No issue is closed merely on source inspection.

## Open questions

Jason must approve this design before implementation. Exact temporary-index integration must retain publication's guard and retry semantics; if inspection shows a different design is necessary, return for approval. Claude probe is still pending, and determines #113's disposition.
