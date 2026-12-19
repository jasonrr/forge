import importlib.util
import os
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('standalone_tmux', os.path.join(os.path.dirname(__file__), 'tmux.py'))
tmux = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tmux)


class DetectTest(unittest.TestCase):
    def test_direct_agent_and_shell(self):
        row = {'socket': '/tmp/tmux-test', 'pane_id': '%0', 'pid': 10}
        with patch.dict(os.environ, {'TMUX': '/tmp/tmux-test,1,0', 'TMUX_PANE': '%0'}), patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'command', return_value='10 1 10 10 /bin/claude\n11 10 11 -1 helper'):
            self.assertEqual(tmux.detect('claude', 11), row)
            self.assertIsNone(tmux.detect('codex', 11))
        with patch.dict(os.environ, {'TMUX': '/tmp/tmux-test,1,0', 'TMUX_PANE': '%0'}), patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'command', return_value='10 1 10 10 /bin/zsh\n11 10 10 10 claude'):
            self.assertIsNone(tmux.detect('claude', 11))


if __name__ == '__main__':
    unittest.main()
