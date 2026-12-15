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
# The public assets are locked together below after generating the approved grid.
PUBLIC_HASHES = {
    "favicon.ico": "2fc2923a2f6221de446297b88a2dc6c13fabd3c6689771862058028ab19cb413",
    "foound-dots.svg": "4f07f884033152eae75f6f5883d1142524a9cc90776d5a8bf11c15dc3c8605b6",
    "index.html": "2e8d5715a34daf50b976057fca2db5c72b807b124a11fc9b957bd70e414359c1",
    "how-it-works/index.html": "3488b25513097b43a62d972051b15dd37160eb464f2e276fec1262f52ef13f6a",
    "mara-at-work.html": "5aecc4e9903d46cdc69647d7c58d778a2e50997c2426a3506f0bec708448797a",
    "dot-type.css": "0355495411197b80e03cee4174f402ef90735b8510f474ccaba88f5c55230258",
    "dot-type.js": "f8de919487cb3dfcaf069ad3d0a0dfa486d83ae795b522ac3caf75d1a77622e8",
}
LANDING_BYTES_BUDGET = 100_000  # the previous landing sent 4.7 MB, 99% one portrait twice


class LandingPublicationTests(unittest.TestCase):
    def test_exact_approved_landing_and_destinations(self):
        landing = (ROOT / "docs/index.html").read_bytes()
        for name, digest in PUBLIC_HASHES.items():
            self.assertEqual(hashlib.sha256((ROOT / 'docs' / name).read_bytes()).hexdigest(), digest, name)
        text = landing.decode()
        self.assertLess(len(landing), LANDING_BYTES_BUDGET)
        self.assertNotIn('data:image/png', text)
        self.assertIn('<h1>Your career agent.</h1>', text)
        self.assertEqual(text.count('<circle '), 96)
        self.assertEqual(text.count('class="wordSpot"'), 8)
        self.assertEqual(text.count('data-opening='), 8)
        for part in ['--first:1621fr','--second:1706fr','translate(5.45 0)','translate(11.25 0)','translate(6.05 0)','translate(12.1 0)']:
            self.assertIn(part, text)
        self.assertIn('id="how-title"', text)
        for page in ("index.html", "mara-at-work.html", "me/index.html", "foound/index.html"):
            markup = (ROOT / "docs" / page).read_text()
            self.assertIn("foound-dots.svg", markup)
            self.assertIn("favicon.ico?v=foound-dots-1", markup)
        self.assertEqual((ROOT / "docs/foound-dots.svg").read_text().count("<circle "), 14)
        self.assertIn('<meta property="og:image" content="https://foound.ai/share.png">', text)
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', text)
        share = (ROOT / 'docs' / 'share.png').read_bytes()
        self.assertEqual(share[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual((int.from_bytes(share[16:20], 'big'), int.from_bytes(share[20:24], 'big')), (1200, 630))
        self.assertLess(len(share), 1_000_000)
        self.assertIn('>Sign in</a>', text)
        self.assertIn('>Get started ', text)
        self.assertEqual(text.count('href="https://app.foound.ai/"'), 2)
        self.assertIn('href="https://app.foound.ai/candidate/example"', text)
        self.assertNotIn('candidate/002', text)
        self.assertNotIn('{{DISCOVERY_URL}}', text)

    def test_how_it_works_is_public_and_self_contained(self):
        home = (ROOT / 'docs/index.html').read_text()
        self.assertIn('href="/how-it-works/">How it works</a>', home)
        self.assertIn("location.hash === '#how'", home)
        self.assertIn("location.replace('/how-it-works/')", home)
        page = (ROOT / 'docs/how-it-works/index.html').read_text()
        self.assertIn('rel="canonical" href="https://foound.ai/how-it-works/"', page)
        self.assertNotIn('noindex', page)
        self.assertIn('href="https://foound.ai/"', page)
        self.assertIn('class="sign" href="https://app.foound.ai/"', page)
        self.assertIn('prefers-reduced-motion: reduce', page)
        for anchor in ('brief', 'search', 'picks'):
            self.assertIn(f'href="#{anchor}"', page)
            self.assertIn(f'id="{anchor}"', page)
        self.assertIn('Show me what you’ve done and where you want to go.<br>I’ll connect the two.', page)
        self.assertEqual(page.count('<details name="roles">'), 8)
        self.assertEqual(page.count('<form'), 1)
        self.assertIn('<form method="dialog"><button>Close</button></form>', page)
        for forbidden in ('fetch(', 'XMLHttpRequest', 'localStorage', 'sessionStorage',
                          'supabase', '<input', '<script src=', '<iframe', 'localhost', '127.0.0.1'):
            self.assertNotIn(forbidden, page)

    def test_approved_mara_example_and_safe_destinations(self):
        import re
        text = (ROOT / "docs/mara-at-work.html").read_text()
        landing = (ROOT / "docs/index.html").read_text()
        self.assertIn('href="https://app.foound.ai/candidate/example"', text)
        roles = re.findall(r'href="mara-at-work.html#(s-[a-z]+)" class="wordSpot"', landing)
        self.assertEqual(len(set(roles)), 8)
        for role in roles:
            self.assertEqual(text.count('id="' + role + '"'), 1)
            self.assertIn('href="#'+role+'"', text)
        for name in ['s-halden','s-ostra']:
            self.assertIn(name, roles)
        self.assertIn('Sample opportunities, not live openings.', text)
        self.assertIn('Example Brief for Mara Lindqvist', text)
        report = text.split('id="search"', 1)[1].split('</section>', 1)[0]
        self.assertEqual(report.count('aria-label="6859"'), 1)
        self.assertIn('Postings checked', report)
        self.assertNotRegex(re.sub(r'<[^>]+>', '', report), r'6,?859')
        text += landing + (ROOT / 'docs/dot-type.js').read_text() + (ROOT / 'docs/dot-type.css').read_text()
        for forbidden in ('fetch(', 'XMLHttpRequest', 'supabase', 'localStorage', 'lovable.',
                          'sessionStorage', '<form', 'design-review/', 'fonts.googleapis.com', '<video'):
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
