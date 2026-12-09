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
# colours: one colour, as in every room of the app (Carlos, 8 December 2026): plum by day,
# night plum when the device asks for dark, and FOOUND's own lens. The share image
# (Carlos, 9 December 2026): share.png in day plum, named by og and twitter tags.
# "See Mara's example" opens Mara's example and nothing else (Carlos, 9 December 2026).
APPROVED_SHA256 = "54682291a02f115019f8037c396ac265d1fc73c8a83f188e364012dfa06971f5"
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
        # One colour: plum by day, night plum when the device asks; the lens for the dots.
        self.assertIn('--paper:#36172E; --ink:#F8F4F2;', text)
        self.assertIn('--paper:#200B1B; --mark:#00F847;', text)
        self.assertIn('url(lens/rose-dark-disc.webp)', text)
        self.assertIn('url(lens/night-disc.webp)', text)
        self.assertNotIn('#986259', text)
        self.assertIn('href="favicon.ico"', text)
        # The share image, 9 December: day plum, 1200 x 630, the landing's own words.
        self.assertIn('<meta property="og:image" content="https://foound.ai/share.png">', text)
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', text)
        share = (ROOT / 'docs' / 'share.png').read_bytes()
        self.assertEqual(share[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual((int.from_bytes(share[16:20], 'big'), int.from_bytes(share[20:24], 'big')), (1200, 630))
        self.assertLess(len(share), 1_000_000)
        for name in ['rose-dark-disc', 'rose-dark-ring', 'rose-dark-halo', 'night-disc', 'night-ring', 'night-halo']:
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
        self.assertIn('href="https://app.foound.ai/candidate/example"', text)
        self.assertNotIn('candidate/002', text)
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
