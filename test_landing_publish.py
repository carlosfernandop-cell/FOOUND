"""Offline publication boundary checks. No network, jobs, email or real records."""
import hashlib
import os
import re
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
    "how-it-works/index.html": "c3e9ea1dcccfa5d894df0303b3e2a02797a29234ad3d1dbad09e3e5b74592e79",
    "index.html": "cce4f2a7c04fe7e5b38f1726b97e4a65bd597c1327f034d8f597ef6001d81b58",
    "mara-at-work.html": "043c08d01e5eeb6b72950fce850ba10b7bb715382956ad9a35a05f6288dcdf65",
    "dot-type.css": "1fc12f439413b542f269c714c5c52dd243c3fd914ec2248517aa99513128c100",
    "dot-motion.js": "5b9f3f41683b41a50117e5d619c665339027f9d768cdb7d036afc63bd598f47e",
    "dot-type.js": "49ccef637dd93bcec19f1c350dd892a3cb8d4e779c976fb48e417c6cb3902ffd",
}
LANDING_BYTES_BUDGET = 340_000  # combined home and self-contained walkthrough


class LandingPublicationTests(unittest.TestCase):
    def test_exact_approved_landing_and_destinations(self):
        landing = (ROOT / "docs/index.html").read_bytes()
        for name, digest in PUBLIC_HASHES.items():
            self.assertEqual(hashlib.sha256((ROOT / 'docs' / name).read_bytes()).hexdigest(), digest, name)
        text = landing.decode()
        self.assertLess(len(landing), LANDING_BYTES_BUDGET)
        self.assertNotIn('data:image/png', text)
        self.assertIn('<h1>Your career agent.</h1>', text)
        self.assertEqual(text.split('<header class="mast">')[0].count('<circle '), 96)
        opening, guide = text.split('<header class="mast">', 1)
        self.assertIn('<p>My job? Finding yours.</p>', opening)
        self.assertIn('property="og:description" content="Your career agent. My job? Finding yours."', opening)
        self.assertEqual(re.findall(r'<a [^>]*href="([^"]+)"', opening), ['#brief', 'https://app.foound.ai/'])
        self.assertIn('>How it works <svg', opening)
        self.assertIn('>Sign in <svg', opening)
        self.assertEqual(opening.count('class="ne"'), 2)
        self.assertIn('aria-label="FOOUND"', opening)
        for old in ('wordSpot', 'data-opening=', 'Explore 8 roles', 'Get started'):
            self.assertNotIn(old, text)
        self.assertIn('>See Mara’s shortlist</a>', guide)
        self.assertIn('>All eight roles <svg', guide)
        self.assertEqual(guide.count('class="recommendation"'), 2)
        self.assertEqual(guide.count('class="exchange"'), 3)
        for city in ('San Francisco', 'New York', 'London'):
            self.assertIn(city, guide)
        self.assertEqual(guide.count('Illustrative annual salary </span>$'), 2)
        for part in ['--first:1621fr','--second:1706fr','translate(5.45 0)','translate(11.25 0)','translate(6.05 0)','translate(12.1 0)']:
            self.assertIn(part, text)
        self.assertIn('id="brief"', text)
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
        self.assertEqual(text.count('href="https://app.foound.ai/"'), 4)
        self.assertNotIn('candidate/002', text)
        self.assertNotIn('{{DISCOVERY_URL}}', text)

    def test_how_it_works_is_public_and_self_contained(self):
        home = (ROOT / 'docs/index.html').read_text()
        redirect = (ROOT / 'docs/how-it-works/index.html').read_text()
        self.assertIn("location.replace('/' + chapter)", redirect)
        self.assertIn("['#brief','#search','#picks']", redirect)
        self.assertIn('location.hash==="#how"', home)
        page = home
        self.assertIn('rel="canonical" href="https://foound.ai/"', page)
        self.assertNotIn('noindex', page)
        self.assertIn('href="#home"', page)
        self.assertIn('class="sign" href="https://app.foound.ai/"', page)
        self.assertIn('prefers-reduced-motion: reduce', page)
        chapters = page.split('<nav aria-label="Chapters">', 1)[1].split('</nav>', 1)[0]
        self.assertEqual(re.findall(r'<a href="#([^"]+)"[^>]*>([^<]+)</a>', chapters),
                         [('brief', 'Learn'), ('search', 'Search'), ('picks', 'Results')])
        self.assertNotIn('Example search for Mara', page)
        self.assertNotIn('Example résumé', page)
        self.assertIn('aria-label="Replay résumé scan"', page)
        for anchor in ('brief', 'search', 'picks'):
            self.assertIn(f'href="#{anchor}"', page)
            self.assertIn(f'id="{anchor}"', page)
        self.assertIn('Show me what you’ve done and where you want to go.<br>I’ll connect the two.', page)
        self.assertEqual(page.count('<details name="roles">'), 8)
        self.assertEqual(page.count('<form'), 1)
        self.assertIn('<form method="dialog"><button>Close</button></form>', page)
        for forbidden in ('fetch(', 'XMLHttpRequest', 'sessionStorage',
                          'supabase', '<input type="text"', '<script src=', '<iframe', 'localhost', '127.0.0.1'):
            self.assertNotIn(forbidden, page)

    def test_approved_mara_example_and_safe_destinations(self):
        text = (ROOT / "docs/mara-at-work.html").read_text()
        landing = (ROOT / "docs/index.html").read_text()
        self.assertIn('href="https://app.foound.ai/candidate/example"', text)
        roles = re.findall(r'href="mara-at-work\.html#(s-[a-z]+)"', landing)
        self.assertEqual(len(roles), 8)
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
        scripts = (ROOT / 'docs/dot-type.js').read_text()
        # Restrict public storage to the next opening. No profile data or timestamps.
        for statement in ("localStorage.getItem('foound:opening')",
                          "localStorage.setItem('foound:opening',{weight:'sift',sift:'spell',spell:'weight'}[id])"):
            self.assertEqual(scripts.count(statement), 1)
            scripts = scripts.replace(statement, '')
            self.assertEqual(landing.count(statement), 1)
            landing = landing.replace(statement, '')
        self.assertNotRegex(text + landing, r'Berlin|Stockholm|Amsterdam|Remote, Europe|€')
        self.assertEqual(landing.count('<form'), 1)
        landing = landing.replace('<form method="dialog"><button>Close</button></form>', '')
        text += landing + scripts + (ROOT / 'docs/dot-motion.js').read_text() + (ROOT / 'docs/dot-type.css').read_text()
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
