import io
import json

from muster import cli, configure


def call(monkeypatch, capsys, payload):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(payload)))
    status = cli.standalone(['settings'])
    return status, json.loads(capsys.readouterr().out)


def test_read_and_save_first_settings(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    monkeypatch.setattr(configure, 'gh_user', lambda: ('me', 7))
    status, initial = call(monkeypatch, capsys, {})
    assert status == 0 and not initial['exists']
    assert initial['user'] == {'login': 'me', 'id': 7}
    values = {'approver_login': 'me', 'approver_id': 7, 'repos': ['o/a']}
    status, saved = call(monkeypatch, capsys, {'version': initial['version'], 'values': values})
    assert status == 0 and saved['exists'] and saved['repos'][0]['slug'] == 'o/a'
    assert saved['values']['repos'] == ['o/a']


def test_check_stale_and_preserve_comments(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    path = tmp_path / 'config.toml'
    original = '# keep\nboard = "old"\nrepos = ["o/a"]\napprover_login = "me"\napprover_id = 7\n'
    path.write_text(original)
    _, initial = call(monkeypatch, capsys, {})
    request = {'version': initial['version'], 'values': {'label': 'ready'}, 'check': True}
    assert call(monkeypatch, capsys, request)[0] == 0
    assert path.read_text() == original
    request.pop('check')
    assert call(monkeypatch, capsys, request)[0] == 0
    assert '# keep' in path.read_text() and original.splitlines()[1] in path.read_text()
    assert [p.read_text() for p in tmp_path.glob('config.toml.bak-*')] == [original]
    status, response = call(monkeypatch, capsys, request)
    assert status == 1 and response['stale']


def test_bad_inputs_do_not_write(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    monkeypatch.setattr(configure, 'gh_user', lambda: None)
    _, initial = call(monkeypatch, capsys, {})
    good = {'approver_login': 'me', 'approver_id': 7, 'repos': ['o/a']}
    for changes in ({'bogus': 1}, {'repos': ['o/a', 'O/A']}, {'repos': [3]},
                    {'approver_id': True}, {'role_agent_domains': ['*']},
                    {'model_names': ['pi:sonnet=']}, {'model_names': ['pi:sonnet=bare']}, {'model_names': ['pi:sonnet=provider/']},
                    {'label': 'bad\x00label'},
                    {'auto_approvers': [3]}, {'auto_approvers': [{'login': 'bot', 'id': 5, 'repos': [3]}]}):
        status, response = call(monkeypatch, capsys, {'version': initial['version'], 'values': {**good, **changes}})
        assert status == 1 and 'error' in response
        assert not (tmp_path / 'config.toml').exists()


def test_change_during_validation_is_stale(tmp_path, monkeypatch, capsys):
    from muster import settings

    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    monkeypatch.setattr(configure, 'gh_user', lambda: None)
    _, initial = call(monkeypatch, capsys, {})
    validate = settings.validate
    def edit(values):
        validate(values)
        (tmp_path / 'config.toml').write_text('# concurrent\n')
    monkeypatch.setattr(settings, 'validate', edit)
    status, response = call(monkeypatch, capsys, {'version': initial['version'], 'values': {
        'approver_login': 'me', 'approver_id': 7, 'repos': ['o/a']}})
    assert status == 1 and response['stale']
    assert (tmp_path / 'config.toml').read_text() == '# concurrent\n'


def test_check_detects_change_during_validation(tmp_path, monkeypatch, capsys):
    from muster import settings

    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    monkeypatch.setattr(configure, 'gh_user', lambda: None)
    _, initial = call(monkeypatch, capsys, {})
    validate = settings.validate
    def edit(values):
        validate(values)
        (tmp_path / 'config.toml').write_text('# concurrent\n')
    monkeypatch.setattr(settings, 'validate', edit)
    status, response = call(monkeypatch, capsys, {'version': initial['version'], 'check': True, 'values': {
        'approver_login': 'me', 'approver_id': 7, 'repos': ['o/a']}})
    assert status == 1 and response['stale']


def test_multiple_bots_and_repo_arrays_round_trip(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    monkeypatch.setattr(configure, 'gh_user', lambda: None)
    (tmp_path / 'release-code').write_text('secret-hash')
    _, initial = call(monkeypatch, capsys, {})
    values = {'approver_login': 'me', 'approver_id': 7, 'repos': ['o/a', 'o/b=/tmp/b@main'],
              'auto_approvers': [{'login': 'one', 'id': 1, 'repos': ['o/a']},
                                 {'login': 'two', 'id': 2, 'repos': ['o/b']}],
              'live_check': ['o/a=echo ok'], 'deploy_branch': ['o/a=production']}
    status, response = call(monkeypatch, capsys, {'version': initial['version'], 'values': values})
    assert status == 0 and response['values']['auto_approvers'] == values['auto_approvers']
    assert response['repos'][1] == {'slug': 'o/b', 'path': '/tmp/b', 'base': 'main'}
    assert 'secret-hash' not in json.dumps(response)


def test_unknown_existing_setting_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    (tmp_path / 'config.toml').write_text('unrelated = "keep"\n')
    status, response = call(monkeypatch, capsys, {})
    assert status == 1 and 'unrelated' in response['error']
    assert (tmp_path / 'config.toml').read_text() == 'unrelated = "keep"\n'


def test_configure_accepts_retired_board(tmp_path, monkeypatch):
    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    assert configure.problem({'approver_login': 'me', 'approver_id': 7, 'repos': ['o/a']}, {"board": "old"}) is None


def test_two_saves_at_publication_keep_one_unique_backup(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / 'config.toml'
    path.write_text('original')
    barrier = Barrier(2)
    def save(text):
        barrier.wait()
        try:
            configure.save(path, 'original', True, text)
            return 'saved'
        except ValueError:
            return 'stale'
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, ['first', 'second'])) == ['saved', 'stale']
    assert path.read_text() in ('first', 'second')
    assert [p.read_text() for p in tmp_path.glob('config.toml.bak-*')] == ['original']
    current = path.read_text()
    configure.save(path, current, True, 'third')
    assert sorted(p.read_text() for p in tmp_path.glob('config.toml.bak-*')) == sorted(['original', current])


def test_invalid_existing_settings_are_controlled_errors(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    path = tmp_path / 'config.toml'
    for text in ('repos = 4\n', 'label = 2020-01-01\n', 'label = "\\u0000"\n'):
        path.write_text(text)
        status, response = call(monkeypatch, capsys, {})
        assert status == 1 and 'error' in response


def test_save_follows_config_symlink(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    path = tmp_path / 'config.toml'
    target = tmp_path / 'actual.toml'
    target.write_text('repos = ["o/a"]\napprover_login = "me"\napprover_id = 7\n')
    path.symlink_to(target)
    _, initial = call(monkeypatch, capsys, {})
    status, _ = call(monkeypatch, capsys, {'version': initial['version'], 'values': {'label': 'ready'}})
    assert status == 0 and path.is_symlink() and 'ready' in target.read_text()


def test_validation_does_not_expose_commands_or_accept_bad_models_and_domains(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    monkeypatch.setattr(configure, 'gh_user', lambda: None)
    _, initial = call(monkeypatch, capsys, {})
    good = {'approver_login': 'me', 'approver_id': 7, 'repos': ['o/a']}
    for changes in ({'live_check': ['wrong/repo=secret-token-123']},
                    {'model_names': [' pi:sonnet=bare']},
                    {'role_prepare_domains': ['bad..example']}):
        status, response = call(monkeypatch, capsys, {'version': initial['version'], 'values': {**good, **changes}})
        assert status == 1 and 'error' in response
        assert 'secret-token-123' not in json.dumps(response)


def test_provider_model_with_trailing_whitespace_needs_model(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MUSTER_HOME', str(tmp_path))
    monkeypatch.setattr(configure, 'gh_user', lambda: None)
    _, initial = call(monkeypatch, capsys, {})
    status, response = call(monkeypatch, capsys, {'version': initial['version'], 'values': {
        'approver_login': 'me', 'approver_id': 7, 'repos': ['o/a'],
        'model_names': [' pi:sonnet=provider/ ']}})
    assert status == 1 and 'error' in response
