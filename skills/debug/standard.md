# Finding a root cause

No fix before root cause. Symptom patches come back.

1. Read the whole error: stack trace, line numbers, warnings. Reproduce it reliably before anything else. If you cannot, gather more data, do not guess. Check what changed recently (`git diff`, new dependencies, config).
2. In a path with several components, instrument each boundary (log what enters and what leaves) and run once to see where it breaks before theorizing about why.
3. Trace a bad value backward to where it originates. The cause, and any fix, belongs at the source, not where it surfaced.
4. Find the nearest working example of the same pattern and diff against it line by line. No difference is too small to matter.
5. An arbitrary sleep or timeout is a symptom patch. Wait on the actual condition.

One hypothesis at a time. State it: "X is the root cause because Y." Make the smallest change that tests it, one
variable at a time. Wrong: undo the probe and form a new hypothesis. Never stack fixes. Unsure: say so and dig.
