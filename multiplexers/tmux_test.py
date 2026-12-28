import contextlib
import io
import json
import importlib.util
import os
import pty
import re
import shutil
import unittest
import tempfile
import time
import struct
import socket
import subprocess
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('standalone_tmux', os.path.join(os.path.dirname(__file__), 'tmux.py'))
tmux = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tmux)


class DetectTest(unittest.TestCase):
    def test_select_server_uses_only_explicit_socket(self):
        with patch.dict(os.environ, {'TMUX': '/tmp/a,1,0', 'TMUX_PANE': '%1'}), patch.object(tmux, 'command', return_value='42\n42') as run, patch.object(tmux, 'start_time', return_value='start'):
            self.assertEqual(tmux.select_server('/tmp/b'), {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'})
            run.assert_called_once_with('tmux', '-N', '-S', '/tmp/b', '-f', '/dev/null', 'list-panes', '-a', '-F', '#{pid}')
        for output in ('', '42\n43', '0', 'bad'):
            with self.subTest(output=output), patch.object(tmux, 'command', return_value=output), self.assertRaises(ValueError):
                tmux.select_server('/tmp/b')
        with self.assertRaises(ValueError):
            tmux.select_server('relative')

    def test_selected_launch_guards_creation_and_checks_child_server(self):
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        row = {'server_pid': 42, 'server_started': 'start', 'pid': 11}
        with patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t42/%1/11']) as run, patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', return_value=True):
            self.assertEqual(tmux.launch('/tmp/b', '/tmp', 'codex', '', 'brief', selected), row)
            self.assertEqual(run.call_args_list[0].args[:6], ('tmux', '-N', '-S', '/tmp/b', '-f', '/dev/null'))
            self.assertIn('#{==:#{pid},42}', run.call_args_list[0].args)
        with patch.object(tmux, 'command', return_value='forge-refused'), patch.object(tmux, 'observe') as observe, self.assertRaises(tmux.LaunchUncertain):
            tmux.launch('/tmp/b', '/tmp', 'codex', '', 'brief', selected)
        observe.assert_not_called()
        with patch.object(tmux, 'command', return_value='%1'), patch.object(tmux, 'observe', return_value={**row, 'server_started': 'new'}), self.assertRaises(tmux.LaunchUncertain):
            tmux.launch('/tmp/b', '/tmp', 'codex', '', 'brief', selected)

    def test_selected_cli_requires_original_context_before_creation(self):
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        address = {'thread': 'original'}
        argv = ['tmux.py', 'launch-selected', json.dumps(selected), json.dumps(address), '/tmp', 'codex', '', 'brief']
        with patch.object(tmux.sys, 'argv', argv), patch.object(tmux, 'select_server', return_value=selected), patch.object(tmux, 'codex_address', return_value={'thread': 'other'}), patch.object(tmux, 'launch') as launch, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(tmux.main(), 1)
            launch.assert_not_called()

    def test_selected_launch_quotes_native_arguments(self):
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        row = {'server_pid': 42, 'server_started': 'start', 'pid': 11}
        brief = "a ; b\n' $x #y"
        with patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t42/%1/11']) as run, patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', return_value=True):
            tmux.launch('/tmp/b', '/tmp', 'codex', 'model', brief, selected)
            native = run.call_args_list[0].args[-2]
            self.assertIn(brief, words(native))
            self.assertEqual(words(native).count(';'), 1)

    def test_report_ignores_worker_context_and_does_not_retry(self):
        row = {'endpoint': 'unix:///tmp/s', 'thread': '12345678-1234-1234-1234-123456789abc', 'server_pid': 42, 'server_started': 'start', 'socket_path': '/tmp/s', 'socket_dev': 1, 'socket_ino': 2}
        with patch.dict(os.environ, {'CODEX_THREAD_ID': 'different'}), patch.object(tmux, 'start_time', return_value='start'), patch.object(tmux, 'codex_endpoint', return_value=row['endpoint']), patch.object(tmux, 'codex_listener', return_value={key: row[key] for key in ('socket_path', 'socket_dev', 'socket_ino')}), patch.object(tmux, 'command', side_effect=OSError('CANARY')) as run:
            with self.assertRaises(OSError):
                tmux.codex_report(json.dumps(row), 'secret')
            run.assert_called_once_with('codex', 'queue', '--remote', row['endpoint'], '--thread', row['thread'], '--message', 'secret')
        error = io.StringIO()
        with patch.object(tmux.sys, 'argv', ['tmux.py', 'codex-report', json.dumps(row), 'secret']), patch.object(tmux, 'start_time', return_value='start'), patch.object(tmux, 'codex_endpoint', return_value=row['endpoint']), patch.object(tmux, 'codex_listener', return_value={key: row[key] for key in ('socket_path', 'socket_dev', 'socket_ino')}), patch.object(tmux, 'command', side_effect=OSError('CANARY')) as run, contextlib.redirect_stderr(error):
            self.assertEqual(tmux.main(), 1)
            self.assertEqual(run.call_count, 1)
            self.assertNotIn('CANARY', error.getvalue())
            self.assertNotIn('secret', error.getvalue())

    def test_codex_settlement_validates_pinned_address_before_and_after_read(self):
        original = '12345678-1234-1234-1234-123456789abc'
        worker = '12345678-1234-1234-1234-123456789abd'
        row = {'thread': original, 'socket_path': '/tmp/pinned'}
        with tempfile.TemporaryDirectory() as package:
            with patch.object(tmux, 'validate_codex_address', return_value=row) as validate, patch.object(tmux, 'command', return_value='{"settled":2}') as run:
                self.assertEqual(tmux.codex_settled('address', '/tmp/worker', worker, 'done', package), 2)
                self.assertEqual(validate.call_count, 2)
                self.assertEqual(run.call_args.args[0], 'node')
                self.assertEqual(run.call_args.args[-4:], ('/tmp/pinned', '/tmp/worker', worker, package))
            with patch.object(tmux, 'validate_codex_address', return_value=row), patch.object(tmux, 'command') as run:
                for candidate, outcome in ((worker, 'blocked'), (original, 'done'), ('bad', 'done')):
                    with self.assertRaises(ValueError):
                        tmux.codex_settled('address', '/tmp/worker', candidate, outcome, package)
                run.assert_not_called()
            with patch.object(tmux, 'validate_codex_address', side_effect=[row, ValueError('changed')]), patch.object(tmux, 'command', return_value='{"settled":1}'), self.assertRaises(ValueError):
                tmux.codex_settled('address', '/tmp/worker', worker, 'failed', package)
            with patch.object(tmux, 'validate_codex_address', return_value=row), patch.object(tmux, 'command', return_value='{}'), self.assertRaises(ValueError):
                tmux.codex_settled('address', '/tmp/worker', worker, 'done', package)

    def test_codex_settlement_refusal_reports_only_allowlisted_stage(self):
        original = '12345678-1234-1234-1234-123456789abc'
        worker = '12345678-1234-1234-1234-123456789abd'
        row = {'thread': original, 'socket_path': '/tmp/CANARY'}
        with tempfile.TemporaryDirectory() as package:
            argv = ['tmux.py', 'codex-settled', 'CANARY-address', '/tmp/CANARY-checkout', worker, 'done', package]
            cases = (
                ([ValueError('CANARY endpoint')], None, 'endpoint precheck refused'),
                ([row], subprocess.CalledProcessError(1, ['node', 'CANARY'], output='{"refused":"loaded metadata unavailable"}'), 'loaded metadata unavailable'),
                ([row], subprocess.CalledProcessError(1, ['node', 'CANARY'], output='{"refused":"loaded turns list RPC refused"}'), 'loaded turns list RPC refused'),
                ([row], subprocess.CalledProcessError(1, ['node', 'CANARY'], output='{"refused":"CANARY payload"}'), 'reader refused'),
                ([row], subprocess.TimeoutExpired(['node', 'CANARY'], 10, output='CANARY'), 'reader timed out'),
                ([row], OSError('CANARY'), 'reader unavailable'),
                ([row, ValueError('CANARY changed')], '{"settled":1}', 'endpoint postcheck refused'),
                ([row, row], '{"settled":"CANARY"}', 'reader result invalid'),
            )
            for validation, result, expected in cases:
                with self.subTest(expected=expected), patch.object(tmux.sys, 'argv', argv), patch.object(tmux, 'validate_codex_address', side_effect=validation), patch.object(tmux, 'command', side_effect=[result]) as run, contextlib.redirect_stderr(io.StringIO()) as error:
                    self.assertEqual(tmux.main(), 1)
                    self.assertEqual(error.getvalue(), f'tmux: Codex settlement refused; {expected}\n')
                    if expected == 'endpoint precheck refused':
                        run.assert_not_called()
            entry = Path(package) / 'index.js'
            entry.touch()
            with patch.object(tmux.sys, 'argv', argv[:-1] + [str(entry)]), patch.object(tmux, 'validate_codex_address') as validate, contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(tmux.main(), 1)
                self.assertEqual(error.getvalue(), 'tmux: Codex settlement refused; input invalid\n')
                validate.assert_not_called()

    def test_selected_cli_rejects_wrong_context_and_stale_server(self):
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        address = {'endpoint': 'unix:///tmp/s', 'thread': '12345678-1234-1234-1234-123456789abc', 'server_pid': 50, 'server_started': 'codex-start', 'socket_path': '/tmp/s', 'socket_dev': 1, 'socket_ino': 2}
        argv = ['tmux.py', 'launch-selected', json.dumps(selected), json.dumps(address), '/tmp', 'codex', '', 'brief']
        for captured in ({**address, 'thread': '12345678-1234-1234-1234-123456789abd'}, {**address, 'server_pid': 51}):
            with self.subTest(captured=captured), patch.object(tmux.sys, 'argv', argv), patch.object(tmux, 'select_server', return_value=selected), patch.object(tmux, 'validate_codex_address', return_value=address), patch.object(tmux, 'codex_address', return_value=captured), patch.object(tmux, 'launch') as launch, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(tmux.main(), 1)
                launch.assert_not_called()
        with patch.object(tmux.sys, 'argv', argv), patch.object(tmux, 'select_server', side_effect=[selected, {**selected, 'server_started': 'new'}]), patch.object(tmux, 'validate_codex_address', return_value=address), patch.object(tmux, 'codex_address', return_value=address), patch.object(tmux, 'launch') as launch, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(tmux.main(), 1)
            launch.assert_not_called()
        for invalid in ({**address, 'server_started': ''}, {**address, 'thread': 'bad'},
                        {**address, 'socket_path': 'relative'}, {**address, 'socket_ino': True}):
            with self.assertRaises(ValueError):
                tmux.validate_codex_address(json.dumps(invalid))

    def test_selected_cli_launches_new_worker_without_dispatcher_pane(self):
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        address = {'endpoint': 'unix:///tmp/codex.sock', 'thread': '12345678-1234-1234-1234-123456789abc', 'server_pid': 50, 'server_started': 'codex-start'}
        child = {**selected, 'pane_id': '%2', 'pid': 51, 'started': 'child-start'}
        argv = ['tmux.py', 'launch-selected', json.dumps(selected), json.dumps(address), '/tmp', 'pi', 'mapped', 'brief']
        out = io.StringIO()
        with patch.dict(os.environ, {'TMUX': '/tmp/a,1,0', 'TMUX_PANE': '%0'}), patch.object(tmux.sys, 'argv', argv), patch.object(tmux, 'select_server', return_value=selected) as select, patch.object(tmux, 'validate_codex_address', return_value=address), patch.object(tmux, 'codex_address', return_value=address), patch.object(tmux, 'detect') as detect, patch.object(tmux, 'launch', return_value=child) as launch, contextlib.redirect_stdout(out):
            self.assertEqual(tmux.main(), 0)
            self.assertEqual(json.loads(out.getvalue()), child)
            self.assertTrue(all(call.args == ('/tmp/b',) for call in select.call_args_list))
            detect.assert_not_called()
            launch.assert_called_once_with('/tmp/b', '/tmp', 'pi', 'mapped', 'brief', selected=selected)
        for action in ('observe', 'close'):
            args = ['tmux.py', action, json.dumps(selected)] + (['codex'] if action == 'close' else [])
            with self.subTest(action=action), patch.object(tmux.sys, 'argv', args), patch.object(tmux, 'command') as command, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(tmux.main(), 1)
                command.assert_not_called()

    def test_report_keeps_original_conversation_for_blocked_and_final(self):
        row = {'endpoint': 'unix:///tmp/s', 'thread': '12345678-1234-1234-1234-123456789abc', 'server_pid': 42, 'server_started': 'start', 'socket_path': '/tmp/s', 'socket_dev': 1, 'socket_ino': 2}
        reports = ['slug: blocked', 'slug: done']
        with patch.dict(os.environ, {'CODEX_THREAD_ID': 'successor', 'TMUX_PANE': '%9'}), patch.object(tmux, 'start_time', return_value='start'), patch.object(tmux, 'codex_endpoint', return_value=row['endpoint']), patch.object(tmux, 'codex_listener', return_value={key: row[key] for key in ('socket_path', 'socket_dev', 'socket_ino')}), patch.object(tmux, 'observe') as observe, patch.object(tmux, 'command') as run:
            for report in reports:
                out = io.StringIO()
                with patch.object(tmux.sys, 'argv', ['tmux.py', 'codex-report', json.dumps(row), report]), contextlib.redirect_stdout(out):
                    self.assertEqual(tmux.main(), 0)
                self.assertEqual(out.getvalue(), 'tmux: report queued; receipt unconfirmed\n')
            observe.assert_not_called()
            self.assertEqual([call.args for call in run.call_args_list], [('codex', 'queue', '--remote', row['endpoint'], '--thread', row['thread'], '--message', report) for report in reports])
        with patch.object(tmux, 'start_time', return_value='start'), patch.object(tmux, 'codex_endpoint', return_value='unix:///tmp/other'), patch.object(tmux, 'command') as run, self.assertRaises(ValueError):
            tmux.codex_report(json.dumps(row), 'line')
        run.assert_not_called()

    def test_selected_launch_preserves_all_worker_arguments(self):
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        row = {'server_pid': 42, 'server_started': 'start', 'pid': 11}
        for kind in ('claude', 'codex', 'pi', 'omp'):
            with self.subTest(kind=kind), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t42/%1/11']) as run, patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', return_value=True):
                tmux.launch('/tmp/b', '/tmp', kind, 'mapped', ';', selected)
                native = words(run.call_args_list[0].args[-2])
                self.assertEqual(native[native.index(kind) + 1:native.index('--')], (['--dangerously-bypass-approvals-and-sandbox'] if kind == 'codex' else []) + ['--model', 'mapped'])
                self.assertEqual(native[native.index('--') + 1:native.index('--') + 3], [';', ';'])

    def test_selected_codex_cli_uses_pinned_remote(self):
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        address = {'endpoint': 'unix:///tmp/alias', 'socket_path': '/tmp/pinned'}
        row = {**selected, 'pane_id': '%1', 'pid': 11, 'started': 'child-start'}
        checkout = '/tmp/check out#1'
        argv = ['tmux.py', 'launch-selected', json.dumps(selected), json.dumps(address), checkout, 'codex', 'mapped', 'brief']
        origin = f'forge-abc\t{checkout}\t42/%1/11'
        samples = iter(['11 42 11 11 /bin/codex\n12 11 11 11 helper', '11 42 11 11 /bin/codex'])

        def native(*args, **kwargs):
            if args[0] == 'ps':
                return next(samples)
            return '%1' if 'if-shell' in args else origin

        with patch.object(tmux.sys, 'argv', argv), patch.object(tmux, 'select_server', return_value=selected), patch.object(tmux, 'validate_codex_address', return_value=address), patch.object(tmux, 'codex_address', return_value=address), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=native) as run, patch.object(tmux, 'observe', return_value=row), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(tmux.main(), 0)
            self.assertEqual(json.loads(out.getvalue()), row)
            native = words(run.call_args_list[0].args[-2])
            self.assertEqual(native[native.index('codex'):native.index(';')], ['codex', '--remote', 'unix:///tmp/pinned', '--cd', checkout, '--dangerously-bypass-approvals-and-sandbox', '--model', 'mapped', '--', 'brief'])
            self.assertEqual(native[native.index('-c') + 1], checkout.replace('#', '##'))
            self.assertEqual(sum(call.args[0] == 'ps' for call in run.call_args_list), 2)
            self.assertEqual(sum('new-session' in str(call.args) for call in run.call_args_list), 1)

    def test_remote_startup_refuses_changed_identity_or_origin(self):
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        row = {**selected, 'pane_id': '%1', 'pid': 11, 'started': 'child-start'}
        origin = 'forge-abc\t/tmp\t42/%1/11'
        for changed, metadata in (({**row, 'started': 'replacement'}, origin),
                                  ({**row, 'server_started': 'replacement'}, origin),
                                  (row, 'forge-abc\t/other\t42/%1/11'),
                                  (row, 'other\t/tmp\t42/%1/11'),
                                  (row, 'forge-abc\t/tmp\t42/%1/12')):
            with self.subTest(changed=changed, metadata=metadata), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', origin, metadata]) as run, patch.object(tmux, 'observe', side_effect=[row, changed]), patch.object(tmux, 'owned', return_value=True) as owner, self.assertRaises(tmux.LaunchUncertain):
                tmux.launch('/tmp/b', '/tmp', 'codex', '', 'brief', selected, remote='unix:///tmp/pinned')
            self.assertLessEqual(owner.call_count, 1)
            self.assertEqual(sum('new-session' in str(call.args) for call in run.call_args_list), 1)

    def test_remote_startup_times_out_without_relaunch(self):
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        row = {**selected, 'pane_id': '%1', 'pid': 11, 'started': 'child-start'}
        origin = 'forge-abc\t/tmp\t42/%1/11'
        def native(*args, **kwargs):
            if args[0] == 'ps':
                return '11 42 11 11 /bin/codex\n12 11 11 11 helper'
            return '%1' if 'if-shell' in args else origin

        clock = [0.0]

        def advance(seconds):
            clock[0] += seconds

        with patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=native) as run, patch.object(tmux, 'observe', return_value=row), patch.object(tmux.time, 'monotonic', side_effect=lambda: clock[0]), patch.object(tmux.time, 'sleep', side_effect=advance), self.assertRaisesRegex(tmux.LaunchUncertain, 'direct owner unproved'):
            tmux.launch('/tmp/b', '/tmp', 'codex', '', 'brief', selected, remote='unix:///tmp/pinned')
        self.assertAlmostEqual(clock[0], 2.0)
        self.assertEqual(sum('new-session' in str(call.args) for call in run.call_args_list), 1)
        self.assertTrue(all(call.kwargs.get('deadline') == 2.0 for call in run.call_args_list[1:]))

    def test_remote_observation_commands_share_startup_deadline(self):
        with patch.object(tmux.time, 'monotonic', side_effect=[0.0, 0.5, 1.0]), patch.object(tmux.subprocess, 'check_output', side_effect=['42\t%1\t11\t0', 'server', 'worker']) as run:
            row = tmux.observe('/tmp/b', '%1', deadline=2.0)
            self.assertEqual(row['started'], 'worker')
            self.assertEqual([call.kwargs['timeout'] for call in run.call_args_list], [2.0, 1.5, 1.0])
        with patch.object(tmux.time, 'monotonic', return_value=2.0), patch.object(tmux.subprocess, 'check_output') as run, self.assertRaises(subprocess.TimeoutExpired):
            tmux.command('ps', deadline=2.0)
        run.assert_not_called()


    def test_procargs_preserves_spaces_and_empty_arguments(self):
        data = struct.pack('=i', 3) + b'/bin/codex\0\0\0codex\0a b\0\0ENV=x\0'
        self.assertEqual(tmux.parse_procargs(data), ['codex', 'a b', ''])
        with self.assertRaises(ValueError):
            tmux.parse_procargs(data[:data.index(b'a b') + 3])

    def test_codex_native_socket_address_and_pinned_report(self):
        thread = '12345678-1234-1234-1234-123456789abc'
        env = {'CODEX_THREAD_ID': thread, 'CODEX_SESSION_ID': thread, 'CODEX_TOOL_CALL_ID': 'call'}
        pid = os.getpid()
        native_command = tmux.command
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='fg-') as root, socket.socket(socket.AF_UNIX) as listener:
            target = Path(root).resolve() / 'target'
            alias = Path(root) / 'alias'
            listener.bind(str(target))
            listener.listen(16)
            alias.symlink_to(target)

            def capture_command(*args, **kwargs):
                if args == ('ps', '-A', '-o', 'pid=,ppid=,uid='):
                    return f'{pid} 1 {os.getuid()}'
                return native_command(*args, **kwargs)

            with patch.dict(os.environ, env), patch.object(tmux, 'command', side_effect=capture_command):
                for endpoint in (target, alias):
                    with patch.object(tmux, 'codex_endpoint', return_value=f'unix://{endpoint}'):
                        # Native listener evidence names the bound target.
                        row = tmux.codex_address()
                        self.assertEqual(row['endpoint'], f'unix://{endpoint}')
                        self.assertEqual(row['socket_path'], str(target))
                        self.assertEqual(row['socket_dev'], target.stat().st_dev)
                        self.assertEqual(row['socket_ino'], target.stat().st_ino)
                with patch.object(tmux, 'codex_endpoint', return_value=f'unix://{alias}'):
                    with patch.object(tmux, 'command', wraps=capture_command) as run:
                        def queue(*args, **kwargs):
                            if args[0] == 'codex':
                                # Simulate an alias swap after validation, at native CLI entry.
                                alias.unlink()
                                alias.symlink_to(Path(root) / 'other')
                                return ''
                            return capture_command(*args, **kwargs)
                        run.side_effect = queue
                        tmux.codex_report(json.dumps(row), 'message')
                        self.assertEqual([call.args for call in run.call_args_list if call.args[0] == 'codex'],
                                         [('codex', 'queue', '--remote', f'unix://{target}', '--thread', thread, '--message', 'message')])

    def test_codex_native_socket_refuses_changed_or_unrelated_listener(self):
        pid = os.getpid()
        thread = '12345678-1234-1234-1234-123456789abc'
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='fg-') as root, socket.socket(socket.AF_UNIX) as listener, socket.socket(socket.AF_UNIX) as replacement:
            target = Path(root).resolve() / 'target'
            alias = Path(root) / 'alias'
            other = Path(root).resolve() / 'other'
            listener.bind(str(target))
            listener.listen(16)
            replacement.bind(str(other))
            replacement.listen(16)
            alias.symlink_to(target)
            endpoint = f'unix://{alias}'
            row = {'endpoint': endpoint, 'server_pid': pid, 'server_started': 'start',
                   'thread': thread, **tmux.codex_listener(pid, endpoint)}
            with patch.object(tmux, 'start_time', return_value='start'), patch.object(tmux, 'codex_endpoint', return_value=endpoint), patch.object(tmux, 'server_sockets', return_value=[str(target), str(other)]), patch.object(tmux, 'command') as run:
                for destination in (None, Path(root) / 'missing', other):
                    alias.unlink()
                    if destination is not None:
                        alias.symlink_to(destination)
                    with self.subTest(destination=destination), patch.object(tmux.socket, 'socket', wraps=socket.socket) as connect:
                        with self.assertRaises((OSError, ValueError)):
                            tmux.codex_report(json.dumps(row), 'message')
                        connect.assert_not_called()
                    if destination is None:
                        alias.symlink_to(target)
                alias.unlink()
                alias.symlink_to(target)
                for change in ({'socket_ino': row['socket_ino'] + 1}, {'socket_dev': row['socket_dev'] + 1}):
                    with self.subTest(change=change), patch.object(tmux.socket, 'socket', wraps=socket.socket) as connect:
                        with self.assertRaises((OSError, ValueError)):
                            tmux.codex_report(json.dumps({**row, **change}), 'message')
                        connect.assert_not_called()
                for change in ({'server_pid': pid + 1}, {'server_started': 'old'}):
                    with self.subTest(change=change), self.assertRaises((OSError, ValueError)):
                        tmux.codex_report(json.dumps({**row, **change}), 'message')
                def changed_alias(_pid):
                    alias.unlink()
                    alias.symlink_to(other)
                    return [str(target), str(other)]

                with patch.object(tmux, 'server_sockets', side_effect=changed_alias), patch.object(tmux.socket, 'socket', wraps=socket.socket) as connect:
                    with self.assertRaises(ValueError):
                        tmux.codex_report(json.dumps(row), 'message')
                    connect.assert_not_called()
                alias.unlink()
                alias.symlink_to(target)
                # Replace the filesystem object while preserving the old bound name.
                target.unlink()
                other.rename(target)
                with patch.object(tmux.socket, 'socket', wraps=socket.socket) as connect:
                    with self.assertRaises((OSError, ValueError)):
                        tmux.codex_report(json.dumps(row), 'message')
                    connect.assert_not_called()
                run.assert_not_called()

    def test_codex_address_requires_matching_context_and_owned_explicit_endpoint(self):
        thread = '12345678-1234-1234-1234-123456789abc'
        env = {'CODEX_THREAD_ID': thread, 'CODEX_SESSION_ID': thread, 'CODEX_TOOL_CALL_ID': 'call'}
        with patch.dict(os.environ, env, clear=True), patch.object(tmux.os, 'getpid', return_value=10), patch.object(tmux, 'command', return_value=f'10 20 {os.getuid()}\n20 1 {os.getuid()}'), patch.object(tmux, 'process_argv', side_effect=lambda pid: ['tool'] if pid == 10 else ['codex', 'app-server', '--listen', 'unix:///tmp/a b']), patch.object(tmux, 'start_time', return_value='start'), patch.object(tmux, 'codex_listener', return_value={'socket_path': '/tmp/a b', 'socket_dev': 1, 'socket_ino': 2}):
            self.assertEqual(tmux.codex_address(), {'endpoint': 'unix:///tmp/a b', 'thread': thread, 'server_pid': 20, 'server_started': 'start', 'socket_path': '/tmp/a b', 'socket_dev': 1, 'socket_ino': 2})
            with patch.object(tmux, 'codex_listener', side_effect=ValueError('unowned')), self.assertRaises(ValueError):
                tmux.codex_address()
            with patch.object(tmux, 'start_time', side_effect=['old', 'new']), self.assertRaises(ValueError):
                tmux.codex_address()
            with patch.dict(os.environ, {'CODEX_SESSION_ID': 'wrong'}), self.assertRaises(ValueError):
                tmux.codex_address()
            with patch.dict(os.environ, {'CODEX_TOOL_CALL_ID': ''}), self.assertRaises(ValueError):
                tmux.codex_address()
            with patch.object(tmux, 'process_argv', return_value=['codex', 'app-server']), self.assertRaises(ValueError):
                tmux.codex_address()

    def test_codex_address_skips_ancestor_of_another_user(self):
        # macOS refuses another user's process arguments: a root-owned login above Codex must not end the walk.
        thread = '12345678-1234-1234-1234-123456789abc'
        env = {'CODEX_THREAD_ID': thread, 'CODEX_SESSION_ID': thread, 'CODEX_TOOL_CALL_ID': 'call'}
        me = os.getuid()
        table = f'10 20 {me}\n20 30 {me}\n30 1 0'

        def endpoint(pid):
            if pid == 30:
                raise OSError('process arguments unavailable')
            return 'unix:///tmp/a' if pid == 20 else None

        with patch.dict(os.environ, env, clear=True), patch.object(tmux.os, 'getpid', return_value=10), patch.object(tmux, 'codex_endpoint', side_effect=endpoint), patch.object(tmux, 'start_time', return_value='start'), patch.object(tmux, 'codex_listener', return_value={'socket_path': '/tmp/a', 'socket_dev': 1, 'socket_ino': 2}):
            with patch.object(tmux, 'command', return_value=table):
                self.assertEqual(tmux.codex_address()['server_pid'], 20)
            with patch.object(tmux, 'command', return_value=table.replace('30 1 0', f'30 1 {me}')):
                with self.assertRaisesRegex(tmux.CodexAddressRefused, 'ancestor arguments unavailable'):
                    tmux.codex_address()

    def test_codex_endpoint_accepts_only_config_settings_before_listen(self):
        listen = ['--listen', 'unix:///tmp/s']
        setting = 'projects={"/x"={trust_level="trusted"}}'
        for args, expected in (
                (listen, 'unix:///tmp/s'), (['-c', setting, *listen], 'unix:///tmp/s'),
                (['--config', 'a=1', '-c', 'b=2', *listen], 'unix:///tmp/s'),
                (['-c', *listen], None), (['-c', 'novalue', *listen], None), (['-c', '--listen', 'unix:///tmp/other', *listen], None),
                (['--stdio', *listen], None), ([*listen, '-c', 'a=1'], None), ([*listen, *listen], None), (['-c', 'a=1'], None),
                (['--listen', 'ws://127.0.0.1:1'], None)):
            with self.subTest(args=args), patch.object(tmux, 'process_argv', return_value=['/opt/bin/codex', 'app-server', *args]):
                self.assertEqual(tmux.codex_endpoint(1), expected)
        for other in (['node', 'app-server', *listen], ['codex'], []):
            with self.subTest(args=other), patch.object(tmux, 'process_argv', return_value=other):
                self.assertIsNone(tmux.codex_endpoint(1))

    def test_codex_address_refusal_reports_only_safe_stage(self):
        thread = '12345678-1234-1234-1234-123456789abc'
        env = {'CODEX_THREAD_ID': thread, 'CODEX_SESSION_ID': thread, 'CODEX_TOOL_CALL_ID': 'call'}
        endpoint = 'unix:///private/CANARY'
        with contextlib.ExitStack() as setup:
            setup.enter_context(patch.dict(os.environ, env, clear=True))
            setup.enter_context(patch.object(tmux.sys, 'argv', ['tmux.py', 'codex-address']))
            setup.enter_context(patch.object(tmux.os, 'getpid', return_value=10))
            setup.enter_context(patch.object(tmux, 'command', return_value=f'10 20 {os.getuid()}\n20 30 {os.getuid()}\n30 1 {os.getuid()}'))
            setup.enter_context(patch.object(tmux, 'codex_endpoint', side_effect=lambda pid: endpoint if pid == 20 else None))
            setup.enter_context(patch.object(tmux, 'start_time', return_value='start'))
            setup.enter_context(patch.object(tmux, 'codex_listener', return_value={'socket_path': '/private/CANARY', 'socket_dev': 1, 'socket_ino': 2}))
            cases = (
                (patch.dict(os.environ, {'CODEX_TOOL_CALL_ID': ''}), 'tool context missing'),
                (patch.dict(os.environ, {'CODEX_SESSION_ID': 'CANARY'}), 'thread identity mismatch'),
                (patch.dict(os.environ, {'CODEX_THREAD_ID': 'CANARY', 'CODEX_SESSION_ID': 'CANARY'}), 'thread identity invalid'),
                (patch.object(tmux, 'command', side_effect=OSError('CANARY')), 'ancestry inspection unavailable'),
                (patch.object(tmux, 'codex_endpoint', side_effect=OSError('CANARY')), 'ancestor arguments unavailable'),
                (patch.object(tmux, 'codex_endpoint', return_value=None), 'explicit app-server ancestor unavailable'),
                (patch.object(tmux, 'codex_listener', side_effect=ValueError('unowned')), 'listener ownership unavailable'),
                (patch.object(tmux, 'start_time', side_effect=['old', 'new']), 'app-server identity changed'),
                (patch.object(tmux, 'codex_endpoint', return_value=endpoint), 'ambiguous app-server ancestry'),
            )
            for change, expected in cases:
                with self.subTest(expected=expected), change, contextlib.redirect_stderr(io.StringIO()) as error:
                    self.assertEqual(tmux.main(), 1)
                    self.assertEqual(error.getvalue(), f'tmux: Codex address refused; {expected}\n')

    def test_codex_report_queues_once_on_original_server(self):
        row = {'endpoint': 'unix:///tmp/server socket', 'thread': '12345678-1234-1234-1234-123456789abc', 'server_pid': 42, 'server_started': 'start', 'socket_path': '/tmp/server socket', 'socket_dev': 1, 'socket_ino': 2}
        with patch.object(tmux, 'start_time', return_value='start'), patch.object(tmux, 'codex_endpoint', return_value=row['endpoint']), patch.object(tmux, 'codex_listener', return_value={key: row[key] for key in ('socket_path', 'socket_dev', 'socket_ino')}), patch.object(tmux, 'command') as run:
            tmux.codex_report(json.dumps(row), 'exact line')
            run.assert_called_once_with('codex', 'queue', '--remote', row['endpoint'], '--thread', row['thread'], '--message', 'exact line')

    def test_codex_report_refuses_stale_server(self):
        row = {'endpoint': 'unix:///tmp/s', 'thread': '12345678-1234-1234-1234-123456789abc', 'server_pid': 42, 'server_started': 'old', 'socket_path': '/tmp/s', 'socket_dev': 1, 'socket_ino': 2}
        with patch.object(tmux, 'start_time', return_value='new'), patch.object(tmux, 'command') as run:
            with self.assertRaises(ValueError):
                tmux.codex_report(json.dumps(row), 'line')
            run.assert_not_called()

    def test_an_own_server_must_still_have_its_codex(self):
        identity = {'socket_path': '/private/tmp/fcx.Ab12Cd/s', 'socket_dev': 1, 'socket_ino': 2}
        thread = '12345678-1234-1234-1234-123456789abc'
        for endpoint, parent, program, expected in (
                ('unix:///tmp/fcx.Ab12Cd/s', 11, '/opt/homebrew/bin/codex', True),
                ('unix:///tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock', 11, 'codex', True),
                ('unix:///tmp/fcx.Ab12Cd/s', 1, 'codex', 'the Codex of this address has ended'),
                ('unix:///tmp/fcx.Ab12Cd/s', 11, '/bin/zsh', 'the parent of this Codex server is no codex program'),
                ('unix:///tmp/shared/s', 1, 'codex', True)):
            address = json.dumps({'endpoint': endpoint, 'thread': thread, 'server_pid': 12, 'server_started': 'then', **identity})
            with self.subTest(endpoint=endpoint, parent=parent, program=program), \
                    patch.object(tmux, 'start_time', return_value='then'), patch.object(tmux, 'codex_endpoint', return_value=endpoint), \
                    patch.object(tmux, 'codex_listener', return_value=identity), \
                    patch.object(tmux, 'command', return_value=f'12 {parent}\n11 1\n'), \
                    patch.object(tmux, 'process_argv', return_value=[program, '--remote', endpoint]):
                if expected is True:
                    self.assertEqual(tmux.validate_codex_address(address)['server_pid'], 12)
                else:
                    with self.assertRaisesRegex(tmux.CodexEnded, f'^{expected}$'):
                        tmux.validate_codex_address(address)

    def test_send_refuses_without_native_command(self):
        error = io.StringIO()
        with patch.object(tmux.sys, "argv", ["tmux.py", "send", "address", "claude", "report"]), patch.object(tmux, "command") as command, contextlib.redirect_stderr(error):
            self.assertEqual(tmux.main(), 1)
        command.assert_not_called()
        self.assertIn("send is unsupported", error.getvalue())

    def test_launch_failure_names_only_generated_session(self):
        with patch.object(tmux.secrets, 'token_hex', return_value='a' * 24), patch.object(tmux, 'command', side_effect=OSError('secret')):
            with self.assertRaises(tmux.LaunchUncertain) as caught:
                tmux.launch('/tmp/socket', '/tmp', 'claude', '', 'secret brief')
            self.assertIn('forge-' + 'a' * 24, str(caught.exception))


    def test_launch_diagnostics_are_fixed(self):
        row = {'server_pid': 10, 'pid': 11}
        cases = [
            ([OSError('CANARY')], row, True, 'native create'),
            (['%1'], OSError('CANARY'), True, 'pane observation'),
            (['%1', OSError('CANARY')], row, True, 'origin read'),
            (['%1', 'CANARY'], row, True, 'origin mismatch: malformed'),
            (['%1', 'CANARY\t/tmp\t10/%1/11'], row, True, 'origin mismatch: session mismatch'),
            (['%1', 'forge-abc\tCANARY\t10/%1/11'], row, True, 'origin mismatch: checkout mismatch'),
            (['%1', 'forge-abc\t/tmp\tCANARY'], row, True, 'origin mismatch: native origin mismatch'),
            (['%1', 'forge-abc\t/tmp\t10/%1/11'], row, False, 'direct owner unproved'),
        ]
        for commands, observation, owner, reason in cases:
            with self.subTest(reason=reason), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=commands), patch.object(tmux, 'observe', side_effect=observation if isinstance(observation, Exception) else None, return_value=row), patch.object(tmux, 'owned', return_value=owner):
                with self.assertRaises(tmux.LaunchUncertain) as caught:
                    tmux.launch('/tmp/s', '/tmp', 'claude', '', 'CANARY')
                self.assertEqual(str(caught.exception), 'forge-abc; ' + reason)
                self.assertNotIn('CANARY', str(caught.exception))

    def test_cli_launch_failure_redacts_inputs(self):
        error = io.StringIO()
        with patch.object(tmux.sys, 'argv', ['tmux.py', 'launch', '/CANARY-socket', '/CANARY-path', 'claude', 'CANARY-model', 'CANARY-payload']), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=OSError('CANARY-error')), contextlib.redirect_stderr(error):
            self.assertEqual(tmux.main(), 1)
        self.assertEqual(error.getvalue(), 'tmux: launch outcome uncertain; inspect session forge-abc; native create\n')

    def test_launch_waits_for_a_starting_agent(self):
        row = {'server_pid': 10, 'server_started': 'then', 'pid': 11}
        with patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t10/%1/11']), patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', side_effect=[False, True]) as owner, patch.object(tmux.time, 'sleep'):
            self.assertEqual(tmux.launch('/tmp/s', '/tmp', 'pi', '', 'brief'), row)
            self.assertEqual(owner.call_count, 2)

    def test_only_claudes_own_caffeinate_is_no_foreground_child(self):
        row = {'socket': '/tmp/s', 'pane_id': '%1', 'pid': 11}
        for kind, parent, child, expected in [
                ('claude', 11, 'caffeinate -i -t 300', True), ('claude', 11, '/usr/bin/caffeinate -i', True),
                ('claude', 12, 'caffeinate -i -t 300', False), ('claude', 11, 'vim caffeinate', False),
                ('pi', 11, 'caffeinate -i -t 300', False)]:
            table = f'11 1 11 11 {kind}\n13 {parent} 11 11 {child}'
            if parent == 12:
                table += '\n12 11 12 11 zsh'
            with self.subTest(kind=kind, parent=parent, child=child), patch.object(tmux, 'command', return_value=table), patch.object(tmux, 'observe', return_value=row):
                self.assertIs(tmux.owned(row, kind), expected)

    def test_a_codex_may_have_exactly_its_own_server_in_the_foreground(self):
        row = {'socket': '/tmp/s', 'pane_id': '%1', 'pid': 11}
        screen = '11 1 11 11 codex --remote unix:///tmp/fcx.Ab12Cd/s'
        own = ['codex', 'app-server', '--listen', 'unix:///tmp/fcx.Ab12Cd/s']
        cases = [
            ('alone', 'codex', screen, own, True),
            ('its own server', 'codex', screen + '\n12 11 11 11 codex app-server', own, True),
            ('settings before listen', 'codex', screen + '\n12 11 11 11 codex app-server',
             ['codex', 'app-server', '-c', 'a b="c d"', '--listen', 'unix:///tmp/fcx.Ab12Cd/s'], True),
            ("the engine's own server", 'codex', screen + '\n12 11 11 11 codex app-server',
             ['codex', 'app-server', '--listen', 'unix:///tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock'], True),
            ('another endpoint', 'codex', screen + '\n12 11 11 11 codex app-server',
             ['codex', 'app-server', '--listen', 'unix:///tmp/shared/s'], False),
            ('a server below another process', 'codex', screen + '\n13 11 13 0 zsh\n12 13 11 11 codex app-server', own, False),
            ('two servers', 'codex', screen + '\n12 11 11 11 codex app-server\n14 11 11 11 codex app-server', own, False),
            ('another kind', 'claude', '11 1 11 11 claude\n12 11 11 11 codex app-server', own, False),
        ]
        for name, kind, table, argv, expected in cases:
            with self.subTest(name), patch.object(tmux, 'command', return_value=table), patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'process_argv', return_value=argv):
                self.assertIs(tmux.owned(row, kind), expected)

    def test_a_codex_that_is_gone_is_a_refusal_with_its_reason_and_nothing_is_queued(self):
        address = json.dumps({'endpoint': 'unix:///tmp/fcx.Ab12Cd/s', 'thread': '12345678-1234-1234-1234-123456789abc', 'server_pid': 50,
                              'server_started': 'start', 'socket_path': '/tmp/x', 'socket_dev': 1, 'socket_ino': 2})
        gone = subprocess.CalledProcessError(1, 'ps')  # ps exits 1 for a process that is gone
        with patch.object(tmux, 'start_time', side_effect=gone), patch.object(tmux, 'command') as run:
            with self.assertRaisesRegex(tmux.CodexEnded, '^the Codex of this address has ended$'):
                tmux.codex_report(address, 'line')
        with patch.object(tmux, 'start_time', side_effect=subprocess.TimeoutExpired('ps', 10)), patch.object(tmux, 'command') as run:
            with self.assertRaisesRegex(ValueError, '^the Codex of this address could not be checked$'):
                tmux.codex_report(address, 'line')
        run.assert_not_called()

    def test_only_a_missing_process_is_an_ended_codex(self):
        address = json.dumps({'endpoint': 'unix:///tmp/fcx.Ab12Cd/s', 'thread': '12345678-1234-1234-1234-123456789abc', 'server_pid': 50,
                              'server_started': 'start', 'socket_path': '/tmp/x', 'socket_dev': 1, 'socket_ino': 2})
        with patch.object(tmux, 'start_time', return_value='start'), \
                patch.object(tmux, 'codex_endpoint', side_effect=subprocess.CalledProcessError(1, 'ps')):
            with self.assertRaisesRegex(ValueError, '^the Codex of this address could not be checked$'):
                tmux.codex_report(address, 'line')

    def test_a_queue_command_with_unreadable_output_may_have_sent_the_report(self):
        broken = UnicodeDecodeError('utf-8', b'\xff', 0, 1, 'invalid start byte')  # a ValueError, but the queue command ran
        with patch.object(tmux, 'validate_codex_address', return_value={'socket_path': '/tmp/x', 'thread': 't'}), \
                patch.object(tmux, 'command', side_effect=broken), self.assertRaises(subprocess.SubprocessError):
            tmux.codex_report('{}', 'line')

    def test_own_server_has_exactly_two_shapes(self):
        for endpoint, expected in (('unix:///tmp/fcx.Ab12Cd/s', True),
                                   ('unix:///tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock', True),
                                   ('unix:///tmp/fcx.Ab12Cd/s2', False), ('unix:///tmp/fcx./s', False),
                                   ('unix:///private/tmp/fcx.Ab12Cd/s', False), ('unix:///tmp/shared/s', False),
                                   ('unix:///tmp/muster-501-ab12cd34/codex-0123.sock', False),
                                   ('unix:///tmp/muster-501-AB12CD34/codex-0123456789abcdef.sock', False)):
            with self.subTest(endpoint):
                self.assertIs(tmux.OWN_SERVER.fullmatch(endpoint) is not None, expected)

    def test_codex_launch_starts_its_own_server_unless_a_server_is_selected(self):
        self.assertTrue(tmux.START.is_file())
        row = {'server_pid': 10, 'pid': 11}
        for kind in ('codex', 'claude', 'pi', 'omp'):
            with self.subTest(kind=kind), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t10/%1/11']) as command, patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', return_value=True):
                tmux.launch('/tmp/s', '/tmp', kind, '', 'brief')
                native = list(command.call_args_list[0].args)
                if kind == 'codex':
                    start = native.index('sh')
                    self.assertEqual(native[start:start + 3], ['sh', str(tmux.START), 'codex'])
                else:
                    self.assertNotIn('sh', native)

    def test_a_codex_with_its_own_server_has_longer_to_start(self):
        # On this path launch reads time.monotonic exactly twice: the end of the wait (0 + 35 or 0 + 5), then one check (6).
        row = {'server_pid': 10, 'pid': 11}
        for kind, started in (('codex', True), ('pi', False)):
            with self.subTest(kind=kind), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t10/%1/11']), patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', side_effect=[False, True]), patch.object(tmux.time, 'sleep'), patch.object(tmux.time, 'monotonic', side_effect=[0, 6, 6]):
                if started:
                    self.assertEqual(tmux.launch('/tmp/s', '/tmp', kind, '', 'brief'), row)
                else:
                    with self.assertRaises(tmux.LaunchUncertain):
                        tmux.launch('/tmp/s', '/tmp', kind, '', 'brief')

    def test_launch_success_unchanged(self):
        row = {'server_pid': 10, 'pid': 11}
        for kind in ('claude', 'codex', 'pi', 'omp'):
            for model in ('', 'mapped-model'):
                with self.subTest(kind=kind, model=model), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t10/%1/11']) as command, patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', return_value=True):
                    self.assertEqual(tmux.launch('/tmp/s', '/tmp', kind, model, 'brief'), row)
                    args = [kind]
                    if kind == 'codex':
                        args.append('--dangerously-bypass-approvals-and-sandbox')
                    if model:
                        args.extend(['--model', model])
                    args.extend(['--', 'brief'])
                    native = command.call_args_list[0].args
                    self.assertEqual(list(native[native.index(kind):native.index(';')]), args)

    def test_launch_tells_a_claude_its_mode(self):
        row = {'server_pid': 10, 'pid': 11}
        on, off = ['env', 'FORGE_NEVER_ASK=1'], ['env', '-u', 'FORGE_NEVER_ASK']
        for kind in ('claude', 'codex', 'pi', 'omp'):
            for mode, prefix in ((None, []), ('ask', off), ('auto', on), ('yolo', on)):
                with self.subTest(kind=kind, mode=mode), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t10/%1/11']) as command, patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', return_value=True):
                    tmux.launch('/tmp/s', '/tmp', kind, '', 'brief', mode=mode)
                    native = command.call_args_list[0].args
                    agent = [kind, *(['--dangerously-bypass-approvals-and-sandbox'] if kind == 'codex' else []), '--', 'brief']
                    if kind == 'codex':
                        agent = ['sh', str(tmux.START), *agent]
                    self.assertEqual(list(native[native.index('/tmp', native.index('-c', native.index('new-session'))) + 1:native.index(';')]),
                                     [*(prefix if kind == 'claude' else []), *agent])

    def test_launch_refuses_an_unknown_mode_before_anything_starts(self):
        with patch.object(tmux, 'command') as command:
            with self.assertRaises(ValueError):
                tmux.launch('/tmp/s', '/tmp', 'claude', '', 'brief', mode='never')
            command.assert_not_called()

    def test_linux_socket_path_keeps_spaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            fd = proc / '123' / 'fd'
            fd.mkdir(parents=True)
            (fd / '3').symlink_to('socket:[456]')
            (proc / 'net').mkdir()
            (proc / 'net/unix').write_text('header\n000: 2 0 0 1 01 456 /tmp/socket , #\n')
            with patch.object(tmux, 'PROC', proc), patch.object(tmux.sys, 'platform', 'linux'):
                self.assertEqual(tmux.server_sockets(123), ['/tmp/socket , #'])

    def test_stale_server_hint_is_not_accepted(self):
        row = {'socket': '/tmp/tmux-test', 'pane_id': '%0', 'pid': 10, 'server_pid': 42}
        with patch.dict(os.environ, {'TMUX': '/tmp/tmux-test,99,0', 'TMUX_PANE': '%0'}), patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', return_value=True):
            self.assertIsNone(tmux.detect('claude', 11))

    def test_missing_lsof_refuses(self):
        with patch.dict(os.environ, {'TMUX': '', 'TMUX_PANE': ''}), patch.object(tmux, 'command', side_effect=['10 1', FileNotFoundError()]):
            self.assertIsNone(tmux.detect('claude', 10))

    def test_ambiguous_discovery_refuses(self):
        rows = {'%1': {'socket': '/tmp/s', 'pane_id': '%1', 'server_pid': 10}, '%2': {'socket': '/tmp/s', 'pane_id': '%2', 'server_pid': 10}}
        with patch.dict(os.environ, {'TMUX': '', 'TMUX_PANE': ''}), patch.object(tmux, 'command', side_effect=['10 1', 'n/tmp/s', '%1\n%2']), patch.object(tmux, 'observe', side_effect=lambda socket, pane: rows[pane]), patch.object(tmux, 'owned', return_value=True):
            self.assertIsNone(tmux.detect('claude', 10))

    def test_launch_origin_mismatch_refuses(self):
        row = {'server_pid': 10, 'pid': 11}
        with patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t10/%1/12']), patch.object(tmux, 'observe', return_value=row):
            with self.assertRaises(tmux.LaunchUncertain):
                tmux.launch('/tmp/s', '/tmp', 'claude', '', 'brief')

    def test_direct_agent_and_shell(self):
        row = {'socket': '/tmp/tmux-test', 'pane_id': '%0', 'pid': 10, 'server_pid': 1}
        with patch.dict(os.environ, {'TMUX': '/tmp/tmux-test,1,0', 'TMUX_PANE': '%0'}), patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'command', return_value='10 1 10 10 /bin/claude\n11 10 11 -1 helper'):
            self.assertEqual(tmux.detect('claude', 11), row)
            self.assertIsNone(tmux.detect('codex', 11))
        with patch.dict(os.environ, {'TMUX': '/tmp/tmux-test,1,0', 'TMUX_PANE': '%0'}), patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'command', return_value='10 1 10 10 /bin/zsh\n11 10 10 10 claude'):
            self.assertIsNone(tmux.detect('claude', 11))


