# Plan: a card that was posted before its id was saved is found again

**Goal:** no reminder card and no warning card stays on the board after the thing it speaks about has ended. This stays true when a step of the post fails, when muster crashes in the middle of the post, and when a person removes the worktree by hand. Fixes #300 and #301.

**Design:** `docs/decisions/2026-12-11-a-card-posted-before-its-id-is-found-again.md`

**Branch:** `fix/a-card-posted-before-its-id-is-found-again`

**Verify the whole feature** (from the worktree root):

```sh
bash scripts/test-engine.sh tests/test_notice_cards.py tests/test_hold.py tests/test_cleanup.py tests/test_cleanup_orca.py tests/test_cleanup_herdr_core.py tests/test_fail_forever_walk.py && sed -n '/^~~~~sh$/,/^~~~~$/p' docs/decisions/2026-12-11-a-card-posted-before-its-id-is-found-again.md | sed '/^~~~~/d' | bash
```

The last part takes the design's own script out of the design file and runs it. It prints `repro: no card is left behind` and exits 0 when the fix works. It exits 1 today.

## The approach

Save the card's key before the post. The key is the fixed text that finds the card again. The design chose this (its choice 1).

- **The hold's reminder** (`engine/muster/hold.py`): `rec["reminder"]` holds the key until the id is known. The three places that end a hold archive the card by that key or id.
- **The cleanup warning** (`engine/muster/cleanup.py`): the entry in `warned` goes to the disk before the post. Its `sig` makes the key.
- **A worktree that is gone from the disk:** a new step after the visits archives its warning. It keeps the entry when the archive fails, so the next pass tries again. It asks for proof first: the disk must say "no such file", and the folder that held the worktree must still be there. An unmounted disk or an unreadable folder is no proof, so the warning stays.

One change to the debugger's trial patch. That patch looked the card up by its key each time a hold ended. Only `create` finds a card by its key, and it makes a new card when the old one is archived. A released hold can be visited on many ticks, so each tick would make one more card. Task 2 saves the id after the first look.

### Does new code need to exist, and is there something to reuse?

Yes, a little. Inspected: `engine/muster/cards.py`, `hold.py`, `cleanup.py`, `files_backend.py` (`create`, line 111), `core.py` (`save_json`, line 375) and their tests.

| Option | Fit | Cost |
|---|---|---|
| Use `made` in `hold.remind`, and clear gone folders | Ends 4 of the 7 failing cases. The 3 crash cases stay | About 5 lines. Not enough |
| **Save the key first (chosen)** | Ends all 7 | About 50 lines. No new file, record, process or dependency |
| A "find by key" command on the board | Clean | Hermes has no such command. `engine/AGENTS.md` says not to build our own version of Hermes's board |
| A package (a job queue or an outbox library) | Poor: the card lives on the Hermes board, which a package cannot write to in one step with our file | A new dependency, its license and its upkeep, for one missing save |

No outside sources were read: this run has no network. The code to own is small, and it uses parts that exist: the key, `core.save_json`, `cards.post` and the `clear_gone` step.

### Followed

- `docs/decisions/2026-12-04-notice-cards.md`: `muster/cards.py` is the one place that posts these cards, and the same key finds the same card. #300 and #301 were parked there.
- `docs/decisions/2026-12-11-a-failure-that-repeats-tells-the-human.md`: cleanup already ends a row when a worktree was removed by hand (`clear_gone`). The new step sits beside it.
- `docs/learnings.md` line 240: `create` with a key returns only a card that is not archived.
- `docs/learnings.md` line 429: act only on a positive reading. A worktree that is not listed is not proof that it is gone. A path that cannot be read is not proof either, so `forget_gone` does not use `os.path.lexists`: that call answers False for every error.
- `docs/learnings.md` line 510: one failed step between two writes loses a card that only a file remembers.
- `engine/AGENTS.md`: tests pass with and without a Hermes checkout.

No run state or move changes (`states.MOVES`), so no state walk is needed.

## Task 1

**`cards.drop`: archive a card by its id or by its key**

**Exists because:** a caller that stopped in the middle of a post knows only the card's key, and nothing today can archive a card by its key.

**Model:** haiku

**Files:** `engine/muster/cards.py`, `engine/tests/test_notice_cards.py`

