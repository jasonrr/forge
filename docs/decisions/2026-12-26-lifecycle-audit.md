# Audit recovery and cleanup tests

## Problem

A cleanup retry could remove the last usable checkout. A crash walk with a fixed range could miss a new effect.

## Chosen approach

Review assertions against the behavior they promise. Start with cleanup and recovery, then decisions and releases, relay and multiplexers, Home, hooks and installation and skills, then suite cleanup. Make one focused test change set per group. Record verdicts and disposable fault experiments beside the original audit and report product defects separately.

For the first group, retry removal after damage to a backup or a change to the index. Restore the checkout and compare its contents and staging. Check interruption coverage against saved effects and review the recovery assertions. Follow the December 10 stored state and December 21 cache cleanup decisions and the run and test lessons on real entry points and separate walk fixtures.

## Cut and why

Keep shipped behavior unchanged. Use the existing Git fixtures and crash walks. No live service experiments are needed.

## Open questions

None.

## Deviations

- T1 commit 75b5f4c9 — deviation: none — not fixed: none
- T2 commit 14618cf1 — deviation: none — not fixed: none
