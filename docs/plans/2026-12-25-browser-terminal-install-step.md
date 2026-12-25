# Plan: the install script sets up the browser terminal

**Goal:** `bash scripts/install.sh` offers a terminal in the browser as an optional step. On a yes it installs `ttyd`, asks for a password, keeps `ttyd` running, shares it as web Home is shared, and writes its address to `~/.forge/person-terminal`.

**Design:** `docs/decisions/2026-12-25-browser-terminal-install-step.md`

**Branch:** `feat/browser-terminal-install-step`

**Verify the whole feature:** `python3 scripts/install.test.py && bash hooks/glossary.test.sh && bash hooks/standards.test.sh` (about 60 seconds)

**For the person to know:** six points where the design left a gap, and what this plan does.

1. **`-d 3` is added to each `ttyd` line, also in `docs/install.md`.** The design says that the password is never logged, and that the lines are exactly those of the doc. Both cannot be true today. `ttyd` 1.7.7 prints `credential: <the password in base64>` each time it starts (seen here with a false password), and launchd saves that in the log. With `-d 3` the line is gone (also seen here). A machine that was set up by hand without `-d 3` can hold the password in its log.
2. **When the multiplexer that starts new work has no link (Orca, Rex),** the part serves the first picked multiplexer that has one. The design asks the question in this case, so a yes must do something.
3. **The check asks for more than the design's four points.** It reads "done" only when all of these are also true: the script and the launchd agent on disk are exactly what this part writes, the `ttyd` process runs, and the address is the right one and is shared. With the four points only, a script made by hand without `-O` or `-c` stays, and so does a phone link that opens nothing. A script that you wrote yourself is replaced.
4. **A `ttyd` that you started by hand must stop first.** If it holds the port, the new one exits at once. The script then says "failed", names the port and the log, and does not write the link.
5. **The launchd agent gets `LANG=en_US.UTF-8`.** launchd gives no language setting. The tmux manual says that tmux then draws `_` for each character that is not plain ASCII. The part also empties the agent's log before each start, because an old log can hold the password (point 1).
6. **After a change of multiplexer, the old line stays in `~/.forge/person-terminal`.** The design says that other lines stay, so this plan keeps them. The old link then opens nothing until you serve that multiplexer by hand or delete its line.

**Needed, or there already?** Needed: `docs/install.md` gives these steps by hand only, and nothing in the repository runs them. What was looked at:

| Option | Fit | Cost to keep |
|---|---|---|
| One more `Part` in `scripts/install.py` (chosen) | Uses the parts, the questions, `plist()`, the launchd steps of `timers_act` and the tailnet commands that are there | About 190 lines, held by tests. No new package for forge. |
| `brew services start ttyd` | Not enough. The `ttyd` formula (1.7.7) has no service, so there is nothing for it to start, and nowhere to put the flags of each multiplexer. | Low, but it does not do the job |
| A terminal of forge's own, or another web terminal | The approved design `docs/decisions/2026-12-25-person-runs-a-command.md` refuses the first and chose `ttyd` (MIT license) | High |

**Decisions followed:** `docs/decisions/2026-12-25-person-runs-a-command.md` (the `ttyd` lines and why each flag is there), `docs/decisions/2026-12-14-install-script.md` (parts, one yes, `Machine`), `docs/decisions/2026-12-21-split-show.md` (the optional part `show`). `2026-12-14` says "No Homebrew"; the new design asks for `brew install ttyd`, as the tmux and Rex parts already do.

**Lessons followed:** from `docs/learnings/releases-and-github.md`, "a done check over a set tests every member" and "a rerun with no flag keeps the value the config already holds". From `docs/learnings/plans-and-reviews.md`, read the fixture before you write a test step, put `bash hooks/glossary.test.sh` in the Verify of a change that adds text, and prove each Verify.

**Proof:** the code below ran in a scratch copy of this branch, task by task. The new tests fail before each task. After Task 3 all 190 tests of `scripts/install.test.py` pass. Each new check was also taken out of the code, one at a time, and a test failed each time. A real `ttyd` 1.7.7 that cannot take its port exits with code 1, and so the process check sees it. Not run here, because this run has no network and no terminal: `brew install ttyd`, `launchctl`, `tailscale serve`, and tmux in the browser. The last section says what to look at on a real machine.

## Task 1
**Give the installer a file mode, a hidden question and one way to load a launchd agent**

- **Exists because:** without it the password file is readable by other users for a moment (`write_text` then `chmod`), the password shows on the screen, and the launchd load loop is copied a second time.
- **Model:** `haiku`
- **Files:** `scripts/install.py`, `scripts/install.test.py`
- **Interfaces, given to later tasks:** `Machine.write(path, text, mode=None)`; `Questions.password(message)`; `load_agent(m, label, text)`, which writes the plist, stops the old agent, waits, loads the new one and returns whether it loaded. In the test file: `Fake.modes` (path to mode) and `Script.password(message)`.
- **Pattern:** `Questions.text` for the question. `load_agent` is the body of the loop in `timers_act`, moved.
- **Rules for this task:** Python 3.9 syntax and the standard library only (`questionary` is imported only inside `class Questions`). `scripts/install.py` touches the machine only through `class Machine`, and `scripts/install.test.py` passes the stand-in `Fake` for it. No AI attribution in a commit message. Use no word that `hooks/glossary.test.sh` refuses.

**Step 1: the failing tests.** Change `scripts/install.test.py`. The block is a normal diff against the file as this task finds it. Save it to a file and run `git apply <file>`, or make the same edit by hand.

```diff
--- a/scripts/install.test.py
+++ b/scripts/install.test.py
@@ -40,6 +40,7 @@ class Fake:
         self.primary_root = self.root
         self.bins, self.runs, self.files, self.links = set(bins), dict(runs or {}), dict(files or {}), dict(links or {})
         self.calls, self.effects, self.broken, self.sums, self.environ, self.memo = [], {}, set(), {}, {}, {}
+        self.modes = {}
 
     def which(self, name):
         return "/bin/" + name if name in self.bins else None
@@ -76,8 +77,8 @@ class Fake:
             return REQUIREMENTS.read_text()
         return None
 
-    def write(self, path, text):
-        self.files[str(path)] = text
+    def write(self, path, text, mode=None):
+        self.files[str(path)], self.modes[str(path)] = text, mode
 
     def exists(self, path):
         return str(path) in self.files or str(path) in self.links
@@ -125,6 +126,9 @@ class Script:
     def text(self, message, default=""):
         return self._next(message)
 
+    def password(self, message):
+        return self._next(message)
+
     def select(self, message, choices, default):
         return self._next(message)
 
@@ -966,6 +970,73 @@ def timers_act_writes_three():
     assert len(booted) == 3, m.calls
 
 
+@test
+def machine_writes_a_file_with_its_mode():
+    m = object.__new__(install.Machine)
+    with tempfile.TemporaryDirectory() as folder:
+        path = Path(folder) / "new" / "credential"
+        m.write(path, "one", 0o600)
+        assert path.read_text() == "one" and path.stat().st_mode & 0o777 == 0o600, oct(path.stat().st_mode)
+        path.chmod(0o644)  # an old file with a wider mode
+        m.write(path, "2", 0o600)
+        assert path.read_text() == "2" and path.stat().st_mode & 0o777 == 0o600, oct(path.stat().st_mode)
+        m.write(path, "#!/bin/sh\n", 0o700)
+        assert path.stat().st_mode & 0o777 == 0o700, oct(path.stat().st_mode)
+        plain = Path(folder) / "plain"
+        m.write(plain, "text")
+        assert plain.read_text() == "text"
+
+
+@test
+def questions_ask_for_a_password_with_the_hidden_prompt():
+    class Asked:
+        def __init__(self, answer):
+            self.answer = answer
+
+        def ask(self):
+            return self.answer
+
+    class Hidden:  # questionary, with the hidden prompt only: any other question raises AttributeError
+        answer = "secret"
+
+        def password(self, message):
+            self.message = message
+            return Asked(self.answer)
+
+    questions = object.__new__(install.Questions)
+    questions.q = Hidden()
+    assert questions.password("A password") == "secret" and questions.q.message == "A password"
+    questions.q.answer = None  # Ctrl-C
+    try:
+        questions.password("A password")
+    except KeyboardInterrupt:
+        return
+    raise AssertionError("Ctrl-C did not stop the script")
+
+
+@test
+def load_agent_waits_for_the_old_one_to_stop():
+    m, target = Fake(), "gui/501/com.x.y"
+    m.runs[("launchctl", "print", target)] = (0, "")  # the old agent runs until the second look
+    m.ok(("launchctl", "bootstrap"))
+    looks = []
+
+    def look(fake, argv):
+        looks.append(argv)
+        if len(looks) == 2:
+            fake.runs[("launchctl", "print", target)] = (1, "")
+
+    m.effects[("launchctl", "print", target)] = look
+    with no_pause():
+        assert install.load_agent(m, "com.x.y", "the plist") is True
+    path = "/h/Library/LaunchAgents/com.x.y.plist"
+    assert m.files[path] == "the plist", m.files
+    assert [argv[1] for argv in calls_of(m, "run", "launchctl")] == ["bootout", "print", "print", "bootstrap"], m.calls
+    m.runs[("launchctl", "bootstrap")] = (5, "")
+    with no_pause():
+        assert install.load_agent(m, "com.x.y", "the plist") is False
+
+
 @test
 def last_check_codes():
     busy = "tick is busy; settings were not checked"
```