**Interfaces:** gives `cards.drop(key, card=None) -> card id`. It raises `core.CommandError` when the board fails. Later work in `hold.py` and `cleanup.py` calls it. It uses `status` and `core.kanban`, as `cards.post` in the same file does. Follow the `create` call in `cards.post`.

**Steps**

1. Write the tests first. In `engine/tests/test_notice_cards.py`, replace:

```python
from muster import cards, config, conversation, core
```

with:

```python
from muster import cards, config, conversation, core, files_backend
```

2. In `engine/tests/test_notice_cards.py`, add this directly above the line `@pytest.mark.parametrize("purpose, fields, thread", [`, with two empty lines on each side:

```python
def titles():
    return [rec["title"] for rec in files_backend.cards(config.settings["board"])]


@pytest.mark.parametrize("known", [True, False])
def test_drop_archives_the_card_its_key_posted(known):
    card, _ = post()
    assert cards.drop("k", card if known else None) == card
    assert cards.status(card) == "archived" and titles() == ["Title"]  # no second card
    assert cards.drop("k", card) == card and titles() == ["Title"]  # a repeat with the id does nothing


def test_drop_by_key_finds_a_card_whose_post_stopped_after_the_create(monkeypatch):
    def dies(card, run_card=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(core, "subscribe", dies)
    with pytest.raises(KeyboardInterrupt):
        post()
    card = cards.drop("k")
    assert cards.status(card) == "archived" and titles() == ["Title"]


def test_drop_by_key_with_no_card_leaves_none_open_and_tells_nobody():
    """The caller stopped after it saved the key and before the post: only `create` looks a key up, so one is made."""
    card = cards.drop("k")
    assert cards.status(card) == "archived" and titles() == ["Ended notice"] and subs(card) == []
```

3. Run the Verify command. The 4 new cases fail with `AttributeError: module 'muster.cards' has no attribute 'drop'`.
4. In `engine/muster/cards.py`, add this directly above the line `def post(purpose, run_card, key, title, body, text, made=None):`, with two empty lines on each side:

```python
def drop(key, card=None):
    """Archive the card that `post` made with `key`, and return its id. `card` is that id when the caller knows it. Without
    it the key finds the card, and only `create` looks a key up: it makes a card when there is none. So call this only
    when a post was begun, and save the id it returns: a second call by key makes a second card."""
    if not card:
        card = json.loads(core.kanban("create", "--body", core.PROVENANCE, "--idempotency-key", key, "--created-by",
                                      core.CREATED_BY, "--json", "--", "Ended notice"))["id"]
    if status(card) != "archived":
        core.kanban("archive", card)
    return card
```

5. Run the Verify command again. All tests pass.

**Verify:** `bash scripts/test-engine.sh tests/test_notice_cards.py`

## Task 2

**The hold saves its reminder's key before the post**

**Exists because:** `hold.remind` saves the card's id only after the whole post. When a step fails or muster crashes first, the end of the hold calls `archive(None)`, does nothing, and the card stays on the board for good (#300).

**Model:** sonnet

**Files:** `engine/muster/hold.py`, `engine/tests/test_hold.py`

**Interfaces:**

- Takes `cards.drop(key, card=None) -> card id` from `engine/muster/cards.py` (it exists already). It archives the card and returns its id. With no `card` it finds the card by `key`. It uses the board's `create` for that, which makes a new card when there is none or when the old one is archived.
- Gives `hold.reminder_key(rec)` and `hold.end_reminder(rec)`, used only in `hold.py`.
- `rec["reminder"]` in `held.json` is now one of three: `None` (no reminder was begun), the key `muster-hold-reminder:<card>` (begun, id not known), or the card's id. No other file reads this field. An old record holds `None` or an id, and both still work.

**Steps**

1. Write the tests first. In `engine/tests/test_hold.py`, add this directly above the line `def test_a_pending_wait_in_the_live_run_holds_the_delivery(fake):`, with two empty lines on each side:

