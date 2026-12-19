import io
import json

from muster import adhoc, launcher, pipeline, runs


def test_observations_are_scoped_to_the_launch_and_prompt(tmp_path, monkeypatch):
    monkeypatch.setattr(runs, 'run_dir', lambda card: tmp_path)
    launch = {'sha256': 'brief', 'prompt': {'at': 10}}
    launcher.append_receipt(tmp_path, {'sha256': 'brief'}, {'session_id': 'one'}, 10)
    for session, event, at in [('one', 'stop', 9), ('two', 'tool', 12), ('one', 'tool', 13)]:
        launcher.append_receipt(tmp_path, {'event': event}, {'session_id': session}, at)
    assert pipeline.session_seen({'card': 'run'}, launch) == {'tool': 13}


def test_subagent_observation_is_not_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr(runs, 'run_dir', lambda card: tmp_path)
    payload = {'hook_event_name': 'PostToolUse', 'session_id': 'one', 'agent_id': 'child'}
    adhoc.handle('run', 'prompt', io.StringIO(json.dumps(payload)))
    assert list(launcher.session_events(tmp_path, 0)) == []


def test_unbound_and_ambiguous_launches_borrow_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(runs, 'run_dir', lambda card: tmp_path)
    launch = {'sha256': 'brief', 'prompt': {'at': 10}}
    launcher.append_receipt(tmp_path, {'event': 'stop'}, {'session_id': 'one'}, 12)
    assert pipeline.session_seen({'card': 'run'}, launch) == {}
    for session in ('one', 'two'):
        launcher.append_receipt(tmp_path, {'sha256': 'brief'}, {'session_id': session}, 10)
    assert pipeline.session_seen({'card': 'run'}, launch) == {}


def test_observation_rejects_subagent_but_records_parent(tmp_path, monkeypatch):
    from muster import progress
    monkeypatch.setattr(runs, 'run_dir', lambda card: tmp_path)
    monkeypatch.setattr(progress, 'touch', lambda *args: None)
    payload = {'hook_event_name': 'PostToolUse', 'session_id': 'one'}
    progress.hooked('run', 'prompt', {**payload, 'agent_id': 'child'})
    assert list(launcher.session_events(tmp_path, 0)) == []
    progress.hooked('run', 'prompt', payload)
    assert [r['event'] for r in launcher.session_events(tmp_path, 0)] == ['tool']


def test_each_ready_session_needs_its_own_stop(tmp_path, monkeypatch):
    from muster import core, multiplexers
    monkeypatch.setattr(runs, 'run_dir', lambda card: tmp_path)
    monkeypatch.setattr(runs, 'owned', lambda card: False)
    monkeypatch.setattr(pipeline, 'save', lambda *args: None)
    monkeypatch.setattr(core, 'kind_of', lambda rec: 'claude')
    class Mux:
        def agent(self, pane):
            return {'agent': 'claude', 'agent_status': 'idle'}
    monkeypatch.setattr(multiplexers, 'of', lambda rec: Mux())
    recs = [{'pane': s, 'sha256': s, 'prompt': {'at': 10}} for s in ('one', 'two')]
    for rec in recs:
        launcher.append_receipt(tmp_path, {'sha256': rec['sha256']}, {'session_id': rec['pane']}, 10)
    launcher.append_receipt(tmp_path, {'event': 'stop'}, {'session_id': 'one'}, 11)
    state = {'sessions': recs}
    assert not pipeline.turn_ended({'card': 'run'}, state)
    launcher.append_receipt(tmp_path, {'event': 'stop'}, {'session_id': 'two'}, 12)
    assert pipeline.turn_ended({'card': 'run'}, state)


def test_missing_identity_uses_readiness_and_new_prompt_invalidates_stop(tmp_path, monkeypatch):
    from muster import core, multiplexers
    monkeypatch.setattr(runs, 'run_dir', lambda card: tmp_path)
    monkeypatch.setattr(runs, 'owned', lambda card: False)
    monkeypatch.setattr(pipeline, 'save', lambda *args: None)
    monkeypatch.setattr(core, 'kind_of', lambda rec: 'claude')
    monkeypatch.setattr(multiplexers, 'of', lambda rec: type('Mux', (), {
        'agent': lambda self, pane: {'agent': 'claude', 'agent_status': 'idle'}})())
    rec = {'pane': 'one', 'sha256': 'brief', 'prompt': {'at': 0}}
    assert not pipeline.turn_ended({'card': 'run'}, {'sessions': [rec]})
    rec['prompt']['at'] = 10
    payload = {'session_id': 'one'}
    launcher.append_receipt(tmp_path, {'sha256': 'brief'}, payload, 10)
    launcher.append_receipt(tmp_path, {'event': 'stop'}, payload, 11)
    launcher.append_receipt(tmp_path, {'event': 'prompt'}, payload, 12)
    rec['idle_since'] = None
    assert not pipeline.turn_ended({'card': 'run'}, {'sessions': [rec]})