Run `python3 scripts/install.test.py machine_writes_a_file_with_its_mode`. It fails with a `TypeError` (`write` takes no mode).

**Step 2: the code.** Change `scripts/install.py`. The block is a normal diff against the file as this task finds it. Save it to a file and run `git apply <file>`, or make the same edit by hand.

```diff
--- a/scripts/install.py
+++ b/scripts/install.py
@@ -90,10 +90,16 @@ class Machine:
         except (OSError, UnicodeDecodeError):
             return None
 
-    def write(self, path, text):
-        """Write the file, making its folders."""
+    def write(self, path, text, mode=None):
+        """Write the file, making its folders. With a mode, the file has that mode before the text is in it."""
         Path(path).parent.mkdir(parents=True, exist_ok=True)
-        Path(path).write_text(text)
+        if mode is None:
+            Path(path).write_text(text)
+            return
+        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
+        with os.fdopen(fd, "w") as file:
+            os.fchmod(fd, mode)  # the file can be an old one with a wider mode
+            file.write(text)
 
     def exists(self, path):
         """Whether anything is at path."""
@@ -157,7 +163,7 @@ class Machine:
 
 
 class Questions:
-    """The questions, through questionary. Tests pass an object with the same four methods instead."""
+    """The questions, through questionary. Tests pass an object with the same five methods instead."""
 
     def __init__(self):
         import questionary
@@ -174,6 +180,10 @@ class Questions:
     def text(self, message, default=""):
         return self._answer(self.q.text(message, default=default))
 
+    def password(self, message):
+        """A question whose answer is not shown."""
+        return self._answer(self.q.password(message))
+
     def select(self, message, choices, default):
         items = [self.q.Choice(title=label, value=value) for value, label in choices]
         values = [value for value, _ in choices]
@@ -790,19 +800,21 @@ def timer_plist(m, label, command, every):
     return plist(label, [m.which("muster"), command], env, extra)
 
 
+def load_agent(m, label, text):
+    """Write a launchd agent's plist and load it, as scripts/install-home.sh loads com.forge.home; whether it loaded."""
+    path, target = agent_plist(m, label), "gui/%d/%s" % (m.uid, label)
+    m.write(path, text)
+    m.run(["launchctl", "bootout", target])
+    for _ in range(10):
+        if m.run(["launchctl", "print", target])[0] != 0:
+            break
+        pause(0.3)
+    return m.run(["launchctl", "bootstrap", "gui/%d" % m.uid, str(path)])[0] == 0
+
+
 def timers_act(m, a, ask):
-    """Write and load the three timers, as scripts/install-home.sh loads com.forge.home."""
-    for label, command, every in TIMERS:
-        path, target = agent_plist(m, label), "gui/%d/%s" % (m.uid, label)
-        m.write(path, timer_plist(m, label, command, every))
-        m.run(["launchctl", "bootout", target])
-        for _ in range(10):
-            if m.run(["launchctl", "print", target])[0] != 0:
-                break
-            pause(0.3)
-        if m.run(["launchctl", "bootstrap", "gui/%d" % m.uid, str(path)])[0] != 0:
-            return False
-    return True
+    """Write and load the three timers."""
+    return all(load_agent(m, label, timer_plist(m, label, command, every)) for label, command, every in TIMERS)
 
 
 def forge_check(m, a):
```

`timers_act` must act as before: the test `timers_act_writes_three` stays as it is and passes.

**Verify:** `python3 scripts/install.test.py && bash hooks/glossary.test.sh`

## Task 2
**Add the part that sets up the terminal in the browser**

- **Exists because:** the person must write the `ttyd` line by hand today, and a wrong line lets another web page type into every terminal.
- **Model:** `sonnet`
- **Files:** `scripts/install.py`, `scripts/install.test.py`, `docs/install.md` (only the three `ttyd` lines of the table and one sentence about `-d 3`)
- **Interfaces, taken (they are in the code now):** `Machine.write(path, text, mode=None)`; the ask seam's `password(message)`; `load_agent(m, label, text)`; `plist(label, args, env, extra)`; `agent_plist(m, label)`; `pause(seconds)`; `home_arg(m, flag)`; `tailnet_check(m, a)`. In the test file: `Fake.modes`, `Script`, `no_pause()`, `printed()`, `calls_of()`, `parts()`, `find()`, `FULL_PLIST`, `home_plist()`.
- **Interfaces, given:** in the test file `RUNNING` (what `launchctl print` says of a running agent) and `served` (the stand-in for `tailscale serve --bg`); in the script `TERMINALS`; `TERMINAL_AGENT`; the part with key `terminal`, which runs when `a["terminal"]` is true and a picked multiplexer is in `TERMINALS`. Nothing asks the question yet, so the part stays off until the next task.
- **Pattern:** the optional part `show` (`show_wanted`, `show_check`, `show_act`), `timer_plist` for the plist, and `tailnet_check` and `tailnet_act` for the share.
- **Rules for this task:** Python 3.9 syntax and the standard library only (`questionary` is imported only inside `class Questions`). `scripts/install.py` touches the machine only through `class Machine`, and `scripts/install.test.py` passes the stand-in `Fake` for it. No AI attribution in a commit message. Use no word that `hooks/glossary.test.sh` refuses.

What the part must do, in this order. It stops at the first step that fails and prints which one:

1. Install `ttyd` with `brew install ttyd` when it is not on the PATH. With no `brew` either, the check says "cannot" and gives the reason.
2. Ask for the password, and write `forge:<password>` to `~/.forge/person-terminal-credential` with mode 0600. The text of a file that is there and not empty is kept, nothing is asked, and its mode becomes 0600. An empty file counts as not there, because the script would wait on it without end.
3. Write `~/.forge/person-terminal.sh` with mode 0700. It waits for the credential file, then becomes `ttyd`.
4. Empty the log `~/Library/Logs/forge-person-terminal.log`. Write and load the launchd agent `com.forge.person-terminal`, with `LANG` set to `en_US.UTF-8`. Then look at the process five times, one second apart. If it does not run at each look, stop the agent, say which port and which log, and fail. `launchctl bootstrap` also succeeds when `ttyd` exits at once, for example because another `ttyd` holds the port.
5. Share the port with `tailscale serve` when web Home is wanted and has Tailscale logins, unless `tailscale serve status` shows `https://<name>:<port>`. The test looks at the outside address only: a line `proxy http://127.0.0.1:<port>` can belong to another outside port.
6. Write the multiplexer's line in `~/.forge/person-terminal`, and keep the other lines.

The check reads "done" only when all of these are true:

- `ttyd` is on the PATH, and the credential file is there and not empty.
- `~/.forge/person-terminal.sh` is the whole text of `terminal_script(m, key)`, and the agent's plist is the whole text of `terminal_plist(m)`. Only the value of PATH may differ. So a script made by hand, or one for another multiplexer, reads "missing" and is written again.
- `launchctl print` says `state = running`.
- `~/.forge/person-terminal` has one line for this multiplexer, with the address that step 6 writes now. If that is an `https://` address, `tailscale serve status` shows the port. So web Home shared later, or a share that was removed, reads "missing".

The security controls are `-O`, `-c` and the one-argument `sh -c '… "$1"' sh` form. `-d 3` keeps the password out of the log: with no `-d`, `ttyd` 1.7.7 prints it in base64 at each start. Never drop one of them. `TERMINAL_LINES` in the test holds each full line, and `terminal_lines_are_those_of_the_manual` holds them equal to `docs/install.md`.

**Step 1: the failing tests.** Change `scripts/install.test.py`. The block is a normal diff against the file as this task finds it. Save it to a file and run `git apply <file>`, or make the same edit by hand.

