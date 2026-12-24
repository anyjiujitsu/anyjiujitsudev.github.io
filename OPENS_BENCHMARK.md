# ANY DEV — OPENS scraper parallelism and benchmark

## Install in DEV only

Overlay this ZIP at the root of `anyjiujitsudev.github.io` and commit all six files together. On macOS use Command + Shift + . to reveal `.github`. Do not delete or replace any other files. In particular leave `opens/live-data.json` (activated DEV Worker URL), competition JSON, events and gyms data, merch, Cloudflare Workers, R2 keys and scheduler settings untouched. The existing Pages deployment caused by uploading the code is expected; the read-only benchmark does not trigger a deployment.

## Run one benchmark at a time

Keep tracking paused in DEV and its Cloudflare cron trigger absent. Open GitHub Actions → **OPENS scraper benchmark (DEV only)** → Run workflow. Use branch `main`, source `saved-git` (the preserved Waco competitions in the current DEV checkout), and these profiles **in order**, one manual run at a time:

| Profile | Maximum fetch workers | Normal bracket downloads |
| --- | --- | --- |
| legacy-3 | 3 | Sequential (baseline) |
| parallel-3 | 3 | Parallel |
| parallel-4 | 4 | Parallel |
| parallel-5 | 5 | Parallel |

Use the same commit and source for comparison. After a profile completes, inspect its summary and download the artifact, especially `benchmark-report.json` and `athletes-benchmark.json`. Do not start the next profile if HTTP 403/429/503, unexpectedly missing brackets, timeouts, or output problems indicate an upstream or correctness issue. No repeat runs are automatically scheduled. A later fresh competition can be tested using `paused-dev-live` as source; it retrieves the current paused DEV snapshot through its fixed public read-only Worker, rejects redirects and verifies the roster content hash. Pause DEV and keep the same input hashes for each profile. Never change inputs between comparison runs.

The benchmark runs in an isolated temp directory with no R2 secrets or GitHub write access, publishes no competition data, invokes no Pages deployment, and uses the same workflow concurrency group as the existing OPENS refresh. A regular DEV refresh remains available. The new normal bracket downloader is enabled by default with three workers for ordinary DEV refreshes; no speed or cadence claims have been verified against real IBJJF yet.

## What to compare

- Scraper wall time and workflow total duration (including setup, queue delay separately). Aim for a reliable scraper runtime under 2 minutes and full refresh completion comfortably below 3 minutes before considering a 3-minute schedule.
- Input config/roster hashes and commit must match. Output full-row SHA-256 should match across profiles for unchanged provider HTML. A difference is a prompt to investigate; never assume it is just a change in ordering, because the fingerprint is order-independent and counts duplicates. Live upstream HTML may change in between runs, so inspect row differences instead of comparing hashes alone.
- Match rows per competition, unique athletes/brackets, WIN/LOSS/BYE/ACTIVE counts, medal counts and Open Class rows. Full output artifact includes exact match data, times, mats, medals, results, academies and bracket URLs.
- HTTP attempts/success/failures/statuses (404 roster fallback can be expected); review 403/429/503, timeouts, missing divisions, unparseable/empty brackets and repeated-run consistency. `normal_bracket_jobs` and `fallback_bracket_jobs` identify which path the scrape actually exercised. Old Waco events may have lost their original IBJJF roster pages; if normal jobs are zero, test a later event with accessible athlete and bracket pages before assessing normal-path optimization.
- Timing metrics are not proof of a live run or upstream load limits. The original 350 ms shared request-start spacing, 30-second request timeout, per-thread sessions, duplicate URL cache, and data validation are preserved. Existing discovery and fallback pools also respect the new worker cap. No extra retries were added.

## After benchmarks

If five workers is stable and materially faster, set the DEV repository **Actions variable** `OPENS_FETCH_WORKERS` to `5`. Lower it to `4` or `3` if necessary. If you need the original sequential normal path, set `OPENS_PARALLEL_BRACKETS=false` and `OPENS_FETCH_WORKERS=3` (repository variables, not secrets). Omit the variables to use the default optimized path with three workers. The benchmark profile explicitly controls its own settings independently of these variables.

This update **does not** add the 3-minute interval; the existing 5/10/15/20-minute choice, completion-based due checks, pause behavior, front-end polling and Cloudflare cron settings remain unchanged. After measured validation, implement the interval and start-relative due checks as a separate DEV-only step, including scheduler coordination to avoid accumulating queued runs. Keep automatic DEV scheduling disabled until deliberately testing it. Promote nothing to PROD yet.
