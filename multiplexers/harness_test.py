import contextlib
import importlib.util
import io
import json
import os
import shutil
import socket
import socketserver
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('standalone_harness', os.path.join(os.path.dirname(__file__), 'harness.py'))
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)

REPORT = 'plan-x: done — PR #1 https://example.test/1 | suite 3 OK | not fixed: none | needs human: none'


class Fake:
    """A real Unix socket server in this process. mode: accept, refuse, close, silent."""

    def __init__(self, mode='accept'):
        self.mode, self.lines = mode, []
        self.root = os.path.realpath(tempfile.mkdtemp(dir='/tmp'))
        self.path = os.path.join(self.root, 's.sock')
        fake = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                self.request.settimeout(3)
                try:
                    line = self.rfile.readline()
                except OSError:
                    return
                if not line:
                    return  # a probe that wrote nothing
                fake.lines.append(line)
                if fake.mode == 'accept':
                    self.request.sendall(b'{"accepted":true}\n')
                elif fake.mode == 'refuse':
                    self.request.sendall(b'{"accepted":false}\n')
                elif fake.mode == 'silent':
                    try:
                        self.rfile.read(1)
                    except OSError:
                        pass

        try:
            self.server = socketserver.ThreadingUnixStreamServer(self.path, Handler)
        except BaseException:
            shutil.rmtree(self.root, ignore_errors=True)
            raise
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def address(self, **over):
        info = os.stat(self.path)
        row = {'kind': 'pi', 'socket_path': self.path, 'socket_dev': info.st_dev, 'socket_ino': info.st_ino,
               'pid': os.getpid(), 'started': harness.start_time(os.getpid())}
        row.update(over)
        return json.dumps(row)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.root, ignore_errors=True)


class Base(unittest.TestCase):
    def fake(self, mode='accept'):
        try:
            fake = Fake(mode)
        except PermissionError:
            self.skipTest('bind not permitted')
        self.addCleanup(fake.close)
        return fake


class ValidateTest(Base):
    def test_accepts_live_address(self):
        fake = self.fake()
        self.assertEqual(harness.validate(fake.address())['pid'], os.getpid())

    def test_refuses_bad_addresses(self):
        fake = self.fake()
        good = json.loads(fake.address())
        other = os.getppid()
        cases = {
            'missing': {k: v for k, v in good.items() if k != 'started'},
            'extra': {**good, 'token': 'x'},
            'kind': {**good, 'kind': 'codex'},
            'relative': {**good, 'socket_path': 's.sock'},
            'dev': {**good, 'socket_dev': good['socket_dev'] + 1},
            'ino': {**good, 'socket_ino': good['socket_ino'] + 1},
            'started': {**good, 'started': 'Mon Jan  1 00:00:00 2001'},
            'peer': {**good, 'pid': other, 'started': harness.start_time(other)},
        }
        for name, row in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                harness.validate(json.dumps(row))
        plain = os.path.join(fake.root, 'plain')
        open(plain, 'w').close()
        with self.assertRaises(ValueError):
            harness.validate(fake.address(socket_path=plain))
        with patch.object(harness.os, 'getuid', return_value=os.getuid() + 1), self.assertRaises(ValueError):
            harness.validate(fake.address())

    def test_refuses_replaced_socket(self):
        fake = self.fake()
        address = fake.address()
        os.unlink(fake.path)
        second = socket.socket(socket.AF_UNIX)
        self.addCleanup(second.close)
        second.bind(fake.path)
        second.listen(1)
        with self.assertRaises(ValueError):
            harness.validate(address)


class ReportTest(Base):
    def test_pi_accepted(self):
        fake = self.fake()
        harness.report(fake.address(), REPORT)
        self.assertEqual(len(fake.lines), 1)
        self.assertTrue(fake.lines[0].endswith(b'\n'))
        self.assertEqual(json.loads(fake.lines[0]), {'type': 'forge-report', 'text': REPORT})

    def test_omp_uses_same_line(self):
        fake = self.fake()
        harness.report(fake.address(kind='omp'), REPORT)
        self.assertEqual(len(fake.lines), 1)

    def test_pi_refused(self):
        fake = self.fake('refuse')
        with self.assertRaises(harness.ReportRefused):
            harness.report(fake.address(), REPORT)
        self.assertEqual(len(fake.lines), 1)

    def test_pi_uncertain(self):
        for mode in ('close', 'silent'):
            fake = self.fake(mode)
            with self.subTest(mode), self.assertRaises(harness.ReportUncertain):
                harness.report(fake.address(), REPORT, timeout=0.3)
            self.assertEqual(len(fake.lines), 1)

    def test_bad_message_connects_nowhere(self):
        fake = self.fake()
        seen = []
        with patch.object(harness.socket.socket, 'connect', side_effect=lambda *a: seen.append(a)):
            for message in ('nope', REPORT + '\n', REPORT.replace(' | ', '\n'), REPORT + 'x' * 2000, 5, REPORT.replace(' | needs', '\r | needs')):
                with self.subTest(message=message), self.assertRaises(ValueError):
                    harness.report(fake.address(), message)
        self.assertEqual((seen, fake.lines), ([], []))

    def test_claude_line_once(self):
        fake = self.fake('silent')
        harness.report(fake.address(kind='claude'), REPORT)
        for _ in range(40):  # the report returns at once; the server thread records it a moment later
            if fake.lines:
                break
            threading.Event().wait(0.05)
        self.assertEqual(len(fake.lines), 1)
        self.assertEqual(json.loads(fake.lines[0]), {'type': 'user', 'from': 'forge', 'message': {'role': 'user', 'content': REPORT}})


