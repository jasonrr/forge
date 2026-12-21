import contextlib
import importlib.util
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import types
import time
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('standalone_harness', os.path.join(os.path.dirname(__file__), 'harness.py'))
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)

REPORT = 'plan-x: done — PR #1 https://example.test/1 | suite 3 OK | not fixed: none | needs human: none'


class Inbox:
    """An inbox folder pair with a helper thread that answers each command. answer: a dict, or None for silence."""

    def __init__(self, answer=None, ready=True):
        self.root = os.path.realpath(tempfile.mkdtemp(dir='/tmp'))
        self.sent, self.answer, self.stop = [], answer, False
        os.mkdir(self.root + '/in')
        os.mkdir(self.root + '/out')
        if ready:
            self.write_ready()
        threading.Thread(target=self.serve, daemon=True).start()

    def write_ready(self, kind='pi', **over):
        row = {'kind': kind, 'session': 's1', 'pid': os.getpid(), 'started': harness.start_time(os.getpid())}
        with open(self.root + '/out/ready.json', 'w') as handle:
            json.dump({**row, **over}, handle)

    def address(self, kind='pi', **over):
        return json.dumps({'kind': kind, 'inbox': self.root, 'pid': os.getpid(), 'started': harness.start_time(os.getpid()), **over})

    def serve(self):
        while not self.stop:
            for name in sorted(os.listdir(self.root + '/in')):
                if name.endswith('.json') and name not in {s[0] for s in self.sent}:
                    with open(self.root + '/in/' + name) as handle:
                        self.sent.append((name, json.load(handle)))
                    if self.answer is not None:
                        with open(self.root + '/out/' + name + '.tmp', 'w') as handle:
                            json.dump(self.answer, handle)
                        os.rename(self.root + '/out/' + name + '.tmp', self.root + '/out/' + name)
            time.sleep(0.02)

    def close(self):
        self.stop = True
        shutil.rmtree(self.root, ignore_errors=True)


class Base(unittest.TestCase):
    def inbox(self, answer=None, **kw):
        box = Inbox(answer, **kw)
        self.addCleanup(box.close)
        return box


class ValidateTest(Base):
    def test_accepts_live_address(self):
        for kind in ('pi', 'omp', 'claude'):
            with self.subTest(kind):
                self.assertEqual(harness.validate(self.inbox().address(kind=kind))['pid'], os.getpid())

    def test_refuses_bad_addresses(self):
        old = {'kind': 'claude', 'socket_path': '/tmp/s.sock', 'socket_dev': 1, 'socket_ino': 2, 'pid': os.getpid(),
               'started': harness.start_time(os.getpid())}
        with self.assertRaisesRegex(ValueError, 'invalid address'):  # the old socket keys
            harness.validate(json.dumps(old))
        box = json.loads(self.inbox().address(kind='claude'))
        for name, row in {'null started': {**box, 'started': None}, 'relative': {**box, 'inbox': 'x'},
                          'missing folder': {**box, 'inbox': box['inbox'] + '/none'}, 'extra': {**box, 'socket_path': '/x'},
                          'missing': {k: v for k, v in box.items() if k != 'started'}, 'kind': {**box, 'kind': 'codex'},
                          'started': {**box, 'started': 'Mon Jan  1 00:00:00 2001'}}.items():
            with self.subTest(name), self.assertRaises(ValueError):
                harness.validate(json.dumps(row))


