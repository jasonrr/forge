# Keyboard shortcuts for Home, peek and the Track page

## Problem

Switching tabs requires focusing the tab bar. Reaching a view or preference takes a trip to the rail, and its key hints disappear when it shrinks.

## Chosen approach

Use the same links, buttons and tab navigation as a click. Keep all existing keys. Press ? or choose Shortcuts in the rail for a guide showing what works in the current view. Escape closes the guide and restores focus. The approved example shows a list beside a peek.

    Home · forge                 Fix login
    > Fix login                  Overview  Chat  [Plan]  PR
    [?] Shortcuts
    ┌ Keyboard shortcuts ─────────────────────── × ┐
    │ 1 / 2 / 3   Home / Backlog / Done this week  │
    │ j / k       Next / previous row              │
    │ Space       Toggle peek                      │
    │ [ / ]       Previous / next track tab        │
    │ x           Open peek as a full page         │
    │ Esc         Close this guide                 │
    │ f           List / Floor                     │
    │ g           Group by repo / status           │
    │ t           Light / dark                     │
    │ \           Full rail / icons only           │
    └──────────────────────────────────────────────┘

Follow the December 22 Home redesign and December 23 Floor decision for shared track tabs, grouping, width limits and saved preferences. Follow the Home lessons on typing and held keys. Leave fields, native scrolling, browser shortcuts, menus and dialogs alone. No new key runs work.

## Cut and why

A command menu adds a step. Changing Chat's send key accidentally could send a draft early, so it stays in Chat options.

## Open questions

None.

## Deviations

- T1 commits fff196a9, bdd113ef — deviation: none — not fixed: none
