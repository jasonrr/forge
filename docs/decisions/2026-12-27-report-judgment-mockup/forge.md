# Report on Forge

## Before release, with a verified pending request

**Release is the next decision.** Main passed CI. Home is waiting for approval to release the chat scrolling fix, the phone controls change and the project report together. If you’re ready to ship all three, choose **Release now** in Home.

## After release, with repository evidence alone

**Forge shipped the three changes I reviewed. I’d check the quality of the report before adding more sources.**

The [report tests](https://github.com/jasonrr/forge/blob/dddaf145/scripts/report.test.py) check whether Forge finds edits, reconciles branches and reads PRs. They leave the [design’s open question](https://github.com/jasonrr/forge/blob/dddaf145/docs/decisions/2026-12-26-work-discovery.md) unanswered. Would a maintainer know what to do next?

Try the same project immediately before and after a release. Before, the report should flag the pending release if it can verify one. After, that recommendation should disappear. If nothing else needs attention, it should say so and stop.

## After release, with the maintainer’s feedback in this conversation

**Fix how the report chooses what matters before bringing it into Assistant.** You already tried it on Forge and couldn’t find much to act on.

The [skill](https://github.com/jasonrr/forge/blob/dddaf145/skills/report/SKILL.md) asks for an accounting of past work even after it identifies the next decision. Move that detail behind a follow-up. Then try the same release question in both places. [Assistant’s tools](https://github.com/jasonrr/forge/blob/dddaf145/engine/muster/assistant_tools.py) still lack the local project reader.
