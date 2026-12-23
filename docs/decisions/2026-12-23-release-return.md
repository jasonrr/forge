# Return to Home after a release

## Problem

A successful Release now leaves the person on the result page until they tap Back to Home (#900).

## Chosen approach

Show the existing result, then return two seconds after the page loads to the exact address of Back to Home, including any track and tab. Keep the button available immediately.

    Release now
    Answered: Release now · Released.
    Returning to Home in 2 seconds.
    [ Back to Home ]

Use a timed HTML refresh. [MDN documents the browser behavior](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Refresh). The release page already has a trusted return address and a script-free layout. Preserve the form policy from 2026-12-18-web-home-client-app and home/AGENTS.md. Only successful Release now results navigate. Confirmations, refusals, failed commands and Roll back stay visible.

## Cut and why

The existing result is the signal. No polling for deploy completion, script, countdown or change to release authorization is needed.

## Open questions

None.

## Deviations

- T1 commit d6ea718d — deviation: none — not fixed: none
