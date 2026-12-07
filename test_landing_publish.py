"""Offline publication boundary checks. No network, jobs, email or real records."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
# Landing in R, the extreme restraint Carlos chose on 2 December 2026: the
# wordmark and one plain line, everything else in the credits. The brand
# colours (7 December): the app's Rose, Day or the device's Dark, and FOOUND's own lens.
APPROVED_SHA256 = "7221780d440a3ac095b92c116cd3ed1ef2f3f472bfd01c164b459927f168157e"
LANDING_BYTES_BUDGET = 100_000  # the previous landing sent 4.7 MB, 99% one portrait twice


class LandingPublicationTests(unittest.TestCase):
    def test_exact_approved_landing_and_destinations(self):
        landing = (ROOT / "docs/index.html").read_bytes()
        self.assertEqual(hashlib.sha256(landing).hexdigest(), APPROVED_SHA256)
        text = landing.decode()
        self.assertLess(len(landing), LANDING_BYTES_BUDGET)
        self.assertNotIn('data:image/png', text)
        # R, chosen 2 December: two sizes, one dot one title, credits, six palettes.
        self.assertIn('<p class="r-big r-plain">Your career agent.</p>', text)
        self.assertIn('id="living-dot"', text)
        # The brand colours: Rose by day, Rose dark when the device asks; the lens for the dots.
        self.assertIn('--paper:#986259; --ink:#F8F4F2;', text)
        self.assertIn('--paper:#36172E; --mark:#01BF35;', text)
        self.assertIn('url(lens/rose-disc.webp)', text)
        self.assertIn('href="favicon.ico"', text)
        for name in ['rose-disc', 'rose-ring', 'rose-halo', 'rose-dark-disc', 'rose-dark-ring', 'rose-dark-halo']:
            self.assertTrue((ROOT / 'docs' / 'lens' / f'{name}.webp').is_file(), name)
        self.assertNotIn('function foundColour', text)
        self.assertNotIn('Never the same', text)
        self.assertNotIn('data-palette="', text)
        self.assertNotIn('id="how-title"', text)
        # The foot (7 December): the lead and two ways in; no key, no motion controls, no example link.
        self.assertIn('<p class="r-lead"><span class="ln">Tell it what you’ve done.<br class="m"> And what you want next.</span>', text)
        self.assertIn('>FOOUND for me →</a>', text)
        for gone in ['See an example', 'Replay the dot</button>', 'Motion on</button>', 'worth your time<br>', 'not for you']:
            self.assertNotIn(gone, text)
        self.assertNotIn('id="candidate-showcase"', text)
        self.assertIn('href="https://app.foound.ai/"', text)
        self.assertIn('href="https://app.foound.ai/candidate/002"', text)
        self.assertNotIn('foound.lovable.app', text)
        self.assertNotIn('{{DISCOVERY_URL}}', text)

    def test_approved_mara_example_and_safe_destinations(self):
        page = (ROOT / "docs/mara-at-work.html").read_bytes()
        self.assertEqual(hashlib.sha256(page).hexdigest(),
                         "b2fb007235fb8f2afcb39245459ec28118611df1b5dcea40696070e3f6e15c40")
        text = page.decode()
        self.assertIn('href="./#candidate-showcase"', text)
        self.assertIn('Sample opportunities, not live openings.', text)
        self.assertIn('Example Brief for Mara Lindqvist', text)
        for forbidden in ('fetch(', 'XMLHttpRequest', 'supabase', 'localStorage',
                          'sessionStorage', '<form', 'design-review/',
                          'fonts.googleapis.com', 'Schibsted'):
            self.assertNotIn(forbidden, text)

    def test_daily_generation_never_overwrites_landing(self):
        config = {key: '' for key in ('NOTION_TOKEN', 'NOTION_DB_ID',
                  'GMAIL_USER', 'GMAIL_APP_PASSWORD', 'RECIPIENT_EMAIL',
                  'ANTHROPIC_API_KEY')}
        with patch.dict(os.environ, config), patch.object(sys, 'argv', ['job_alerts.py']):
            import job_alerts as ja
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'docs'
            output.mkdir()
            landing = (ROOT / 'docs/index.html').read_bytes()
            (output / 'index.html').write_bytes(landing)
            agent = replace(ja.load_agent_config('001'), output_dir=str(output))
            with patch.object(ja, 'rank_with_fit', return_value=([], False)), \
                 patch.object(ja._fstate, 'record_engine_run'), \
                 patch.object(ja.requests, 'get', side_effect=AssertionError('No network')), \
                 patch.object(ja.requests, 'post', side_effect=AssertionError('No network')):
                for day in (22, 22, 23):
                    with patch.object(ja, '_et_now', return_value=datetime(2026, 9, day, 8)):
                        ja.build_shortlist(agent, [], set(), 0)
                    self.assertEqual((output / 'index.html').read_bytes(), landing)
                    self.assertTrue((output / 'current-edition.html').exists())
                    self.assertTrue((output / f'archive/2026-09-{day}.html').exists())
                    self.assertIn('href="/current-edition.html"',
                                  (output / 'current-edition.html').read_text())
                    self.assertIn('href="../current-edition.html"',
                                  (output / 'archive/index.html').read_text())
            self.assertEqual(len(list((output / 'archive').glob('2026-*.html'))), 2)


if __name__ == '__main__':
    unittest.main()
