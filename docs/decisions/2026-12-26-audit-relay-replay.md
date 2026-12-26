# Distinguish relay history and verify terminal ownership

## Problem

Home closes a stream when a live event changes its track. A second historical change without a replay marker can trigger the same behavior. A reporter can also move away from its agent between process observations.

## Chosen approach

Use the existing socket pair to receive past and live track changes. Bound the read and check watcher exit. Vary the second process observation separately for the reporter and foreground process. Follow the December 17 relay ownership and December 18 multiplexer decisions and the test lessons on bounded waits.

## Cut and why

Keep these tests local. No real agent, terminal or changed delivery behavior is needed.

## Open questions

None.

## Deviations

- T1 commit 34e63b3f — deviation: none — not fixed: none
