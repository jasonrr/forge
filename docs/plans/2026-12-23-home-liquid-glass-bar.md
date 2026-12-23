# Plan: the phone's two bars in web Home are lower and made of tinted glass

**Goal:** on a phone, web Home's two floating bars are 92 px high in place of 112 px, and the list that scrolls behind them shows through as tinted glass.

**Design:** `docs/decisions/2026-12-23-home-liquid-glass-bar.md`

**Branch:** `feat/home-liquid-glass-bar`

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs --require`

**Followed:** colours are pairs in `COLORS` (`home/design.js`), as `shade` is. The contrast test follows "the text colours can be read on each surface" in `home/design.test.js`. Rule m of `home/layout-check.mjs` counts what a link's `::after` adds to its 44 px, as `.hsw::after` and `.hmeta a.k-pr::after` in `home/page.js` do. `docs/learnings.md`: headless Chrome reports each safe-area inset as 0, so the space under the bars on an iPhone needs a look on a real one.

**Known before the build:** every replacement below was applied to a copy of `f84dede7`. There, all of `home/*.test.js` and `home/layout-check.mjs --require` passed.

## Task 1
**The glass bars**

**Exists because:** the bars are opaque, 112 px high, and a fade hides the list behind them.

**Model:** sonnet

**Files:** `home/design.test.js`, `home/design.js`, `home/page.js`, `home/AGENTS.md`. No other file. The markup in `home/app/views.js` and `watchBar` in `home/app/main.js` stay.

**Interfaces:** new names in `COLORS`: `glass`, `rim`, `shine`, `veil`, `drop`, each `[light, dark]` as `#rrggbbaa`. `cssVars()` writes them as `--f-glass` and so on. `--foot` is a new CSS variable on `.hm`, the space under the bars.

**Steps:** each "Find" text is there exactly once in its file. Replace it exactly; the 6 spaces before each line here are only this list's indent. In `home/page.js` the text `${OFF}` is a template placeholder that is already used in that file: write it as shown. If a "Find" text is not there once, stop and report it.

1. The failing test, in `home/design.test.js`. Run `node --test home/design.test.js` after it: the new test must fail.

   1. Find:

      ```
      test("the CSS has no class that nothing draws"
      ```

      Replace with:

      ```
      test("words on the phone's glass bars can be read over a yellow button and over solid text (4.5 to 1)", () => {
        const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
        const lum = (c) => { const [r, g, b] = c.map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
        const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
        const over = (top, under) => { const a = parseInt(top.slice(7, 9), 16) / 255; return rgb(top).map((v, i) => v * a + under[i] * (1 - a)); }; // a colour with an alpha, on what is under it
        const strong = (c, s = 1.8) => { const grey = 0.213 * c[0] + 0.715 * c[1] + 0.072 * c[2]; return c.map((v) => Math.min(255, Math.max(0, grey + (v - grey) * s))); }; // saturate(180%), as in page.js
        assert.ok(CSS.includes("backdrop-filter:blur(8px) saturate(180%)") && CSS.includes("background:var(--f-glass)"));
        for (const i of [0, 1]) for (const [text, behind] of [["ink", "pcap"], ["ink", "ink"], ["ink", "plate"], ["yout", "pcap"], ["yout", "plate"]]) { // a count over solid text is left out: blurred letters are never one solid colour
          const r = ratio(rgb(COLORS[text][i]), over(COLORS.glass[i], strong(rgb(COLORS[behind][i]))));
          assert.ok(r >= 4.5, `${text} on glass over ${behind} ${i ? "dark" : "light"}: ${r.toFixed(2)}`);
        }
      });
      
      test("the CSS has no class that nothing draws"
      ```

2. The colours, in `home/design.js`:

   1. Find:

      ```
      shade: ["#191b1a40", "#000000bb"],
      };
      ```

      Replace with:

      ```
      shade: ["#191b1a40", "#000000bb"],
        glass: ["#e6e8e499", "#272a27b3"], rim: ["#ffffffb0", "#ffffff24"], shine: ["#ffffff", "#ffffff4d"], veil: ["#191b1a1f", "#ffffff24"], drop: ["#191b1a2e", "#00000059"], // the phone's bars: the plate as a tint, its edge, the light on its top, a chosen part, the shadow
      };
      ```

3. The CSS, in `home/page.js`:

   1. Find:

      ```
      --bars:calc(120px + max(12px,env(safe-area-inset-bottom)))
      ```

      Replace with:

      ```
      --foot:max(12px,env(safe-area-inset-bottom) - 14px);--bars:calc(100px + var(--foot))
      ```

   2. Find:

      ```
      .hbar{display:grid;grid-template-columns:minmax(0,1fr) 56px;gap:8px 12px;position:fixed;inset:auto 0 0;z-index:3;padding:0 max(12px,env(safe-area-inset-right)) max(12px,env(safe-area-inset-bottom)) max(12px,env(safe-area-inset-left))}.hbar::before{content:"";position:absolute;inset:-26px 0 0;z-index:-1;pointer-events:none;background:linear-gradient(transparent,var(--f-plate) 62px)}
      ```

      Replace with:

      ```
      .hbar{display:grid;grid-template-columns:minmax(0,1fr) 48px;gap:8px;position:fixed;inset:auto 0 0;z-index:3;padding:0 max(12px,env(safe-area-inset-right)) var(--foot) max(12px,env(safe-area-inset-left));pointer-events:none}.hbar>*{pointer-events:auto}
      .hfilter,.hviews,.hbar .round:not(${OFF}){background:var(--f-glass);-webkit-backdrop-filter:blur(8px) saturate(180%);backdrop-filter:blur(8px) saturate(180%);box-shadow:inset 0 0 0 .5px var(--f-rim),inset 0 1px .5px -.5px var(--f-shine),0 2px 10px var(--f-drop)}@media(prefers-reduced-transparency:reduce),(prefers-contrast:more){.hfilter,.hviews,.hbar .round:not(${OFF}){background:var(--f-plate);-webkit-backdrop-filter:none;backdrop-filter:none}}
      ```

   3. Find:

      ```
      .hfilter,.hviews{background:var(--f-plate);box-shadow:0 1px 3px var(--f-shade),0 6px 20px var(--f-shade)}.hfilter{grid-column:1/-1;display:flex;align-items:center;justify-self:start;max-width:100%;min-width:0;overflow:hidden;border-radius:24px;
      ```

      Replace with:

      ```
      .hfilter{grid-column:1/-1;display:flex;align-items:center;justify-self:start;height:36px;max-width:100%;min-width:0;border-radius:18px;
      ```

   4. Find:

      ```
      .hfilter>i{flex:none;width:1px;height:29px;background:var(--f-line)}
      ```

      Replace with:

      ```
      .hfilter>i{flex:none;width:1px;height:18px;background:var(--f-veil)}
      ```

   5. Find:

      ```
      min-height:48px;padding:0 9px 0 13px;font-size:14px;font-weight:500;color:var(--f-mid);
      ```

      Replace with:

      ```
      min-height:44px;padding:0 9px 0 13px;font-size:14px;font-weight:500;color:var(--f-ink);
      ```

   6. Find:

      ```
      .hfilter>a{padding:0 11px 0 19px}
      ```

      Replace with:

      ```
      .hfilter>a{padding:0 10px 0 16px}
      ```

   7. Find:

      ```
      .hfilter .i{width:20px;height:20px}
      ```

      Replace with:

      ```
      .hfilter .i{width:18px;height:18px}
      ```

   8. Find:

      ```
      .hfilter .z{color:var(--f-mute);font-weight:500}
      ```

      Replace with:

      ```
      .hfilter .z{color:var(--f-ink);font-weight:500}
      ```

   9. Find:

      ```
      min-width:0;padding-right:6px;overflow-x:auto;
      ```

      Replace with:

      ```
      min-width:0;margin-right:6px;overflow-x:auto;
      ```

   10. Find:

      ```
      gap:4px;height:56px;padding:5px;border-radius:28px}.hviews a{position:relative;display:grid;place-items:center;border-radius:23px;color:var(--f-mid)}.hviews .on{background:var(--f-hi);color:var(--f-ink)}.hviews .i{width:24px;height:24px}
      ```

      Replace with:

      ```
      gap:4px;height:48px;padding:4px;border-radius:24px}.hviews a{position:relative;display:grid;place-items:center;border-radius:20px;color:var(--f-ink)}.hviews a::after{content:"";position:absolute;inset:-4px 0}.hviews .on{background:var(--f-veil)}.hviews .i{width:22px;height:22px}
      ```

   11. Find:

      ```
      left:calc(50% + 8px);top:4px;
      ```

      Replace with:

      ```
      left:calc(50% + 8px);top:2px;
      ```

   12. Find:

      ```
      .hb.round{width:54px;height:54px;padding:0;border-radius:50%;justify-self:center}
      ```

      Replace with:

      ```
      .hb.round{width:48px;height:48px;padding:0;border-radius:50%;transform:none}.hbar .round:not(${OFF}){color:var(--f-ink)}.hbar .round:not(${OFF}):active{background:var(--f-hi)}
      ```

   13. Find:

      ```
      bottom:calc(142px + env(safe-area-inset-bottom))
      ```

      Replace with:

      ```
      bottom:calc(110px + max(12px,env(safe-area-inset-bottom) - 14px))
      ```

   14. Find:

      ```
      .hb.key:not(${OFF}):hover
      ```

      Replace with:

      ```
      .hb.key:not(.round,${OFF}):hover
      ```

   15. Find:

      ```
      .hb.key:not(${OFF}):active
      ```

      Replace with:

      ```
      .hb.key:not(.round,${OFF}):active
      ```

4. The rule, in `home/AGENTS.md`:

   1. Find:

      ```
      and on a phone two floating bars.
      ```

      Replace with:

      ```
      and on a phone two floating bars of tinted glass (`.hfilter`, `.hviews` and the round Start work; design `docs/decisions/2026-12-23-home-liquid-glass-bar.md`): the list shows through, so words on them use `ink`, a count badge has a solid `tone`, and a test in `design.test.js` holds the filter row's words and counts to 4.5 to 1 over a yellow button; the glass stands on the element itself, never on a pseudo-element in an isolated or clipped box, which lets sharp text through.
      ```

5. Run `node --test home/*.test.js` and `node home/layout-check.mjs --require`. Both must pass.

**Verify:** `grep -q "var(--f-glass)" home/page.js && node --test home/design.test.js home/list.test.js home/app.test.js && node home/layout-check.mjs --require`

## Before the merge

A look at Home on a real iPhone in Safari: the glass draws, the bars stand clear of the home indicator, and no sharp copy of the text shows under the blur. If one shows, change nothing: tell the person, because more blur or more tint changes the look they approved. Only the person can do this. The build agent says it in the pull request as a check for the person, and does not tick it.

## Not in this plan

Bent light at the edges, glass on the top bar, toasts or dialogs, bars that hide on scroll, and a setting for the tint (the design's Cut section).
