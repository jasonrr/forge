# Kit, second pass

One panel, three surface tones, no frames. **The only things that stand up from the panel are the lit phase and the keys you can press.**

## Removed, and why
- **Boxes.** Module frames, chips, tabs, card, peek edge, rail edge and heading rules are gone. Tone, space and alignment do the grouping. One hairline stays between rows, between Floor lanes and above the message field. Text fields keep an outline, because they must read as fields.
- **Black glass.** Phase, plan and activity are drawn on the panel.
- **The letters D P B R M L.** A row shows six marks and the current phase as a word. The track page names all six over the same marks.
- **Repo colours.** A repo is its symbol and its name, both in ink.
- **Hatching and two greens** in the activity strip. Work is tall and green, waiting is a low flat yellow bar.
- **Seven-segment numerals**, except the one "Needs you" count.
- **Capital mono labels.** Mono is left for branches, files, commands and key hints.
- **Yellow on Start work.** It answers nothing, so it is a neutral keycap. Yellow now always means your move.

Frames counted by script at 1440 x 900, v-kit then this file. Filled blocks are 12 px or taller. SVG marks and the keycaps' own rims are not counted.

| View | Outlined boxes | Filled blocks |
|---|---|---|
| Home | 26, now 0 | 113, now 32 |
| Home with peek | 37, now 2 (the two text fields) | 132, now 39 |
| Floor | 22, now 0 | 51, now 24 |

## Tokens
| Token | Light | Dark | Used for |
|---|---|---|---|
| rail | #d7dad5 | #1e201e | rail, phone bar |
| plate | #e6e8e4 | #272a27 | panel, decision card |
| hi | #f6f7f4 | #323632 | peek, selected row, Floor tokens, inputs |
| tone | #dee1dc | #3a3e3a | flat buttons, my chat messages, code |
| line | #ced2cc | #393d39 | row hairline |
| off | #aab1ab | #565c57 | phases still to come, empty line |
| edge | #777e79 | #8b928c | phases passed, input outline |
| pipe | #69706b | #959c96 | Floor line with work on it |
| ink | #191b1a | #eef0eb | text |
| mid | #383c39 | #cdd1cb | supporting text |
| mute | #525854 | #abb1ab | secondary text |
| you | #ffc91f | #ffc91f | your move: lamp, pointer, waiting bar |
| youl | #8f6800 | #ffc91f | rim of every yellow mark |
| yout | #6d5000 | #ffd047 | your move, as text |
| run | #1c8657 | #4cc487 | agent working: lamp, bars |
| runt | #0a5f40 | #74dca7 | agent working, passed, as text |
| red | #b3251a | #ff705c | stuck, failed |
| cap | #fdfdfb | #4e544e | neutral keycap |
| wall | #949b95 | #101110 | its side wall |
| pcap | #ffc91f | #f5c01c | yellow keycap |
| pwall | #a87f00 | #7d5e00 | its side wall |

Contrast on rail, panel and peek, lowest value of each. Light: text 12.27, supporting 7.94, secondary 5.16, green mark 3.24, yellow rim 3.59, red 4.66. Dark: 10.71, 7.94, 5.62, 5.59, 7.97, 4.52, in the same order.

Type: Helvetica Neue. 21 view, 22 track (30 on the full page), 15 repo, 13.5 track name, 13 body, 12 detail. Tabular numerals.

## States
| State | Row symbol | Phase mark | Activity | Floor |
|---|---|---|---|---|
| Your move | yellow pointer | yellow, rimmed | low yellow bar | shut yellow valve |
| Agent's move | moving green bars | solid green | tall green bars | green dashes on the line |
| Wrapping up | green dial, stepping | green outline that slowly fills and empties | paler green bars | dial on the token |
| Stuck | red stop sign | solid red | red crosses, then yellow | red valve |

Primary keys travel down 4 px and their side wall closes. Secondary actions are flat and do not move.

## Theme
Follows the system. The switch in the rail foot overrides it until reload. `#dark` or `#light` forces it and combines with the other states: `#peek=6&dark`, `#floor&light`, `#group=move&dark`.

## Weak points
- Yellow fails on a pale panel by itself. In light it needs a brown rim, and "2 need you" is brown text. Dark carries the meaning better.
- The phone has no theme switch, because the rail is hidden there. It follows the system.
- The word beside the phase marks repeats down the column.
- A wait of a few minutes is drawn at least 6 px wide, so it looks longer than it was.
- With the peek open the activity strip has 22 bars, about 5 minutes each, down from 28.
- The Home list is about 10 px taller than v-kit. No row was lost.
- Repos are told apart by symbol and name only. Two similar symbols would be a real problem now.
- In Group: Move, notes are still cut short at 1440 px.
- On Floor with the peek open, long repo names wrap.
- In dark, a neutral keycap is quieter than a yellow one by design, so Start work can be missed.
