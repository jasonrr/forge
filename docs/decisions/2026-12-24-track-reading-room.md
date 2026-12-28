# Give tab content more room in Peek and Track

> Superseded in part (2026-12-28): Track opens on Chat when available and uses compact Overview and bottom sheets instead of attached tabs. [Decision](2026-12-28-compact-track.md).

## Problem

In #964 a long branch takes two rows, the question appears twice and a separately scrolling card clips the choices and fights Chat for the wheel.

## Chosen approach

Use the shared Track of the December 22 Home redesign and keep the December 23 Home Chat composer anchored. Keep repository, navigation and status, omit a title identical to the branch and replace the repeated question with a Needs you shortcut. Drop the generic question heading and redundant waiting line. On scrolling away from the document top or latest chat, shrink to tabs, navigation and a yellow shortcut. Restore at the starting edge. Keep the layout steady while answering.

    forge / feat/export       ↻ ↗ ×
    ● Needs you
    Overview  Chat  Plan  Design  PR  Issues
    Agent   The preview is ready.
    Include archived invoices?
    [ Include invoices from all accounts ]
    [ Only the current account           ]
    [ Other…                             ]
    [ Message the agent…               ↑ ]

    Scrolled
    Overview  Chat  Plan  Design  PR  ● ×

Put the question in the same scroll as the content, expanded after Chat history and first on Overview, folded first on Plan, Design, PR and Issues. Wrap full-width options. Needs you opens and reveals it. Follow new questions to their beginning only for readers at the end. Preserve drafts, editing and focus. Follow the Home lessons on long content at Peek width and testing real scroll movement.

## Cut and why

No focus setting or floating question. The shared layout solves both frames without an extra control.

## Open questions

None.

## Deviations

- T1 commit da5db4ab — deviation: Short windows use compact navigation immediately to keep at least 120 px of chat visible above the keyboard. The local layout walk also reports a Floor fit failure on the unchanged base. — not fixed: none in Track.
- review commit 0dce926a — deviation: Keep the existing warning row above wide Chat so the log cannot obscure errors. — not fixed: none
- review commit 136f3ac4 — deviation: The browser walk now proves its question exceeds the log height and checks the first line after the header expands. — not fixed: none
