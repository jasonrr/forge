// Home’s design tokens, adapted from cockpit (see THIRD_PARTY_NOTICES.md).
export const RADIUS = { sm: 4, md: 6, lg: 8, xl: 12 };
export const TEXT = { xs: 11, sm: 12, base: 13, md: 14, lg: 15, xl: 18, xxl: 20 };
export const SPACE = { 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24 };
// The colours of the list views, [light, dark]. Three surface tones do the grouping (rail, plate, hi); any other colour is a state: you, run, red. cap: a key's top, wall: its side; p*: the yellow key.
export const COLORS = {
  rail: ["#d7dad5", "#1e201e"], plate: ["#e6e8e4", "#272a27"], hi: ["#f6f7f4", "#323632"], hov: ["#edefeb", "#2d302d"], tone: ["#dee1dc", "#3a3e3a"], tone2: ["#d2d6d0", "#454a45"], line: ["#ced2cc", "#393d39"], edge: ["#777e79", "#8b928c"], off: ["#aab1ab", "#565c57"], pipe: ["#69706b", "#959c96"],
  ink: ["#191b1a", "#eef0eb"], mid: ["#383c39", "#cdd1cb"], mute: ["#525854", "#abb1ab"],
  you: ["#ffc91f", "#ffc91f"], youl: ["#8f6800", "#ffc91f"], yout: ["#6d5000", "#ffd047"], run: ["#1c8657", "#4cc487"], runt: ["#0a5f40", "#74dca7"], red: ["#b3251a", "#ff705c"],
  cap: ["#fdfdfb", "#4e544e"], caph: ["#ffffff", "#5a605a"], wall: ["#949b95", "#101110"], capt: ["#191b1a", "#f4f5f1"], pcap: ["#ffc91f", "#f5c01c"], pcaph: ["#ffd64f", "#ffcf3a"], pwall: ["#a87f00", "#7d5e00"], pt: ["#191b1a", "#17150c"],
  slot: ["#7d847f", "#101110"], focus: ["#0b57c2", "#8dbcff"], shade: ["#191b1a40", "#000000bb"],
  glass: ["#e6e8e499", "#272a27b3"], rim: ["#ffffffb0", "#ffffff24"], shine: ["#ffffff", "#ffffff4d"], veil: ["#191b1a1f", "#ffffff24"], drop: ["#191b1a2e", "#00000059"], // the phone's bars: the plate as a tint, its edge, the light on its top, a chosen part, the shadow
};
// light-dark() needs Chrome 123, Safari 17.5 or Firefox 120. An older browser would drop every colour that uses such a variable, so the light values stand first and the pairs come in an @supports block.
export const themed = (css) => css.replace(/light-dark\(((?:var\([^)]*\)|[^,()])+),(?:var\([^)]*\)|[^()])+\)/g, "$1").replace(/color-scheme:[^;}]+/g, "color-scheme:light") + "\n@supports(color:light-dark(#000,#fff)){" + css + "}";
export const TONES = ["you", "work", "wrap", "stop", "done", "idle"];
export const TONE_LABEL = { you: "Needs you", work: "Working", wrap: "Wrapping up", stop: "Stuck", done: "Done", idle: "Nobody is working" };
// The CSS custom properties web Home writes at :root, from the numbers above: --r-sm..--r-xl, --t-xs..--t-xxl, --s-1..--s-6, and --f-<name> for each colour, which follows color-scheme.
export const cssVars = () => [...Object.entries(RADIUS).map(([k, v]) => `--r-${k}:${v}px`), ...Object.entries(TEXT).map(([k, v]) => `--t-${k}:${v}px`), ...Object.entries(SPACE).map(([k, v]) => `--s-${k}:${v}px`), '--f-body:"Helvetica Neue",Helvetica,Arial,sans-serif', ...Object.entries(COLORS).map(([k, [light, dark]]) => `--f-${k}:light-dark(${light},${dark})`)].join(";");
