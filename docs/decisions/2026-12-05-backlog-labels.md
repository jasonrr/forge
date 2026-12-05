# Backlog shows every label and filters by label

## Problem

The Backlog tab of Home (`renderBacklog` in `herdr/mods/forge/main.js`) has one KIND column. It shows one word from `kind()` in `model.js`: `bug`, `feature` or `question`. Its filter buttons know only Bugs and Features. The repository now puts a category label and a triage state label on each issue (`ready-for-agent`, `ready-for-human`, `needs-info`, `needs-triage`). The human cannot see the state label and cannot filter by it. The Backlog lane on Home (`backlogRow` in `model.js`) has the same limit in its grey text.

Follows `docs/decisions/2026-11-06-forge-home.md` (the Backlog tab and its chips) and the rule in `AGENTS.md` to build Home's UI from `ui.js`.

## Chosen approach

All in `herdr/mods/forge/`. The human approved this mockup on 5 December 2026:

```
Backlog   [Search…]  [All] [Created by agents] [Yours]                            [Home]
LABELS    (bug 58) (enhancement 23) (ready-for-agent 39) (ready-for-human 38) (needs-info 2)  Clear
ISSUE  TITLE                                  LABELS                        BY     AGE
#315   glossary guard misses model_tiers…     (bug) (ready-for-agent)       agent  1d   [Start]
#223   Linear intake: start work from…        (enhancement) (ready-for-…)   you    2d   [Start]
showing 9 of 31 · filter: bug + ready-for-agent
```

1. **LABELS column.** It replaces KIND, in the same place, and is hidden on a narrow pane as KIND is today (below 640 px). It is wider than KIND, so the FROM column now shows only from 900 px. It shows every label of the issue as a small tag, in the issue's own order, cut off with no wrap when they do not fit. `bug` is red, `enhancement`/`feature` purple, `ready-for-agent` green, `ready-for-human` blue, `needs-info`/`needs-triage` yellow, all from the theme; every other label is neutral. The label buttons use the same colours (the mockup the human approved showed them; the first build left them out).
2. **Label row.** A second row under the header: one button for each label that at least one listed issue has (paused issues are not listed), with its count, most used first. A click turns a label on, a second click turns it off. A picked label is drawn selected. `Clear` shows only while a label is picked and turns all off.
3. **Filter.** With labels picked, the list keeps the issues that have every picked label (AND). It combines with the search field and with the All / Created by agents / Yours buttons. The count on each label button counts the issues that would stay if the list keeps its present filters and that label too. A picked label that no issue has any more (after a refresh) is dropped from the picked set.
4. **Bugs and Features buttons are removed.** The label buttons do that job. `this.filter` keeps `all`, `agent`, `yours`.
5. **State.** The picked labels live in the view (`this.labels`, a list), as `this.filter` does. Picking resets `this.shown` to 50. The footer adds `· filter: a + b` while labels are picked.
6. **Home lane.** `backlogRow` puts every label name, joined by ` · `, before the age in `meta` (in place of the one word from `kind()`; an agent's issue with no label keeps `agent`).
7. **Model and test.** The filter and the counts are pure functions in `model.js` (labels of an issue, issues that pass a picked set, counts per label), with cases in `model.test.js`, and a case for `backlogRow`'s meta. `kind()` stays: `branchFor` and the tag tone use it.

## Cut and why

- No label filter on the Home lane: it shows a few rows, and the Backlog tab is the place to filter.
- No "any of these labels" (OR) mode: nobody asked; add it on request.
- No saved filter: it resets when the tab closes, as the filter does today.
- No GitHub label colours: the fetch (`labels` of `gh issue list`) is slimmed to names (`slimIssue`), and one neutral tone is enough to read.

## Open questions

None.

## Deviations

- T1 commit af03e68 — deviation: none — not fixed: none
- T2 commit ee47096 — deviation: none — not fixed: none