def test_tool_after_stop_requires_fresh_readiness(tmp_path, monkeypatch):
    from muster import core, multiplexers
    monkeypatch.setattr(runs, 'run_dir', lambda card: tmp_path)
    monkeypatch.setattr(runs, 'owned', lambda card: False)
    monkeypatch.setattr(pipeline, 'save', lambda *args: None)
    monkeypatch.setattr(core, 'kind_of', lambda rec: 'claude')
    monkeypatch.setattr(multiplexers, 'of', lambda rec: type('Mux', (), {
        'agent': lambda self, pane: {'agent': 'claude', 'agent_status': 'idle'}})())
    rec = {'pane': 'one', 'sha256': 'brief', 'prompt': {'at': 10}}
    payload = {'session_id': 'one'}
    launcher.append_receipt(tmp_path, {'sha256': 'brief'}, payload, 10)
    launcher.append_receipt(tmp_path, {'event': 'stop'}, payload, 11)
    launcher.append_receipt(tmp_path, {'event': 'tool'}, payload, 12)
    assert not pipeline.turn_ended({'card': 'run'}, {'sessions': [rec]})


def test_silent_without_identity_or_prompt_is_not_proven(tmp_path, monkeypatch):
    monkeypatch.setattr(runs, 'run_dir', lambda card: tmp_path)
    assert not pipeline.silent('run', {'kind': 'pi'})


def test_silent_requires_heartbeat_after_latest_prompt(monkeypatch):
    monkeypatch.setattr(pipeline, 'session_seen', lambda run, rec: {'beat': 10, 'prompt': 20})
    assert not pipeline.silent('run', {'kind': 'pi', 'prompt': {'at': 1}})


def test_new_unbound_prompt_restarts_old_readiness_clock(tmp_path, monkeypatch):
    from muster import core, multiplexers
    monkeypatch.setattr(runs, 'run_dir', lambda card: tmp_path)
    monkeypatch.setattr(runs, 'owned', lambda card: False)
    monkeypatch.setattr(pipeline, 'save', lambda *args: None)
    monkeypatch.setattr(core, 'kind_of', lambda rec: 'claude')
    monkeypatch.setattr(multiplexers, 'of', lambda rec: type('Mux', (), {
        'agent': lambda self, pane: {'agent': 'claude', 'agent_status': 'idle'}})())
    rec = {'pane': 'one', 'sha256': 'brief', 'prompt': {'at': 20}, 'idle_since': 10}
    assert not pipeline.turn_ended({'card': 'run'}, {'sessions': [rec]})
    assert rec['idle_since'] > 20


def test_native_subagent_activity_is_session_scoped_tool_progress(tmp_path, monkeypatch):
    from muster import progress
    monkeypatch.setattr(runs, 'run_dir', lambda card: tmp_path)
    monkeypatch.setattr(progress, 'touch', lambda *args: None)
    launch = {'sha256': 'brief', 'prompt': {'at': 10}, 'kind': 'pi'}
    launcher.append_receipt(tmp_path, {'sha256': 'brief'}, {'session_id': 'one'}, 10)
    progress.hooked('run', 'prompt', {'hook_event_name': 'SubagentActivity', 'session_id': 'two', 'at': 12})
    assert pipeline.session_seen({'card': 'run'}, launch) == {}
    progress.hooked('run', 'prompt', {'hook_event_name': 'SubagentActivity', 'session_id': 'one', 'at': 13})
    assert pipeline.session_seen({'card': 'run'}, launch) == {'tool': 13}
    assert not pipeline.silent('run', launch)


def test_file_backed_reference_rejects_known_sibling_or_provider(tmp_path):
    launch = {"settings": "settings-2.json", "startup_file": "startup-2.md",
              "sha256": "reference", "prompt": {"at": 20}}
    sibling = {"settings": "settings-1.json", "sha256": "other", "prompt": {"at": 10}}
    (tmp_path / "run.json").write_text(json.dumps({"pipeline_state": {"sessions": [sibling, launch]}}))
    launcher.append_receipt(tmp_path, {"sha256": "other"}, {"session_id": "sibling"}, 12)
    launcher.append_receipt(tmp_path, {"sha256": "reference"}, {"session_id": "sibling"}, 21)
    assert launcher.first_prompt_session(tmp_path, launch) is None
    launch["prompt"]["at"] = 30
    launch["prompt"]["session"] = "original"
    launcher.append_receipt(tmp_path, {"sha256": "reference"}, {"session_id": "replacement"}, 31)
    assert launcher.first_prompt_session(tmp_path, launch) is None
