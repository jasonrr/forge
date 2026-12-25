# Writing a design

Goal: an approved design the size of the problem. No code, scaffolding or file edits until the human approves the design.

## With the human

1. Read the code first. Know the areas the request touches before you ask anything. Open `docs/learnings.md` when present. If it has a `## Subjects` heading with links into `docs/learnings/`, it is an index: use each line's description to read only the linked subjects the work touches. If none apply, read no subject files. Otherwise, if the file is present but not an index, read it as a flat file. Read the files in `docs/decisions/` that touch the same areas, and say in the design which decisions and lessons you followed.
2. Look outside for an unfamiliar capability. When the request needs something this repository has not done before (an integration, a platform feature, a protocol), search before you propose approaches or an experiment. Check the native features and upstream documentation of the versions in use. Look for working implementations, plugins, upstream issues and reported failures. In the design's chosen approach, link the strongest evidence and say what can be reused, what failed elsewhere and what still needs a check here. Mark each fact as documented behavior, a third party's result, or verified here: a result on one platform or harness does not establish support on another. Give an experiment only the questions the evidence leaves open, and skip it when the evidence already answers them. If the search finds nothing, or you cannot go online, say so in one line and state your assumptions. A routine change that follows a known local pattern needs no search.
3. Ask in rounds. A round holds every question you can ask now: each one whose answer does not depend on a question that is still open. Number the questions. Give each one concrete options when the choice is discrete, and the answer you recommend, worded so that "yes" takes it. A question that depends on an open one waits for a later round. Never ask the human for a fact you can find yourself, in the code, the records or with a tool: find it, and ask the rest of the round while you look. Stop asking when the next answer would not change the design.
4. Propose two or three approaches, with the one you recommend and what each trades away. If only one sane approach exists, say so and skip the menu.
5. Apply the cut test to every element: "what breaks if we don't build this?" No concrete answer means cut it, and say what was cut. Prefer the version that ships less.
6. For any change to a screen or a terminal UI, make mockups with realistic data and get sign-off on a mockup, not on prose. Pick the kind by the change. A web screen gets an HTML page: one file, its CSS inside it, no script, no linked file. A terminal UI or a text gets a markdown file; a drawing in a code block is fine. A small change may stay an ASCII drawing in the design. Mockup files go in `docs/decisions/<design file name without .md>-mockup/`, at most 12, each at most 256 KiB, each named in lower-case letters, digits and dashes and ending `.html` or `.md`. The design names each file and says which of its pieces ship. Put each mockup in front of the human with the tool your harness has: a show tool (a picture of the page, a before and after, or the markdown), else a browser pane, else the file's path. Name the file's path in your message too: Web Home turns that path into a link to the mockup in the track's Design tab.

## The file

`docs/decisions/YYYY-MM-DD-<slug>.md`: today's date, and a short kebab-case `<slug>` that the branch reuses. It is not committed by whoever writes it. Four sections, in this order: **Problem**, **Chosen approach**, **Cut and why**, **Open questions**. Keep it under a page. The next agent starts from this file and saw none of the conversation, so the file must stand alone. A choice you made without asking is written in **Chosen approach** as a choice, so the human approves it and the next agent does not guess it.

## Who approves

The human approves the design, in their own words. An agent's judgment that a design is good is not approval. Nobody is asked to approve the plan that follows: its reviewer is its check.

If the human approves with changes, revise the design and ask for explicit approval of the revised design before building.
