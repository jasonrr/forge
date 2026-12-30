# Show available and active work in Track navigation

**Design:** `docs/decisions/2026-12-29-sidebar-content.md`
Branch feat/in-the-sidebar-it-s-hard-to-tell-what-ha. Verify with `node --test home/*.test.js && node home/layout-check.mjs --require`.

## Task 1
**Match content and activity markers in Overview and the mobile bar**

**Exists because:** Identical links force people to open empty panels and repeated labels obscure progress.
**Model:** sonnet

**Files and interfaces:** home/app/views.js (Tabs, Overview, Strip), home/page.js CSS, home/chat-page.js liveHtml, home/app.test.js, home/chat-page.test.js, home/layout-check.mjs and home/docs/track-page.md. Follow Dec 28 compact Track and Dec 29 glass, home-track touch and home-chat tool lessons.

**Steps, test first:**
1. Fail view tests on the new order with and without chat, shared markers including mockup-only Design, idle, active, empty and populated rows, retention of PR checks and plan tasks, absence of Terminal details and activity key. Check chat live target start, finish, unrelated tools and interruptions. Compare the live target as well as its label when replacing a piece. Test identical text gaining and losing a target, completion and reconnect. Check browser order, visibility, keyboard and tight widths.
2. Use one ordered list design, plan, pr, terminal after optional Chat and Overview. Share icon and accessible status rendering. Use trackParts tab.empty independent of counts. Follow markers.html including toned down empty labels, solid and hollow circles, green ◔ with icon. Keep visible labels, navigation, tap sizes and counts. Remove Terminal summary and Strip KEY and tky styles only. Preserve chart and times.
3. Use rail.state explicit working phase Designing, Planning, Reviewing, guard stale phases including phaseAt mismatch, and rail.state.pr.checks.running including mixed results. Never infer editing from file presence. Follow chat-page eventPieces live tail: tag visible #live only for identifiable active edit/write of docs/decisions or docs/plans or a targeted PR mutation such as gh pr edit. Match structured operation and detail, never generic tool title. Use scoped :has on nonhidden live target with accessible text (including live-only activity), no polling. Clear on completion, reset or loss of work. Keep raw tool inputs out of attributes. Preserve lazy Chat mounting and document that direct Overview uses the phase and checks until Chat supplies identifiable edits. Test direct Overview activity without Chat and targeted edits after mounting, excluding replay.
4. Follow Home test fixtures, update affected navigation assertions, verify both responsive layouts and accessible states.
**Verify:** `node --test home/app.test.js home/chat-page.test.js && node home/layout-check.mjs --require`
