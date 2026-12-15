// The sizes and tones both Homes draw with: native Home (ui.js) and web Home (home/page.js) read these, so they cannot drift.
export const RADIUS = { sm: 4, md: 6, lg: 8, xl: 12 };
export const TEXT = { xs: 11, sm: 12, base: 13, md: 14, lg: 15, xl: 18, xxl: 20 };
export const SPACE = { 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24 };
export const RAIL = { web: 340, native: 300, narrow: 820 };
export const TOAST_MS = 6000;
export const TONES = ["you", "work", "stop", "done", "idle"];
export const TONE_LABEL = { you: "Your move", work: "Agent's move", stop: "Stuck", done: "Done", idle: "Nobody is working" };
// The CSS custom properties web Home writes at :root, from the numbers above: --r-sm..--r-xl, --t-xs..--t-xxl, --s-1..--s-6, --rail.
export const cssVars = () => [...Object.entries(RADIUS).map(([k, v]) => `--r-${k}:${v}px`), ...Object.entries(TEXT).map(([k, v]) => `--t-${k}:${v}px`), ...Object.entries(SPACE).map(([k, v]) => `--s-${k}:${v}px`), `--rail:${RAIL.web}px`].join(";");
