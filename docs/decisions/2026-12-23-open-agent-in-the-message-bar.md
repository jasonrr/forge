# Web Home: Open agent stands beside Send, in a bar that is always at the bottom

Issue #911. Approved by the human on 2026-12-23.

## Problem

- On the Track page and the peek, "Open agent" is in the card at the top of the Overview. It is far from the thumb, it scrolls away, and other tabs do not have it.
- The foot (`.tft` in `home/app/views.js`: the Reply box, or "Message the agent") is not always at the bottom. On a phone (under 640 px) it floats up under a short tab, seen in the layout check's picture `track-plan-390x844.png`. There `.hm` becomes a flex column (`home/page.js`) and `.track` has no `flex:1`, so the track is only as high as its content. A short chat has the same cause.
- "Open agent" selects the agent's terminal in a Herdr window. On a phone or any browser away from Herdr the person sees nothing happen: Herdr has no address that a browser can open.

## Chosen approach

```
Reply box:            [message to the agent…] [Send] [Open agent]
Chat, no reply now:   [Message the agent] [Open agent]      (inside Herdr)
                      [Message the agent]                   (elsewhere)
Chat tab, in Herdr:   [pic]     claude · terminal (↑) [Open agent]
```

1. **Place.** On a track (page and peek) "Open agent" leaves the card and stands in the foot, right of Send. The card keeps every other button (Start, Stop, Pause and so on).
2. **Always at the bottom.** The track fills the height on a phone, so the foot, and the chat's own message box on the Chat tab, end at the bottom of what the person sees, above a phone's keyboard as now (`--kb`). The foot is on every tab. It is absent only while a document is edited, and when there is no agent to open or message.
3. **A question that waits** is still answered in the card. The foot then stays with "Open agent" or "Message the agent" when they apply, and with no second text box.
4. **Inside Herdr or not.** Inside Herdr the button does what it does today (`POST /focus`). Elsewhere it is a link to the track's Chat tab. The Home list's "Open agent" follows the same rule.
   - Herdr's app has no web view. Forge opens Home there in `terminal-browser` through `scripts/web-home.sh`, so that script adds a mark to the address and the app keeps it for that browser tab (`sessionStorage`). An address typed by hand has no mark and gets the Chat link. The mark is a hint for what to draw and no authority: `POST /focus` keeps its own checks.
5. **No double buttons.** Where "Open agent" would only lead to the Chat tab and "Message the agent" is there, only "Message the agent" is drawn. This covers an agent that runs in Forge (the relay), whose button always leads to its chat. On the Chat tab "Open agent" is drawn only inside Herdr and only for a terminal agent.
6. **Cannot be used.** Elsewhere than in Herdr, with no chat to open, "Open agent" is drawn disabled with its reason. The existing reason when no Herdr window is open stays, inside Herdr.

Accepted: in a normal browser on a Mac where Herdr runs with the `forge-open` mod, the button could bring Herdr to the front. It now opens the chat instead. The human chose one clear rule over this case. The mod stays: it serves Home in `terminal-browser` when the server is on another machine.

Checks: the layout check (`home/layout-check.mjs`) holds that the foot and the chat box end at the bottom of the window on every tab, short ones too, on a phone and on a wide window, and that a long reply row does not push a button out. Unit tests hold rules 1 and 3 to 6; `scripts/web-home.test.sh` holds the mark. `home/AGENTS.md` describes the foot, the card and the mark.

Followed: `2026-12-12-web-home-track-page.md`, `2026-12-22-home-redesign.md`, `2026-12-16-web-home-agent-link.md` (its one label "Open agent" stays; its rule that every tap goes to Herdr is superseded in part by 4), and the learning that a footer row that gains a control must let its text shrink.

## Cut and why

- Recognizing `terminal-browser` by its user agent: it also runs outside Herdr, and the launcher already knows.
- A setting for where the button leads: the mark answers it.
- A full chat box on every tab: the Chat tab has it.
- A deep link into Herdr: Herdr has none.

## Open questions

None.

## Deviations

- T1 commit d2665e70 — deviation: none — not fixed: none
- T2 commit c330f875 — deviation: home/server.js: a chat with no state counts as a chat (`hasChat`), because the plan's own condition refused it — not fixed: none
- T3 commit 7f948574, fe5d2703 — deviation: the plan's `!ask` took the yellow from Open agent beside a Reply box; the foot uses `!asks` — not fixed: none
- T4 commit 86f3fbee, a49c1096, 38bb2d9f — deviation: the chat box has a column that can shrink, and a narrow track leaves out the "Shift Enter" hint (the button was cut off in the peek); outside Herdr with no live chat the button is not drawn on the Chat tab — not fixed: none
- review commit 31caf965 — deviation: in a window under 400 px high the foot is hidden while a question waits, because it left the question no room (design rule 2 says every tab); the reason of the disabled button says "no live chat", because an ended chat can still be opened — not fixed: none
