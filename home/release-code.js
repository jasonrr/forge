// Checks a typed release code through the engine. The code goes on stdin, never in an argument; five wrong ones in 15 minutes lock it (a script that guesses).
const WINDOW = 15 * 60 * 1000, MAX_WRONG = 5;

export function makeCheck(exec, now = Date.now) {
  let wrong = [];
  return async (code) => {
    if (typeof code !== "string" || code === "" || code.includes("\n")) return "wrong";
    wrong = wrong.filter((t) => now() - t <= WINDOW);
    if (wrong.length >= MAX_WRONG) return "locked";
    let r;
    try { r = await exec("muster", ["release-code", "check"], { input: code + "\n", timeout: 10000 }); } catch { return "failed"; }
    if (r.code === 0) { wrong = []; return "ok"; }
    if (r.code === 2) return "unset";
    if (r.code === 1) { wrong.push(now()); return "wrong"; }
    return "failed";
  };
}
