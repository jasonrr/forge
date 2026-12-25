# Return to the view that opened a release

## Problem

A release link names the repository being released. The scriptless confirmation page uses that repository to build its return address, dropping the current repository filter and other view choices. The same address is used by the automatic return after Release now.

## Chosen approach

Release now and Roll back links carry the current Home or Track address. The release page uses it for Cancel and Back to Home and carries it through confirmation and retry. Successful Release now returns there after the existing two seconds. The server accepts only local Home list and Track routes, falls back to the existing destination for older or invalid links, and keeps return navigation independent of the release answer.

## Cut and why

The view is already in the address for reloads and shared links. Carry that address through the existing forms and keep the release page scriptless. No server-side view state is needed.

## Open questions

None.

## Deviations

- T1 commit 6e532969 — deviation: none — not fixed: none
