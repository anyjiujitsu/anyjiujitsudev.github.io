"""Offline concurrency and match-output regression tests for the DEV scraper."""
import copy
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'opens'))
import refresh_ibjjf as scraper
import benchmark_scraper as benchmark


def card(number, names, *, losers=(), final=False, scheduled=True):
    header = f'FIGHT {number} Mat 2 Sat 12/05 10:30 AM' if scheduled else ''
    final_label = '<span class="tournament-category__final-label">FINAL</span>' if final else ''
    people = ''.join(
        f'<div class="match-card__competitor {"match-competitor--loser" if name in losers else ""}">'
        f'<div class="match-card__competitor-name">{name}</div>'
        '<div class="match-card__club-name">Test Academy</div></div>' for name in names)
    return (f'<div class="tournament-category__match">{final_label}'
            f'<div class="tournament-category__match-header">{header}</div>{people}</div>')


class FetchTests(unittest.TestCase):
    def setUp(self):
        for name, value in [('_stats', copy.deepcopy(scraper._stats)), ('_cache', {}),
                            ('_cache_inflight', {}), ('_next_start', 0.0)]:
            p = patch.object(scraper, name, value)
            p.start(); self.addCleanup(p.stop)

    def test_five_worker_bound_order_and_missing_links(self):
        peak = active = 0
        lock = threading.Lock()
        barrier = threading.Barrier(5)
        seen = []
        def fake_fetch(url):
            nonlocal peak, active
            with lock:
                active += 1; peak = max(peak, active); seen.append(url)
            if int(url) < 5:
                barrier.wait(timeout=5)
            time.sleep(0.01 if url != '0' else 0.03)
            with lock:
                active -= 1
            return url
        jobs = [(i, [i], {'url': str(i)} if i != 7 else None) for i in range(12)]
        with patch.object(scraper, 'WORKERS', 5), patch.object(scraper, 'PARALLEL_BRACKETS', True), patch.object(scraper, '_fetch_bracket', fake_fetch):
            results = list(scraper._ordered_bracket_pages(jobs))
        self.assertEqual([x[0] for x in results], list(range(12)))
        self.assertEqual([x[3] for x in results], [str(i) if i != 7 else None for i in range(12)])
        self.assertEqual(peak, 5)
        self.assertEqual(sorted(seen), sorted(str(i) for i in range(12) if i != 7))

    def test_legacy_mode_fetches_serially(self):
        seen = []
        def fake_fetch(url):
            seen.append(url); return url
        jobs = [(i, [], {'url': str(i)}) for i in range(5)]
        with patch.object(scraper, 'WORKERS', 3), patch.object(scraper, 'PARALLEL_BRACKETS', False), patch.object(scraper, '_fetch_bracket', fake_fetch):
            pages = scraper._ordered_bracket_pages(jobs)
            self.assertEqual(next(pages)[3], '0')
            self.assertEqual(seen, ['0'])
            self.assertEqual([x[3] for x in pages], ['1', '2', '3', '4'])

    def test_same_url_one_network_download_independent_trees(self):
        calls = []
        barrier = threading.Barrier(5)
        def fake_http(url):
            calls.append(url); time.sleep(0.03); return '<p>hello</p>'
        def fetch(_):
            barrier.wait(timeout=5)
            return scraper.get_soup('test://same')
        with patch.object(scraper, '_fetch_html', fake_http):
            with ThreadPoolExecutor(max_workers=5) as pool:
                soups = list(pool.map(fetch, range(5)))
        self.assertEqual(calls, ['test://same'])
        self.assertEqual(len({id(s) for s in soups}), 5)
        self.assertTrue(all(s.p.text == 'hello' for s in soups))
        self.assertEqual(scraper._stats['cache_hits'], 4)

    def test_global_350ms_pacing_timeout_and_error_metrics(self):
        starts = []
        class FakeSession:
            def get(self, url, timeout):
                starts.append((time.monotonic(), timeout))
                response = requests.Response()
                response.status_code = 429 if url == 'throttled' else 200
                response.url = 'https://example.test/'
                response._content = b'<p>test</p>'
                return response
        with patch.object(scraper, '_session', return_value=FakeSession()):
            with ThreadPoolExecutor(max_workers=5) as pool:
                list(pool.map(scraper._fetch_html, ['first', 'second', 'third']))
            with self.assertRaises(requests.HTTPError):
                scraper._fetch_html('throttled')
        self.assertEqual(scraper.REQUEST_SPACING, 0.35)
        self.assertTrue(all(t == 30 for _, t in starts))
        self.assertTrue(all(b[0]-a[0] >= 0.33 for a, b in zip(starts, starts[1:])))
        self.assertEqual(scraper._stats['network_requests'], 4)
        self.assertEqual(scraper._stats['successful_requests'], 3)
        self.assertEqual(scraper._stats['failed_requests'], 1)
        self.assertEqual(scraper._stats['http_statuses'], {'200': 3, '429': 1})

    def test_result_parity_for_all_profiles(self):
        comp = {'id':'42','name':'Test Comp','date':'', 'venue_timezone':'America/Chicago',
                'event_start_date':'2026-12-05','event_end_date':'2026-12-05'}
        fixtures = {
            'Light': card(1, ['Alpha', 'Beta'], losers=['Beta'], final=True),
            'Open Class': card(2, ['Gamma', 'Delta']),
            'Heavy': card(3, ['Epsilon', 'BYE'], final=True, scheduled=False),
            'Middle': card(4, ['Zeta', 'Eta'], losers=['Zeta','Eta']),
            'Rooster': '', # empty parsed page retains verified previous row
        }
        roster = []; entries = {}; soups = {}; previous = {}
        all_names = {'Light':['Alpha','Beta'], 'Open Class':['Gamma','Delta'],
                     'Heavy':['Epsilon'], 'Middle':['Zeta','Eta'], 'Rooster':['Theta'],
                     'Feather':['Iota'], 'Ultra Heavy':['Kappa']}
        for weight,names in all_names.items():
            bracket = f'Blue / Adult / Male / {weight}'
            url = f'https://example.test/{weight}'
            if weight != 'Ultra Heavy':
                entries[scraper.category_key(bracket.split('/'))] = {'url':url}
            if weight in fixtures:
                soups[url]=fixtures[weight]
            for name in names:
                row = {'competition_id':'42','competition_name':'Test Comp','name':name,'team':'Test Academy',
                       'date':'','bracket':bracket,'time':'','mat':'','day':'','result':'','placement':3}
                roster.append(row)
                if weight in ('Rooster','Feather','Ultra Heavy'):
                    previous[('42',name,bracket)] = [dict(row, result='WIN', bracket_url=url)]
        def fake_soup(url):
            if url not in soups:
                raise requests.Timeout('test timeout')
            return BeautifulSoup(soups[url], 'html.parser')
        outputs = {}
        with patch.object(scraper, 'get_soup', fake_soup), redirect_stdout(io.StringIO()):
            for profile,(workers,parallel) in benchmark.PROFILES.items():
                with patch.object(scraper,'WORKERS',workers), patch.object(scraper,'PARALLEL_BRACKETS',parallel):
                    outputs[profile] = scraper.fill_assignments(copy.deepcopy(roster), entries, previous, comp)
        for profile, output in outputs.items():
            self.assertEqual(output, outputs['legacy-3'], profile)
        rows, completed, missed = outputs['legacy-3']
        by_name = {r['name']:r for r in rows}
        self.assertEqual(len(rows), 10)
        self.assertEqual(completed, 7)
        self.assertEqual(missed, 1)
        self.assertEqual((by_name['Alpha']['result'],by_name['Alpha']['placement']), ('WIN',1))
        self.assertEqual((by_name['Beta']['result'],by_name['Beta']['placement']), ('LOSS',2))
        self.assertEqual(by_name['Gamma']['result'], '')
        self.assertEqual(by_name['Gamma']['scheduled_at'], '2026-12-05T16:30:00Z')
        self.assertNotIn('placement',by_name['Gamma'])
        self.assertEqual(by_name['Epsilon']['result'], 'BYE')
        self.assertEqual(by_name['Zeta']['result'], 'LOSS')
        self.assertEqual(by_name['Eta']['result'], 'LOSS')
        self.assertEqual(by_name['Theta']['result'], 'WIN')
        self.assertEqual(by_name['Iota']['result'], 'WIN')
        self.assertEqual(by_name['Kappa']['result'], 'WIN')


