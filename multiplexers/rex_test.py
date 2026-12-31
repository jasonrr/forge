import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('standalone_rex', os.path.join(os.path.dirname(__file__), 'rex.py'))
rex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rex)

BLOCK = 'block:01a2ad95-7d80-7261-bb46-06ba2206bef4'
ROW = {'server': 'unix:///tmp/r/s', 'instance_id': 'i', 'host_id': 'h', 'block_id': BLOCK, 'pid': 7,
       'started': 'Fri Dec 25 14:00:00 2026'}
LITERAL = ('{"server":"unix:///tmp/r/s","instance_id":"i","host_id":"h",'
           '"block_id":"block:01a2ad95-7d80-7261-bb46-06ba2206bef4","pid":7,"started":"Fri Dec 25 14:00:00 2026"}')


def done(value='', code=0):
    return subprocess.CompletedProcess([], code, value if isinstance(value, str) else json.dumps(value), '')


WHOAMI = done({'endpoint': ROW['server'], 'instance_id': 'i', 'host_id': 'h', 'pid': 1})
INSPECT = done({'session_id': 'session:s', 'block': {'block_id': BLOCK, 'host_id': 'h'}})
PROCESS = done({'child': {'pid': 7}, 'foreground': {'pid': 7}, 'last_exit': None})
GONE = done(code=3)
EXITED = done({'last_exit': {'exit_code': 1}, 'home': '/h'})  # the listed block of an ended program
LIVE = [WHOAMI, INSPECT, PROCESS]
CREATED = done({'session_id': 'session:s', 'initial_windows': [{'window_id': 'window:w', 'block_ids': [BLOCK]}]})


@contextlib.contextmanager
def native(*results, table='7 1 7 7 claude', started=ROW['started']):
    with patch.object(rex, 'command', side_effect=list(results)) as run, patch.object(rex, 'start_time', return_value=started), \
            patch.object(rex.tmux, 'command', return_value=table):
        yield run