class SendTest(Base):
    def test_each_sender_case_writes_exactly_its_command(self):
        path = os.path.join(os.path.dirname(__file__), '..', 'engine', 'tests', 'contract', 'inbox', 'cases.json')
        with open(path) as handle:
            cases = json.load(handle)['sender']
        for case in cases:
            box = self.inbox({'ok': True})
            with self.subTest(case['name']):
                status, answer = harness.send(json.loads(box.address()), case['op'], origin=case['origin'], text=case['text'],
                                              turn=case['turn'], session=case['session'], wait=3)
                self.assertEqual((status, answer), ('ok', {'ok': True}))
                (name, body), = box.sent
                self.assertEqual(body.pop('id') + '.json', name)
                self.assertRegex(name, r'^\d{13}-[0-9a-f]{8}\.json$')
                self.assertEqual(body, case['command'])

    def test_report_ok_refused_uncertain(self):
        harness.report(self.inbox({'ok': True}).address(), REPORT)
        box = self.inbox({'ok': False, 'refused': 'not a report line'})
        with self.assertRaisesRegex(harness.ReportRefused, 'not a report line'):
            harness.report(box.address(), REPORT)
        self.assertEqual(box.sent[0][1]['origin'], 'worker')
        self.assertEqual(box.sent[0][1]['op'], 'follow_up')
        box = self.inbox(None)
        original = harness.send
        with patch.object(harness, 'send', side_effect=lambda a, *args, **kw: original(a, *args, **{**kw, 'wait': 0.3})):
            with self.assertRaises(harness.ReportUncertain):
                harness.report(box.address(), REPORT)
        self.assertEqual(len(box.sent), 1)

    def test_nothing_is_written_without_a_live_agent(self):
        box = self.inbox({'ok': True}, ready=False)
        self.assertEqual(harness.send(json.loads(box.address()), 'inspect', wait=0.3), ('refused', 'no live agent at this inbox'))
        box.write_ready(pid=2 ** 22 + 12345)
        self.assertEqual(harness.send(json.loads(box.address()), 'inspect', wait=0.3), ('refused', 'no live agent at this inbox'))
        box.write_ready(started='Mon Jan  1 00:00:00 2001')
        self.assertEqual(harness.send(json.loads(box.address()), 'inspect', wait=0.3), ('refused', 'no live agent at this inbox'))
        self.assertEqual((box.sent, os.listdir(box.root + '/in')), ([], []))

    def test_a_null_started_is_accepted(self):
        box = self.inbox({'ok': True}, ready=False)
        box.write_ready(started=None)
        self.assertEqual(harness.send(json.loads(box.address()), 'inspect', wait=3)[0], 'ok')

    def test_command_file_goes_before_the_answer_file(self):
        box = self.inbox({'ok': True})
        gone = []
        original = os.unlink
        with patch.object(harness.os, 'unlink', side_effect=lambda p: (gone.append(os.path.basename(p)), original(p))):
            harness.send(json.loads(box.address()), 'inspect', wait=3)
        (name, _), = box.sent
        self.assertEqual(gone, [name, name])
        self.assertEqual(os.listdir(box.root + '/in'), [])
        self.assertEqual(os.listdir(box.root + '/out'), ['ready.json'])


class ReportTest(Base):
    def test_bad_message_connects_nowhere(self):
        box = self.inbox({'ok': True})
        for message in ('nope', REPORT + '\n', REPORT.replace(' | ', '\n'), REPORT + 'x' * 2000, 5, REPORT.replace(' | needs', '\r | needs')):
            with self.subTest(message=message), self.assertRaises(ValueError):
                harness.report(box.address(kind='claude'), message)
        self.assertEqual(box.sent, [])

    def test_claude_report_is_one_follow_up_from_the_worker(self):
        box = self.inbox({'ok': True})
        harness.report(box.address(kind='claude'), REPORT)
        (_, body), = box.sent
        self.assertEqual((body['op'], body['origin'], body['text']), ('follow_up', 'worker', REPORT))


class AddressTest(Base):
    def test_pi_omp_claude_use_the_tool(self):
        for kind in ('pi', 'omp', 'claude'):
            with self.subTest(kind), self.assertRaisesRegex(ValueError, 'use the forge_return_address tool'):
                harness.address(kind)


class ShapeTest(Base):
    def test_a_bad_result_and_long_non_english_text_are_sent(self):
        box = self.inbox({'ok': True})
        lines = [REPORT.replace('suite 3 OK', 'suite 3 FAIL'), REPORT.replace('not fixed: none', 'not fixed: ' + 'é' * 900)]
        for line in lines:
            harness.report(box.address(), line)
        self.assertEqual([body['text'] for _, body in box.sent], lines)

    def test_control_characters_are_never_sent(self):
        box = self.inbox({'ok': True})
        for code in ('\x1b]52;c;AAAA\x07', '\r', '\x9b1m'):
            with self.subTest(code), self.assertRaises(harness.ReportInvalid):
                harness.report(box.address(), REPORT + code)
        self.assertEqual(box.sent, [])


