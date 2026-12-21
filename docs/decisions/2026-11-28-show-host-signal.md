# forge show: tell omp from plain pi by `pi.arktype`, not `pi.typebox`

> Moved (2026-12-21): the show tool is now jasonrr/show.

Issue #60 (from PR #58).

## Problem

`pi/extensions/show.ts` registers its `tool_call` confirm (ask before a view runs commands; refuse with no UI) only when `pi.typebox` is absent, because omp asks through the tool's own `approval` and plain pi ignores `approval`. `pi.typebox` is the field plain pi is most likely to grow: its tool schemas are TypeBox (`ToolDefinition<TParams extends TSchema>`). If it does, the gate stops registering and a view's `command` runs unasked, silently. The gate matters in plain pi: pi users gate bash through `tool_call` (pi's own `examples/extensions/permission-gate.ts`), and show would bypass that.

## Chosen approach

- Host test: omp is the host that injects `pi.arktype` (omptype's `type(...)` builder, omp's own schema library; documented in omp's extensions doc next to `pi.zod`, `pi.typebox`, `pi.pi`). Register the `tool_call` gate when `pi.arktype` is absent.
- Failure direction: a wrong guess now asks twice (omp drops `arktype` → omp shows its approval and the confirm), never zero times. Silent bypass needs plain pi to add an omptype builder, which it has no reason to do.
- `pi.typebox` stays only where it is used: wrapping `SPEC.inputSchema` in `typebox.Type.Unsafe` for omp's parameters.
- Update the code comment to name the new assumption and its failure direction.
- Test in `pi/extensions/show.test.mjs`: a host with `pi.typebox` but no `pi.arktype` (the #60 scenario) registers the `tool_call` gate; the omp fixture gains `arktype` and still registers none.

## Cut and why

- Dropping `approval` for the `tool_call` confirm in both hosts: removes detection, but loses omp's native approval (Tern Approve, RPC/ACP elicitation, `tools.approval.show`, approval events). Prefer the host's native feature.
- Release-time check in `scripts/publish.sh`: only fires at a forge release, not when a person upgrades pi.
- Requiring `typebox && arktype`: no gain over `arktype` alone, and omp calls its typebox a legacy shim, so a future omp dropping it would double-prompt for nothing.

## Open questions

None.

## Deviations

- T1 commit 9eb8fa8 — deviation: none — parked: none
- review commit f0124f9 — deviation: `docs/decisions/2026-11-28-omp-show.md:16` also corrected (it said plain pi gets a TypeBox `Type.Unsafe` schema; it gets the plain JSON Schema) — parked: none
