#!/usr/bin/env python3
"""Read-only DEV benchmark: one profile per invocation, from fixed Git inputs.

Runs refresh_ibjjf.py in a private temporary copy. No live_data import, R2
credentials or writes, Git commit, dispatch, or deployment. Optional live input
is retrieved read-only from the fixed DEV Worker. Only benchmark artifacts leave
that directory. Re-run the same checkout for comparisons; no fetch reuse across
profiles. Historical events can change upstream between independent runs.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
DEV_REPOSITORY = 'anyjiujitsu/anyjiujitsudev.github.io'
DEV_ORIGIN = 'https://anyjj-opens-live-dev.anynejiujitsu.workers.dev'
PROFILES = {'legacy-3': (3, False), 'parallel-3': (3, True),
            'parallel-4': (4, True), 'parallel-5': (5, True)}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def sha256(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def row_counter(snapshot):
    return Counter(canonical(r) for r in snapshot.get('athletes', []))


def describe(snapshot):
    rows = snapshot.get('athletes', [])
    counts = Counter(str(r.get('competition_id', '')) for r in rows)
    results = Counter(str(r.get('result') or 'ACTIVE') for r in rows)
    placements = Counter(str(r['placement']) for r in rows if r.get('placement') is not None)
    return {
        'rows': len(rows),
        'distinct_athletes_per_competition': len({(r.get('competition_id'), r.get('name'), r.get('team')) for r in rows}),
        'distinct_brackets': len({r.get('bracket_url') for r in rows if r.get('bracket_url')}),
        'rows_by_competition': dict(sorted(counts.items())),
        'results': dict(sorted(results.items())),
        'placements': dict(sorted(placements.items())),
        'open_class_rows': sum('open class' in str(r.get('bracket', '')).lower() for r in rows),
        'scheduled_at_rows': sum(bool(r.get('scheduled_at')) for r in rows),
        'loaded_competition_ids': snapshot.get('loaded_competition_ids', []),
        'roster_errors': snapshot.get('errors', {}),
        # Full-row multiset, capturing schedule, medal, result, all other fields,
        # and duplicates. Excludes only envelope metadata, including updated_at.
        'row_sha256': sha256(canonical(sorted(row_counter(snapshot).items()))),
    }



def read_seed(source):
    if source == 'saved-git':
        return (ROOT / 'config.json').read_bytes(), (ROOT / 'athletes.json').read_bytes()
    # Optional future benchmark against a paused current DEV snapshot. Read from
    # the fixed read-only Worker without credentials, reject redirects, and
    # verify the content-addressed roster. Never consult PROD or mutable local
    # environment configuration. Keep DEV paused between profiles for parity.
    def read(path):
        response = requests.get(DEV_ORIGIN + '/' + path, timeout=30,
                                allow_redirects=False, headers={'Accept':'application/json'})
        if response.status_code != 200:
            raise RuntimeError(f'DEV snapshot read failed: HTTP {response.status_code}')
        return response.content
    manifest = json.loads(read('manifest.json'))
    config = manifest.get('config')
    key = manifest.get('roster_key', '')
    if manifest.get('schema') != 1 or not isinstance(config, dict) or config.get('enabled') is not False:
        raise RuntimeError('Current DEV snapshot must be valid and tracking paused.')
    if not re.fullmatch(r'rosters/[a-f0-9]{64}\.json', key):
        raise RuntimeError('Invalid DEV roster key.')
    roster = read(key)
    if hashlib.sha256(roster).hexdigest() != key.split('/')[1][:-5]:
        raise RuntimeError('DEV roster integrity check failed.')
    snapshot = json.loads(roster)
    configured = {str(c['id']) for c in config.get('competitions', [])}
    published = {str(c['id']) for c in snapshot.get('published_competitions', [])}
    if configured != published or any(str(r.get('competition_id')) not in configured for r in snapshot.get('athletes', [])):
        raise RuntimeError('DEV roster and config competitions differ.')
    return canonical(config).encode('utf-8'), roster

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=PROFILES, required=True)
    parser.add_argument('--source', choices=('saved-git', 'paused-dev-live'), default='saved-git')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    repo = os.environ.get('GITHUB_REPOSITORY')
    if repo != DEV_REPOSITORY:
        raise SystemExit('Benchmark refuses to run outside the ANY DEV repository.')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    workers, parallel = PROFILES[args.profile]
    config_bytes, previous_bytes = read_seed(args.source)
    config = json.loads(config_bytes)
    previous = json.loads(previous_bytes)
    if not config.get('competitions') or not previous.get('athletes'):
        raise SystemExit('Benchmark requires the saved DEV competition configuration and roster.')
    report = {
        'profile': args.profile,
        'input_source': args.source,
        'workers': workers,
        'parallel_normal_brackets': parallel,
        'repo': repo,
        'commit': os.environ.get('GITHUB_SHA', ''),
        'config_sha256': hashlib.sha256(config_bytes).hexdigest(),
        'seed_roster_sha256': hashlib.sha256(previous_bytes).hexdigest(),
        'competition_ids': [str(c['id']) for c in config['competitions']],
        'competition_names': [c['name'] for c in config['competitions']],
        'seed': describe(previous),
        'warnings': [],
    }
    with tempfile.TemporaryDirectory(prefix='anyjj-dev-benchmark-') as td:
        work = Path(td)
        opens = work / 'opens'
        opens.mkdir()
        for name in ('refresh_ibjjf.py', 'match_timing.py'):
            shutil.copyfile(ROOT / name, opens / name)
        (opens / 'config.json').write_bytes(config_bytes)
        (opens / 'athletes.json').write_bytes(previous_bytes)
        catalog = ROOT.parent / 'admin' / 'matches-competitions.json'
        if catalog.is_file():
            (work / 'admin').mkdir()
            shutil.copyfile(catalog, work / 'admin' / catalog.name)
        env = {k: v for k, v in os.environ.items() if not (
            k.startswith(('R2_', 'OPENS_', 'AWS_')) or k in ('GITHUB_TOKEN', 'GH_TOKEN'))}
        env.update(OPENS_FETCH_WORKERS=str(workers),
                   OPENS_PARALLEL_BRACKETS=str(parallel).lower(),
                   OPENS_METRICS_PATH=str(output / 'fetch-metrics.json'),
                   PYTHONUNBUFFERED='1')
        start = time.monotonic()
        print(f'Benchmark {args.profile}: {workers} workers; normal prefetch={parallel}; '
              f'competitions={report["competition_ids"]}; NO PUBLISH', flush=True)
        # Only one bounded scrape per manually requested workflow. No automatic
        # repetitions. A subprocess failure never masquerades as a fresh roster.
        try:
            with (output / 'scrape.log').open('w', encoding='utf-8') as log:
                with subprocess.Popen([sys.executable, str(opens / 'refresh_ibjjf.py')],
                                      cwd=work, env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True,
                                      encoding='utf-8', errors='replace') as proc:
                    for line in proc.stdout:
                        log.write(line)
                        print(line, end='', flush=True)
                    report['scraper_exit_code'] = proc.wait()
        finally:
            report['scraper_wall_seconds'] = round(time.monotonic() - start, 3)
        metrics_path = output / 'fetch-metrics.json'
        report['metrics'] = json.loads(metrics_path.read_text()) if metrics_path.exists() else {}
        success = report['scraper_exit_code'] == 0 and bool(report['metrics'])
        if success:
            new_bytes = (opens / 'athletes.json').read_bytes()
            snapshot = json.loads(new_bytes)
            if new_bytes == previous_bytes or not snapshot.get('athletes'):
                success = False
                report['warnings'].append('Scraper did not create a fresh nonempty snapshot.')
            else:
                report['output'] = describe(snapshot)
                before, after = row_counter(previous), row_counter(snapshot)
                report['vs_saved_seed'] = {'added_or_changed_rows': sum((after - before).values()),
                                           'removed_or_changed_rows': sum((before - after).values())}
                (output / 'athletes-benchmark.json').write_bytes(new_bytes)
        statuses = report['metrics'].get('http_statuses', {})
        if any(statuses.get(code, 0) for code in ('403', '429', '503')):
            report['warnings'].append('Upstream 403, 429 or 503 detected. Review before running the next profile; do not escalate concurrency.')
        for metric in ('missing_division_links', 'unavailable_normal_brackets', 'unavailable_discovery_brackets',
                       'unavailable_fallback_brackets', 'normal_brackets_without_fights', 'fallback_brackets_without_identity'):
            if report['metrics'].get(metric, 0):
                report['warnings'].append(f'{metric}: {report["metrics"][metric]} — inspect before promotion.')
        if report['metrics'].get('failed_requests', 0):
            report['warnings'].append('Some HTTP attempts failed (including possible expected roster 404s); compare error types and output.')
        if not report['metrics'].get('normal_bracket_jobs', 0):
            report['warnings'].append('No normal bracket jobs: this run cannot measure the new normal-path prefetch.')
        report['scrape_completed'] = success
        report['review_required'] = bool(report['warnings']) or not success
        (output / 'benchmark-report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    result = report.get('output', {})
    metrics = report['metrics']
    lines = [f'## OPENS scraper benchmark — {args.profile}', '',
             f'Commit: `{report["commit"]}`', f'Competitions: {", ".join(report["competition_ids"])}', '',
             '| Metric | Result |', '|---|---:|',
             f'| Scraper wall time (seconds) | {report["scraper_wall_seconds"]} |',
             f'| HTTP attempts | {metrics.get("network_requests", "—")} |',
             f'| Failed HTTP attempts | {metrics.get("failed_requests", "—")} |',
             f'| Normal bracket jobs | {metrics.get("normal_bracket_jobs", "—")} |',
             f'| Fallback bracket jobs | {metrics.get("fallback_bracket_jobs", "—")} |',
             f'| Output match rows | {result.get("rows", "—")} |',
             f'| Output unique brackets | {result.get("distinct_brackets", "—")} |',
             f'| Completed | {report["scrape_completed"]} |', '',
             f'Input config SHA-256: `{report["config_sha256"]}`',
             f'Input roster SHA-256: `{report["seed_roster_sha256"]}`',
             f'Output full-row SHA-256: `{result.get("row_sha256", "none")}`', '',
             'No R2 upload or GitHub Pages deployment. Compare JSON reports and snapshots at the same input hashes.']
    if report['warnings']:
        lines += ['', '**Review before progressing:**'] + [f'- {w}' for w in report['warnings']]
    summary = '\n'.join(lines) + '\n'
    print(summary, flush=True)
    (output / 'summary.md').write_text(summary)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write(summary)
    # Explicit throttle/server-denial signals stop the benchmark sequence; no
    # further profile is launched automatically in any case.
    if not success or any(statuses.get(code, 0) for code in ('403', '429', '503')):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
