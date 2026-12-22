// Home’s design tokens, adapted from cockpit (see THIRD_PARTY_NOTICES.md).
export const RADIUS = { sm: 4, md: 6, lg: 8, xl: 12 };
export const TEXT = { xs: 11, sm: 12, base: 13, md: 14, lg: 15, xl: 18, xxl: 20 };
export const SPACE = { 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24 };
const RAIL = 340;
export const TONES = ["you", "work", "wrap", "stop", "done", "idle"];
export const TONE_LABEL = { you: "Your move", work: "Agent's move", wrap: "Wrapping up", stop: "Stuck", done: "Done", idle: "Nobody is working" };
// The CSS custom properties web Home writes at :root, from the numbers above: --r-sm..--r-xl, --t-xs..--t-xxl, --s-1..--s-6, --rail.
export const cssVars = () => [...Object.entries(RADIUS).map(([k, v]) => `--r-${k}:${v}px`), ...Object.entries(TEXT).map(([k, v]) => `--t-${k}:${v}px`), ...Object.entries(SPACE).map(([k, v]) => `--s-${k}:${v}px`), `--rail:${RAIL}px`].join(";");