```python
def reminder_stops(fake, monkeypatch, at):
    """#493's agent is gone, so #494's hold posts its one reminder, and the post stops once at `at`: "save" (a crash
    before the card is made), "create" (a crash right after it) or "show" (the read-back fails). The reminder's key."""
    tick()
    del fake.world.agents[fake.pane(493)]
    key, real, stopped = f"muster-hold-reminder:{fake.card_of(494)}", core.kanban, []

    def kanban(*args):
        mine = args[0] == "create" and key in args
        if at == "save" and mine and not stopped:
            stopped.append(at)
            raise KeyboardInterrupt
        out = real(*args)
        if at == "create" and mine and not stopped:
            stopped.append(at)
            raise KeyboardInterrupt
        if at == "show" and args[0] == "show" and args[1] in fake.keys.get(key, []) and not stopped:
            stopped.append(at)
            raise core.CommandError("database is locked")
        return out

    monkeypatch.setattr(core, "kanban", kanban)
    if at == "show":
        tick()
    else:
        with pytest.raises(KeyboardInterrupt):
            tick()
    assert stopped == [at]
    return key


@pytest.mark.parametrize("end", ["closed", "recover"])
@pytest.mark.parametrize("at", ["save", "create", "show"])
def test_a_reminder_whose_post_stopped_ends_with_its_hold(fake, monkeypatch, at, end):
    """Issue #300: its id was saved only after the whole post, so the end of the hold archived nothing."""
    key = reminder_stops(fake, monkeypatch, at)
    if end == "closed":
        fake.issues[494].update(state="closed", state_reason="completed")
        tick()
    else:
        assert intake.recover(argparse.Namespace(card=fake.card_of(494), resend=False, adopt=False)) == 0
    tick()
    [card] = fake.keys[key]
    assert fake.cards[card]["status"] == "archived"
    assert held(fake, 494)["finished"] is True and held(fake, 494)["reminder"] == card


def test_a_reminder_whose_post_stopped_is_posted_by_the_next_tick(fake, monkeypatch):
    key = reminder_stops(fake, monkeypatch, "create")
    tick()
    tick()
    [card] = fake.keys[key]
    assert fake.cards[card]["blocks"] == ["needs_input"] and held(fake, 494)["reminder"] == card


def test_a_released_hold_that_waits_ends_its_reminder_once(fake, monkeypatch):
    """A released hold can wait many ticks for its launch. A look by the key on each one would make a card each time."""
    key = reminder_stops(fake, monkeypatch, "create")
    rec = held(fake, 494)
    for _ in range(3):
        hold.end_reminder(rec)
        rec = held(fake, 494)
    [card] = fake.keys[key]
    assert fake.cards[card]["status"] == "archived" and rec["reminder"] == card
```

2. Run the Verify command. `test_a_reminder_whose_post_stopped_ends_with_its_hold` fails in its 6 cases, and `test_a_released_hold_that_waits_ends_its_reminder_once` fails. `test_a_reminder_whose_post_stopped_is_posted_by_the_next_tick` passes already: it guards the retry that works today.
3. In `engine/muster/hold.py`, add this directly above the line `def remind(rec, why):`, with two empty lines on each side:

```python
def reminder_key(rec):
    return f"muster-hold-reminder:{rec['card']}"


def end_reminder(rec):
    """Archive the hold's reminder, if one was begun. `reminder` holds the card's key until its id is known (remind)."""
    if rec["reminder"]:
        key = reminder_key(rec)
        rec["reminder"] = cards.drop(key, None if rec["reminder"] == key else rec["reminder"])
        save(rec)  # the id: a second look by the key would make a second card
```

4. In `engine/muster/hold.py`, replace:

```python
    if rec["reminder"]:
        return
```

with:

```python
    key = reminder_key(rec)
    if rec["reminder"] not in (None, key):
        return
    rec["reminder"] = key  # before the post: a step that fails, or a crash, leaves a card that end_reminder still finds
    save(rec)
```

5. In `engine/muster/hold.py`, replace:

```python
        cards.ASK, rec["card"], f"muster-hold-reminder:{rec['card']}",
```

with:

```python
        cards.ASK, rec["card"], key,
```

6. The line `archive(rec["reminder"])` is in this file three times: twice in `sweep_one` (state `closed` and state `released`) and once in `release`. Replace each one with `end_reminder(rec)`. Keep the indentation. Do not change `archive(card)`.
7. Run the Verify command again. All tests pass.

**Verify:** `bash scripts/test-engine.sh tests/test_hold.py`

## Task 3

**Cleanup saves a warning before it posts the card**

**Exists because:** `warned` goes to the disk only at the end of a cleanup pass. A crash during the post loses the warning's `sig`. The `sig` is a hash (a short code made from the worktree's state), so it cannot be made again after that state changes, and the card stays on the board.