```diff
--- a/scripts/install.test.py
+++ b/scripts/install.test.py
@@ -1207,6 +1207,285 @@ def main_with_tailnet_cannot():
     assert not [q for q in ask.asked if q.startswith("Do these")], ask.asked
 
 
+TERMINAL_FILE, TERMINAL_CREDENTIAL = "/h/.forge/person-terminal", "/h/.forge/person-terminal-credential"
+TERMINAL_SCRIPT = "/h/.forge/person-terminal.sh"
+TERMINAL_PLIST = "/h/Library/LaunchAgents/com.forge.person-terminal.plist"
+TERMINAL_PRINT = ("launchctl", "print", "gui/501/com.forge.person-terminal")
+TERMINAL_LOG = "/h/Library/Logs/forge-person-terminal.log"
+RUNNING, WAITING = (0, "\tstate = running\n"), (0, "\tstate = spawn scheduled\n")  # of launchctl print
+TERMINAL_ANSWERS = {"agents": ["claude"], "multiplexers": ["herdr-core"], "starts": "herdr-core", "home": False,
+                    "sandboxed": False, "terminal": True}
+TERMINAL_LINES = {  # the security controls: -O, -c, and one argument after sh -c
+    "herdr-core": """exec ttyd -W -O -a -d 3 -c "$(cat /h/.forge/person-terminal-credential)" -i 127.0.0.1 -p 7681 """
+                  """sh -c 'exec hc attach -- "$1"' sh""",
+    "tmux": """exec env -u TMUX ttyd -W -O -a -d 3 -c "$(cat /h/.forge/person-terminal-credential)" -i 127.0.0.1 """
+            """-p 7682 sh -c 'exec tmux attach -t "$1"' sh""",
+    "herdr": """exec ttyd -W -O -d 3 -c "$(cat /h/.forge/person-terminal-credential)" -i 127.0.0.1 -p 7683 herdr""",
+}
+
+
+def terminal_answers(key, **more):
+    """The answers with this one multiplexer."""
+    return dict(TERMINAL_ANSWERS, multiplexers=[key], starts=key, **more)
+
+
+def served(fake, argv):
+    """tailscale serve --bg --https=<port>: the port now shows in tailscale serve status."""
+    status = ("tailscale", "serve", "status")
+    port = argv[3].split("=")[1]
+    line = "https://mac.tail.ts.net:%s (tailnet only)\n|-- / proxy %s\n" % (port, argv[4])
+    fake.runs[status] = (0, fake.runs.get(status, (0, ""))[1] + line)
+
+
+def terminal_machine(bins=("brew",), files=None, runs=None):
+    """A Fake where brew installs ttyd, launchctl loads the agent and tailscale shares."""
+    m = Fake(bins=bins, files=files, runs=runs)
+    m.ok(("brew", "install"), ("launchctl", "bootstrap"), ("tailscale", "serve", "--bg"))
+    m.effects[("brew", "install", "ttyd")] = lambda fake, argv: fake.bins.add("ttyd")
+    m.effects[("launchctl", "bootstrap")] = lambda fake, argv: fake.runs.update({TERMINAL_PRINT: RUNNING})
+    m.effects[("launchctl", "bootout")] = lambda fake, argv: fake.runs.pop(TERMINAL_PRINT, None)
+    m.effects[("tailscale", "serve", "--bg")] = served
+    return m
+
+
+def terminal_act(m, a, ask):
+    """Run the part's act with no pause: (its result, what it printed)."""
+    with no_pause():
+        return printed(lambda: find("terminal").act(m, a, ask))
+
+
+@test
+def terminal_part_serves_the_multiplexer_that_starts_work():
+    def key(multiplexers, starts, terminal=True):
+        a = dict(TERMINAL_ANSWERS, multiplexers=multiplexers, starts=starts, terminal=terminal)
+        return install.terminal_key(a) if find("terminal").when(a) else None
+
+    assert key(["herdr-core", "tmux"], "tmux") == "tmux" and key(["herdr"], "herdr") == "herdr"
+    assert key(["orca", "tmux"], "orca") == "tmux"  # Orca has no link: the first picked one that has
+    assert key(["orca", "rex"], "orca") is None and key(["tmux"], "tmux", terminal=False) is None
+    assert not find("terminal").when({k: v for k, v in TERMINAL_ANSWERS.items() if k != "terminal"})
+    keys = [part.key for part in install.PARTS]
+    assert keys.index("terminal") > max(keys.index("home"), keys.index("tailnet")), keys
+
+
+@test
+def terminal_act_sets_up_each_multiplexer():
+    for key, name, port in (("herdr-core", "herdr-app", 7681), ("tmux", "tmux", 7682), ("herdr", "herdr", 7683)):
+        m, a, ask = terminal_machine(), terminal_answers(key), Script("s&cret pass")
+        assert find("terminal").check(m, a) == ("missing", "Terminal in the browser (%s, port %d)" % (name, port))
+        worked, out = terminal_act(m, a, ask)
+        assert worked is True and find("terminal").check(m, a)[0] == "done", (key, out)
+        assert m.files[TERMINAL_SCRIPT].splitlines()[-1] == TERMINAL_LINES[key], m.files[TERMINAL_SCRIPT]
+        assert "until [ -s /h/.forge/person-terminal-credential ]; do" in m.files[TERMINAL_SCRIPT]
+        assert m.files[TERMINAL_CREDENTIAL] == "forge:s&cret pass\n", m.files
+        assert m.modes[TERMINAL_CREDENTIAL] == 0o600 and m.modes[TERMINAL_SCRIPT] == 0o700, m.modes
+        assert m.files[TERMINAL_FILE] == "%s http://127.0.0.1:%d\n" % (name, port), m.files
+        # The password is in its own file only: not printed, not in a command, not in another file.
+        others = [text for path, text in m.files.items() if path != TERMINAL_CREDENTIAL]
+        assert not [text for text in others + [out, repr(m.calls)] if "cret pass" in text], (others, out, m.calls)
+        steps = [argv[:2] for argv in calls_of(m, "run") if argv[:2] != ("launchctl", "print")]
+        assert steps == [("brew", "install"), ("launchctl", "bootout"), ("launchctl", "bootstrap")], steps
+
+
+@test
+def terminal_plist_runs_the_script_and_keeps_it_running():
+    m = terminal_machine()
+    terminal_act(m, TERMINAL_ANSWERS, Script("pw"))
+    agent = plistlib.loads(m.files[TERMINAL_PLIST].encode())
+    assert agent["Label"] == "com.forge.person-terminal" and agent["RunAtLoad"] is agent["KeepAlive"] is True, agent
+    assert agent["ProgramArguments"] == ["/bin/sh", TERMINAL_SCRIPT], agent
+    assert agent["EnvironmentVariables"] == {"PATH": os.environ["PATH"], "HOME": "/h",
+                                             "LANG": "en_US.UTF-8"}, agent  # no UTF-8 here: tmux draws _ for it
+    assert agent["StandardOutPath"] == agent["StandardErrorPath"] == TERMINAL_LOG, agent
+
+
+@test
+def terminal_lines_are_those_of_the_manual():
+    manual = (Path(__file__).resolve().parent / "../docs/install.md").read_text()
+    for _, _, line in install.TERMINALS.values():
+        assert "`" + line.replace('"$(cat FILE)"', "forge:<password>") + "`" in manual, line
+
+
+@test
+def terminal_script_gives_ttyd_the_password_from_the_file():
+    with tempfile.TemporaryDirectory() as folder:
+        home, bins = Path(folder) / "a home", Path(folder) / "bin"
+        (home / ".forge").mkdir(parents=True)
+        bins.mkdir()
+        (bins / "ttyd").write_text('#!/bin/sh\nfor arg; do printf "%s\\n" "$arg"; done\n')
+        (bins / "ttyd").chmod(0o755)
+        m = Fake()
+        m.home = home
+        (home / ".forge/person-terminal-credential").write_text("forge:a 'b' \"c\" $HOME `d`\n")
+        ends = {"herdr-core": ["sh", "-c", 'exec hc attach -- "$1"', "sh"],
+                "tmux": ["sh", "-c", 'exec tmux attach -t "$1"', "sh"], "herdr": ["herdr"]}
+        for key, end in ends.items():
+            script = home / ".forge/person-terminal.sh"
+            script.write_text(install.terminal_script(m, key))
+            done = subprocess.run(["/bin/sh", str(script)], env={"PATH": "%s:/usr/bin:/bin" % bins, "TMUX": "x"},
+                                  capture_output=True, text=True, timeout=20)
+            args = done.stdout.splitlines()
+            assert "-O" in args and args[args.index("-c") + 1] == "forge:a 'b' \"c\" $HOME `d`", (done, key)
+            assert args[args.index("-i") + 1] == "127.0.0.1" and args[args.index("-p") + 2:] == end, (args, key)
+
+
+@test
+def terminal_credential_that_is_there_is_kept():
+    m, ask = terminal_machine(bins=("ttyd",), files={TERMINAL_CREDENTIAL: "forge:mine\n"}), Script()
+    assert terminal_act(m, TERMINAL_ANSWERS, ask)[0] is True
+    assert ask.asked == [] and m.files[TERMINAL_CREDENTIAL] == "forge:mine\n", (ask.asked, m.files)
+    assert m.modes[TERMINAL_CREDENTIAL] == 0o600, m.modes  # a file made by hand can have a wider mode
+    assert calls_of(m, "run", "brew") == [], m.calls
+    m, ask = terminal_machine(files={TERMINAL_CREDENTIAL: ""}), Script("", "  ", "pw")  # empty: ttyd would wait for ever
+    worked, out = terminal_act(m, TERMINAL_ANSWERS, ask)
+    assert worked is True and out.count("Type a password.") == 2, out
+    assert m.files[TERMINAL_CREDENTIAL] == "forge:pw\n", m.files
+
+
+@test
+def terminal_check_wants_every_piece():
+    m = terminal_machine()
+    terminal_act(m, TERMINAL_ANSWERS, Script("pw"))
+    check = find("terminal").check
+    assert check(m, TERMINAL_ANSWERS)[0] == "done"
+    assert check(m, terminal_answers("tmux"))[0] == "missing"
+    for path in (TERMINAL_CREDENTIAL, TERMINAL_FILE, TERMINAL_SCRIPT, TERMINAL_PLIST):
+        text = m.files.pop(path)
+        assert check(m, TERMINAL_ANSWERS)[0] == "missing", path
+        m.files[path] = text
+    # Both multiplexers have a line, and ttyd runs for tmux: the desktop app's terminal is not there.
+    m.files[TERMINAL_FILE] += "tmux http://127.0.0.1:7682\n"
+    m.files[TERMINAL_SCRIPT] = install.terminal_script(m, "tmux")
+    assert check(m, TERMINAL_ANSWERS)[0] == "missing" and check(m, terminal_answers("tmux"))[0] == "done"
+    for state in ((1, ""), WAITING):  # not loaded; loaded, but ttyd exits each time
+        m.runs[TERMINAL_PRINT] = state
+        assert check(m, terminal_answers("tmux"))[0] == "missing", state
+    m.runs[TERMINAL_PRINT] = RUNNING
+    m.bins.discard("ttyd")
+    assert check(m, terminal_answers("tmux"))[0] == "missing"
+
+
+@test
+def terminal_replaces_a_script_or_agent_that_is_not_its_own():
+    def rewritten(path, text):
+        m = terminal_machine()
+        terminal_act(m, TERMINAL_ANSWERS, Script("pw"))
+        safe, m.calls = m.files[path], []
+        m.files[path], m.files[TERMINAL_LOG] = text(safe), "credential: Zm9yZ2U6cHc=\n"
+        assert find("terminal").check(m, TERMINAL_ANSWERS)[0] == "missing", m.files[path]
+        assert terminal_act(m, TERMINAL_ANSWERS, Script())[0] is True
+        assert m.files[path] == safe and find("terminal").check(m, TERMINAL_ANSWERS)[0] == "done", m.files[path]
+        assert calls_of(m, "run", "launchctl", "bootout") and calls_of(m, "run", "launchctl", "bootstrap"), m.calls
+        assert m.files[TERMINAL_LOG] == "", m.files[TERMINAL_LOG]  # the old password is gone from the log
+
+    rewritten(TERMINAL_SCRIPT, lambda safe: "#!/bin/sh\nexec ttyd -W -a -p 7681 hc attach\n")  # made by hand
+    for part in (" -O", ' -c "$(cat /h/.forge/person-terminal-credential)"', " -d 3", " -i 127.0.0.1"):
+        assert part in TERMINAL_LINES["herdr-core"], part
+        rewritten(TERMINAL_SCRIPT, lambda safe: safe.replace(part, ""))
+    rewritten(TERMINAL_PLIST, lambda safe: safe.replace("<key>LANG</key><string>en_US.UTF-8</string>\n", ""))
+    m = terminal_machine()
+    terminal_act(m, TERMINAL_ANSWERS, Script("pw"))
+    with patch.dict(os.environ, {"PATH": "/another/shell"}):  # another PATH is no reason to start it again
+        assert find("terminal").check(m, TERMINAL_ANSWERS)[0] == "done"
+
+
+@test
+def terminal_fails_when_ttyd_does_not_stay_running():
+    for good_looks in (0, 3):  # an older ttyd holds the port: this one exits at once, or a little later
+        m, looks = terminal_machine(), []
+
+        def look(fake, argv):
+            if TERMINAL_PRINT in fake.runs:
+                looks.append(argv)
+                fake.runs[TERMINAL_PRINT] = RUNNING if len(looks) <= good_looks else WAITING
+
+        m.effects[TERMINAL_PRINT] = look
+        worked, out = terminal_act(m, TERMINAL_ANSWERS, Script("pw"))
+        assert worked is False and TERMINAL_LOG in out and "port 7681" in out and "pw" not in out, out
+        assert TERMINAL_FILE not in m.files and TERMINAL_PRINT not in m.runs, (m.files, m.runs)  # stopped, no link
+        assert find("terminal").check(m, TERMINAL_ANSWERS)[0] == "missing"
+
+
+@test
+def terminal_cannot_with_no_brew():
+    state, detail = find("terminal").check(Fake(), TERMINAL_ANSWERS)
+    assert state == "cannot" and "brew is not on the PATH" in detail, detail
+    with parts(find("terminal")):
+        left, out = printed(lambda: install.work(Fake(), TERMINAL_ANSWERS, Script(), print))
+    assert left == set() and "cannot: " + detail in out, (left, out)  # optional: it does not fail the install
+
+
+TERMINAL_SHARE = ("tailscale", "serve", "--bg", "--https=7681", "http://127.0.0.1:7681")
+
+
+@test
+def terminal_is_shared_as_web_home_is():
+    def act(files, status="", home=True, bins=("brew", "tailscale")):
+        m = terminal_machine(bins=bins, files=files, runs={("tailscale", "serve", "status"): (0, status)})
+        assert terminal_act(m, dict(TERMINAL_ANSWERS, home=home), Script("pw"))[0] is True
+        return m.files[TERMINAL_FILE], calls_of(m, "run", "tailscale", "serve", "--bg")
+
+    shared, local = "herdr-app https://mac.tail.ts.net:7681\n", "herdr-app http://127.0.0.1:7681\n"
+    assert act({HOME_PLIST: FULL_PLIST}) == (shared, [TERMINAL_SHARE])
+    there = "https://mac.tail.ts.net:7681 (tailnet only)\n|-- / proxy http://127.0.0.1:7681\n"
+    assert act({HOME_PLIST: FULL_PLIST}, there) == (shared, [])
+    # Another outside port that leads to 7681 does not share https://…:7681.
+    other = "https://mac.tail.ts.net:8443 (tailnet only)\n|-- / proxy http://127.0.0.1:7681\n"
+    assert act({HOME_PLIST: FULL_PLIST}, other) == (shared, [TERMINAL_SHARE])
+    assert act({HOME_PLIST: home_plist("--port", "8801")}) == (local, [])  # no Tailscale logins
+    assert act({HOME_PLIST: FULL_PLIST}, home=False) == (local, [])
+    assert act({HOME_PLIST: FULL_PLIST}, bins=("brew",)) == (local, [])
+
+
+@test
+def terminal_check_follows_the_share():
+    status, a = ("tailscale", "serve", "status"), dict(TERMINAL_ANSWERS, home=True)
+    shared, local = "herdr-app https://mac.tail.ts.net:7681\n", "herdr-app http://127.0.0.1:7681\n"
+    m = terminal_machine(bins=("brew", "tailscale"))  # web Home is not shared yet
+    terminal_act(m, a, Script("pw"))
+    assert m.files[TERMINAL_FILE] == local and find("terminal").check(m, a)[0] == "done", m.files
+    m.files[HOME_PLIST] = FULL_PLIST  # now it is
+    assert find("terminal").check(m, a)[0] == "missing"
+    assert terminal_act(m, a, Script())[0] is True
+    assert m.files[TERMINAL_FILE] == shared and find("terminal").check(m, a)[0] == "done", m.files
+    m.runs[status], m.calls = (0, "No serve config\n"), []  # the person removed the share
+    assert find("terminal").check(m, a)[0] == "missing"
+    assert terminal_act(m, a, Script())[0] is True
+    assert calls_of(m, "run", "tailscale", "serve", "--bg") == [TERMINAL_SHARE], m.calls
+    assert find("terminal").check(m, a)[0] == "done"
+    m.files[TERMINAL_FILE] = shared + local  # two lines for one multiplexer
+    assert find("terminal").check(m, a)[0] == "missing"
+
+
+@test
+def terminal_address_keeps_the_other_lines():
+    old = "tmux https://mac:7682\nherdr-app https://old:8443\nherdr http://127.0.0.1:7683\n"
+    m = terminal_machine(files={TERMINAL_FILE: old})
+    assert terminal_act(m, TERMINAL_ANSWERS, Script("pw"))[0] is True
+    assert m.files[TERMINAL_FILE] == ("tmux https://mac:7682\nherdr http://127.0.0.1:7683\n"
+                                      "herdr-app http://127.0.0.1:7681\n"), m.files[TERMINAL_FILE]
+
+
+@test
+def terminal_stops_at_the_first_step_that_fails():
+    def fails(prefix, files=None):
+        m = terminal_machine(bins=("brew", "tailscale"), files=files or {HOME_PLIST: FULL_PLIST})
+        m.runs[prefix] = (1, "")
+        m.effects.pop(prefix, None)
+        worked, out = terminal_act(m, dict(TERMINAL_ANSWERS, home=True), Script("pw"))
+        assert worked is False and TERMINAL_FILE not in m.files, (prefix, m.files)
+        return m, out
+
+    m, out = fails(("brew", "install", "ttyd"))
+    assert "brew install ttyd failed" in out and TERMINAL_CREDENTIAL not in m.files, (out, m.files)
+    m, out = fails(("launchctl", "bootstrap"))
+    assert "launchctl could not start" in out and calls_of(m, "run", "tailscale") == [], (out, m.calls)
+    _, out = fails(("tailscale", "serve", "--bg"))
+    assert "tailscale serve could not share port 7681" in out, out
+    m, out = fails(("none",), {HOME_PLIST: home_plist("--allow", "me@example.com")})
+    assert "tailnet name" in out and calls_of(m, "run", "tailscale", "serve", "--bg") == [], (out, m.calls)
+
+
 @test
 def srt_part():
     assert find("srt").check(Fake(bins=("srt",)), {}) == ("done", "srt, for Sandboxed runs")
```

