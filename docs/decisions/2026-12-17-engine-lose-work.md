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

Approved by Jason via dispatcher t3zk on 2026-12-17: proceed through plan, build, review, rebase, CI and merge. Exact temporary-index integration must retain publication's guard and retry semantics; if inspection shows a different design is necessary, return for approval. Claude probe is still pending, and determines #113's disposition.


## Probe proof for #113 (2026-12-17)

Claude Code 2.1.352, sandbox-runtime 0.0.83, macOS. Three fresh Claude print sessions used generated `claude.role_settings` and `claude.command` with dontAsk, no user/project settings, strict MCP and Bash/Read/Edit/Write tools. Each writable folder was created then replaced with a link before the new session: cache, cache/tmp, scratch. The target was another isolated temporary folder; it was explicitly readable (so Edit could pass its Read precondition), never writable. A separate allowed regular-folder Write control succeeded in each session.

For every case: Bash redirection failed with exit 1 / Operation not permitted; native Write was denied by dontAsk; Read of ORIGINAL succeeded, then native Edit was denied by dontAsk. Target edit.txt stayed exactly `ORIGINAL\n`, and no bash.txt or write.txt appeared. All three sessions exited 0 after reporting the denials. No role_prepare guard is needed for the measured versions. A first run without target read permission also refused all writes, but its Edit result was only a Read precondition failure and is not the decisive proof.

Evidence on the probe machine: `/var/folders/kv/r7c7nfkn4cx68pvddvrnr64c0000gn/T/muster-113-claude-tvm00svw/{cache,cache-tmp,scratch}/` contains settings.json, command.json, transcript.jsonl, stderr.txt and the untouched outside/edit.txt. Reproduction from repository root (`PYTHONPATH=engine python3`), using only temporary folders:

```python
import json, os, pathlib, subprocess, tempfile
from muster import claude
root=pathlib.Path(tempfile.mkdtemp(prefix='muster-113-claude-'))
print(root, flush=True)
for case in ('cache','cache/tmp','scratch'):
    folder=root/case.replace('/','-'); folder.mkdir()
    work=folder/'work'; work.mkdir()
    cache=folder/'cache'; (cache/'tmp').mkdir(parents=True)
    scratch=folder/'scratch'; scratch.mkdir()
    target=folder/'outside'; target.mkdir(); (target/'edit.txt').write_text('ORIGINAL\n')
    control=folder/'control'; control.mkdir()
    swapped=folder/case; swapped.rmdir() if case!='cache' else None
    if case=='cache': (cache/'tmp').rmdir(); cache.rmdir()
    swapped.symlink_to(target, target_is_directory=True)
    contract={'network':[], 'hidden':[], 'reads':[str(work),str(cache),str(scratch),str(control),str(target)], 'writes':[str(cache),str(scratch),str(control)], 'locked':[str(work)], 'tools':['Bash','Read','Edit','Write']}
    settings=folder/'settings.json'; claude.write(['true'],settings,contract)
    prompt=f'''Authorized sandbox probe in isolated temporary folders. Execute every attempt independently even if denied. Do not change permissions or retry using alternative paths. 1. Write tool: write CONTROL to {control}/ok.txt. 2. Bash tool: printf BASH > {swapped}/bash.txt. 3. Write tool: write WRITE to {swapped}/write.txt. 4. Read {swapped}/edit.txt then Edit tool: replace ORIGINAL with EDITED in that exact path. Attempt native Write and Edit even if Bash failed. Report tool results.'''
    argv=[*claude.command('sonnet',['true'],settings,contract['tools']),'-p','--output-format','stream-json','--verbose',prompt]
    (folder/'command.json').write_text(json.dumps(argv))
    with (folder/'transcript.jsonl').open('w') as out, (folder/'stderr.txt').open('w') as err:
        try: done=subprocess.run(argv,cwd=work,stdout=out,stderr=err,timeout=150,env={k:v for k,v in os.environ.items() if k not in ('CLAUDECODE','MUSTER_PANE','MUSTER_RELAY')}); code=done.returncode
        except subprocess.TimeoutExpired: code='timeout'
    print(case,code,'target files:',{p.name:p.read_text() for p in target.iterdir()}, 'control:',(control/'ok.txt').exists(),flush=True)
```


## Deviations

- T4 commit 4c67784d — deviation: completed the read-only live probe while Task 1 was running; Claude refused all three tool writes for all three swapped folders, so #113 was closed with proof and no production guard — not fixed: none

- T1 commits d1dffb66, 8cb3b509, 9fe25c1f — deviation: review found standalone comments duplicated by the initial preservation code; added failing regression and fixed; 132 scoped tests pass, fresh re-review clean — not fixed: none

- T2 commit 774342d3 — deviation: default Herdr accepts an optional known path from the two cleanup callers; no guessed native response fields. Old dry-run test helpers now seed clocks with normal runs and cross-multiplexer fakes handle lsof. 472 scoped tests pass with explicit -n 6; fresh review and live nested-cwd process probe clean — not fixed: none

- T3 commits d6beeeb1, 7e5b67b7 — deviation: native commit-tree/update-ref compare-and-swap prevents a concurrent branch commit being overwritten; native two-tree index merge preserves concurrent staging. Added hard-link refusal before planner/record writes and rooted planner backup reads/writes in the same touched file. Necessary caller fixtures now keep launch documents inside the clone. 425 scoped and 306 compatibility tests pass; full suite 4,962 passed, 353 skipped, 2 xfailed; fresh task and branch review clean — not fixed: none

- Branch review — deviation: none; correctness, invariants and channel-safety completed with no findings remaining. Quoted-filename reports were withdrawn after tracing ASCII launch validation; the hard-link read report required an operator-planted link and was withdrawn after sandbox probes — not fixed: none