**Model:** sonnet

**Files:** `engine/muster/cleanup.py`, `engine/tests/test_cleanup.py`

**Interfaces:**

- Takes `cards.drop(key, card=None) -> card id` from `engine/muster/cards.py` (it exists already). It archives the card and returns its id. With no `card` it finds the card by `key`.
- Takes `core.save_json(path, data)`: it writes the whole file or nothing.
- Gives `warning_key(signature) -> str`, `begin(warned, key, entry)` and `end_warning(held) -> card id` in `cleanup.py`. The next task calls `end_warning`.
- An entry in `warned` (in `logs/cleanup.json`) can now have no `card`: `{"sig": ..., "unsent": true}`. `sent()` already treats `unsent` as "try again".

**Steps**

1. Write the tests first. In `engine/tests/test_cleanup.py`, add this directly above the line `# 7b. agent scaffolding copied from the main checkout --------------------------------`, with two empty lines on each side:

```python
def dies(card, run_card=None):
    raise KeyboardInterrupt


def saved_warnings():
    return json.loads(cleanup.state_path().read_text())["warned"]


def test_a_warning_whose_post_crashed_is_archived_once_its_state_changes(world, monkeypatch):
    """Issue #301: `warned` was saved only at the end of the pass, so a crash lost the only way to find the card."""
    world.status = "UU a.py\n"
    window(world, 5)  # 5 more passes, 25 minutes: the next pass reaches the 30 quiet minutes and posts the warning
    clocks, subscribe = quiet_state(), core.subscribe
    monkeypatch.setattr(core, "subscribe", dies)
    with pytest.raises(KeyboardInterrupt):
        tick(world, 5)
    [card] = world.cards
    assert world.cards[card]["status"] == "ready"
    assert saved_warnings()[world.path]["unsent"] is True and quiet_state() == clocks  # the quiet clocks are kept
    monkeypatch.setattr(core, "subscribe", subscribe)
    world.status = ""
    tick(world, 5)
    assert world.cards[card]["status"] == "archived" and list(world.cards) == [card] and saved_warnings() == {}


def test_a_warning_whose_post_crashed_is_sent_by_the_next_pass(world, monkeypatch):
    world.status = "UU a.py\n"
    subscribe = core.subscribe
    monkeypatch.setattr(core, "subscribe", dies)
    with pytest.raises(KeyboardInterrupt):
        window(world)
    monkeypatch.setattr(core, "subscribe", subscribe)
    tick(world, 5)
    tick(world, 5)
    [card] = world.cards
    assert world.cards[card]["status"] == "blocked" and world.blocks == {card: 1}
```

   `quiet_state`, `window`, `tick` and the `world` fixture are in the file already.
2. Run the Verify command. `test_a_warning_whose_post_crashed_is_archived_once_its_state_changes` fails. The other new test passes already: it guards the retry.
3. In `engine/muster/cleanup.py`, add this directly above the line `def escalate(link, reason, signature, made, run_card=None, stranded=False, overdue=False):`, with two empty lines on each side:

```python
def warning_key(signature):
    return f"muster-cleanup:{signature}"
```

4. In `engine/muster/cleanup.py`, replace:

```python
    return cards.post(cards.ASK, run_card, f"muster-cleanup:{signature}", title,
```

with:

```python
    return cards.post(cards.ASK, run_card, warning_key(signature), title,
```

5. In `engine/muster/cleanup.py`, add this directly above the line `def unsent(warned, key, entry):`, with two empty lines on each side:

```python
def begin(warned, key, entry):
    """Save the warning before its card is posted, so a crash cannot lose `sig`, which makes the key that finds the card.
    It cannot be worked out again once the worktree is gone. The quiet clocks in the file stay as they are."""
    warned[key] = {**entry, "unsent": True}
    try:
        old = json.loads(state_path().read_text())
    except (OSError, ValueError):
        old = {}
    core.save_json(state_path(), {**(old if isinstance(old, dict) else {}), "warned": warned})
```

6. Call it in `step`, inside the `try`. In `engine/muster/cleanup.py`, replace:

```python
            card = escalate(target["link"], reason, signature,
```

with:

```python
            begin(warned, key, {"sig": signature})
            card = escalate(target["link"], reason, signature,
```

7. Call it in `overdue`, inside the `try`. In `engine/muster/cleanup.py`, replace:

```python
        card = escalate(link, why, signature,
```

with:

```python
        begin(warned, key, {"sig": signature, "overdue": True})
        card = escalate(link, why, signature,
```

8. `forget` must work with an entry that has no id. In `engine/muster/cleanup.py`, replace:

```python
def forget(name, key, warned):
    """Archive the target's warning card: the state it warned about changed."""
    card = warned.pop(key)["card"]
    try:
        if events.status(card) != "archived":
            core.kanban("archive", card)
        say(f"{name}: state changed; warning card {card} archived")
    except FAILURES as error:  # the card is only a notice: forget it rather than stall this target
        say(f"{name}: state changed; archiving warning card {card} failed, archive it by hand: {error}")
        trace(error)
```

with:

```python
def end_warning(held):
    """Archive a saved warning's card, found by its key when its id was never saved. Its id."""
    return cards.drop(warning_key(held["sig"]), held.get("card"))


def forget(name, key, warned):
    """Archive the target's warning card: the state it warned about changed."""
    held = warned.pop(key)
    try:
        say(f"{name}: state changed; warning card {end_warning(held)} archived")
    except FAILURES as error:  # the card is only a notice: forget it rather than stall this target
        say(f"{name}: state changed; archiving warning card {held.get('card') or held['sig']} failed, archive it by "
            f"hand: {error}")
        trace(error)
```

   `forget` still drops the entry when the archive fails. That is right here: the worktree is still there and must not be held up (`test_a_warning_card_that_cannot_be_archived_does_not_stall_cleanup`).
9. Run the Verify command again. All tests pass.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py`

## Task 4

**A warning ends when its worktree is gone from the disk**

**Exists because:** only a visit to a worktree archives its warning card. A worktree that a person removed by hand gets no visit, so its card asks about a folder that does not exist, for ever (#301).

**Model:** sonnet

**Files:** `engine/muster/cleanup.py`, `engine/tests/test_cleanup.py`, `docs/muster/reference.md`

**Interfaces:**

- Takes `end_warning(held) -> card id` from `engine/muster/cleanup.py` (it exists already). It archives the card of one `warned` entry, by its id or by its key, and raises one of `FAILURES` when the board fails.
- Takes the test helpers `unread`, `dies`, `saved_warnings`, `resolvable`, `overdue_cards`, `window` and `tick` from `engine/tests/test_cleanup.py` (they exist already).
- Gives `gone(path) -> bool` (True only with proof) and `forget_gone(warned, found) -> bool` (True on a failure). `run_once` calls it beside `clear_gone`, the step that already handles folders removed by hand. `found` is the target list of `targets()`.

**Rules the code must keep**

- Archive only when the folder is gone from the disk. When a worktree list fails, its worktrees are not in `found`, but their folders are still there. Their warnings must stay.
- A path that cannot be found is not enough proof. On an unmounted disk the path is missing too, and git then reports the worktree as `prunable`, so `listed` leaves it out of `found`. Archive only when `os.lstat` raises `FileNotFoundError` and the parent folder is still there. Any other error keeps the warning. Do not use `os.path.lexists` or `os.path.exists` here: they answer False for every error.
- A worktree that git has locked stays a target after its folder is gone. Its card must stay: it tells the human to unlock it.
- When the archive fails, keep the entry. The next pass tries again. `forget` does not change.
- A dry run changes nothing.

**Steps**

1. Write the tests first. In `engine/tests/test_cleanup.py`, add this directly above the line `# 7b. agent scaffolding copied from the main checkout --------------------------------`, with two empty lines on each side:

```python
def warned_folder(world, monkeypatch, fault=None):
    """A worktree with a real folder, and its warning card. `fault`: how the card's subscription fails."""
    Path(world.path).mkdir()
    world.status = "UU a.py\n"
    subscribe = core.subscribe
    if fault:
        monkeypatch.setattr(core, "subscribe", fault)
    if fault is dies:
        with pytest.raises(KeyboardInterrupt):
            window(world)
    else:
        window(world)
    monkeypatch.setattr(core, "subscribe", subscribe)
    [card] = world.cards
    return card


def remove_by_hand(world):
    shutil.rmtree(world.path)
    world.removed = True


@pytest.mark.parametrize("fault", [None, unread, dies])
def test_a_warning_ends_when_its_worktree_is_removed_by_hand(world, monkeypatch, fault):
    """Issue #301: only a visit to the worktree archived its warning, and a worktree that is gone gets no visit."""
    card = warned_folder(world, monkeypatch, fault)
    remove_by_hand(world)
    assert tick(world, 5) == 0
    assert world.cards[card]["status"] == "archived" and list(world.cards) == [card] and saved_warnings() == {}


def test_an_overdue_warning_ends_when_its_worktree_is_removed_by_hand(world, monkeypatch):
    resolvable(world)
    Path(world.path).mkdir()
    world.agent_status["wR:p2"] = "working"
    assert main([]) == 0
    subscribe = core.subscribe
    monkeypatch.setattr(core, "subscribe", dies)
    with pytest.raises(KeyboardInterrupt):
        tick(world, 60 * 25)
    monkeypatch.setattr(core, "subscribe", subscribe)
    [card] = overdue_cards(world)
    remove_by_hand(world)
    tick(world, 5)
    assert world.cards[card]["status"] == "archived" and list(overdue_cards(world)) == [card]


def test_a_failed_worktree_list_keeps_the_warning_of_a_folder_that_is_there(world, monkeypatch):
    card = warned_folder(world, monkeypatch)
    before = saved_warnings()
    world.fail_on = {("herdr", "worktree", "list")}
    assert tick(world, 5) == 1
    assert world.cards[card]["status"] == "blocked" and saved_warnings() == before


def test_a_warning_stays_while_the_disk_of_its_worktree_is_away(world, monkeypatch, tmp_path):
    """An unmounted disk takes the folder above the worktree away too: the worktree may come back, with the same card."""
    disk = tmp_path / "disk"
    disk.mkdir()
    world.path = world.card["worktree"] = str(disk / "wt15")
    world._write_card()
    card = warned_folder(world, monkeypatch)
    before = saved_warnings()
    disk.rename(tmp_path / "away")
    world.removed = True  # git calls it prunable, so cleanup has no target for it
    assert tick(world, 5) == 0
    assert world.cards[card]["status"] == "blocked" and saved_warnings() == before
    (tmp_path / "away").rename(disk)
    world.removed = False
    window(world)
    assert list(world.cards) == [card] and world.blocks == {card: 1}  # the human is not asked again


def test_a_warning_stays_while_its_worktree_cannot_be_read(world, monkeypatch):
    card = warned_folder(world, monkeypatch)
    before, real = saved_warnings(), os.lstat

    def denied(path, *args, **kwargs):
        if str(path) == world.path:
            raise PermissionError(13, "Permission denied", world.path)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", denied)
    world.removed = True
    assert tick(world, 5) == 0
    assert world.cards[card]["status"] == "blocked" and saved_warnings() == before


def test_a_locked_worktree_whose_folder_is_gone_keeps_its_overdue_warning(world):
    """git still lists it, so cleanup still visits it: its card asks the human to unlock it."""
    resolvable(world)
    world.locked = "held"
    assert main([]) == 0
    tick(world, 60 * 25)
    [card] = overdue_cards(world)
    tick(world, 5)
    assert not Path(world.path).exists()
    assert world.cards[card]["status"] == "blocked" and list(overdue_cards(world)) == [card]


@pytest.mark.parametrize("verb", ["show", "archive"])
def test_a_warning_of_a_gone_worktree_that_cannot_be_archived_is_tried_again(world, monkeypatch, capsys, verb):
    card = warned_folder(world, monkeypatch)
    remove_by_hand(world)
    world.fail_on = {("hermes", "kanban", "--board", config.settings["board"], verb)}
    assert tick(world, 5) == 1
    assert "the next pass tries again" in capsys.readouterr().out
    assert world.cards[card]["status"] == "blocked" and saved_warnings()[world.path]["card"] == card
    world.fail_on = set()
    assert tick(world, 5) == 0
    assert world.cards[card]["status"] == "archived" and saved_warnings() == {}


def test_a_dry_run_keeps_the_warning_of_a_gone_worktree(world, monkeypatch):
    card = warned_folder(world, monkeypatch)
    remove_by_hand(world)
    tick(world, 5, ["--dry-run"])
    assert world.cards[card]["status"] == "blocked" and saved_warnings()[world.path]["card"] == card
```

   The `world` fixture has no real folder at `world.path`. `warned_folder` makes one, so the check of the disk is a real check.