Run `python3 scripts/install.test.py terminal_act_sets_up_each_multiplexer`. It fails with `StopIteration` (there is no such part).

**Step 2: the code.** Change `scripts/install.py`. The block is a normal diff against the file as this task finds it. Save it to a file and run `git apply <file>`, or make the same edit by hand.

```diff
--- a/scripts/install.py
+++ b/scripts/install.py
@@ -12,6 +12,7 @@ import hashlib
 import json
 import os
 import re
+import shlex
 import shutil
 import subprocess
 import sys
@@ -921,6 +922,11 @@ def home_links(m):
     return [args[i + 1] for i, v in enumerate(args[:-1]) if v == "--link"]
 
 
+def tailnet_name(m):
+    """This machine's tailnet name in web Home's arguments, or None."""
+    return home_arg(m, "--name") or urlparse(home_arg(m, "--origin") or "").hostname
+
+
 def home_check(m, a):
     """Web Home loaded in launchd; the detail says its port and where it opens agents."""
     if m.run(["launchctl", "print", "gui/%d/com.forge.home" % m.uid])[0] != 0:
@@ -938,7 +944,7 @@ def home_act(m, a, ask):
         allow = ask.text("Tailscale login that may open web Home from your other devices (blank: this machine only)")
     if allow:
         args += ["--allow", allow]
-    name = home_arg(m, "--name") or urlparse(home_arg(m, "--origin") or "").hostname
+    name = tailnet_name(m)
     if name:
         args += ["--name", name]
     if home_arg(m, "--port"):
@@ -978,6 +984,158 @@ def tailnet_act(m, a, ask):
     return codes == [0, 0]
 
 
+TERMINAL_AGENT = "com.forge.person-terminal"
+# multiplexer: (its name in ~/.forge/person-terminal, the port, the ttyd line of docs/install.md). FILE is the
+# credential file. -O, -c and the one-argument sh -c form keep other web pages out of the terminals, and -d 3 keeps
+# the password out of the log: with no -d, ttyd prints it in base64 at each start.
+TERMINALS = {
+    "herdr-core": ("herdr-app", 7681, """ttyd -W -O -a -d 3 -c "$(cat FILE)" -i 127.0.0.1 -p 7681 """
+                                      """sh -c 'exec hc attach -- "$1"' sh"""),
+    "tmux": ("tmux", 7682, """env -u TMUX ttyd -W -O -a -d 3 -c "$(cat FILE)" -i 127.0.0.1 -p 7682 """
+                           """sh -c 'exec tmux attach -t "$1"' sh"""),
+    "herdr": ("herdr", 7683, """ttyd -W -O -d 3 -c "$(cat FILE)" -i 127.0.0.1 -p 7683 herdr"""),
+}
+
+
+def terminal_key(a):
+    """The multiplexer the browser terminal opens: the one that starts new work, or the first picked one with a link
+    when that one has none (Orca, Rex). None when no picked multiplexer has a link."""
+    picked = [key for key, _ in MULTIPLEXERS if key in a["multiplexers"] and key in TERMINALS]
+    return a["starts"] if a["starts"] in picked else next(iter(picked), None)
+
+
+def terminal_wanted(a):
+    """The browser terminal question was answered yes, and a picked multiplexer has a link."""
+    return bool(a.get("terminal")) and terminal_key(a) is not None
+
+
+def terminal_paths(m):
+    """The addresses file that the Link lines of multiplexers/*.md read, the credential file and the script."""
+    folder = m.home / ".forge"
+    return folder / "person-terminal", folder / "person-terminal-credential", folder / "person-terminal.sh"
+
+
+def terminal_script(m, key):
+    """The script launchd runs: wait for the credential, then become ttyd."""
+    file = shlex.quote(str(terminal_paths(m)[1]))
+    return ("#!/bin/sh\n"
+            "# The terminal in the browser (docs/install.md). scripts/install.py writes this file.\n"
+            "until [ -s %s ]; do sleep 5; done\n"
+            "exec %s\n") % (file, TERMINALS[key][2].replace("FILE", file))
+
+
+def terminal_log(m):
+    """Where launchd puts what ttyd prints."""
+    return m.home / "Library/Logs/forge-person-terminal.log"
+
+
+def terminal_plist(m):
+    """The launchd agent of the browser terminal. It names the script, never the password. launchd gives no LANG, and
+    without UTF-8 in it tmux draws _ for each character that is not ASCII."""
+    log = escaped(terminal_log(m))
+    extra = ("<key>RunAtLoad</key><true/><key>KeepAlive</key><true/><key>StandardOutPath</key><string>%s</string>"
+             "<key>StandardErrorPath</key><string>%s</string>" % (log, log))
+    return plist(TERMINAL_AGENT, ["/bin/sh", str(terminal_paths(m)[2])],
+                 {"PATH": os.environ["PATH"], "HOME": str(m.home), "LANG": "en_US.UTF-8"}, extra)
+
+
+def terminal_written(m, key):
+    """Whether the script and the launchd agent on disk are, in full, what this part writes: a script made by hand can
+    lack a security flag. Only PATH may differ, because it changes from shell to shell."""
+    def no_path(text):
+        return re.sub(r"(<key>PATH</key><string>)[^<]*", r"\1", text or "")
+
+    return (m.read(terminal_paths(m)[2]) == terminal_script(m, key)
+            and no_path(m.read(agent_plist(m, TERMINAL_AGENT))) == no_path(terminal_plist(m)))
+
+
+def terminal_running(m):
+    """Whether the launchd agent's process runs now. A loaded agent whose ttyd exits at once also prints."""
+    code, text = m.run(["launchctl", "print", "gui/%d/%s" % (m.uid, TERMINAL_AGENT)])
+    return code == 0 and re.search(r"^\s*state = running$", text, re.M) is not None
+
+
+def terminal_address(m, a, port):
+    """Where the link leads: the tailnet when web Home is shared there, else this machine. None with no tailnet name."""
+    if not a["home"] or tailnet_check(m, a)[0] == "cannot":
+        return "http://127.0.0.1:%d" % port
+    name = tailnet_name(m)
+    return "https://%s:%d" % (name, port) if name else None
+
+
+def terminal_shared(m, port):
+    """Whether tailscale serve has this outside port. The line "proxy http://127.0.0.1:<port>" does not count: another
+    outside port can lead there."""
+    return re.search(r"https://\S+:%d\b" % port, m.run(["tailscale", "serve", "status"])[1]) is not None
+
+
+def terminal_check(m, a):
+    """ttyd, the credential, the exact script and agent, a running process, the share, and this multiplexer's address."""
+    key = terminal_key(a)
+    name, port, _ = TERMINALS[key]
+    if not m.which("ttyd") and not m.which("brew"):
+        return "cannot", "Terminal in the browser: ttyd comes from Homebrew, and brew is not on the PATH (https://brew.sh)"
+    addresses, credential, _ = terminal_paths(m)
+    address = terminal_address(m, a, port)
+    lines = [line.split() for line in (m.read(addresses) or "").splitlines()]
+    there = (m.which("ttyd") and m.read(credential) and terminal_written(m, key) and terminal_running(m)
+             and [line for line in lines if line[:1] == [name]] == [[name, address]]
+             and (address.startswith("http://") or terminal_shared(m, port)))
+    return present("Terminal in the browser (%s, port %d)" % (name, port), there)
+
+
+def new_password(ask):
+    """A password from the person, asked again until it is not blank."""
+    while True:
+        password = ask.password("Choose a password for the terminal in the browser (the name to type with it is forge)")
+        if password.strip():
+            return password
+        print("Type a password.")
+
+
+def terminal_stays(m):
+    """Whether the process still runs at each of five looks, one second apart. A ttyd that cannot start exits at once, and
+    launchd waits about ten seconds before it starts it again."""
+    for _ in range(5):
+        pause(1)
+        if not terminal_running(m):
+            return False
+    return True
+
+
+def terminal_act(m, a, ask):
+    """Install ttyd, keep it running with a password the person chooses, share it as web Home is, and write its address."""
+    key = terminal_key(a)
+    name, port, _ = TERMINALS[key]
+    addresses, credential, script = terminal_paths(m)
+    if not m.which("ttyd") and m.run(["brew", "install", "ttyd"], timeout=600)[0] != 0:
+        print("brew install ttyd failed")
+        return False
+    # The text of a file that is there stays; the write gives it the mode 0600.
+    m.write(credential, m.read(credential) or "forge:%s\n" % new_password(ask), 0o600)
+    m.write(script, terminal_script(m, key), 0o700)
+    m.write(terminal_log(m), "", 0o600)  # an old log can hold a password that a ttyd without -d 3 printed
+    if not load_agent(m, TERMINAL_AGENT, terminal_plist(m)):
+        print("launchctl could not start %s" % TERMINAL_AGENT)
+        return False
+    if not terminal_stays(m):
+        m.run(["launchctl", "bootout", "gui/%d/%s" % (m.uid, TERMINAL_AGENT)])  # else launchd starts it for ever
+        print("ttyd did not stay running. Look in %s. If another program holds port %d (a ttyd started by hand?), stop it. "
+              "If %s does not hold forge:<password>, delete it." % (terminal_log(m), port, credential))
+        return False
+    address = terminal_address(m, a, port)
+    if address is None:
+        print("web Home's launchd agent does not hold this machine's tailnet name")
+        return False
+    if address.startswith("https://") and not terminal_shared(m, port):
+        if m.run(["tailscale", "serve", "--bg", "--https=%d" % port, "http://127.0.0.1:%d" % port])[0] != 0:
+            print("tailscale serve could not share port %d" % port)
+            return False
+    kept = [line for line in (m.read(addresses) or "").splitlines() if line.split()[:1] != [name]]
+    m.write(addresses, "\n".join(kept + ["%s %s" % (name, address)]) + "\n")
+    return True
+
+
 def adapter_part(agent):
     """The part that installs the relay's adapter of one agent."""
     def check(m, a):
@@ -1003,6 +1161,8 @@ PARTS += [adapter_part(agent) for agent in ADAPTER_AGENTS]
 PARTS += [
     Part("tailnet", "Share web Home on the tailnet", lambda a: a["home"], tailnet_check, tailnet_act,
          needs=("home",), optional=True),
+    Part("terminal", "Set up the terminal in the browser", terminal_wanted, terminal_check, terminal_act,
+         optional=True),
     Part("srt", "Install srt", lambda a: a["sandboxed"],
          lambda m, a: present("srt, for Sandboxed runs", m.which("srt")),
          lambda m, a, ask: npm_global(m, *SRT), needs=("node",)),
```

