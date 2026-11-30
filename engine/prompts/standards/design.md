# Writing a design

Goal: an approved design the size of the problem. No code, scaffolding or file edits until the human approves the design.

## With the human

1. Read the code first. Know the areas the request touches before you ask anything. Read `docs/learnings.md` and the files in `docs/decisions/` that touch the same areas too, when the repository has them, and say in the design which ones you followed.
2. Ask one question at a time, with concrete options when the choice is discrete. Stop asking when the next answer would not change the design.
3. Propose two or three approaches, with the one you recommend and what each trades away. If only one sane approach exists, say so and skip the menu.
4. Apply the cut test to every element: "what breaks if we don't build this?" No concrete answer means cut it, and say what was cut. Prefer the version that ships less.
5. For any change to a screen or a terminal UI, show ASCII mockups with realistic data and get sign-off on a mockup, not on prose.

## The file

`docs/decisions/YYYY-MM-DD-<slug>.md`: today's date, and a short kebab-case `<slug>` that the branch reuses. It is not committed by whoever writes it. Four sections, in this order: **Problem**, **Chosen approach**, **Cut and why**, **Open questions**. Keep it under a page. The next agent starts from this file and saw none of the conversation, so the file must stand alone.

## Who approves

The human approves the design, in their own words. An agent's judgment that a design is good is not approval. Nobody is asked to approve the plan that follows: its reviewers are its check.