class AddressTest(Base):
    def test_claude_address(self):
        fake = self.fake()
        env = {'CLAUDE_CODE_MESSAGING_SOCKET': 'uds:' + fake.path, 'CLAUDE_CODE_MESSAGING_TOKEN': 'fake-token-canary'}
        with patch.dict(os.environ, env), patch.object(harness, 'peer_pid', return_value=os.getpid()):
            row = harness.address('claude')
        self.assertEqual(set(row), {'kind', 'socket_path', 'socket_dev', 'socket_ino', 'pid', 'started'})
        self.assertEqual(row['kind'], 'claude')
        self.assertNotIn('fake-token-canary', json.dumps(row))

    def test_claude_address_needs_socket_and_ancestor(self):
        fake = self.fake()
        with patch.dict(os.environ), self.assertRaises(ValueError):
            os.environ.pop('CLAUDE_CODE_MESSAGING_SOCKET', None)
            harness.address('claude')
        # the listener is an ancestor, not this process: the walk finds it
        with patch.dict(os.environ, {'CLAUDE_CODE_MESSAGING_SOCKET': fake.path}), \
                patch.object(harness, 'peer_pid', return_value=os.getppid()):
            self.assertEqual(harness.address('claude')['pid'], os.getppid())
        # a listener that is not an ancestor of this process
        with patch.dict(os.environ, {'CLAUDE_CODE_MESSAGING_SOCKET': fake.path}), \
                patch.object(harness, 'peer_pid', return_value=os.getpid() + 100000), self.assertRaises(ValueError):
            harness.address('claude')

    def test_pi_omp_use_the_tool(self):
        for kind in ('pi', 'omp'):
            with self.subTest(kind), self.assertRaisesRegex(ValueError, 'use the forge_return_address tool'):
                harness.address(kind)


class ShapeTest(Base):
    def test_a_bad_result_and_long_non_english_text_are_sent(self):
        fake = self.fake()
        for line in (REPORT.replace('suite 3 OK', 'suite 3 FAIL'), REPORT.replace('not fixed: none', 'not fixed: ' + 'é' * 900)):
            harness.report(fake.address(), line)
        self.assertEqual([json.loads(line)['text'] for line in fake.lines], [REPORT.replace('suite 3 OK', 'suite 3 FAIL'), REPORT.replace('not fixed: none', 'not fixed: ' + 'é' * 900)])
        self.assertTrue(all(len(line if isinstance(line, bytes) else line.encode()) < 4096 for line in fake.lines))

    def test_control_characters_are_never_sent(self):
        fake = self.fake()
        for code in ('\x1b]52;c;AAAA\x07', '\r', '\x9b1m'):
            with self.subTest(code), self.assertRaises(harness.ReportInvalid):
                harness.report(fake.address(), REPORT + code)
        self.assertEqual(fake.lines, [])


class CodexTest(Base):
    def test_a_failed_queue_command_is_uncertain(self):
        failed = harness.subprocess.TimeoutExpired('codex', 10)
        fake = types.SimpleNamespace(codex_report=Mock(side_effect=failed))
        with patch.dict(sys.modules, {'tmux': fake}), self.assertRaises(harness.ReportUncertain):
            harness.report('{"thread": "t"}', REPORT)
        fake.codex_report.assert_called_once_with('{"thread": "t"}', REPORT)


class MainTest(Base):
    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['harness.py', *args]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = harness.main()
        return code, out.getvalue(), err.getvalue()

    def test_commands(self):
        fake = self.fake()
        self.assertEqual(self.run_main('validate', fake.address())[:2], (0, 'valid\n'))
        self.assertEqual(self.run_main('report', fake.address(), REPORT)[:2], (0, 'report queued; receipt unconfirmed\n'))

    def test_refusals_print_fixed_text(self):
        fake = self.fake('refuse')
        address = fake.address()
        for args, text in ((('report', address, REPORT), 'report refused\n'), (('report', address, 'nope'), 'report not sent: the line does not have the report shape; correct it and send it\n'),
                           (('report', '{bad', REPORT), 'report refused\n'), (('address', 'pi'), 'address refused\n')):
            with self.subTest(args):
                code, out, err = self.run_main(*args)
                self.assertEqual((code, out, err), (1, '', text))
        fake = self.fake('close')
        code, out, err = self.run_main('report', fake.address(), REPORT)
        self.assertEqual((code, out, err), (2, '', 'report outcome uncertain; do not send again\n'))


if __name__ == '__main__':
    unittest.main()