**Step 3: the lines in the manual.** Change `docs/install.md`. The block is a normal diff against the file as this task finds it. Save it to a file and run `git apply <file>`, or make the same edit by hand.

```diff
--- a/docs/install.md
+++ b/docs/install.md
@@ -131,13 +131,13 @@ Forge does not serve the terminal. [ttyd](https://github.com/tsl0922/ttyd) does,
 
 | Multiplexer | Keep this running | Line in `~/.forge/person-terminal` |
 |---|---|---|
-| Herdr desktop app | `ttyd -W -O -a -c forge:<password> -i 127.0.0.1 -p 7681 sh -c 'exec hc attach -- "$1"' sh` | `herdr-app <address>` |
-| tmux | `env -u TMUX ttyd -W -O -a -c forge:<password> -i 127.0.0.1 -p 7682 sh -c 'exec tmux attach -t "$1"' sh` | `tmux <address>` |
-| herdr | `ttyd -W -O -c forge:<password> -i 127.0.0.1 -p 7683 herdr`, started in a terminal outside herdr (the link opens herdr, not the one tab) | `herdr <address>` |
+| Herdr desktop app | `ttyd -W -O -a -d 3 -c forge:<password> -i 127.0.0.1 -p 7681 sh -c 'exec hc attach -- "$1"' sh` | `herdr-app <address>` |
+| tmux | `env -u TMUX ttyd -W -O -a -d 3 -c forge:<password> -i 127.0.0.1 -p 7682 sh -c 'exec tmux attach -t "$1"' sh` | `tmux <address>` |
+| herdr | `ttyd -W -O -d 3 -c forge:<password> -i 127.0.0.1 -p 7683 herdr`, started in a terminal outside herdr (the link opens herdr, not the one tab) | `herdr <address>` |
 | Orca | None. Finish the command in the Orca app. | None |
 | Rex | None. Finish the command in Rex. | None |
 
-`-W` lets you type. `-c` sets a name and a password that you choose: the browser asks for them the first time. `-O` and the password together keep another web page in your browser out of your terminals: never leave either out. `-a` lets the link name the terminal, and the `sh -c … sh` form gives the attach command that one name and nothing else from the link.
+`-W` lets you type. `-c` sets a name and a password that you choose: the browser asks for them the first time. `-O` and the password together keep another web page in your browser out of your terminals: never leave either out. `-a` lets the link name the terminal, and the `sh -c … sh` form gives the attach command that one name and nothing else from the link. `-d 3` keeps your password out of the log: without it `ttyd` prints the password, in base64 (a code that anyone can read back), each time it starts.
 
 `<address>` has no `/` at the end. On this machine only, it is `http://127.0.0.1:<port>`. For your other devices, run this once for each port you use, as for web Home, and write `https://<this machine's tailnet name>:<port>` instead:
 
