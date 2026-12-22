# Kit, second pass

One panel, three surface tones, no frames. **The only things that stand up from the panel are the lit phase and the keys you can press.**

## Removed, and why
- **Boxes.** Module frames, chips, tabs, card, peek edge, rail edge and heading rules are gone. Tone, space and alignment do the grouping. One hairline stays between rows, between Floor lanes and above the message field. Text fields keep an outline, because they must read as fields.
- **Black glass.** Phase, plan and activity are drawn on the panel.
- **The letters D P B R M L.** A row shows six marks and the current phase as a word. The track page names all six over the same marks.
- **Repo colours.** A repo is its symbol and its name, both in ink.
- **Hatching and two greens** in the activity strip. Work is tall and green, waiting is a low flat yellow bar.
- **Seven-segment numerals**, except the one "Needs you" count above the list. The phone's filter row uses plain figures.
- **Capital mono labels.** Mono is left for branches, files, commands and key hints.
- **Yellow on Start work.** It answers nothing, so it is a neutral keycap. Yellow now always means it needs you.

Frames counted by script at 1440 x 900, v-kit then this file. Filled blocks are 12 px or taller. SVG marks and the keycaps' own rims are not counted.

| View | Outlined boxes | Filled blocks |
|---|---|---|
| Home | 26, now 0 | 113, now 32 |
| Home with peek | 37, now 2 (the two text fields) | 132, now 39 |
| Floor | 22, now 0 | 51, now 24 |

## Tokens
| Token | Light | Dark | Used for |
|---|---|---|---|
| rail | #d7dad5 | #1e201e | rail |
| plate | #e6e8e4 | #272a27 | panel, decision card, phone bars |
| hi | #f6f7f4 | #323632 | peek, selected row, open view, Floor tokens, inputs |
| tone | #dee1dc | #3a3e3a | flat buttons, my chat messages, code |
| line | #ced2cc | #393d39 | row hairline |
| off | #aab1ab | #565c57 | phases still to come, empty line |
| edge | #777e79 | #8b928c | phases passed, input outline |
| pipe | #69706b | #959c96 | Floor line with work on it |
| ink | #191b1a | #eef0eb | text |
| mid | #383c39 | #cdd1cb | supporting text |
| mute | #525854 | #abb1ab | secondary text |
| you | #ffc91f | #ffc91f | needs you: lamp, pointer, waiting bar |
| youl | #8f6800 | #ffc91f | rim of every yellow mark |
| yout | #6d5000 | #ffd047 | needs you, as text |
| run | #1c8657 | #4cc487 | agent working: lamp, bars |
| runt | #0a5f40 | #74dca7 | agent working, passed, as text |
| red | #b3251a | #ff705c | stuck, failed |
| cap | #fdfdfb | #4e544e | neutral keycap |
| wall | #949b95 | #101110 | its side wall |
| pcap | #ffc91f | #f5c01c | yellow keycap |
| pwall | #a87f00 | #7d5e00 | its side wall |

Contrast on rail, panel and peek, lowest value of each. Light: text 12.27, supporting 7.94, secondary 5.16, green mark 3.24, yellow rim 3.59, red 4.66. Dark: 10.71, 7.94, 5.62, 5.59, 7.97, 4.52, in the same order.

Type: Helvetica Neue. 21 view, 22 track (30 on the full page), 15 repo, 13.5 track name, 13 body, 12 detail. Tabular numerals.

## Rail: views, then repos
- The Forge logo is a link to Home: all repos, list view, from any page. Accessible name "Forge, go to Home". The focus ring sits inside the button, so the rail does not clip it. On the phone the logo beside the title does the same.
- First the three views: Home, Backlog, Done this week, each with the count of what it shows for the chosen repo. The open view is a lit pill (`aria-current="page"`).
- Then "Repos": All repos and each repo. A repo is a filter on whichever view is open, and it stays when the view changes. The chosen repo is bold with a dot in the gutter, never a pill (`aria-pressed`).
- The title names both: "Backlog · forge". Plain "Home" for all repos. The middle dot is used in this title and nowhere else.
- A repo's two counts are always working (Run) and needs you (You), in every view. Counts that followed the view would change two columns to one and make the rail jump.
- Icon rail: the same order, with a gap between the two groups.
- Phone: the rail is gone and two floating bars take its place. See "Phone".