2. Run `bash scripts/test-engine.sh tests/test_cleanup.py`. These fail: `test_a_warning_ends_when_its_worktree_is_removed_by_hand` (3 cases), `test_an_overdue_warning_ends_when_its_worktree_is_removed_by_hand` and `test_a_warning_of_a_gone_worktree_that_cannot_be_archived_is_tried_again` (2 cases). The failed list, the disk that is away, the folder that cannot be read, the locked worktree and the dry run pass already: they guard against a fix that archives too much.
3. In `engine/muster/cleanup.py`, add this directly above the line `def resolved(run_card):`, with two empty lines on each side:

```python
def gone(path):
    """True only on proof that the folder was removed: the disk says it is not there, and the folder that held it is. An
    unmounted disk takes both away, and a folder that cannot be read proves nothing (os.path.lexists is False for each)."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return os.path.isdir(os.path.dirname(path))
    except OSError:
        return False
    return False


def forget_gone(warned, found):
    """Archive the warning card of each worktree that is gone from the disk: no target visits it any more, so `forget`
    never runs for it. A folder that is still there keeps its warning: a worktree list that failed names no target either.
    A failed archive keeps the entry, so the next pass tries again. True on a failure."""
    visited, failed = {target["key"] for target in found}, False
    for key in [k for k in warned if k not in visited and gone(k)]:
        try:
            card = end_warning(warned[key])
        except FAILURES as error:
            say(f"{key}: worktree gone; archiving its warning card failed, the next pass tries again: {error}")
            trace(error)
            failed = True
            continue
        del warned[key]
        say(f"{key}: worktree gone; warning card {card} archived")
    return failed
```

4. Call it in `run_once`. In `engine/muster/cleanup.py`, replace:

```python
        clear_gone()
    failed = settle(dry) or failed
```

with:

```python
        clear_gone()
        failed = forget_gone(warned, found) or failed
    failed = settle(dry) or failed
```

5. Remove the note in `run_once` that is no longer true. Delete this whole line from `engine/muster/cleanup.py`:

```python
    # ponytail: a warning for a worktree removed by hand stays in `warned`; its card stays for the human to close.
```

6. Update the text at the top of the module. In `engine/muster/cleanup.py`, replace:

```text
with the workspace, branch, reason and what each choice does. The card is archived when that state changes; a new
problem opens a new card. This job never pushes, commits, discards, deletes a branch, merges or deploys.
```

with:

```text
with the workspace, branch, reason and what each choice does. The card is archived when that state changes, or
when the worktree is gone from the disk; a new problem opens a new card. This job never pushes, commits, discards,
deletes a branch, merges or deploys.
```

7. Update the manual. In `docs/muster/reference.md`, replace:

```text
  Archive it to keep the worktree.
```

with:

```text
  Archive it to keep the worktree.

When you remove the worktree by hand, the next cleanup archives its warning card. If the folder that held the worktree
is gone too, or its disk is not mounted, the card stays: archive it yourself when you no longer need it.
```

8. Run the Verify command. All tests pass. Its last part takes the script out of the design file and runs it. It prints `repro: no card is left behind`.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py && sed -n '/^~~~~sh$/,/^~~~~$/p' docs/decisions/2026-12-11-a-card-posted-before-its-id-is-found-again.md | sed '/^~~~~/d' | bash`

## Known limits

- When a post stops after the key was saved and before the card was made (a crash, or a board that fails), the end step makes one card and archives it at once. This is true for the reminder and for the warning. Nobody is told.
- When muster crashes after it archived a card by its key and before it saved the id, the next pass makes one more card and archives it at once. Nobody is told.
- When a person removes the worktree and also the folder that held it, the warning card stays. Muster cannot tell this from a disk that is not mounted. A person can archive it. A wrong archive is worse: it would ask the human twice.
- When a disk is mounted exactly on the folder that holds the worktrees, and the system leaves that folder empty after the unmount, muster reads the worktree as removed and archives the card. When the disk comes back, the human gets one new card. To see the difference, muster would have to save facts about the disk with each warning. That is not worth its upkeep for one extra card.
- A card that an older muster lost, on a hold that is already finished, stays on the board. Archive it by hand.
- The tests use a fake board or the files board. They do not kill a real process. CI runs the suite with a real Hermes checkout.
