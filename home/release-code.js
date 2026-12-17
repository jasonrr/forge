// Checks a typed release code through the engine. The code goes on stdin, never in an argument; five wrong ones in 15 minutes lock it (a script that guesses).
const WINDOW = 15 * 60 * 1000, MAX_WRONG = 5;

export function makeCheck(exec, now = Date.now) {
  let wrong = [], inflight = 0;
  return async (code) => {
    if (typeof code !== "string" || code === "" || code.includes("\n")) return "wrong";
    wrong = wrong.filter((t) => now() - t <= WINDOW);
    if (wrong.length + inflight >= MAX_WRONG) return "locked"; // in-flight checks count, so a parallel burst cannot pass the lock
    let r;
    inflight++;
    try { r = await exec("muster", ["release-code", "check"], { input: code + "\n", timeout: 10000 }); } catch { return "failed"; } finally { inflight--; }
    if (r.code === 0) { wrong = []; return "ok"; }
    if (r.code === 2) return "unset";
    if (r.code === 4) return "unreadable";
    if (r.code === 1) { wrong.push(now()); return "wrong"; }
    return "failed";
  };
}