class PairTest(unittest.TestCase):
    pane = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start', 'pane_id': '%1', 'pid': 10, 'started': 'pane-start'}
    address = {'kind': 'pi', 'inbox': '/tmp/m', 'pid': 11, 'started': 'later'}
    kinds = ('claude', 'codex', 'pi', 'omp')

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(tmux.sys, 'argv', ['tmux.py', *argv]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            return tmux.main(), out.getvalue(), err.getvalue()

    def worker_argv(self, pane=None, kind='pi', address=None, worker='pi'):
        return ['launch-worker', json.dumps(pane or self.pane), kind, json.dumps(address or {**self.address, 'kind': kind}), '/tmp/work', worker, 'm', 'brief']

    def test_pair_refuses_every_pair_while_empty(self):
        for worker in self.kinds:
            for dispatcher in ('claude', 'pi', 'omp', 'codex'):
                with self.subTest(worker=worker, dispatcher=dispatcher), patch.object(tmux, 'PAIRS', frozenset()):
                    self.assertEqual(self.run_main('pair', worker, dispatcher), (1, '', 'tmux: pair unproved; work in-session\n'))

    def test_pair_proves_only_listed_pair(self):
        with patch.object(tmux, 'PAIRS', frozenset({('pi', 'claude'), ('pi', 'codex')})):
            for worker, dispatcher in (('pi', 'claude'), ('pi', 'codex')):
                self.assertEqual(self.run_main('pair', worker, dispatcher), (0, 'proven\n', ''))
            for worker, dispatcher in (('pi', 'omp'), ('claude', 'claude'), ('claude', 'codex')):
                self.assertEqual(self.run_main('pair', worker, dispatcher)[0], 1)

    def run_worker(self, pairs=frozenset({('pi', 'pi')}), argv=None, observe=None, owned=True, validate=None, descends=True):
        child = {**self.pane, 'pane_id': '%2', 'pid': 12}
        with patch.object(tmux, 'PAIRS', pairs), patch.object(tmux, 'observe', return_value=observe or self.pane) as obs, patch.object(tmux, 'owned', return_value=owned) as own, \
                patch.object(tmux.harness, 'validate', **(validate or {'return_value': {**self.address}})) as val, patch.object(tmux, 'descends', return_value=descends), \
                patch.object(tmux, 'launch', return_value=child) as launch:
            result = self.run_main(*(argv or self.worker_argv()))
        return result, launch, obs, own, val, child

    def test_launch_worker_launches_once_after_two_checks(self):
        result, launch, obs, own, val, child = self.run_worker()
        self.assertEqual(result[0], 0)
        self.assertEqual(json.loads(result[1]), child)
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        launch.assert_called_once_with('/tmp/b', '/tmp/work', 'pi', 'm', 'brief', selected)
        self.assertEqual((obs.call_count, own.call_count, val.call_count), (2, 2, 2))
        self.assertEqual(own.call_args_list[0].args, (self.pane, 'pi'))

    def test_launch_commands_take_a_mode_as_their_last_two_arguments(self):
        result, launch, *_ = self.run_worker(argv=[*self.worker_argv(), '--mode', 'yolo'])
        self.assertEqual(result[0], 0)
        self.assertEqual(launch.call_args.kwargs, {'mode': 'yolo'})
        with patch.object(tmux, 'launch', return_value={}) as launch:
            self.assertEqual(self.run_main('launch', '/tmp/s', '/tmp', 'claude', '', 'brief', '--mode', 'auto')[0], 0)
            launch.assert_called_once_with('/tmp/s', '/tmp', 'claude', '', 'brief', mode='auto')
            launch.reset_mock()
            self.assertEqual(self.run_main('launch', '/tmp/s', '/tmp', 'claude', '', '--mode')[0], 0)
            launch.assert_called_once_with('/tmp/s', '/tmp', 'claude', '', '--mode')
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        with patch.object(tmux, 'select_server', return_value=selected), patch.object(tmux, 'validate_codex_address', return_value={}), \
                patch.object(tmux, 'codex_address', return_value={}), patch.object(tmux, 'launch', return_value={}) as launch:
            self.assertEqual(self.run_main('launch-selected', json.dumps(selected), '{}', '/tmp', 'claude', '', 'brief', '--mode', 'ask')[0], 0)
            launch.assert_called_once_with('/tmp/b', '/tmp', 'claude', '', 'brief', selected=selected, mode='ask')
        with patch.object(tmux, 'command') as command:
            self.assertEqual(self.run_main('launch', '/tmp/s', '/tmp', 'claude', '', 'brief', '--mode', 'never')[0], 1)
            command.assert_not_called()

    def test_launch_worker_refuses_without_launch(self):
        cases = {
            'pair': dict(pairs=frozenset()),
            'codex dispatcher with an inbox address': dict(pairs=frozenset({('pi', 'codex')}), argv=self.worker_argv(kind='codex')),
            'pane keys': dict(argv=self.worker_argv(pane={**self.pane, 'extra': 1})),
            'pane changed': dict(observe={**self.pane, 'pid': 99}),
            'not owned': dict(owned=False),
            'invalid address': dict(validate={'side_effect': ValueError('x')}),
            'kind differs': dict(validate={'return_value': {**self.address, 'kind': 'claude'}}),
            'foreign recipient': dict(descends=False),
            'brief over the tmux limit': dict(argv=[*self.worker_argv()[:-1], 'x' * 12001]),
        }
        for name, case in cases.items():
            with self.subTest(name):
                result, launch, *_ = self.run_worker(**case)
                self.assertEqual(result[0], 1)
                launch.assert_not_called()

    def test_launch_worker_takes_a_codex_dispatcher_by_its_own_server(self):
        codex = {'endpoint': 'unix:///tmp/fcx.Ab12Cd/s', 'thread': '12345678-1234-1234-1234-123456789abc', 'server_pid': 13,
                 'server_started': 'then', 'socket_path': '/private/tmp/fcx.Ab12Cd/s', 'socket_dev': 1, 'socket_ino': 2}
        argv = ['launch-worker', json.dumps(self.pane), 'codex', json.dumps(codex), '/tmp/work', 'pi', 'm', 'brief']
        with patch.object(tmux, 'validate_codex_address', return_value=codex) as check:
            result, launch, obs, own, val, child = self.run_worker(pairs=frozenset({('pi', 'codex')}), argv=argv)
        self.assertEqual(result[0], 0)
        launch.assert_called_once()
        val.assert_not_called()
        self.assertEqual(check.call_count, 2)
        self.assertEqual(own.call_args_list[0].args, (self.pane, 'codex'))
        for name, options in (('server changed', {'side_effect': ValueError('server changed')}), ('foreign server', None)):
            with self.subTest(name), patch.object(tmux, 'validate_codex_address', **(options or {'return_value': codex})):
                result, launch, *_ = self.run_worker(pairs=frozenset({('pi', 'codex')}), argv=argv, descends=options is not None)
            self.assertEqual(result[0], 1)
            launch.assert_not_called()

    def test_a_codex_that_ended_is_named_in_the_refusal(self):
        for argv in (['launch-worker', json.dumps(self.pane), 'codex', '{}', '/tmp/work', 'pi', 'm', 'brief'], ['codex-report', '{}', 'line']):
            with self.subTest(argv[0]), patch.object(tmux, 'validate_codex_address', side_effect=tmux.CodexEnded('the Codex of this address has ended')):
                result, launch, *_ = self.run_worker(pairs=frozenset({('pi', 'codex')}), argv=argv)
                self.assertEqual(result, (1, '', 'tmux: operation refused; the Codex of this address has ended\n'))
                launch.assert_not_called()

    def test_descends_walks_to_pane_pid(self):
        table = '10 1\n11 10\n12 11\n20 1'
        with patch.object(tmux, 'command', return_value=table):
            self.assertTrue(tmux.descends(12, 10))
            self.assertTrue(tmux.descends(10, 10))
            self.assertFalse(tmux.descends(20, 10))
            self.assertFalse(tmux.descends(99, 10))

    def test_codex_worker_starts_in_its_checkout_with_no_cd_and_no_remote(self):
        # With --remote, --cd makes Codex ask for trust of a linked worktree of a trusted repository (seen live
        # 2026-12-21): the pane's own folder is the checkout, for the server and the screen.
        selected = {'socket': '/tmp/b', 'server_pid': 42, 'server_started': 'start'}
        row = {'server_pid': 42, 'server_started': 'start', 'pid': 11}
        pane = {**selected, 'pane_id': '%0', 'pid': 10, 'started': 'start'}
        argv = ['tmux.py', 'launch-worker', json.dumps(pane), 'claude', 'A', '/tmp', 'codex', 'm', 'brief']
        with patch.object(tmux.sys, 'argv', argv), patch.object(tmux, 'verify_dispatcher'), contextlib.redirect_stdout(io.StringIO()), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t42/%1/11']) as run, patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', return_value=True):
            self.assertEqual(tmux.main(), 0)
            native = words(run.call_args_list[0].args[-2])
            expected = ['-c', '/tmp', 'sh', str(tmux.START), 'codex', '--dangerously-bypass-approvals-and-sandbox', '--model', 'm', '--', 'brief']
            self.assertEqual(native[native.index('-c'):native.index(';')], expected)

    def test_pairs_match_gate(self):
        gate = json.loads((Path(__file__).resolve().parents[1] / 'engine/tests/contract/messaging/gate.json').read_text())
        cases = ('done', 'failed', 'blocked', 'blocked-then-done', 'blocked-then-failed', 'busy', 'approval', 'replacement', 'lost-sender-result')

        def passed(worker, dispatcher, case):
            # A codex dispatcher counts only with its own server (codex-start.sh); shared-server rows are older evidence.
            return [r['outcome'] for r in gate if r['case'] == 'tmux-pair-' + case and r['result'] == 'pass'
                    and r['sender']['kind'] == worker and r['receiver']['kind'] == dispatcher
                    and (dispatcher != 'codex' or r['receiver']['mode'] == 'own-server')]

        for worker in self.kinds:
            for dispatcher in ('claude', 'codex', 'pi', 'omp'):
                holds = True
                for case in cases:
                    got = passed(worker, dispatcher, case)
                    if case.startswith('blocked-then-'):
                        holds = holds and 'blocked' in got and case.removeprefix('blocked-then-') in got
                    else:
                        holds = holds and bool(got)
                with self.subTest(worker=worker, dispatcher=dispatcher):
                    self.assertEqual((worker, dispatcher) in tmux.PAIRS, holds)


