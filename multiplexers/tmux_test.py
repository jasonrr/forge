import contextlib
import io
import importlib.util
import os
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('standalone_tmux', os.path.join(os.path.dirname(__file__), 'tmux.py'))
tmux = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tmux)


class DetectTest(unittest.TestCase):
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


if __name__ == '__main__':
    unittest.main()
