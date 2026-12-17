"""Regressions for model instructions; run with python3 hooks/skill-doc-text.test.py."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class SkillWords(unittest.TestCase):
    def test_model_requirement_is_scoped_to_claude(self):
        for skill in ('build', 'review-branch'):
            text = (ROOT / 'skills' / skill / 'SKILL.md').read_text()
            with self.subTest(skill=skill):
                self.assertIn("In Claude Code's Agent tool", text)
                self.assertIn('When the line or the name is missing, pass no model', text)

    def test_setup_rejects_ambiguous_provider_models(self):
        text = (ROOT / 'skills/setup/SKILL.md').read_text()
        self.assertIn('For pi and omp, require `provider/model`', text)
        self.assertIn('ask again before writing', text)

    def test_blank_track_check_requires_a_working_reader(self):
        for skill in ('brainstorm', 'plan', 'debug', 'start'):
            text = (ROOT / 'skills' / skill / 'SKILL.md').read_text()
            with self.subTest(skill=skill):
                self.assertIn('If both readers fail, stop', text)
                self.assertIn('without suppressing stderr', text)

    def test_activation_is_defined(self):
        self.assertIn('**Activation**:', (ROOT / 'GLOSSARY.md').read_text())

    def test_surface_contract_describes_web_home(self):
        text = (ROOT / 'docs/surfaces.md').read_text()
        for words in ('### Web Home', 'Tailscale-User-Login', 'Origin', 'release code', 'GET /events'):
            with self.subTest(words=words):
                self.assertIn(words, text)
        self.assertNotIn('herdr/mods/forge/', text)
        self.assertNotIn('| Herdr Home | None added', text)

if __name__ == '__main__':
    unittest.main()
