import datetime
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import update_languages as ul


class UpdateLanguagesTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.datetime(2026, 12, 19, 12, 0, tzinfo=datetime.timezone.utc)

    def test_outlier_repo_cannot_dominate_stack(self):
        records = [
            ({'private': True, 'archived': False, 'created_at': '2026-12-01T00:00:00Z', 'pushed_at': '2026-12-16T00:00:00Z'}, {'C': 150_000_000, 'C++': 4_000_000}),
        ]
        for _ in range(12):
            records.append(
                ({'private': True, 'archived': False, 'created_at': '2026-04-10T00:00:00Z', 'pushed_at': '2026-12-15T00:00:00Z'}, {'TypeScript': 180_000, 'CSS': 20_000})
            )
        stats = ul.compute_stats(records, now=self.now)
        by_name = {l.name: l for l in stats.languages}
        self.assertEqual(stats.languages[0].name, 'TypeScript')
        self.assertGreater(by_name['TypeScript'].percent, 70.0)
        self.assertLess(by_name['C'].percent, 15.0)
        self.assertEqual(len(stats.months), 12)
        self.assertEqual(stats.months[-1].cumulative, 13)
        self.assertEqual(len(stats.radar), 5)

    def test_recency_and_archived_damping(self):
        records = [
            ({'private': False, 'archived': False, 'created_at': '2026-12-10T00:00:00Z', 'pushed_at': '2026-12-18T00:00:00Z'}, {'Rust': 100_000}),
            ({'private': True, 'archived': True, 'created_at': '2023-01-01T00:00:00Z', 'pushed_at': '2023-01-01T00:00:00Z'}, {'Python': 100_000}),
        ]
        stats = ul.compute_stats(records, now=self.now)
        by_name = {l.name: l for l in stats.languages}
        self.assertGreater(by_name['Rust'].percent, by_name['Python'].percent)
        self.assertEqual(stats.active_recent_repos, 1)
        self.assertEqual(stats.public_repos, 1)
        self.assertEqual(stats.private_repos, 1)

    def test_collect_excludes_forks_and_profile_repo_and_leaks_no_private_names(self):
        secret_name = 'super-secret-private-project-xyz'
        repos = [
            {'name': 'alyasewar', 'owner': {'login': 'alyasewar'}, 'fork': False, 'private': False, 'created_at': '2026-01-01T00:00:00Z', 'pushed_at': '2026-12-18T00:00:00Z'},
            {'name': 'some-fork', 'owner': {'login': 'alyasewar'}, 'fork': True, 'private': False, 'created_at': '2026-05-01T00:00:00Z', 'pushed_at': '2026-12-18T00:00:00Z'},
            {'name': secret_name, 'owner': {'login': 'alyasewar'}, 'fork': False, 'private': True, 'created_at': '2026-10-01T00:00:00Z', 'pushed_at': '2026-12-17T00:00:00Z'},
            {'name': 'public-tool', 'owner': {'login': 'alyasewar'}, 'fork': False, 'private': False, 'created_at': '2026-11-01T00:00:00Z', 'pushed_at': '2026-12-10T00:00:00Z'},
        ]

        def fake_api(path, _token):
            if path.startswith('/user/repos'):
                return repos if 'page=1' in path else []
            if secret_name in path:
                return {'TypeScript': 120_000, 'Rust': 80_000}
            if 'public-tool' in path:
                return {'Python': 60_000}
            return {}

        stats = ul.collect('alyasewar', 'dummy', api=fake_api, now=self.now)
        self.assertEqual(stats.repos_with_code, 2)
        self.assertEqual(stats.private_repos, 1)
        self.assertEqual(stats.public_repos, 1)

        for theme in ('dark', 'light'):
            for svg in (ul.render(stats, theme=theme), ul.render_header(stats, theme=theme)):
                ET.fromstring(svg)
                self.assertNotIn(secret_name, svg)

        def fake_public_api(path, _token):
            if path.startswith('/user/repos'):
                # A misbehaving API that returns a private repo must still not leak it.
                return [r for r in repos] if 'page=1' in path else []
            if '/commits' in path:
                return [{'commit': {'author': {'date': '2026-12-10T22:15:00Z'}}}] * 30
            return {}

        shipped, hours = ul.poster.collect_public_extras('alyasewar', 'dummy', fake_public_api, now=self.now)
        self.assertEqual([n for _, n in shipped], ['public-tool'])
        sheet = ul.poster.render_languages_sheet(stats)
        ET.fromstring(sheet)
        self.assertNotIn(secret_name, sheet)
        svg = ul.poster.render_poster(stats, shipped, hours)
        ET.fromstring(svg)
        self.assertNotIn(secret_name, svg)
        self.assertIn('public-tool', svg)
        self.assertIn('20:00 &#8212; 01:00 UTC', svg)  # window centred on the 22:00 peak

    def test_empty_stats_render_valid_xml(self):
        stats = ul.compute_stats([], now=self.now)
        for theme in ('dark', 'light'):
            ET.fromstring(ul.render(stats, theme=theme))
            ET.fromstring(ul.render_header(stats, theme=theme))
        ET.fromstring(ul.poster.render_poster(stats))
        ET.fromstring(ul.poster.render_languages_sheet(stats))

    def test_poster_months_follow_calendar_year(self):
        records = [({'private': True, 'archived': False, 'created_at': '2026-03-05T00:00:00Z',
                     'pushed_at': '2026-12-15T00:00:00Z'}, {'TypeScript': 5000})]
        stats = ul.compute_stats(records, now=self.now)
        months = ul.poster.year_months(stats, 2026)
        self.assertEqual(len(months), 12)
        self.assertEqual(months[2], 1)   # created in March
        self.assertEqual(months[11], 1)  # pushed in December


if __name__ == '__main__':
    unittest.main()