class CodexTest(Base):
    def test_a_failed_queue_command_is_uncertain(self):
        failed = harness.subprocess.TimeoutExpired('codex', 10)
        fake = types.SimpleNamespace(CodexEnded=type('Ended', (ValueError,), {}), codex_report=Mock(side_effect=failed))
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
        box = self.inbox({'ok': True})
        self.assertEqual(self.run_main('validate', box.address(kind='claude'))[:2], (0, 'valid\n'))
        self.assertEqual(self.run_main('validate', box.address())[:2], (0, 'valid\n'))
        self.assertEqual(self.run_main('report', box.address(kind='claude'), REPORT)[:2], (0, 'report queued; receipt unconfirmed\n'))
        self.assertEqual(self.run_main('report', box.address(), REPORT)[:2], (0, 'report queued; receipt unconfirmed\n'))

    def test_a_codex_with_no_server_of_its_own_is_refused_with_the_reason(self):
        fake = types.SimpleNamespace(codex_address=Mock(side_effect=ValueError('explicit app-server ancestor unavailable')))
        with patch.dict(sys.modules, {'tmux': fake}):
            self.assertEqual(self.run_main('address', 'codex'), (1, '', 'address refused: explicit app-server ancestor unavailable\n'))

    def test_a_report_to_a_codex_that_ended_says_why(self):
        class Ended(ValueError):
            pass
        fake = types.SimpleNamespace(CodexEnded=Ended, codex_report=Mock(side_effect=Ended('the Codex of this address has ended')))
        with patch.dict(sys.modules, {'tmux': fake}):
            self.assertEqual(self.run_main('report', '{"thread": "t"}', REPORT), (1, '', 'report refused: the Codex of this address has ended\n'))

    def test_refusals_print_the_reason(self):
        box = self.inbox({'ok': False, 'refused': 'a turn runs'})
        address = box.address()
        for args, text in ((('report', address, REPORT), 'report refused: a turn runs\n'),
                           (('report', address, 'nope'), 'report not sent: the line does not have the report shape; correct it and send it\n'),
                           (('report', '{bad', REPORT), 'report refused\n'), (('address', 'pi'), 'address refused: use the forge_return_address tool\n')):
            with self.subTest(args):
                code, out, err = self.run_main(*args)
                self.assertEqual((code, out, err), (1, '', text))

    def test_no_answer_is_uncertain(self):
        box = self.inbox(None)
        original = harness.send
        with patch.object(harness, 'send', side_effect=lambda a, *args, **kw: original(a, *args, **{**kw, 'wait': 0.3})):
            self.assertEqual(self.run_main('report', box.address(), REPORT), (2, '', 'uncertain: no answer\n'))


class FakeHerdr:
    """herdr's socket for one request: it records the JSON line it got and answers answer(request): bytes, or None to
    close with no answer."""

    def __init__(self, test, answer):
        self.root = tempfile.mkdtemp(dir='/tmp')
        self.path, self.got = self.root + '/s', []
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.server.bind(self.path)
        except PermissionError:
            self.close()
            test.skipTest('this sandbox refuses a Unix socket')
        self.server.listen(1)
        threading.Thread(target=self.serve, args=(answer,), daemon=True).start()

    def serve(self, answer):
        conn, _ = self.server.accept()
        with conn:
            request = json.loads(conn.makefile('rb').readline())
            self.got.append(request)
            out = answer(request)
            if out is not None:
                conn.sendall(out)

    def close(self):
        self.server.close()
        shutil.rmtree(self.root, ignore_errors=True)


def made(pane):
    return lambda request: json.dumps({'id': request['id'], 'result': {'layout': {'root': {'pane_id': pane}}}}).encode() + b'\n'