def run_main(*argv):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(rex.sys, 'argv', ['rex.py', *argv]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        return rex.main(), out.getvalue(), err.getvalue()


class ObserveTest(unittest.TestCase):
    def test_address_round_trip(self):
        with patch.object(rex, 'detect', return_value=ROW):
            self.assertEqual(run_main('detect', 'claude', '11'), (0, LITERAL + '\n', ''))
        with native(*LIVE):
            self.assertEqual(run_main('observe', LITERAL), (0, 'live\n', ''))

    def test_live_block_is_its_row(self):
        with native(*LIVE) as run:
            self.assertEqual(rex.observe(ROW), ROW)
            self.assertEqual([call.args for call in run.call_args_list], [
                ('-S', ROW['server'], 'whoami', '--json'),
                ('-S', ROW['server'], 'block', 'inspect', BLOCK, '--json'),
                ('-S', ROW['server'], 'block', 'call', '-b', BLOCK, 'process')])

    def test_gone_block_or_changed_child_is_absent(self):
        other = done({'child': {'pid': 8}})
        for results in ([WHOAMI, GONE], [WHOAMI, INSPECT, GONE], [WHOAMI, INSPECT, other], [WHOAMI, INSPECT, EXITED]):
            with self.subTest(results=results), native(*results):
                self.assertIsNone(rex.observe(ROW))
        with native(*LIVE, started='later'):
            self.assertIsNone(rex.observe(ROW))

    def test_doubt_is_unknown(self):
        changed = done({'endpoint': ROW['server'], 'instance_id': 'j', 'host_id': 'h'})
        foreign = done({'session_id': 's', 'block': {'block_id': BLOCK, 'host_id': 'other'}})
        cases = ([done(code=4)], [changed], [done('CANARY')], [WHOAMI, done(code=1)], [WHOAMI, done('CANARY')],
                 [WHOAMI, foreign], [WHOAMI, INSPECT, done(code=4)], [WHOAMI, INSPECT, done('[]')],
                 [WHOAMI, INSPECT, done({'last_exit': None})])
        for results in cases:
            with self.subTest(results=results), native(*results), self.assertRaisesRegex(ValueError, '^rex: [a-z ]+$'):
                rex.observe(ROW)

    def test_command_never_starts_a_server(self):
        with patch.object(rex.subprocess, 'run') as run:
            rex.command('ls')
        self.assertEqual(run.call_args.args[0], ['rex', '--autostart=false', 'ls'])
        self.assertLessEqual(run.call_args.kwargs['timeout'], 10)


class OwnedTest(unittest.TestCase):
    def test_detect_needs_the_block_the_descent_and_the_kind(self):
        table = '7 1 7 7 claude\n11 7 11 7 helper\n20 1 20 20 other'
        with patch.dict(os.environ, {'REX_BLOCK': BLOCK}):
            with native(WHOAMI, PROCESS, *LIVE, table=table):
                self.assertEqual(rex.detect('claude', '11'), ROW)
            for kind, reporter in (('claude', '20'), ('codex', '11')):
                with self.subTest(kind=kind, reporter=reporter), native(WHOAMI, PROCESS, *LIVE, table=table):
                    self.assertIsNone(rex.detect(kind, reporter))
        with patch.dict(os.environ, {}, clear=True), native() as run:
            self.assertIsNone(rex.detect('claude', '11'))
            run.assert_not_called()

    def test_the_agent_is_alone_in_the_foreground(self):
        own = ['codex', 'app-server', '--listen', 'unix:///tmp/fcx.Ab12Cd/s']
        cases = [
            ('alone', 'claude', '7 1 7 7 claude', True),
            ('run by node', 'pi', '7 1 7 7 node /x/bin/pi.js', True),
            ('a shell above the agent', 'claude', '7 1 7 7 zsh\n8 7 7 7 claude', False),
            ('a nested agent', 'claude', '7 1 7 7 claude\n8 7 7 7 claude -p x', False),
            ("Claude's caffeinate", 'claude', '7 1 7 7 claude\n8 7 7 7 caffeinate -i', True),
            ('its own Codex server', 'codex', '7 1 7 7 codex\n8 7 7 7 codex app-server', True),
            ('two Codex servers', 'codex', '7 1 7 7 codex\n8 7 7 7 codex app-server\n9 7 7 7 codex app-server', False),
            ('a background child', 'claude', '7 1 7 7 claude\n8 7 8 7 sleep 1', True),
        ]
        for name, kind, table, expected in cases:
            with self.subTest(name), native(*LIVE, table=table), patch.object(rex.tmux, 'codex_endpoint', return_value=own[-1]):
                self.assertIs(rex.owned(ROW, kind), expected)

    def test_owned_refuses_a_block_that_changed(self):
        with native(WHOAMI, GONE):
            self.assertFalse(rex.owned(ROW, 'claude'))


class LaunchTest(unittest.TestCase):
    def launch(self, kind, model='', mode=None, **options):
        with patch.object(rex.secrets, 'token_hex', return_value='0123abcd'), native(CREATED, WHOAMI, PROCESS) as run, \
                patch.object(rex, 'owned', return_value=True):
            self.assertEqual(rex.launch(ROW['server'], '/tmp/w', kind, model, 'brief', mode=mode, **options), ROW)
        return run

    def test_launch_argv_for_each_kind_and_mode(self):
        on, off = ['env', 'FORGE_NEVER_ASK=1'], ['env', '-u', 'FORGE_NEVER_ASK']
        for kind in ('claude', 'codex', 'pi', 'omp'):
            for model in ('', 'mapped-model'):
                for mode, prefix in ((None, []), ('ask', off), ('auto', on), ('yolo', on)):
                    with self.subTest(kind=kind, model=model, mode=mode):
                        run = self.launch(kind, model, mode)
                        agent = [kind]
                        if kind == 'codex':
                            agent.append('--dangerously-bypass-approvals-and-sandbox')
                        if model:
                            agent += ['--model', model]
                        agent += ['--', 'brief']
                        if kind == 'codex':
                            agent = ['sh', str(rex.tmux.START), *agent]
                        if kind == 'claude':
                            agent = [*prefix, *agent]
                        self.assertEqual(list(run.call_args_list[0].args), [
                            '-S', ROW['server'], 'new', f'forge-{kind}-0123abcd', '--shell=none', '--env', 'PATH',
                            '--env', f"REX_SERVER={ROW['server']}", '-c', '/tmp/w', '--json', '--', *agent])
                        for call in run.call_args_list:
                            self.assertFalse({'send', 'send-key', 'write'} & set(call.args[:8]))

    def test_launch_refuses_bad_input_before_anything_starts(self):
        with patch.object(rex, 'command') as run:
            for args, mode in ((('', '/tmp', 'claude'), None), ((ROW['server'], 'w', 'claude'), None),
                               ((ROW['server'], '/tmp', 'vim'), None), ((ROW['server'], '/tmp', 'claude'), 'never')):
                with self.assertRaises(ValueError):
                    rex.launch(*args, '', 'brief', mode=mode)
            run.assert_not_called()

    def test_launch_diagnostics_are_fixed(self):
        timeout = subprocess.TimeoutExpired(['rex', 'CANARY'], 10)
        cases = [
            ([timeout], True, 'native create'),
            ([done('CANARY')], True, 'native create'),
            ([done(code=1)], True, 'native create'),
            ([CREATED, done(code=4)], True, 'server identity'),
            ([CREATED, WHOAMI, done('CANARY')], True, 'block observation'),
            ([CREATED, WHOAMI, PROCESS], False, 'direct owner unproved'),
        ]
        for results, owner, stage in cases:
            with self.subTest(stage=stage), patch.object(rex.secrets, 'token_hex', return_value='0123abcd'), \
                    native(*results) as run, patch.object(rex, 'owned', return_value=owner), \
                    patch.object(rex.time, 'monotonic', side_effect=[0, 99]):
                with self.assertRaises(rex.LaunchUncertain) as caught:
                    rex.launch(ROW['server'], '/tmp', 'claude', '', 'CANARY')
                self.assertEqual(str(caught.exception), 'forge-claude-0123abcd; ' + stage)
                self.assertEqual(sum('new' in call.args for call in run.call_args_list), 1)

    def test_launch_waits_for_a_starting_agent(self):
        with native(CREATED, WHOAMI, PROCESS, PROCESS), patch.object(rex, 'owned', side_effect=[False, True]) as owner, \
                patch.object(rex.time, 'sleep'):
            self.assertEqual(rex.launch(ROW['server'], '/tmp', 'pi', '', 'brief'), ROW)
            self.assertEqual(owner.call_count, 2)

    def test_a_codex_has_longer_to_start(self):
        for kind, started in (('codex', True), ('pi', False)):
            with self.subTest(kind=kind), native(CREATED, WHOAMI, PROCESS, PROCESS), patch.object(rex, 'owned', side_effect=[False, True]), \
                    patch.object(rex.time, 'sleep'), patch.object(rex.time, 'monotonic', side_effect=[0, 6, 6]):
                if started:
                    self.assertEqual(rex.launch(ROW['server'], '/tmp', kind, '', 'brief'), ROW)
                else:
                    with self.assertRaises(rex.LaunchUncertain):
                        rex.launch(ROW['server'], '/tmp', kind, '', 'brief')


class CloseTest(unittest.TestCase):
    def test_close_verifies_absence_then_sweeps_empty_sessions(self):
        sessions = done({'sessions': [{'session_id': 'session:empty', 'label': 'forge-pi-0123abcd'},
                                      {'session_id': 'session:used', 'label': 'forge-claude-0123abcd'},
                                      {'session_id': 'session:mine', 'label': 'work'}]})
        empty, used = done({'blocks': []}), done({'blocks': [{'block_id': BLOCK}]})
        with native(*LIVE, done(), WHOAMI, GONE, GONE, sessions, empty, done(), used) as run, patch.object(rex, 'owned', return_value=True):
            rex.guarded(ROW, 'claude')
        calls = [call.args[2:] for call in run.call_args_list]
        self.assertIn(('block', 'close', BLOCK), calls)
        self.assertEqual(calls[-4:], [('ls', '--json', '--short=false'),
                                      ('block', 'ls', '-s', 'session:empty', '--json', '--short=false'),
                                      ('kill', 'session:empty'),
                                      ('block', 'ls', '-s', 'session:used', '--json', '--short=false')])

    def test_an_absent_block_is_closed_and_a_failed_sweep_is_ignored(self):
        with native(WHOAMI, GONE, GONE, done('CANARY')) as run:
            rex.guarded(ROW, 'claude')
        self.assertNotIn('close', [arg for call in run.call_args_list for arg in call.args])

    def test_close_closes_the_listed_block_of_an_ended_program(self):
        sessions = done({'sessions': [{'session_id': 'session:s', 'label': 'forge-pi-0123abcd'}]})
        for closed in (done(), GONE):
            with self.subTest(closed=closed.returncode), \
                    native(WHOAMI, INSPECT, EXITED, EXITED, closed, GONE, sessions, done({'blocks': []}), done()) as run:
                rex.guarded(ROW, 'pi')
                calls = [call.args[2:] for call in run.call_args_list]
                self.assertIn(('block', 'close', BLOCK), calls)
                self.assertEqual(calls[-1], ('kill', 'session:s'))
        with native(WHOAMI, INSPECT, EXITED, EXITED, done(code=1), INSPECT), \
                self.assertRaisesRegex(ValueError, '^rex: close uncertain$'):
            rex.guarded(ROW, 'pi')

    def test_close_refuses_without_closing(self):
        changed = done({'endpoint': ROW['server'], 'instance_id': 'j', 'host_id': 'h'})
        for results, owner, row in (([changed, done(code=4)], True, ROW), (LIVE, False, ROW), ([], True, {**ROW, 'extra': 1})):
            with self.subTest(owner=owner, row=row), native(*results) as run, patch.object(rex, 'owned', return_value=owner):
                with self.assertRaises(ValueError):
                    rex.guarded(row, 'claude')
                self.assertNotIn('close', [arg for call in run.call_args_list for arg in call.args])

    def test_close_after_a_restart_ends_only_the_restored_shell_of_forges_own_session(self):
        """A restarted Rex server puts an idle shell in the block and keeps its id and its session (#980)."""
        restarted = done({'endpoint': ROW['server'], 'instance_id': 'j', 'host_id': 'h'})
        sessions = done({'sessions': [{'session_id': 'session:s', 'label': 'forge-claude-0123abcd'}]})
        theirs = done({'sessions': [{'session_id': 'session:s', 'label': 'work'}]})
        shell = done({'child': {'pid': 9}, 'last_exit': None})
        ended = [restarted, INSPECT, sessions, shell, done(), GONE, sessions, done({'blocks': []}), done()]
        for table in ('9 1 9 9 /bin/zsh', '9 1 9 9 login -flp me\n10 9 10 10 -zsh'):
            with self.subTest(table=table), native(*ended, table=table) as run:
                rex.guarded(ROW, 'claude')
                calls = [call.args[2:] for call in run.call_args_list]
                self.assertEqual(calls[4], ('block', 'close', BLOCK))
                self.assertEqual(calls[-1], ('kill', 'session:s'))
        with native(restarted, GONE, sessions, done({'blocks': []}), done()) as run:  # the block is already closed
            rex.guarded(ROW, 'claude')
            self.assertEqual(run.call_args_list[-1].args[2:], ('kill', 'session:s'))
        refused = {'a person\'s session': ([theirs], ''), 'another kind': ([sessions], '', 'pi'),
                   'an agent': ([sessions, shell], '9 1 9 9 claude'),
                   'a shell with work': ([sessions, shell], '9 1 9 9 -zsh\n10 9 10 10 sleep 9'),
                   'a script': ([sessions, shell], '9 1 9 9 /bin/sh -c script'),
                   'login with other work': ([sessions, shell], '9 1 9 9 login -flp me\n10 9 10 10 vim')}
        for name, (results, table, *kind) in refused.items():
            with self.subTest(name), native(restarted, INSPECT, *results, table=table or '9 1 9 9 zsh') as run:
                with self.assertRaisesRegex(ValueError, '^rex: close uncertain$'):
                    rex.guarded(ROW, *(kind or ['claude']))
                self.assertNotIn('close', [arg for call in run.call_args_list for arg in call.args])
        foreign = done({'endpoint': ROW['server'], 'instance_id': 'j', 'host_id': 'other'})
        with native(foreign), self.assertRaisesRegex(ValueError, '^rex: server changed$'):
            rex.guarded(ROW, 'claude')

    def test_close_that_leaves_the_block_is_uncertain(self):
        with native(*LIVE, done(), *LIVE), patch.object(rex, 'owned', return_value=True), \
                self.assertRaisesRegex(ValueError, '^rex: close uncertain$'):
            rex.guarded(ROW, 'claude')


def block_of(number):
    return f'block:01a2ad95-7d80-7261-bb46-{number:012d}'


def listing(*blocks):
    return [done({'sessions': [{'session_id': 'session:s', 'label': 'work'}]}), done({'blocks': list(blocks)})]


def program(pid, cwd='/w'):
    return done({'child': {'pid': pid, 'cwd': cwd}, 'last_exit': None})


def records(*pairs):
    return done({'records': [{'state': state, 'owner': {'pid': pid}} for state, pid in pairs]})


def address_of(number, pid):
    return 'rex:' + json.dumps({**ROW, 'block_id': block_of(number), 'pid': pid}, separators=(',', ':'))


class ListTest(unittest.TestCase):
    def test_only_the_agent_blocks_of_this_host_are_listed(self):
        blocks = [{'block_id': block_of(n), 'host_id': 'h'} for n in (1, 2, 3, 4)]
        blocks += [{'block_id': block_of(5), 'host_id': 'other'}, {'block_id': block_of(6), 'host_id': 'h', 'flavor': 'com.example.web'}]
        table = ('7 1 7 7 claude\n8 1 8 8 claude\n81 8 8 8 node language-server\n82 8 8 8 node mcp\n'
                 '9 1 9 9 zsh\n91 9 9 9 claude')
        with native(WHOAMI, *listing(*blocks), program(7, '/a'), program(8, '/b'), program(9), EXITED,
                    records(), records(), WHOAMI, table=table) as run:
            code, out, err = run_main('list')
        self.assertEqual((code, err, out.count('\n')), (0, '', 1))
        self.assertEqual(json.loads(out), {'up': True, 'agents': [
            {'address': address_of(1, 7), 'kind': 'claude', 'cwd': '/a', 'status': 'idle', 'pid': 7},
            {'address': address_of(2, 8), 'kind': 'claude', 'cwd': '/b', 'status': 'idle', 'pid': 8}]})
        self.assertEqual(run.call_args_list[-2].args, ('-S', ROW['server'], 'block', 'call', '-b', block_of(2), 'program_status'))

    def test_no_server_is_an_empty_list_that_says_so(self):
        for result in (done(code=4), FileNotFoundError('rex')):
            with self.subTest(result=result), native(result):
                self.assertEqual(run_main('list'), (0, '{"up":false,"agents":[]}\n', ''))

    def test_a_failed_read_prints_no_list(self):
        one = listing({'block_id': BLOCK, 'host_id': 'h'})
        changed = done({'endpoint': ROW['server'], 'instance_id': 'j', 'host_id': 'h'})
        cases = {'whoami': [done(code=1)], 'sessions': [WHOAMI, done(code=4)], 'blocks': [WHOAMI, one[0], done(code=1)],
                 'process': [WHOAMI, *one, done(code=1)], 'status': [WHOAMI, *one, PROCESS, done(code=1)],
                 'another server': [WHOAMI, *one, GONE, changed]}
        for name, results in cases.items():
            with self.subTest(name), native(*results):
                code, out, err = run_main('list')
                self.assertEqual((code, out, err.count('\n')), (1, '', 1))
        with native(WHOAMI, *one, PROCESS), patch.object(rex.tmux, 'command', side_effect=subprocess.CalledProcessError(1, 'ps')):
            code, out, err = run_main('list')
        self.assertEqual((code, out, err.count('\n')), (1, '', 1))

    def test_a_block_that_is_gone_during_the_walk_is_skipped(self):
        one = listing({'block_id': BLOCK, 'host_id': 'h'})
        for results in ([GONE], [PROCESS, GONE]):
            with self.subTest(results=results), native(WHOAMI, *one, *results, WHOAMI):
                self.assertEqual(run_main('list'), (0, '{"up":true,"agents":[]}\n', ''))
        with native(WHOAMI, one[0], GONE, WHOAMI):
            self.assertEqual(run_main('list'), (0, '{"up":true,"agents":[]}\n', ''))

    def test_a_program_that_ends_before_its_start_time_is_read_is_skipped(self):
        two = listing(*({'block_id': block_of(n), 'host_id': 'h'} for n in (1, 2)))
        table = '7 1 7 7 claude\n8 1 8 8 claude'
        results = [WHOAMI, *two, program(7), program(8), records(), records(), WHOAMI]
        gone = subprocess.CalledProcessError(1, 'ps')
        with native(*results, table=table), patch.object(rex, 'start_time', side_effect=[gone, 'then']):
            code, out, err = run_main('list')
        self.assertEqual((code, err, [a['pid'] for a in json.loads(out)['agents']]), (0, '', [8]))
        for other in (subprocess.CalledProcessError(2, 'ps'), subprocess.TimeoutExpired('ps', 10)):
            with self.subTest(other=other), native(*results, table=table), patch.object(rex, 'start_time', side_effect=other):
                self.assertEqual(run_main('list')[0], 1)

    def test_status_is_the_record_of_the_agent_or_a_descendant(self):
        table = '7 1 7 7 claude\n8 7 8 8 helper\n9 8 9 9 helper\n20 1 20 20 other'
        cases = [((), 'idle'), ((('working', 7),), 'working'), ((('blocked', 9),), 'blocked'), ((('idle', 7),), 'idle'),
                 ((('done', 7),), 'idle'), ((('error', 7),), 'idle'), ((('working', 20),), 'idle'),
                 ((('working', 20), ('blocked', 8), ('working', 7)), 'blocked')]
        for pairs, expected in cases:
            with self.subTest(pairs=pairs), native(WHOAMI, *listing({'block_id': BLOCK, 'host_id': 'h'}), PROCESS,
                                                   records(*pairs), WHOAMI, table=table):
                self.assertEqual(json.loads(run_main('list')[1])['agents'][0]['status'], expected)


    def test_a_record_of_nobody_is_skipped(self):
        own = {'state': 'working', 'owner': {'pid': 7}}
        for nobody in ({'state': 'blocked', 'owner': None}, {'state': 'blocked'}):
            with self.subTest(nobody=nobody), native(WHOAMI, *listing({'block_id': BLOCK, 'host_id': 'h'}), PROCESS,
                                                     done({'records': [nobody, own]}), WHOAMI):
                code, out, err = run_main('list')
                self.assertEqual((code, err), (0, ''))
                self.assertEqual(json.loads(out)['agents'][0]['status'], 'working')

    def test_unusual_arguments_do_not_fail_the_process_read(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'ps').write_text("#!/bin/sh\nprintf '7 1 7 7 claude \\377\\342\\200\\250x\\n8 7 7 7 sh\\n'\n")
            os.chmod(f'{folder}/ps', 0o755)
            with patch.dict(os.environ, {'PATH': f"{folder}:{os.environ['PATH']}"}):
                self.assertEqual(rex.processes(), {7: (1, 7, 7, 'claude ' + chr(0xfffd) + chr(0x2028) + 'x'), 8: (7, 7, 7, 'sh')})


class ProgramLaunchTest(unittest.TestCase):
    def test_prints_the_address(self):
        with patch.object(rex.secrets, 'token_hex', return_value='0123abcd'), native(WHOAMI, CREATED, WHOAMI, PROCESS, *LIVE) as run:
            self.assertEqual(run_main('launch', '/tmp/w', 'claude', '["claude","--","task"]'), (0, f'rex:{LITERAL}\n', ''))
        self.assertEqual(run.call_args_list[1].args, (
            '-S', ROW['server'], 'new', 'forge-claude-0123abcd', '--shell=none', '--env', 'PATH',
            '--env', f"REX_SERVER={ROW['server']}", '-c', '/tmp/w', '--json', '--', 'claude', '--', 'task'))

    def test_refuses_before_anything_starts(self):
        cases = [('vim', '["vim"]'), ('claude', '{"a":1}'), ('claude', '"claude"'), ('claude', '[]'), ('claude', '["claude",""]'),
                 ('claude', '["claude",1]'), ('claude', 'CANARY')]
        for kind, argv in cases:
            with self.subTest(kind=kind, argv=argv), native(WHOAMI) as run:
                code, out, err = run_main('launch', '/tmp/w', kind, argv)
                self.assertEqual((code, out, err.count('\n')), (1, '', 1))
                self.assertFalse([call for call in run.call_args_list if 'new' in call.args])
        with native(done(code=4)) as run:
            self.assertEqual(run_main('launch', '/tmp/w', 'pi', '["pi"]')[:2], (1, ''))
            self.assertEqual(run.call_count, 1)

    def test_a_block_that_never_shows_the_kind_is_exit_2_and_one_start(self):
        with patch.object(rex.secrets, 'token_hex', return_value='0123abcd'), \
                native(WHOAMI, CREATED, WHOAMI, PROCESS, *LIVE, table='7 1 7 7 zsh') as run, \
                patch.object(rex.time, 'monotonic', side_effect=[0, 99]):
            code, out, err = run_main('launch', '/tmp/w', 'claude', '["claude"]')
        self.assertEqual((code, out), (2, ''))
        self.assertEqual(err, 'rex: launch outcome uncertain; inspect session forge-claude-0123abcd; direct owner unproved\n')
        self.assertEqual(sum('new' in call.args for call in run.call_args_list), 1)


class FocusTest(unittest.TestCase):
    address = f'rex:{LITERAL}'

    def test_focuses_the_full_block_id_on_the_rows_server(self):
        with patch.object(rex.subprocess, 'run', side_effect=[*LIVE, done()]) as run, \
                patch.object(rex, 'start_time', return_value=ROW['started']), \
                patch.object(rex.tmux, 'command', return_value='7 1 7 7 claude'):
            self.assertEqual(run_main('focus', self.address, 'claude'), (0, '', ''))
        self.assertEqual(run.call_args.args[0], ['rex', '--autostart=false', '-S', ROW['server'], 'focus', BLOCK])

    def test_a_changed_identity_is_not_focused(self):
        other = done({'child': {'pid': 8}})
        for address, kind, results, table in ((self.address, 'claude', [WHOAMI, INSPECT, other], '7 1 7 7 claude'),
                                              (self.address, 'pi', LIVE, '7 1 7 7 claude'),
                                              (self.address, 'claude', [done(code=4)], ''),
                                              (LITERAL, 'claude', LIVE, '7 1 7 7 claude')):
            with self.subTest(kind=kind, address=address, results=results), native(*results, table=table) as run:
                self.assertEqual(run_main('focus', address, kind), (1, '', 'rex: identity changed\n'))
                self.assertFalse([call for call in run.call_args_list if 'focus' in call.args])

    def test_rex_says_why_it_refused(self):
        refused = subprocess.CompletedProcess([], 1, '', 'error: no window is attached\n')
        with native(*LIVE, refused):
            self.assertEqual(run_main('focus', self.address, 'claude'), (1, '', 'error: no window is attached\n'))


class CliTest(unittest.TestCase):
    address = {'kind': 'pi', 'inbox': '/tmp/m', 'pid': 11, 'started': 'later'}

    def worker(self, dispatcher='pi', observe=ROW, owned=True, validate=None, descends=True, extra=()):
        argv = ['launch-worker', LITERAL, dispatcher, json.dumps(self.address), '/tmp/work', 'claude', 'm', 'brief', *extra]
        with patch.object(rex, 'observe', return_value=observe), patch.object(rex, 'owned', return_value=owned) as own, \
                patch.object(rex.harness, 'validate', **(validate or {'return_value': self.address})) as val, \
                patch.object(rex.tmux, 'descends', return_value=descends), patch.object(rex, 'launch_argv', return_value=BLOCK) as launch, \
                native(WHOAMI, PROCESS):
            return run_main(*argv), launch, own, val

    def test_launch_worker_checks_the_dispatcher_before_and_after(self):
        result, launch, own, val = self.worker(extra=('--mode', 'yolo'))
        self.assertEqual(result, (0, LITERAL + '\n', ''))
        launch.assert_called_once()
        self.assertEqual(launch.call_args.args[2][:3], ['env', 'FORGE_NEVER_ASK=1', 'claude'])
        self.assertEqual(val.call_count, 2)
        self.assertEqual([call.args[1] for call in own.call_args_list], ['pi', 'claude', 'pi'])

    def test_launch_worker_refuses_without_launch(self):
        for name, case in {'changed': dict(observe=None), 'not owned': dict(owned=False),
                           'invalid address': dict(validate={'side_effect': ValueError('CANARY')}),
                           'kind differs': dict(dispatcher='claude'), 'foreign recipient': dict(descends=False)}.items():
            with self.subTest(name):
                result, launch, *_ = self.worker(**case)
                self.assertEqual(result, (1, '', 'rex: operation refused or outcome uncertain\n'))
                launch.assert_not_called()

    def test_a_dispatcher_that_changes_during_the_launch_leaves_an_uncertain_launch(self):
        with patch.object(rex.secrets, 'token_hex', return_value='0123abcd'):
            result, *_ = self.worker(validate={'side_effect': [self.address, ValueError('CANARY')]})
        self.assertEqual(result, (1, '', 'rex: launch outcome uncertain; inspect session forge-claude-0123abcd; dispatcher changed\n'))

    def test_a_codex_dispatcher_is_taken_by_its_own_server(self):
        with patch.object(rex.tmux, 'validate_codex_address', return_value={'server_pid': 13}) as check, \
                patch.object(rex.tmux, 'descends', return_value=True) as descends, patch.object(rex, 'observe', return_value=ROW), \
                patch.object(rex, 'owned', return_value=True):
            rex.verify_dispatcher(ROW, 'codex', 'address')
        check.assert_called_once_with('address')
        descends.assert_called_once_with(13, 7)

    def test_cli_failure_redacts_inputs(self):
        cases = (['send', 'CANARY', 'claude', 'CANARY'], ['send'], ['observe', 'CANARY'], ['close', '{"CANARY":1}', 'claude'],
                 ['detect', 'CANARY', '1'], ['CANARY'], [])
        for argv in cases:
            with self.subTest(argv=argv), patch.object(rex, 'command', side_effect=OSError('CANARY')):
                code, out, err = run_main(*argv)
                self.assertEqual((code, out), (1, ''))
                self.assertNotIn('CANARY', err)
                self.assertEqual(err.count('\n'), 1)

    def test_cli_launch_failure_redacts_inputs(self):
        with patch.object(rex, 'verify_dispatcher'), patch.object(rex.secrets, 'token_hex', return_value='0123abcd'), \
                patch.object(rex, 'command', side_effect=OSError('CANARY-error')):
            result = run_main('launch-worker', LITERAL, 'pi', 'CANARY', '/CANARY', 'claude', 'CANARY', '--mode')
        self.assertEqual(result, (1, '', 'rex: launch outcome uncertain; inspect session forge-claude-0123abcd; native create\n'))


@unittest.skipUnless(shutil.which('rex'), 'rex is not installed')
class LiveTest(unittest.TestCase):
    """A private server of its own; the person's Rex server is never touched."""

    def private_server(self, folder=None, restore='false'):
        """(folder, endpoint) of a new server, stopped and removed after the test."""
        if folder is None:
            folder = tempfile.mkdtemp(dir='/tmp')  # short: a socket path is at most 104 bytes on a Mac
            self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        endpoint = f'unix://{folder}/s'
        binary = shutil.which('rex')
        server = subprocess.Popen(
            [binary, 'server', 'run', '--listen', endpoint, '--state-dir', f'{folder}/state', f'--restore={restore}', '--config', '/dev/null'],
            env={'PATH': f'/usr/bin:/bin:{os.path.dirname(binary)}', 'HOME': os.environ['HOME']},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def stop():
            try:
                subprocess.run([binary, '--autostart=false', '-S', endpoint, 'server', 'stop'], capture_output=True, timeout=10)
                server.wait(10)
            finally:
                server.kill()

        self.addCleanup(stop)
        self.stop_server = stop
        deadline = time.monotonic() + 10
        while subprocess.run([binary, '--autostart=false', '-S', endpoint, 'whoami'], capture_output=True).returncode:
            self.assertLess(time.monotonic(), deadline, 'the private server did not start')
            time.sleep(0.05)
        return folder, endpoint

    def assert_no_forge_session(self):
        sessions = json.loads(rex.command('ls', '--json', '--short=false').stdout)['sessions']
        self.assertEqual([s for s in sessions if s['label'].startswith('forge-')], [])

    def test_an_ended_program_is_absent_and_close_removes_its_block(self):
        folder, endpoint = self.private_server()
        with patch.dict(os.environ, {'REX_SERVER': endpoint}):
            block = rex.launch_argv(endpoint, folder, ['/usr/bin/false'], 'forge-pi-0123abcd')
            row = {**rex.server(), 'block_id': block, 'pid': 2, 'started': 'gone'}
            deadline = time.monotonic() + 10
            while not rex.exited(row):
                self.assertLess(time.monotonic(), deadline, 'the program did not end')
                time.sleep(0.05)
            self.assertIsNone(rex.observe(row))
            rex.guarded(row, 'pi')
            self.assertEqual(rex.command('-S', endpoint, 'block', 'inspect', block, '--json').returncode, 3)
            self.assert_no_forge_session()

    def test_close_after_a_restart_leaves_only_the_persons_session(self):
        folder, endpoint = self.private_server(restore='true')
        os.symlink('/bin/sleep', f'{folder}/pi')
        with patch.dict(os.environ, {'REX_SERVER': endpoint, 'PATH': f"{folder}:{os.environ['PATH']}"}):
            row = rex.start(folder, 'pi', '["pi","600"]')
            rex.command('new', 'work')
            self.stop_server()
            self.private_server(folder, restore='true')
            with self.assertRaises(rex.Restarted):
                rex.observe(row)
            deadline = time.monotonic() + 10
            while True:  # the restored shell may still run its start files
                try:
                    rex.guarded(row, 'pi')
                    break
                except ValueError:
                    self.assertLess(time.monotonic(), deadline, 'the restored block was not closed')
                    time.sleep(0.1)
            sessions = json.loads(rex.command('ls', '--json', '--short=false').stdout)['sessions']
            self.assertEqual([each['label'] for each in sessions], ['work'])

    def test_a_launched_program_is_listed(self):
        folder, endpoint = self.private_server()
        os.symlink('/bin/sleep', f'{folder}/pi')
        with patch.dict(os.environ, {'REX_SERVER': endpoint, 'PATH': f"{folder}:{os.environ['PATH']}"}):
            code, out, err = run_main('launch', folder, 'pi', '["pi","600"]')
            self.assertEqual((code, err), (0, ''))
            address = out.strip()
            row = json.loads(address.removeprefix('rex:'))
            code, out, err = run_main('list')
            self.assertEqual((code, err), (0, ''))
            (found,) = json.loads(out)['agents']
            self.assertEqual((found['address'], found['kind'], found['status'], found['pid']), (address, 'pi', 'idle', row['pid']))
            self.assertEqual(os.path.realpath(found['cwd']), os.path.realpath(folder))
            rex.guarded(row, 'pi')

    def test_launch_observe_close(self):
        folder, endpoint = self.private_server()
        deadline = time.monotonic() + 10
        # A "pi" that is /bin/sleep, on the caller's PATH only: the server's PATH does not have it.
        os.symlink('/bin/sleep', f'{folder}/pi')
        with patch.dict(os.environ, {'REX_SERVER': endpoint, 'PATH': f"{folder}:{os.environ['PATH']}"}):
            block = rex.launch_argv(endpoint, folder, ['pi', '600'], 'forge-pi-0123abcd')
            row = rex.block_row(rex.server(), block)
            while not rex.owned(row, 'pi'):
                self.assertLess(time.monotonic(), deadline, 'the block was not owned')
                time.sleep(0.05)
            self.assertEqual(rex.observe(json.loads(json.dumps(row))), row)
            rex.guarded(row, 'pi')
            self.assertIsNone(rex.observe(row))
            self.assert_no_forge_session()


if __name__ == '__main__':
    unittest.main()