## Phone (below 640 px)
- **Top:** the logo (goes Home) and the title with the chosen repo, "Backlog · forge". On Home the Group switch (Repo, Status) stands at the right of the title. A long repo name is cut there; its chip in the filter row is marked too.
- **View bar:** a floating pill with Home, Backlog and Done this week as the rail's icons. The open view has the rail's lit pill (`aria-current="page"`). Home carries the count of tracks and Backlog the count of open issues, for the chosen repo.
- **Start work:** a round keycap "+" beside the view bar, apart from it. It answers nothing, so it is neutral, not yellow.
- **Filter row:** a second pill directly above, with two kinds of filter. "Needs you N" (a status) sits at the left end and never moves; chosen, it is bold like the Group switch's choice, with no dot. A quiet hairline, 60% of the pill's height, separates it from the scope: All repos, then each repo with its symbol, name and needs-you count when above zero. Only the repos scroll. A chosen repo is bold with the rail's dot (`aria-pressed`) and is scrolled into view. "Needs you" and a repo work together. The scroll area fades only at an edge that hides something.
- **Mouse in a narrow window:** a vertical wheel over the pill scrolls the repos (at either end it is left to the page), click-and-drag scrolls them (more than 5 px is a drag, not a click), and a chip reached by Tab scrolls into view. No scroll-snap, so nothing pulls back against the wheel.
- A repo filters whichever view is open. "Needs you" is about tracks, so from Backlog or Done it opens Home filtered. A second tap clears it, and so does a tap on a view.
- **Floating:** panel colour and a soft shadow (`--float`), no outline and no blur. Rows fade out behind the bars. The list ends above both bars and the safe area, so its last row is always reachable.
- **Hidden** while Start work (full screen on the phone) or a track is open, so the keyboard never meets them. Every target is 44 px or more.

## Floor is a view of Home
"View: List | Floor" stands before the Group switch, in the same slide-switch style. Key `f` flips it. It is shown only when 1280 px are free beside the icon rail, so from a 1336 px window. Below that there is no switch and Home is the list; the choice is kept and comes back when the window is wide again. The Group switch is hidden in Floor, because the map is always by repo. The narrow stacked Floor is gone: the list by Repo says the same. With the peek open the same rule holds in the space left of it: the map is shown only while every phase has its normal minimum width there (about 185 px, so a window of at least 1746 px). Otherwise Home is the list by repo beside the peek, both switches are hidden, and the map returns when the peek closes. The map never scrolls sideways.

## Icon grid
Every rail icon, view or repo, is drawn on 24 x 24 with stroke 2, round caps and joins, and no fill. Lines run from 4 to 20, so the visible shape is 18 across in its longer direction, 14 or more in the other, and centred. The rail draws them at 24 px; headings use the same drawing at 20 px. `check.mjs` measures this.

## Empty states
Words on the panel, in line with the content column: what is empty (bold), why (quiet), one next action. No box, no picture, no "yet", no exclamation mark. Each is in the "Demo states" menu at the rail foot and at `#demo=<name>`.