class HerdrStartTest(unittest.TestCase):
    ARGV = ['claude', '--model', 'sonnet', '--', 'Read .forge-brief.md']

    def herdr(self, answer):
        fake = FakeHerdr(self, answer)
        self.addCleanup(fake.close)
        status = patch.object(harness, 'command', return_value=json.dumps({'socket': fake.path}))
        self.command = status.start()
        self.addCleanup(status.stop)
        return fake

    def test_one_layout_apply_runs_the_argv_as_the_panes_own_program(self):
        fake = self.herdr(made('w1:p3'))
        self.assertEqual(harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV), 'w1:p3')
        (request,) = fake.got
        self.assertEqual(request['method'], 'layout.apply')
        self.assertEqual(request['params'], {'workspace_id': 'w1', 'tab_label': 'build-x', 'focus': False, 'root': {
            'type': 'pane', 'command': [*harness.HERDR_WRAP, *self.ARGV], 'cwd': '/tmp/c', 'label': 'build-x'}})
        self.command.assert_called_once_with('herdr', 'status', 'server', '--json')

    def test_a_named_session_asks_its_own_server(self):
        self.herdr(made('w1:p3'))
        harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV, session='fx3c-ab12cd')
        self.command.assert_called_once_with('herdr', '--session', 'fx3c-ab12cd', 'status', 'server', '--json')

    def test_an_error_is_a_refusal_by_its_code_only(self):
        self.herdr(lambda r: json.dumps({'id': r['id'], 'error': {'code': 'workspace_not_found', 'message': 'SECRET'}}).encode() + b'\n')
        with self.assertRaises(ValueError) as caught:
            harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV)
        self.assertIn('workspace_not_found', str(caught.exception))
        self.assertNotIn('SECRET', str(caught.exception))

    def test_no_answer_or_another_id_after_the_send_is_uncertain(self):
        for answer in (lambda r: None, lambda r: b'{"id": "other", "result": {}}\n'):
            with self.subTest(answer):
                self.herdr(answer)
                with self.assertRaises(harness.StartUncertain):
                    harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV)

    def test_a_pane_id_or_a_code_that_is_no_text_is_never_printed(self):
        self.herdr(made(None))
        with self.assertRaises(harness.StartUncertain):
            harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV)
        self.herdr(lambda r: json.dumps({'id': r['id'], 'error': {'code': {'message': 'SECRET'}}}).encode() + b'\n')
        with self.assertRaisesRegex(ValueError, '^herdr refused: no result$'):
            harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV)
        self.herdr(lambda r: json.dumps({'id': r['id'], 'error': {'code': 'bad\x1b[2J'}}).encode() + b'\n')
        with self.assertRaisesRegex(ValueError, r'^herdr refused: bad \[2J$'):
            harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV)

    def test_no_server_or_no_socket_is_a_refusal(self):
        for status, why in ((json.dumps({'socket': '/tmp/none-such-herdr/s'}), 'no server'), ('not json', 'names no socket')):
            with self.subTest(why), patch.object(harness, 'command', return_value=status):
                with self.assertRaisesRegex(ValueError, why):
                    harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV)

    def test_bad_arguments_ask_nothing(self):
        with patch.object(harness, 'command', side_effect=AssertionError('asked herdr')):
            for args in (('', '/tmp/c', 'x', self.ARGV), ('w1', 'rel', 'x', self.ARGV), ('w1', '/tmp/c', '', self.ARGV),
                         ('w1', '/tmp/c', 'x', []), ('w1', '/tmp/c', 'x', ['']), ('w1', '/tmp/c', 'x\x1b]0;y\x07', self.ARGV)):
                with self.subTest(args), self.assertRaisesRegex(ValueError, 'invalid arguments'):
                    harness.herdr_start(*args)

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['harness.py', 'herdr-start', *args]), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = harness.main()
        return code, out.getvalue(), err.getvalue()

    def test_main_prints_the_pane_or_why_not(self):
        with patch.object(harness, 'herdr_start', return_value='w1:p3') as start:
            self.assertEqual(self.run_main('--session', 's1', 'w1', '/tmp/c', 'build-x', '--', *self.ARGV), (0, 'w1:p3\n', ''))
            start.assert_called_once_with('w1', '/tmp/c', 'build-x', self.ARGV, 's1')
            code, _, err = self.run_main('w1', '/tmp/c', 'build-x', *self.ARGV)  # no "--"
            self.assertEqual(code, 1)
            self.assertIn('start refused: usage', err)
        with patch.object(harness, 'herdr_start', side_effect=harness.StartUncertain('build-x')):
            code, out, err = self.run_main('w1', '/tmp/c', 'build-x', '--', *self.ARGV)
            self.assertEqual((code, out), (2, ''))
            self.assertIn('start uncertain', err)
        with patch.object(harness, 'herdr_start', side_effect=ValueError('herdr refused: workspace_not_found')):
            code, _, err = self.run_main('w1', '/tmp/c', 'build-x', '--', *self.ARGV)
            self.assertEqual((code, err), (1, 'start refused: herdr refused: workspace_not_found\n'))


if __name__ == '__main__':
    unittest.main()