```

**Verify:** `python3 scripts/install.test.py && bash hooks/glossary.test.sh`

## Task 3
**Ask the question, and run the whole script with it**

- **Exists because:** without the question no answer turns the part on, so nobody can reach it, and `--check` never lists it.
- **Model:** `sonnet`
- **Files:** `scripts/install.py`, `scripts/install.test.py`
- **Interfaces, taken (they are in the code now):** `TERMINALS` (its keys are the multiplexers with a link), `TERMINAL_AGENT`, `agent_plist(m, label)`, and the part with key `terminal`, which reads `a["terminal"]`. In the test file: `TERMINAL_FILE`, `TERMINAL_PLIST`, `TERMINAL_SHARE`, `RUNNING`, `served`, `sets()`, `whole()`, `bare_machine()`, `first()`.
- **Interfaces, given:** `survey(m)["terminal"]` (the launchd agent's plist is there) and `ask_answers(...)["terminal"]`.
- **Pattern:** the show question in `ask_answers`, and `"home"` in `survey`.
- **Rules for this task:** Python 3.9 syntax and the standard library only (`questionary` is imported only inside `class Questions`). `scripts/install.py` touches the machine only through `class Machine`, and `scripts/install.test.py` passes the stand-in `Fake` for it. No AI attribution in a commit message. Use no word that `hooks/glossary.test.sh` refuses.

The question comes right after the web Home question. It comes only when a picked multiplexer is in `TERMINALS`.

**Step 1: the failing tests.** Change `scripts/install.test.py`. Each existing `Script(...)` that picks the desktop app, tmux or herdr gets one more `False`, after its web Home answer. The stand-in for `install-home.sh` (`home_installed`) now also writes `--origin`, as the real script does when it has a login. The stand-in for `launchctl bootstrap` (`booted`) now says that the process runs. The block is a normal diff against the file as this task finds it. Save it to a file and run `git apply <file>`, or make the same edit by hand.

```diff
--- a/scripts/install.test.py
+++ b/scripts/install.test.py
@@ -186,7 +186,7 @@ def survey_claude_and_app():
 @test
 def ask_again_on_no_agent():
     found = install.survey(Fake())
-    ask = Script([], ["claude"], ["herdr"], False, False)
+    ask = Script([], ["claude"], ["herdr"], False, False, False)
     a, out = printed(lambda: install.ask_answers(Fake(), ask, found))
     assert "Pick at least one." in out, out
     assert ask.asked.count("Which agents will you use?") == 2, ask.asked
@@ -225,7 +225,7 @@ def main_when_all_settled():
     done = install.Part("done", "Done", lambda a: True, lambda m, a: ("done", "here"), lambda m, a, ask: True)
     tailnet = install.Part("tailnet", "Tailnet", lambda a: True, lambda m, a: ("cannot", "no Tailscale"),
                            lambda m, a, ask: True, optional=True)
-    ask = Script(["claude"], ["herdr"], False, False)
+    ask = Script(["claude"], ["herdr"], False, False, False)
     with parts(done, tailnet):
         code, out = printed(lambda: install.main([], ask, Fake(bins=("claude", "herdr"))))
     assert code == 0, code
@@ -415,7 +415,7 @@ def omp_signin_check():
 def omp_signin_never_exports():
     m = omp_machine("1\n")
     m.bins.add("herdr")
-    ask = Script(["omp"], ["herdr"], False, False, True)
+    ask = Script(["omp"], ["herdr"], False, False, False, True)
     printed(lambda: install.main([], ask, m))
     assert calls_of(m, "run", "omp", "auth") == [], m.calls
     assert calls_of(m, "run", "sqlite3") == [STORE], m.calls
@@ -664,10 +664,10 @@ SHOW_MANUAL = "manual: show (not a git clone; left alone)"
 @test
 def show_question_comes_only_with_the_herdr_app():
     found = install.survey(Fake())
-    ask = Script(["claude"], ["herdr-core"], False, False, True)
+    ask = Script(["claude"], ["herdr-core"], False, False, False, True)
     a = install.ask_answers(Fake(), ask, found)
     assert a["show"] is True and ask.asked[-1].startswith("Show, to draw"), (a, ask.asked)
-    ask = Script(["claude"], ["tmux"], False, False)
+    ask = Script(["claude"], ["tmux"], False, False, False)
     a = install.ask_answers(Fake(), ask, found)
     assert a["show"] is False and not any(q.startswith("Show") for q in ask.asked), (a, ask.asked)
     assert install.survey(Fake(files={SHOW_INSTALL: ""}))["show"] is True
@@ -1058,7 +1058,7 @@ def main_with_last_check(code, text):
     late = install.Part("late", "Late", lambda a: True, lambda m, a: ("done" if made else "missing", "late"),
                         lambda m, a, ask: made.append(1) or True)
     with parts(done, late):
-        return printed(lambda: install.main([], Script(["claude"], ["herdr"], False, False, True), m))
+        return printed(lambda: install.main([], Script(["claude"], ["herdr"], False, False, False, True), m))
 
 
 @test