ROW = {'socket': '/tmp/s', 'server_pid': 42, 'server_started': 'then', 'pane_id': '%1', 'pid': 11, 'started': 'now'}
ADDRESS = 'tmux:{"socket":"/tmp/s","server_pid":42,"server_started":"then","pane_id":"%1","pid":11,"started":"now"}'
SERVER = {'socket': '/tmp/s', 'server_pid': 42, 'server_started': 'then'}
PANE = ('/tmp/s', 42, '%1', 11, '/w')


def run_main(*argv):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(tmux.sys, 'argv', ['tmux.py', *argv]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        return tmux.main(), out.getvalue(), err.getvalue()


def done(stdout='', code=0, stderr=''):
    return subprocess.CompletedProcess([], code, stdout, stderr)


def words(native):
    """The words tmux reads in an if-shell string: each in double quotes, and the bare `;` between two commands."""
    word = r'"(?:[^"\\$~\n\r\t]|\\[\\"$~nrt])*"'
    if not re.fullmatch(f'(?:{word}|;)(?: (?:{word}|;))*', native):
        raise AssertionError(f'not the quoted form: {native!r}')
    plain = {'n': '\n', 'r': '\r', 't': '\t'}
    return [';' if token == ';' else re.sub(r'\\(.)', lambda m: plain.get(m[1], m[1]), token[1:-1])
            for token in re.findall(f'{word}|;', native)]


class ListTest(unittest.TestCase):
    def test_reads_each_live_pane_once_from_the_server_tmux_picks(self):
        lines = '/tmp/s\t42\t%1\t11\t0\t/w é\tx\ny END\n/tmp/s\t42\t%2\t12\t1\t/deadEND\n/tmp/s\t42\t%1\t11\t0\t/w é\tx\ny END\n'
        with patch.object(tmux.subprocess, 'run', return_value=done(lines)) as run, patch.object(tmux.secrets, 'token_hex', return_value='END'):
            self.assertEqual(tmux.panes(), [('/tmp/s', 42, '%1', 11, '/w é\tx\ny ')])
        self.assertEqual(run.call_args.args[0][:7], ['tmux', '-u', '-N', '-f', '/dev/null', 'list-panes', '-a'])

    def test_a_server_with_no_session_is_up_and_empty(self):
        with patch.object(tmux.subprocess, 'run', return_value=done(code=1, stderr='no current target\n')):
            self.assertEqual(run_main('list'), (0, '{"up":true,"agents":[]}\n', ''))

    def test_no_server_or_no_tmux_is_down(self):
        for result in (done(code=1, stderr='no server running on /tmp/s'), done(code=1, stderr='error connecting to /tmp/s (No such file or directory)'),
                       done(code=1, stderr='error connecting to /tmp/s (Connection refused)'), FileNotFoundError()):
            with self.subTest(result=result), patch.object(tmux.subprocess, 'run', side_effect=[result]):
                self.assertEqual(run_main('list'), (0, '{"up":false,"agents":[]}\n', ''))

    def test_another_failure_is_exit_1_with_one_line(self):
        with patch.object(tmux.subprocess, 'run', return_value=done(code=1, stderr='CANARY')):
            code, out, err = run_main('list')
        self.assertEqual((code, out, err.count('\n')), (1, '', 1))

    def agents(self, panes=(PANE,), table=None, observe=None, servers=(SERVER, SERVER)):
        table = table or {11: (1, 11, 11, '/bin/pi 600')}
        with patch.object(tmux, 'panes', return_value=list(panes)), patch.object(tmux, 'processes', return_value=table), \
                patch.object(tmux, 'observe', side_effect=observe or (lambda socket, pane: ROW)), \
                patch.object(tmux, 'select_server', side_effect=list(servers)):
            return run_main('list')

    def test_lists_a_pane_whose_own_program_is_an_agent(self):
        code, out, err = self.agents(panes=[PANE, ('/tmp/s', 42, '%2', 20, '/w')],
                                     table={11: (1, 11, 11, '/bin/pi 600'), 20: (1, 20, 21, '-zsh'), 21: (20, 21, 21, 'claude')})
        self.assertEqual((code, err), (0, ''))
        self.assertEqual(json.loads(out), {'up': True, 'agents': [
            {'address': ADDRESS, 'kind': 'pi', 'cwd': '/w', 'status': 'unknown', 'pid': 11}]})

    def test_a_script_named_for_an_agent_counts_under_any_name_of_its_interpreter(self):
        """Homebrew's Python on macOS runs as its app's program, with a capital P."""
        for program in ('node', 'python3', '/opt/homebrew/x/Python.app/Contents/MacOS/Python'):
            with self.subTest(program=program):
                table = {11: (1, 11, 11, f'{program} /bin/pi 600')}
                code, out, _ = self.agents(table=table)
                self.assertEqual((code, [a['kind'] for a in json.loads(out)['agents']]), (0, ['pi']))
                listed = f'11 1 11 11 {program} /bin/pi 600'
                with patch.object(tmux, 'command', return_value=listed), patch.object(tmux, 'observe', return_value=ROW):
                    self.assertIs(tmux.owned(ROW, 'pi'), True)

    def test_a_pane_that_ends_during_the_walk_is_left_out(self):
        for observe in (subprocess.CalledProcessError(1, 'ps'), ValueError('invalid pane observation'), lambda s, p: {**ROW, 'pid': 99}):
            with self.subTest(observe=observe):
                code, out, _ = self.agents(observe=observe if callable(observe) else [observe])
                self.assertEqual((code, json.loads(out)), (0, {'up': True, 'agents': []}))

    def test_a_server_that_changes_during_the_walk_is_a_failure(self):
        cases = (dict(servers=(SERVER, {**SERVER, 'server_started': 'later'})), dict(servers=(SERVER, subprocess.CalledProcessError(1, 'tmux'))),
                 dict(observe=lambda s, p: {**ROW, 'server_started': 'later'}))
        for case in cases:
            with self.subTest(case=case):
                code, out, err = self.agents(**case)
                self.assertEqual((code, out, err.count('\n')), (1, '', 1))


class ProgramLaunchTest(unittest.TestCase):
    """`launch CWD KIND ARGV_JSON`: the pane's own program is that command line."""

    def launch(self, kind='pi', argv=('pi', '--', 'task'), shows=0.0, server=True, path='/a:/b', cwd='/tmp'):
        clock = [0.0]

        def command(*args, **kwargs):
            if 'if-shell' in args:
                return '%1'
            if '#{socket_path}\t#{pid}' in args:
                if not server:
                    raise subprocess.CalledProcessError(1, args)
                return '/tmp/s\t42'
            return f'forge-abc\t{cwd}\t42/%1/11'

        def advance(seconds):
            clock[0] += 1

        def table():
            return {11: (1, 11, 11, f'/bin/{kind} x' if clock[0] >= shows else '/bin/env x')}

        with patch.object(tmux, 'start_time', return_value='then'), patch.object(tmux, 'processes', side_effect=table), \
                patch.object(tmux, 'observe', return_value=ROW), patch.object(tmux.secrets, 'token_hex', return_value='abc'), \
                patch.object(tmux, 'command', side_effect=command) as run, patch.dict(os.environ, {'PATH': path}), \
                patch.object(tmux.time, 'monotonic', side_effect=lambda: clock[0]), patch.object(tmux.time, 'sleep', side_effect=advance):
            result = run_main('launch', cwd, kind, argv if isinstance(argv, str) else json.dumps(list(argv)))
        return result, run

    def native(self, run):
        (call,) = [call for call in run.call_args_list if 'new-session' in call.args[-2]]
        self.assertEqual(call.args[:5], ('tmux', '-N', '-S', '/tmp/s', '-f'))
        self.assertIn('#{==:#{pid},42}', call.args)
        return words(call.args[-2])

    def test_prints_the_address_and_carries_the_callers_path(self):
        result, run = self.launch()
        self.assertEqual(result, (0, ADDRESS + '\n', ''))
        native = self.native(run)
        self.assertEqual(native[native.index('-e') + 1], 'PATH=/a:/b')
        self.assertEqual(native[native.index('-c') + 2:native.index(';')], ['pi', '--', 'task'])

    def test_one_word_is_not_given_to_a_shell(self):
        result, run = self.launch(argv=['pi'])
        native = self.native(run)
        self.assertEqual(native[native.index('-c') + 2:native.index(';')], ['env', 'pi'])

    def test_a_codex_behind_env_has_35_seconds(self):
        argv = ['env', 'A=1', 'sh', 'codex-start.sh', 'codex']
        self.assertEqual(self.launch('codex', argv, shows=8)[0][:2], (0, ADDRESS + '\n'))
        (code, out, err), run = self.launch('pi', ['env', 'pi'], shows=8)
        self.assertEqual((code, out), (2, ''))
        self.assertEqual(err, 'tmux: launch outcome uncertain; inspect session forge-abc; direct owner unproved\n')
        self.native(run)  # exactly one start

    def test_a_text_over_the_tmux_limit_is_refused_before_anything_is_made(self):
        result, run = self.launch(argv=['pi', '--', 'x' * 11990], path='/' + 'p' * 4499)
        self.assertEqual(result, (1, '', 'tmux: the task is too long to start in tmux\n'))
        self.assertFalse([call for call in run.call_args_list if 'if-shell' in call.args])
        # A newline is two bytes in the string tmux reads.
        result, run = self.launch(argv=['pi', '--', '\n' * 8200])
        self.assertEqual(result, (1, '', 'tmux: the task is too long to start in tmux\n'))

    def test_each_word_is_quoted_for_tmux(self):
        word = 'a\\ "b" $c ~d\n  e\r\tf #{g}; \\'
        self.assertEqual(tmux.tmux_words(['x', word]), '"x" "a\\\\ \\"b\\" \\$c \\~d\\n  e\\r\\tf #{g}; \\\\"')

    def test_refuses_before_anything_starts(self):
        cases = (dict(kind='vim'), dict(argv='{"a":1}'), dict(argv='"pi"'), dict(argv=[]), dict(argv=['pi', '']), dict(argv='[1]'),
                 dict(argv='CANARY'), dict(cwd='relative'), dict(cwd='/no/such/folder'), dict(server=False))
        for case in cases:
            with self.subTest(case=case):
                (code, out, err), run = self.launch(**case)
                self.assertEqual((code, out, err.count('\n')), (1, '', 1))
                self.assertFalse([call for call in run.call_args_list if 'if-shell' in call.args])


class FocusTest(unittest.TestCase):
    def focus(self, clients='0\t5\told\n1\t9\tcontrol\n0\t7\tlatest', address=ADDRESS, kind='pi', observed=ROW):
        with patch.object(tmux, 'observe', return_value=observed), \
                patch.object(tmux, 'processes', return_value={11: (1, 11, 11, 'pi')}), \
                patch.object(tmux, 'command', side_effect=[clients, '']) as run:
            return run_main('focus', address, kind), run

    def test_switches_the_client_with_the_latest_activity(self):
        result, run = self.focus()
        self.assertEqual(result, (0, '', ''))
        self.assertEqual(run.call_args.args[-5:], ('switch-client', '-c', 'latest', '-t', '%1'))

    def test_no_client_says_how_to_attach(self):
        for clients in ('', '1\t9\tcontrol'):
            result, run = self.focus(clients)
            self.assertEqual(result, (1, '', 'tmux: no terminal shows this tmux server now; run: tmux attach\n'))
            self.assertEqual(run.call_count, 1)

    def test_a_changed_identity_is_not_focused(self):
        for case in (dict(observed={**ROW, 'pid': 12}), dict(kind='claude'), dict(address=ADDRESS[5:]), dict(address='tmux:{}')):
            with self.subTest(case=case):
                result, run = self.focus(**case)
                self.assertEqual(result, (1, '', 'tmux: identity changed\n'))
                run.assert_not_called()


PI = ['pi', '-c', 'sleep 600; :']  # the live tests' agent


@unittest.skipUnless(shutil.which('tmux'), 'tmux is not installed')
class LiveTest(unittest.TestCase):
    """A private server of its own; the person's tmux server is never touched."""

    def setUp(self):
        folder = tempfile.mkdtemp(dir='/tmp')  # short: a socket path is at most 104 bytes on a Mac
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.folder = os.path.realpath(folder)
        environ = patch.dict(os.environ, {'TMUX_TMPDIR': self.folder, 'PATH': f"{self.folder}:{os.environ['PATH']}"})
        environ.start()
        self.addCleanup(environ.stop)
        os.environ.pop('TMUX', None)
        # A "pi" that is bash: /bin/sleep can be one binary for all tools on Linux, which picks the tool by its name, and
        # /bin/sh becomes bash on a Mac and loses the name.
        os.symlink('/bin/bash', f'{self.folder}/pi')
        self.addCleanup(self.tmux, 'kill-server', check=False)

    def tmux(self, *args, check=True):
        return subprocess.run(['tmux', '-u', '-f', '/dev/null', *args], capture_output=True, encoding='utf-8', check=check, timeout=10).stdout.strip()

    def wait(self, ready, what):
        deadline = time.monotonic() + 10
        while not (value := ready()):
            self.assertLess(time.monotonic(), deadline, what)
            time.sleep(0.05)
        return value

    def test_launch_list_focus(self):
        self.tmux('new-session', '-d', '-s', 'shell', 'sh', '-c', f'echo "$TMUX" > {self.folder}/env; exec sleep 600')
        cwd = f'{self.folder}/é #1'
        os.mkdir(cwd)
        words = PI
        code, out, err = run_main('launch', cwd, 'pi', json.dumps(words))
        self.assertEqual((code, err), (0, ''))
        address = out.strip()
        row = json.loads(address.removeprefix('tmux:'))
        for locale in ({}, {'LC_ALL': 'C'}):
            with self.subTest(locale=locale), patch.dict(os.environ, locale):
                code, out, err = run_main('list')
                self.assertEqual((code, err), (0, ''))
                self.assertEqual(json.loads(out), {'up': True, 'agents': [
                    {'address': address, 'kind': 'pi', 'cwd': cwd, 'status': 'unknown', 'pid': row['pid']}]})
        hint = self.wait(lambda: Path(f'{self.folder}/env').read_text(), 'no $TMUX').split(',')[0]
        self.assertEqual(row['socket'], hint)

        self.assertEqual(run_main('focus', address, 'pi'),
                         (1, '', 'tmux: no terminal shows this tmux server now; run: tmux attach\n'))
        client, terminal = pty.fork()
        if not client:
            os.environ['TERM'] = 'xterm'
            os.execvp('tmux', ['tmux', '-f', '/dev/null', 'attach', '-t', 'shell'])
        self.addCleanup(os.waitpid, client, 0)
        self.addCleanup(os.close, terminal)
        self.addCleanup(self.tmux, 'kill-server', check=False)

        def shown():
            return self.tmux('list-clients', '-F', '#{pane_id}')

        self.assertNotEqual(self.wait(shown, 'no client'), row['pane_id'])
        self.assertEqual(run_main('focus', address, 'pi'), (0, '', ''))
        self.assertEqual(shown(), row['pane_id'])

        self.tmux('kill-server')
        down = (0, '{"up":false,"agents":[]}\n', '')
        # For a moment the ending server answers "server exited unexpectedly", which is a failure.
        self.wait(lambda: run_main('list') == down, 'the list did not say down')
        self.assertEqual(run_main('list'), down)  # and the first one started nothing

    def test_the_words_reach_the_program_as_written(self):
        self.tmux('new-session', '-d', 'sleep', '600')
        # The fake pi is a shell, so its words can be read back from ps.
        lines = 'one $HOME ~\n    indented "q" \'s\'\n\ttab\n# a heading\n%if 1\nsplit \\\nline\r\n%endif\nends \\'
        argv = ['pi', '-c', 'sleep 600; :', 'a ## b #S #{pid} $HOME ~ "q" \'s\';', lines]
        code, out, err = run_main('launch', self.folder, 'pi', json.dumps(argv))
        self.assertEqual((code, err), (0, ''))
        self.assertEqual(tmux.process_argv(json.loads(out.removeprefix('tmux:'))['pid']), argv)

    def test_a_brief_of_the_selected_path_arrives_whole(self):
        self.tmux('new-session', '-d', 'sleep', '600')
        os.unlink(f'{self.folder}/pi')
        Path(f'{self.folder}/pi').write_text('#!/usr/bin/env node\nsetTimeout(() => {}, 600000)\n')
        os.chmod(f'{self.folder}/pi', 0o755)
        selected = tmux.select_server(self.tmux('display-message', '-p', '#{socket_path}'))
        brief = 'Task:\n    indented\n\ttab\n# a heading\n%if 1\nsplit \\\nline $HOME ~\nends \\'
        row = tmux.launch(selected['socket'], self.folder, 'pi', '', brief, selected)
        self.assertEqual(tmux.process_argv(row['pid'])[-2:], ['--', brief])
        sessions = self.tmux('list-sessions')
        with self.assertRaisesRegex(tmux.Refused, 'too long'):  # refused by its length in tmux's quotes
            tmux.launch(selected['socket'], self.folder, 'pi', '', '\n' * 11000, selected)
        self.assertEqual(self.tmux('list-sessions'), sessions)  # nothing made, nothing cut
        for size in range(16200, 15000, -20):  # the longest brief that is not refused does start
            try:
                row = tmux.launch(selected['socket'], self.folder, 'pi', '', 'x' * size, selected)
                break
            except tmux.Refused:
                pass
        self.assertEqual(tmux.process_argv(row['pid'])[-1], 'x' * size)
        self.assertGreater(size, 15000)

    def test_a_server_with_no_session_lists_nothing_and_takes_a_launch(self):
        self.tmux('new-session', '-d', '-s', 'a', 'sleep', '600')
        self.tmux('set-option', '-s', 'exit-empty', 'off')
        self.tmux('kill-session', '-t', 'a')
        self.assertEqual(run_main('list'), (0, '{"up":true,"agents":[]}\n', ''))
        code, out, err = run_main('launch', self.folder, 'pi', json.dumps(PI))
        self.assertEqual((code, err), (0, ''))

    def test_a_folder_with_a_newline_does_not_break_the_list(self):
        cwd = f'{self.folder}/a\nb'
        os.mkdir(cwd)
        self.tmux('new-session', '-d', '-c', cwd, *PI)
        self.tmux('new-session', '-d', '-c', self.folder, *PI)

        def folders():
            code, out, err = run_main('list')
            self.assertEqual((code, err), (0, ''))
            return sorted(agent['cwd'] for agent in json.loads(out)['agents'])

        # On Linux a pane has the server's folder until its new process has changed to its own.
        self.wait(lambda: folders() == [self.folder, cwd], 'the folders are not listed')


if __name__ == '__main__':
    unittest.main()