| Where | `#demo=` | Words | Action |
|---|---|---|---|
| Backlog, repo with no issues | backlog | No open issues in <repo>. You can describe the work instead. | Start work; link Open issues on GitHub |
| Backlog, issues load | loading | Three skeleton rows. Screen readers hear "Loading issues" | none |
| Home, no tracks at all | first | No agent is at work. Home shows each agent’s work in your repos, and what needs you. | Start work |
| Home, idle repo | repo | Nobody is working in <repo>. A track shows here from its first prompt until it is live. | Start work in <repo> |
| Home by Status, nothing needs you | quiet | Needs you: Nothing needs you. | none, the group stays |
| Home by Status, none working | quiet | Working: No agent is working. | none, the group stays |
| Home by Repo, nothing needs you | none | Nothing needs you. (in place of the count) | none |
| Stuck, Wrapping up with nothing | quiet | The group is hidden | none |
| Done this week | done | Nothing was merged this week. A track shows here after its change is merged and live. With a repo: Nothing was merged in <repo> this week. | link See what is running now |
| Floor, idle repo | floor | Nobody is working | Start work, small, in its lane |
| Plan tab, in Design | plan | No plan. The design comes first. | link Read the design |
| Plan tab, in Plan | none | No plan. The agent is writing it now. | link Open the chat, or See its steps when Sandboxed |
| Plan tab, later | none | No plan. This work went straight to the build. | the same |
| Design tab | design | No design. This work was small enough to start with a plan. | link Read the plan |
| Design tab, in Design | none | No design. The agent is still working on it. | link Open the chat |
| PR tab | pr | No pull request. The agent opens a draft when it starts to build. | link Open the chat, or Read the plan |
| Issues tab | issues | No linked issue. This track started from a brief. | link See the backlog of <repo> |
| Chat tab, Sandboxed | chat | A Sandboxed run has no chat. Its questions show here. You can leave a note for the next step below. | the note field; its steps are listed |
| Start work, search | search | No open issue in <repo> matches “<words>”. You can describe the work above instead. | link Clear the search |
| Start work, repo with no issues | none | No open issues in <repo>. Describe the work above. | the field above |
| Engine not reached | engine | Home cannot reach the engine. It is not running on your Mac, so Home cannot show what your agents are doing. | Try again |
| No repos | norepos | No repos found. Home shows the repos in your forge-repos file, and that file lists none. | Try again |

While the engine is not reached or there are no repos, Start work stays in place, disabled, and its tooltip says why.

## States
| State | Row symbol | Phase mark | Activity | Floor |
|---|---|---|---|---|
| Needs you | its own yellow symbol: question mark (Answer), eye (Review), branch (Merge), upward arrow (Release) | yellow, rimmed | low yellow bar | shut yellow valve |
| Working | none by repo; moving green bars on the Status heading | solid green | tall green bars | green dashes on the line |
| Wrapping up | green dial, stepping | green outline that slowly fills and empties | paler green bars | dial on the token |
| Stuck | red stop sign | solid red | red crosses, then yellow | red valve |

Primary keys travel down 4 px and their side wall closes. Secondary actions are flat and do not move.

## Theme
Follows the system. The switch in the rail foot overrides it until reload. `#dark` or `#light` forces it and combines with the other states: `#peek=6&dark`, `#floor&light`, `#group=move&dark`, `#backlog&repo=forge`, `#demo=first&light`, `#needs&dark` (the Needs you filter).

## Widths
- **Rail:** full from 900 px, icons with counts from 640 px, hidden on the phone. It also shrinks early when that makes room for the peek or the Floor map.
- **Home:** one grid. As it narrows it drops Issue, Runs in, Plan, the activity label, then PR.
- **Status rows** carry no symbol; the heading has it. The repo is quiet text under the title. Repo symbols stand on headings only.
- `node check.mjs` sweeps 360 to 1800 px for overlaps; `node check.mjs shots` also retakes shots3/, and `node check.mjs phone` retakes only the phone shots. It checks the switch, the logo, the repo filter, the phone bars and the icon grid too.

## Weak points
- Yellow fails on a pale panel by itself. In light it needs a brown rim, and "2 need you" is brown text. Dark carries the meaning better.
- The Floor map needs a 1336 px window, so a 1280 px laptop never sees the switch.
- The phone has no Demo states menu; use `#demo=`.
- Backlog has no words for "GitHub cannot be read" as its own case.
- The phone has no theme switch, because the rail is hidden there. It follows the system.
- The word beside the phase marks repeats down the column.
- A wait of a few minutes is drawn at least 6 px wide, so it looks longer than it was.
- With the peek open the activity strip has 22 bars, about 5 minutes each, down from 28.
- The Home list is about 10 px taller than v-kit. No row was lost.
- Repos are told apart by symbol and name only. Two similar symbols would be a real problem now.
- In Group: Status, notes can still be cut short.
- In dark, a neutral keycap is quieter than a yellow one by design, so Start work can be missed.