class BenchmarkTests(unittest.TestCase):
    def test_hash_checks_all_row_fields_and_duplicates(self):
        rows = [{'name':'A','result':'WIN','placement':1}, {'name':'B','result':'LOSS','placement':2}]
        def digest(rs): return benchmark.describe({'athletes':rs})['row_sha256']
        self.assertEqual(digest(rows), digest(list(reversed(rows))))
        self.assertNotEqual(digest(rows), digest(rows + [rows[0]]))
        changed = copy.deepcopy(rows); changed[0]['placement'] = 3
        self.assertNotEqual(digest(rows), digest(changed))

    def test_optional_live_source_uses_fixed_dev_origin_checks_integrity_and_pause(self):
        snapshot = {'published_competitions':[{'id':'42'}], 'athletes':[{'competition_id':'42','name':'A'}]}
        raw = json.dumps(snapshot).encode()
        key = 'rosters/' + benchmark.hashlib.sha256(raw).hexdigest() + '.json'
        config = {'enabled':False,'competitions':[{'id':'42','name':'Test'}]}
        manifest = {'schema':1,'config':config,'roster_key':key}
        calls = []
        def fake_get(url, **kwargs):
            calls.append(url)
            self.assertFalse(kwargs['allow_redirects'])
            response = requests.Response(); response.status_code = 200
            response._content = json.dumps(manifest).encode() if url.endswith('/manifest.json') else raw
            return response
        with patch.object(benchmark.requests,'get',fake_get):
            self.assertEqual(benchmark.read_seed('paused-dev-live')[1],raw)
            self.assertEqual(calls,[benchmark.DEV_ORIGIN+'/manifest.json',benchmark.DEV_ORIGIN+'/'+key])
            manifest['config']['enabled'] = True
            with self.assertRaisesRegex(RuntimeError,'tracking paused'):
                benchmark.read_seed('paused-dev-live')
            manifest['config']['enabled'] = False
            manifest['roster_key'] = 'rosters/' + 'a'*64 + '.json'
            with self.assertRaisesRegex(RuntimeError,'integrity'):
                benchmark.read_seed('paused-dev-live')

    def test_runner_refuses_prod(self):
        with patch.dict(os.environ, {'GITHUB_REPOSITORY':'anyjiujitsu/anyjiujitsu.github.io'}), patch.object(sys, 'argv', ['benchmark','--profile','legacy-3','--output','unused']):
            with self.assertRaisesRegex(SystemExit, 'outside the ANY DEV repository'):
                benchmark.main()

    def test_runner_copies_files_and_does_not_publish(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'opens'; root.mkdir()
            config = {'competitions':[{'id':'42','name':'Test'}]}
            original = {'athletes':[{'name':'A','result':'LOSS'}]}
            (root / 'config.json').write_text(json.dumps(config))
            (root / 'athletes.json').write_text(json.dumps(original))
            (root / 'match_timing.py').write_text('')
            (root / 'refresh_ibjjf.py').write_text('''import os, json
from pathlib import Path
assert not any(k.startswith('R2_') for k in os.environ)
assert os.environ['OPENS_FETCH_WORKERS'] == '5'
assert os.environ['OPENS_PARALLEL_BRACKETS'] == 'true'
root = Path(__file__).parent
(root/'athletes.json').write_text(json.dumps({'athletes':[{'name':'A','result':'WIN'}]}))
Path(os.environ['OPENS_METRICS_PATH']).write_text(json.dumps({'network_requests':1,'normal_bracket_jobs':1}))
''')
            output = Path(td) / 'out'
            with patch.object(benchmark,'ROOT',root), patch.dict(os.environ, {'GITHUB_REPOSITORY':benchmark.DEV_REPOSITORY,'R2_SECRET_ACCESS_KEY':'should-never-pass','GITHUB_STEP_SUMMARY':str(output/'job-summary.md')}), patch.object(sys,'argv',['benchmark','--profile','parallel-5','--output',str(output)]), redirect_stdout(io.StringIO()):
                benchmark.main()
            self.assertEqual(json.loads((root/'athletes.json').read_text()), original)
            self.assertEqual(json.loads((root/'config.json').read_text()), config)
            report = json.loads((output/'benchmark-report.json').read_text())
            self.assertTrue(report['scrape_completed'])
            self.assertEqual(report['output']['results'], {'WIN':1})
            self.assertEqual(report['vs_saved_seed'], {'added_or_changed_rows':1,'removed_or_changed_rows':1})


if __name__ == '__main__':
    unittest.main()
