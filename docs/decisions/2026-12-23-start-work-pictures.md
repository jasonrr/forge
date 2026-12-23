# Pictures in Start work

Issue: #892.

## Problem

1. The Start work dialog of web Home takes text only. A person with a screenshot must say in words where the file is, and the agent must search for it. The chat already takes pictures (`home/pictures.js`, `POST /chat/upload`).
2. In the same dialog, in the terminal browser, the arrow of the agent and model menus stands on a second line, under the chosen words.

**Cause of 2 (verified here).** terminal-browser 0.19.0 puts `select, ::picker(select) { appearance: base-select !important }` in every page (`SELECT_PICKER_PRELOAD` in its `browser/dist/main.js`). Such a menu lays out its words and its arrow as a flex row. `.wk :is(textarea,select,.wq){display:block}` in `START_CSS` (`home/page.js`) undoes that, so the arrow wraps. A scratch page in headless Chrome gave the same picture as the person's screenshot, at the narrow and at the wide sizes: the width is not the cause. With `display:flex;align-items:center` on the select, the arrow was on the line at the right end, and the normal menu looked as before.

## Chosen approach

Use the chat's picture code again, and give the agent the file paths in its first prompt, as the chat does.

```
What to do   ┌──────────────────────────────────────────┐
             │ The arrow of the agent menu is on a       │
             │ second line at a narrow width             │
             └──────────────────────────────────────────┘
             [▣ Add pictures]  or paste or drop them here
             ┌────┐× ┌────┐×
             │shot│  │shot│
             └────┘  └────┘
             ☐ Also open an issue, so it shows in the backlog…

Agent        [ Claude Code      ▼ ] [ Default model     ▼ ]
─────────────────────────────────────────────────────────
             A picture is still uploading.      [  Start  ]
```

- **Adding.** By the button, by paste and by drop anywhere in the dialog. The kinds and limits are the chat's: PNG, JPEG, GIF or WebP, 7 MiB each, 4 at most (`takeable` in `app/logic.js`). Paste works as in the chat: text that is pasted with a picture stays text. On a phone the button opens the photo picker.
- **Upload.** A new route `POST /start/upload` saves the bytes with `save` of `pictures.js` in the same folder and answers with an id. It differs from `/chat/upload` only in naming no chat. The same checks hold it: the Origin check, the tailnet allow list, the 7 MiB body limit (`maxBody`, and raw bytes in `handler`), the kind read from the bytes, 200 files, 7 days.
- **Start.** The form sends the ids as `image` fields. `POST /start` refuses more than 4, and refuses an id whose file is gone ("A picture is missing. Add it again.", at the question What to do), before it makes a worktree.
- **The prompt.** `startArgs` puts one line `Picture: <absolute path>` for each picture after the text and before the flags line, with an issue too. This is the wording the chat uses (`named` in `engine/muster/pictures.py`).
- **State.** The pictures are part of the dialog's pick (`startDrafts`), so they follow the text: they stay when the dialog closes, when a start is refused, and when another repository is picked; they go when the start ran. A text or a picture makes a kept draft. The pictures are kept only while the page is open, as the text is.
- **The button.** Start waits while a picture uploads, and while one that failed is not removed; the words beside it say why. A picture alone does not start work, except on an issue: the first line of the text names the branch.
- **The start skill.** `skills/start/SKILL.md` gets three sentences. Read each file that a `Picture:` line names before you route. When the brief asks for an issue too, add each picture to it with `gh issue create --attach <file>` when `gh issue create --help` names `--attach`; when an upload fails and `gh` printed the issue's address, do not make the issue again and say that a picture is missing; with no address, make it without the pictures. In an issue, a design or a brief for another agent, say in words what the picture shows and leave the local path out, because the file is on this machine only and goes after 7 days.
- **The menus.** `.wk.dlg select{display:flex;align-items:center}` after the shared rule (`.wk select` alone loses against `.wk :is(textarea,select,.wq)`, which counts as two classes). This is the only `<select>` of Home.
- **Checks.** Unit tests for the route, the refusals, `startArgs` and the kept pictures. New lines in `START_STATES` and `START_STEPS` (`home/states.js`) for a picture that uploads, failed or was removed. The layout check draws the dialog with four pictures, and once with the terminal browser's `base-select` rule, where the arrow must be on the line of the words. The new route goes in the threat list of `home/AGENTS.md`.

Choices made without asking: a picture goes to GitHub only when the person ticks "Also open an issue" (in a public repository, as forge is, everyone can then see it, so with a picture the tick box says "Also open an issue with the pictures, …"), the 4-picture limit, the shared folder with its 7 days, and that an agent at mode `ask` can ask for permission to read the picture, because the file is outside its worktree (a picture in a terminal chat has the same cost).

Followed: `docs/learnings.md` on `<select>` with `appearance:none` (so no arrow of our own is drawn), and on the 7 MiB limit for a picture that goes to a model (#807).

## Cut and why

- **Adding pictures to an issue that was picked in the dialog.** The person did not ask for a change of that issue. The agent gets the pictures in its prompt.
- **A copy in the worktree.** It would show as an uncommitted file and could be committed by mistake.
- **Pictures for a draft's start.** That dialog has no text box; the design or plan holds the work.
- **Pictures in the native prompt format of each agent.** Four formats for the same result: each agent can read a file by its path.

## Open questions

None.

## Deviations

- T1 commit 8839f660, 609caa50 — deviation: `overflow-wrap:anywhere` added after review (a long model name pushed the arrow out of the box) — not fixed: none
- T2 commit 482f510a — deviation: none — not fixed: none
- T3 commit f5f04fd6, e06f5d35 — deviation: two more walks with pictures (slow loading, two repositories) after review, because one walk left states out of the table — not fixed: none. Ruled, not changed (review p3): when a picked repository goes away and "no repo" holds a text or picture of its own, that one shows and the other stays under its repository; text did so before
- T5 commit 485f52f4 — deviation: no reviewer of its own (three sentences, read in full by the builder); the branch review reads it — not fixed: none
- T4 commit 92022fc3, 2936b92e — deviation: a pasted picture that is too big or of another kind now says why, in the chat too (review p3) — not fixed: none
- review commit 5ee60359 — deviation: only a `Picture:` line in the text the agent was started with counts, never one in an issue, a comment or a file; a missing picture is named by its number; the limit says "in one start" (a request is a question for a person in the glossary); a Sandboxed start passes on the tick "Also open an issue" too — not fixed: none
