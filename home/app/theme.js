// Runs before the page is painted: the shell loads it as a plain script in its head, so the theme a person picked is there at the first paint. With none, the CSS follows the system.
try { const t = localStorage.getItem("forge.theme"); if (t === "light" || t === "dark") document.documentElement.dataset.theme = t; } catch { /* storage refused: the system's theme */ }