@@ -1200,7 +1200,7 @@ def tailnet_act_shares_both_ports():
 @test
 def main_with_tailnet_cannot():
     done = install.Part("done", "Done", lambda a: True, lambda m, a: ("done", "here"), lambda m, a, ask: True)
-    ask = Script(["claude"], ["herdr"], True, False)
+    ask = Script(["claude"], ["herdr"], True, False, False)
     with parts(done, find("tailnet")):
         code, out = printed(lambda: install.main([], ask, Fake(bins=("claude", "herdr"))))
     assert code == 0, (code, out)
@@ -1486,6 +1486,33 @@ def terminal_stops_at_the_first_step_that_fails():
     assert "tailnet name" in out and calls_of(m, "run", "tailscale", "serve", "--bg") == [], (out, m.calls)
 
 
+TERMINAL_QUESTION = ("A terminal in the browser, to finish a command an agent cannot run (a sudo password, a login) "
+                     "from Home or your phone?")
+
+
+@test
+def terminal_question_comes_after_home_and_only_with_a_link():
+    class Defaults(Script):
+        def confirm(self, message, default):
+            self.defaults = dict(getattr(self, "defaults", {}), **{message: default})
+            return self._next(message)
+
+    for key in ("herdr-core", "tmux", "herdr"):
+        ask = Defaults(["claude"], [key], False, True, False, False)
+        a = install.ask_answers(Fake(), ask, install.survey(Fake()))
+        assert a["terminal"] is True and a["sandboxed"] is False, a
+        at = ask.asked.index(TERMINAL_QUESTION)
+        assert ask.asked[at - 1].startswith("Web Home") and ask.asked[at + 1].startswith("Sandboxed"), ask.asked
+        assert ask.defaults[TERMINAL_QUESTION] is False, ask.defaults
+    ask = Script(["claude"], ["orca", "rex"], "orca", False, False)
+    a = install.ask_answers(Fake(), ask, install.survey(Fake()))
+    assert a["terminal"] is False and TERMINAL_QUESTION not in ask.asked, (a, ask.asked)
+    there = Fake(files={TERMINAL_PLIST: ""})  # the question starts from the launchd agent
+    ask = Defaults(["claude"], ["tmux"], False, True, False)
+    install.ask_answers(there, ask, install.survey(there))
+    assert ask.defaults[TERMINAL_QUESTION] is True, ask.defaults
+
+
 @test
 def srt_part():
     assert find("srt").check(Fake(bins=("srt",)), {}) == ("done", "srt, for Sandboxed runs")
@@ -1542,13 +1569,14 @@ def home_installed(fake, argv):
     extra = ("--port", given[0] or "8801")
     for flag, value in zip(("--multiplexer", "--allow"), given[1:]):
         extra += (flag, install.escaped(value)) if value else ()
+    extra += ("--origin", "https://m.example.ts.net:8802") if given[2] else ()
     fake.files[HOME_PLIST] = home_plist(*extra, node="/bin/node")
     fake.runs[("launchctl", "print", "gui/501/com.forge.home")] = (0, "")
 
 
 def booted(fake, argv):
-    """launchctl bootstrap: the plist's label now prints."""
-    fake.runs[("launchctl", "print", "gui/501/" + Path(argv[-1]).name[:-len(".plist")])] = (0, "")
+    """launchctl bootstrap: the plist's label now prints, and its process runs."""
+    fake.runs[("launchctl", "print", "gui/501/" + Path(argv[-1]).name[:-len(".plist")])] = RUNNING
 
 
 def npm_installed(fake, argv):
@@ -1595,6 +1623,7 @@ def effects_for(fake, multiplexer, agent):
         ("npm", "i", "-g"): npm_installed,
         ("tailscale", "serve", "--bg"): sets(runs={
             ("tailscale", "serve", "status"): (0, "https://m.example.ts.net:8802 (tailnet only)\nhttps://m.example.ts.net:8804 (tailnet only)\n")}),
+        TERMINAL_SHARE: served,
     }
     fake.effects.update(effects)
     fake.runs.update({prefix: (0, "") for prefix in effects if prefix not in fake.runs})
@@ -1617,7 +1646,8 @@ def whole(m, ask, argv=()):
         return printed(lambda: install.main(list(argv), ask, m))
 
 
-BARE_ANSWERS = (["claude", "omp"], ["herdr-core", "orca"], "herdr-core", True, True, False)  # the last: no show
+# Web Home yes, the browser terminal no, Sandboxed runs yes, show no
+BARE_ANSWERS = (["claude", "omp"], ["herdr-core", "orca"], "herdr-core", True, False, True, False)
 
 
 def bare_machine():
@@ -1687,7 +1717,8 @@ def whole_design_mac():
     assert left[0][0] == "old", left
     home = [detail for part, state, detail in rows if part.key == "home" and state == "done"]
     assert home and home[0].endswith("opens agents on the relay)"), rows
-    ask = Script(["claude", "codex"], ["herdr-core"], True, False, False, True)  # home, no Sandboxed, no show, go
+    # home, no browser terminal, no Sandboxed, no show, go
+    ask = Script(["claude", "codex"], ["herdr-core"], True, False, False, False, True)
     code, out = whole(m, ask)
     assert code == 0, out
     assert out.rstrip().endswith("Forge is fully running. Restart Claude Code, or run /reload-plugins."), out
@@ -1710,6 +1741,43 @@ def whole_complete_machine():
     assert ask.asked == [], ask.asked
 
 
+@test
+def whole_shares_the_browser_terminal_when_web_home_comes_later():
+    def answers(home):
+        return (["claude", "omp"], ["herdr-core", "orca"], "herdr-core", home, True, True, False, True)
+
+    m = bare_machine()
+    m.bins.add("ttyd")
+    code, out = whole(m, Script(*answers(False) + ("s3cret",)))
+    assert code == 0 and m.files[TERMINAL_FILE] == "herdr-app http://127.0.0.1:7681\n", (out, m.files.get(TERMINAL_FILE))
+    ask = Script(*answers(True) + ("me@example.com",))  # the credential file is there: no password question
+    code, out = whole(m, ask)
+    assert code == 0 and ask.answers == [] and "Set up the terminal in the browser ... done" in out, (out, ask.answers)
+    assert m.files[TERMINAL_FILE] == "herdr-app https://m.example.ts.net:7681\n", m.files[TERMINAL_FILE]
+    assert calls_of(m, "run", *TERMINAL_SHARE), m.calls
+
+
+@test
+def whole_with_the_browser_terminal():
+    answers = (["claude", "omp"], ["herdr-core", "orca"], "herdr-core", True, True, True, False)
+    m = bare_machine()
+    m.bins.add("brew")
+    m.effects[("brew", "install", "ttyd")] = sets(bins=("ttyd",))
+    m.ok(("brew", "install", "ttyd"))
+    ask = Script(*answers + (True, "me@example.com", "s3cret"))
+    code, out = whole(m, ask)
+    assert code == 0 and "Set up the terminal in the browser ... done" in out, out
+    assert ask.answers == [] and "s3cret" not in out, (ask.answers, out)
+    assert m.files[TERMINAL_FILE] == "herdr-app https://m.example.ts.net:7681\n", m.files[TERMINAL_FILE]
+    home, port = first(m, "run", "bash", "/repo/scripts/install-home.sh"), first(m, "run", *TERMINAL_SHARE)
+    assert home < first(m, "run", "tailscale", "serve", "--bg", "--https=8802") < port, m.calls
+    ask = Script(*answers)  # the second run finds nothing to do and asks for no password
+    code, out = whole(m, ask)
+    assert code == 0 and out.rstrip().endswith("Forge is fully running.") and ask.answers == [], (out, ask.answers)
+    code, out = whole(m, Script(), ["--check"])
+    assert code == 0 and "done     Terminal in the browser (herdr-app, port 7681)" in out, out
+
+
 @test
 def whole_failure_does_not_stop_the_rest():
     m = bare_machine()
```

Run `python3 scripts/install.test.py terminal_question_comes_after_home_and_only_with_a_link`. It fails with `KeyError: 'terminal'`.

**Step 2: the code.** Change `scripts/install.py`. The block is a normal diff against the file as this task finds it. Save it to a file and run `git apply <file>`, or make the same edit by hand.

```diff
--- a/scripts/install.py
+++ b/scripts/install.py
@@ -235,6 +235,7 @@ def survey(m):
         "multiplexers": [key for key, _ in MULTIPLEXERS if there[key]],
         "starts": starts if starts in there else None,
         "home": m.exists(m.home / "Library/LaunchAgents/com.forge.home.plist"),
+        "terminal": m.exists(agent_plist(m, TERMINAL_AGENT)),
         "sandboxed": bool(m.which("srt")),
         "show": m.exists(show_dir(m) / "install.sh"),
     }
@@ -264,7 +265,8 @@ def pick(ask, message, choices, found):
 
 
 def ask_answers(m, ask, found):
-    """The questions, each starting from what is on the machine. The show question comes only with the Herdr desktop app."""
+    """The questions, each starting from what is on the machine. The browser terminal question comes only with a
+    multiplexer that has a link, the show question only with the Herdr desktop app."""
     agents = pick(ask, "Which agents will you use?", agent_labels(m), found["agents"])
     multiplexers = pick(ask, "Which multiplexers will you use?", labelled(MULTIPLEXERS, found["multiplexers"]),
                         found["multiplexers"])
