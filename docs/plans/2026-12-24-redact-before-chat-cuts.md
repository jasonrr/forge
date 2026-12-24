# Hide secrets before shortening agent text for chat

**Design:** `docs/decisions/2026-12-24-redact-before-chat-cuts.md`
**Branch:** `feat/p2-part-of-a-password-can-show-in-a-chat`
**Verify all:** `bash scripts/test-engine.sh`

## Task 1
**Redact complete agent text before chat limits (#941)**

**Exists because:** Cutting off the @ in a URL leaves part of the password visible after core.display.
**Model:** sonnet
**Files:** engine/muster/adhoc.py, engine/muster/pipeline.py, engine/tests/test_pipeline_text.py, engine/tests/test_orchestrator_files.py, engine/tests/test_pipeline_bug.py, engine/tests/test_pipeline_loop.py. Keep public signatures and return shapes.

1. Test first with write_findings and note. Move postgres://bob:ZZZZZ@db.example/x over each limit (zero through six password positions inside), assert no Z before and after core.display and useful surrounding text survives. Cover finding 500, labelled and plain line 500, plain total 1500 (two 500-character lines and newlines first), first reason 300, note 4096 bytes and reason 4096 characters (leading whitespace keeps the URL on screen). Test oversized reason still blocks. Exercise said directly and the other chat cuts below. Watch failures.
2. Follow sandbox.py's failed output and chat.py's detail, docs/decisions/2026-12-04-own-secret-redaction.md and 2026-12-11-blocked-coder-gets-a-request.md, and docs/learnings/runs.md on capping redacted text. In adhoc.said collapse redact.secrets(str(text)).split() before the existing slice. In read_findings use redact.secrets before collapse and [:500], preserving NUL and surrogate cleanup.
3. Extract pipeline.blocked_text(contract) returning the complete redacted decoded note, None for missing, or the existing size message. Reuse blocked_note's _read_file and NOTE_MAX, decode with replacement. Call from blocked_note before encoding and cutting at 4096 bytes and decoding with replacement, and via a lazy pipeline import in blocked_reason before [:4096] and first-line selection. Keep labels, empty fallback, symlink/FIFO rejection and all caps.
4. Audit all said callers and other agent text cuts. In pipeline hide secrets before _words on answer prose, before ROOT_SHOWN on the debugger cause (use uncapped _data for that input), before still_open's feedback slice and before checklist and task commit title cuts. Preserve choice matching, repro.sh, raw commands and machine identifiers. Keep generic _data's GitHub handling for non-display inputs. Test these paths with synthetic URLs in the named tests, using existing helpers where possible.

5. Scope is agent prose going to people in adhoc and pipeline. Redact the full error before last_line selects its tail. Leave the precomputed short check text alone. In read_answer preserve matching for valid choices and redact an invalid choice before the error cap (retain the full input to do so). Only the first debugger output gets uncapped cleaning and full redaction, the second keeps its existing cap and cleaning. Use test_pipeline_bug's report fixture and test_pipeline_loop's passing check for these integration tests. For blocked_text return None only on code missing, otherwise return why on error.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_text.py tests/test_orchestrator_files.py tests/test_role_runs.py tests/test_orchestrator_answer.py tests/test_pipeline_bug.py tests/test_pipeline_loop.py`
