# Check what a merge retry can act on

## Problem

A valid first read can hide a later change in the pull request. The deploy test samples four and six minutes around a five minute deadline.

## Chosen approach

For the second audit group, test a changed base after marking ready and a changed commit while waiting for GitHub. Check that the request fails with the right reason and no merge call. Check the last second of the wait for a missing deploy run and the first instant the check may start. Follow both December 16 merge decisions and the release lesson on checking again when acting. Record the fault results alongside the original audit.

## Cut and why

Use the existing fake GitHub and clock. No live deployment or production change is needed.

## Open questions

None.

## Deviations

- T1 commit b9e64bef — deviation: none — not fixed: none