@@ -275,11 +277,14 @@ def ask_answers(m, ask, found):
         default = found["starts"] if found["starts"] in multiplexers else picked[0][0]
         starts = ask.select("Which one starts new work?", picked, default)
     home = ask.confirm("Web Home, to see and drive work from a browser or phone?", found["home"])
+    terminal = any(key in TERMINALS for key in multiplexers) and ask.confirm(
+        "A terminal in the browser, to finish a command an agent cannot run (a sudo password, a login) "
+        "from Home or your phone?", found["terminal"])
     sandboxed = ask.confirm("Sandboxed runs (agents shut in, with no network)?", found["sandboxed"])
     show = "herdr-core" in multiplexers and ask.confirm(
         "Show, to draw charts and pages beside an agent in the Herdr desktop app?", found["show"])
     return {"agents": agents, "multiplexers": multiplexers, "starts": starts, "home": home, "sandboxed": sandboxed,
-            "show": show}
+            "show": show, "terminal": terminal}
 
 
 def listing(m, a):
```

**Verify:** `python3 scripts/install.test.py && bash hooks/glossary.test.sh`

## Task 4
**Say in the docs that the script offers this step**

- **Exists because:** `docs/install.md` tells the person to do every step by hand, and nothing says how to remove what the script sets up. An agent that changes the `ttyd` lines later has no rule that says which flags must stay.
- **Model:** `haiku`
- **Files:** `docs/install.md`, `scripts/AGENTS.md`
- **Interfaces:** none. The step exists in `scripts/install.py` as the part `terminal`. The three `ttyd` lines in the table of `docs/install.md` are held by a test: do not change them.
- **Pattern:** the "Show" section of `scripts/AGENTS.md`, and the sentence about `bash scripts/install.sh` in `docs/muster/setup.md`.
- **Rules for this task:** short, plain sentences. No AI attribution in a commit message. Use no word that `hooks/glossary.test.sh` refuses.

**Step 1: see it fail.** Run the Verify command below. It fails, because the text is not there.

**Step 2: the text.** Change both files. The steps by hand stay, below the new text. The block is a normal diff against the file as this task finds it. Save it to a file and run `git apply <file>`, or make the same edit by hand.

```diff
--- a/docs/install.md
+++ b/docs/install.md
@@ -13,10 +13,11 @@ It installs uv when it is missing. Then it asks:
 - which agents you use: Claude Code, Codex, pi, omp;
 - which multiplexers you use: the Herdr desktop app, the herdr TUI, Orca, Rex, tmux; and, when you pick more than one, which one starts new work;
 - whether you want web Home;
+- when you pick the Herdr desktop app, tmux or the herdr TUI, whether you want [a terminal in the browser](#a-terminal-in-the-browser-optional);
 - whether you want Sandboxed runs;
 - when you pick the Herdr desktop app, whether you want [show](#show-optional).
 
-It lists each part as done or missing, asks once, and installs the missing parts. It can stop for a sign-in or for muster's settings. muster and its three timers are always on the list. You can run it again at any time.
+It lists each part as done or missing, asks once, and installs the missing parts. It can stop for a sign-in, for muster's settings, or for the password of the browser terminal. muster and its three timers are always on the list. You can run it again at any time.
 
 `bash scripts/install.sh --check` prints the list for the agents and multiplexers already on the machine and installs none of the parts. It still installs uv when that is missing.
 
@@ -125,6 +126,21 @@ It shows runs when `muster` is set up on the same machine.
 
 An agent sometimes needs you at a terminal: `sudo` asks for your password, or a login opens a prompt. The agent then starts the command in a terminal of its own and asks you on Home to finish it there (`/forge:terminal`). With this setup the request has a link that opens that terminal in a browser, also on your phone. Without it you open the terminal in your multiplexer.
 
+`bash scripts/install.sh` offers this step. When you say yes, it installs `ttyd` with Homebrew, asks you to choose a password, keeps `ttyd` running for the multiplexer that starts new work, and writes the address. It shares the address with your other devices when web Home is shared with them. The browser asks for the name `forge` and your password.
+
+| File | What it holds |
+|---|---|
+| `~/.forge/person-terminal-credential` | `forge:<password>`, which only you can read. To change the password, delete the file and run the script again. |
+| `~/.forge/person-terminal.sh` | The `ttyd` line. The launchd agent `com.forge.person-terminal` runs it. |
+| `~/.forge/person-terminal` | The address of each multiplexer's terminal. |
+
+To remove it, run these two lines (the second only when the port is shared), then delete the multiplexer's line in `~/.forge/person-terminal`:
+
+    launchctl bootout gui/$(id -u)/com.forge.person-terminal; rm ~/Library/LaunchAgents/com.forge.person-terminal.plist
+    tailscale serve --https=<port> off
+
+The rest of this section gives the same steps by hand. Use them for a second multiplexer. If you already run `ttyd` by hand on the same port, stop it before you run the script. The script replaces a `person-terminal.sh` that you wrote yourself.
+
 Forge does not serve the terminal. [ttyd](https://github.com/tsl0922/ttyd) does, with your multiplexer's own attach command:
 
     brew install ttyd
@@ -145,7 +161,7 @@ Forge does not serve the terminal. [ttyd](https://github.com/tsl0922/ttyd) does,
 
 Whoever has the address and the password can type in every terminal of that multiplexer, your agents' too.
 
-Checked on 25 December 2026 with ttyd 1.7.7 on `127.0.0.1`: the link and typing for the Herdr desktop app and tmux with the lines above, that `-O` refuses another origin, and that a request with no password gets a 401. The `tailscale serve` line follows web Home's and was not run with `ttyd`.
+Checked on 25 December 2026 with ttyd 1.7.7 on `127.0.0.1`: the link and typing for the Herdr desktop app and tmux with the lines above, that `-O` refuses another origin, and that a request with no password gets a 401. Through `tailscale serve`, checked for the Herdr desktop app: the password, the link and typing work, and another origin is refused.
 
 ## Herdr mod
 
--- a/scripts/AGENTS.md
+++ b/scripts/AGENTS.md
@@ -6,6 +6,8 @@ Paths are from the repository root. The root `AGENTS.md` applies too.
 
 Install script: `scripts/install.sh` installs uv when missing and runs `scripts/install.py` (a uv script; `questionary` is its one package), which installs everything forge and muster need on a Mac for the picked agents and multiplexers (design `docs/decisions/2026-12-14-install-script.md`). It is forge-side: it imports nothing from `engine/` and runs every part as a command. `class Machine` is its one seam to the machine, and `scripts/install.test.py` (plain `python3`, standard library, Python 3.9 syntax, no questionary) passes a stand-in for it. Its adapter and `srt` versions are constants that the test holds equal to `docs/muster/setup.md`: change both together, with `PINNED` in `engine/muster/relay.py`. A new tool to install is a new `Part` in `PARTS`, in run order.
 
+The optional part `terminal` sets up the terminal in the browser (design `docs/decisions/2026-12-25-browser-terminal-install-step.md`): its `ttyd` lines are `TERMINALS` in `scripts/install.py`, and the test holds them equal to `docs/install.md`. The check compares the whole script and launchd agent with what the part writes, so a changed line is written again. Never drop `-O`, `-c`, `-d 3` or the one-argument `sh -c` form from a line: they keep other web pages out of the person's terminals and the password out of the log.
+
 `forge restart [home|relay] [--agents]` (the launcher, `scripts/forge_update.py`) restarts web Home's launchd agent and `muster serve` (`muster serve --restart`); `--agents` also restarts each idle relay agent (`muster relay restart <id> --idle`), and skips one that is not idle (design `docs/decisions/2026-12-18-forge-restart.md`).
 
 ## Show
```

**Verify:** `grep -q 'install.sh. offers this step' docs/install.md && grep -q 'bootout gui/' docs/install.md && grep -q 'optional part .terminal. sets up' scripts/AGENTS.md && python3 scripts/install.test.py && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

## Not in this plan

- What the design cut: a part for Orca or Rex, a `--remove`, a step in `forge update` or `forge restart`, two multiplexers at once, and a password that the script makes up.
- Taking out the old multiplexer's line after a change of multiplexer: the design says that other lines stay.

**To look at once on a real machine, after the merge.** No test can do these, because they need launchd, a tailnet and a browser:

1. Run `bash scripts/install.sh` and answer yes. It must say `Set up the terminal in the browser ... done`.
2. Run `launchctl print gui/$(id -u)/com.forge.person-terminal | grep 'state ='`. It must show `state = running`.
3. Open the link on your phone, give the name `forge` and your password, and type in the terminal.
4. With tmux as the multiplexer, run `printf '\342\234\263 \342\224\200 \303\251\n'` in that terminal. It must show `✳ ─ é`, not `_ _ _`.
5. Run `grep credential ~/Library/Logs/forge-person-terminal.log`. It must print nothing.
6. Stop the agent with `launchctl bootout gui/$(id -u)/com.forge.person-terminal`. Start a `ttyd` by hand on the same port, and run the script again. It must say `failed` and name the log. Then stop your `ttyd` and run the script once more.
