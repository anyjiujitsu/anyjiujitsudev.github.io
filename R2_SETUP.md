# ANY DEV — lower environment and R2 setup

This package rebuilds DEV from the supplied DEV repository snapshot
`b2db23c5f1968a43d93c75e4992229182faa3df1`, using the already deployed PROD
R2 update as the source of common functionality. It is a **full DEV codebase**
and must not be uploaded to PROD.

## Scope and repository cleanup

- Public EVENTS, GYMS and COMPS and their admin, Python scraper, CSS and UI
  match the production implementation, including the R2 data-delivery pipeline.
- DEV's original events.csv, directory.csv, athletes.json, config.json,
  refresh-state.json, splash.json and competition catalog are preserved
  byte-for-byte. Tracking starts PAUSED (15-minute refresh setting retained).
- MERCH and all seven product photographs are unchanged. The existing shirt
  icon links to the local merch archive in DEV (opens in a new tab as before).
- DEV branding, social preview, GitHub admin target and GitHub icon identify
  DEV, not PROD.

**Remove these old directories from the DEV repository** (an upload overlay
does not delete existing files):

- `bostonopen/`
- `flyers/`
- `shop/`
- `printful-worker/`

The old root `*howto.txt` is renamed to `_howto.txt` to match PROD. Delete the
old filename after the replacement is present. These repository deletions do
not delete any previously deployed Cloudflare Flyer or Printful Workers; this
package intentionally does not change them. Retire those Cloudflare resources
separately only if you confirm they have no other consumers.

## Deployment targets (DO NOT reuse the production resources)

| Item | DEV |
| --- | --- |
| GitHub repo | anyjiujitsu/anyjiujitsudev.github.io |
| R2 bucket | anyjj-opens-live-dev |
| Worker | anyjj-opens-live-dev |
| Data Worker address | https://anyjj-opens-live-dev.anynejiujitsu.workers.dev |
| Scheduler Worker | anyjj-opens-scheduler-dev |
| R2 binding | OPENS_DATA |
| GitHub branch | main |

All three new DEV Cloudflare resources are separate from the running PROD
resources. The same Cloudflare account and Account ID can be used, but create
new bucket-specific R2 credentials and a separate DEV-only GitHub token.

The GitHub workflow is **manual-only** by default. This intentionally removes
the in-repo five-minute cron from DEV. The DEV scheduler can be enabled for
live testing and checks the DEV manifest first; when monitoring is PAUSED it
skips dispatching any GitHub job. This preserves the same underlying scrape
and state-control logic without idle scheduled workflow runs.

## Step 1 — Install the complete DEV codebase

Download and extract this archive. Upload the contents into the root of the
DEV repository (not an additional nested directory). Show hidden files in
Finder using Cmd+Shift+. so you also upload .github/workflows; replace both
existing OPENS workflows. Keep the competition catalog workflow.

Remove the retired directories listed above. If you use an upload overlay
instead of a full tree replacement, you must explicitly delete those directories
in GitHub or from a local Git checkout. Do not delete `opens/` or `merch/`.
Review the commit on DEV. If any DEV data has changed since the supplied archive,
retain the newer data files rather than overwriting them with the archive copies.

The `opens/live-data.json` URL is initially blank. This is intentional: DEV
continues using its repository data until R2 is seeded and verified. Its other
fields are environment guards; do not remove or replace them.

## Step 2 — Create a separate DEV R2 bucket

Cloudflare dashboard -> Storage & databases -> R2 Object Storage -> Create bucket.
Name: `anyjj-opens-live-dev`. Location: Automatic. Storage class: Standard.
Keep public access disabled. Leave the production bucket untouched.

Under R2 API Tokens, create a new Account API token named
`anyjj-opens-live-dev`: Object Read & Write; specific buckets only;
select only the DEV bucket. TTL Forever if you prefer the same expiration
policy as PROD. Copy the Access Key ID and Secret Access Key privately; never
use the production keys, token value, or an account-wide permission.

## Step 3 — Set up DEV GitHub secrets and variables

Open:
https://github.com/anyjiujitsu/anyjiujitsudev.github.io/settings/secrets/actions

Under Repository secrets add:
- R2_ACCESS_KEY_ID = new DEV bucket access key ID
- R2_SECRET_ACCESS_KEY = new DEV bucket secret access key

Under Repository variables add:
- R2_ACCOUNT_ID = same Cloudflare account ID already used for PROD
- R2_BUCKET = anyjj-opens-live-dev

The code checks the expected repository, bucket and Worker origin in the DEV
selector. If you accidentally set R2_BUCKET to PROD, it fails before attempting
R2 access. The new token must also be restricted to DEV at Cloudflare.

## Step 4 — Deploy the DEV data Worker

Cloudflare -> Compute -> Workers & Pages -> Create application -> Start with
Hello World. Name: `anyjj-opens-live-dev`. Deploy.

Edit its code and replace the default code with
`cloudflare/opens-live/worker.js` (exact same read-only code as PROD).
Deploy, then under Settings -> Bindings add an R2 bucket binding:
- Variable name: OPENS_DATA
- Bucket: anyjj-opens-live-dev

The stored `cloudflare/opens-live/wrangler.toml` matches these settings for
future CLI deployments. Use either dashboard or Wrangler for deployment; don't
accidentally deploy over PROD. Verify workers.dev address is enabled and is
exactly https://anyjj-opens-live-dev.anynejiujitsu.workers.dev. If your actual
account subdomain differs, update expected_url in opens/live-data.json and
DEV_MANIFEST in the DEV scheduler code together before activation.

## Step 5 — Seed and verify DEV

Open DEV Actions -> OPENS match refresh -> Run workflow.
- Branch: main
- Mode: seed
- Request ID and candidate: blank
- Force (Run immediate scrape): unchecked

The already paused DEV snapshot has 1,393 athlete rows covering the three
previously tracked Waco competitions. The seed validates that roster and config
agree, uploads the roster and manifest, and refuses to overwrite an existing
manifest. It must not create a Git commit or new Pages deployment.

After success, confirm the DEV bucket contains `manifest.json` and `rosters/`.
Open https://anyjj-opens-live-dev.anynejiujitsu.workers.dev/manifest.json
and verify it reports the DEV Waco snapshot, enabled:false and refresh_minutes:15.
Copy its roster_key and open the corresponding path on the same Worker origin
to confirm athlete records are returned. Do not use a PROD manifest/roster URL.

## Step 6 — Activate DEV R2

Change **only url** in DEV opens/live-data.json to:

```json
{
  "url": "https://anyjj-opens-live-dev.anynejiujitsu.workers.dev",
  "expected_url": "https://anyjj-opens-live-dev.anynejiujitsu.workers.dev",
  "expected_bucket": "anyjj-opens-live-dev",
  "expected_repository": "anyjiujitsu/anyjiujitsudev.github.io"
}
```

Commit and let DEV Pages deploy. Reload public DEV and DEV admin. Verify same
Waco match data, filtering and paused state. Verify EVENTS/GYMS list and MERCH;
GitHub icon should open DEV.

Run an ordinary refresh (unchecked Force) while paused: it should restore DEV
R2 state, skip scraping, and make no commit. To demonstrate actual writing
without an available new live competition, use PAUSE mode (manual dispatch
with a blank request ID) in DEV; it updates the manifest's configuration
timestamp while retaining the same roster. Confirm the DEV manifest changes
and the production manifest remains unaffected, and no DEV Pages deployment
is started by that operation. Don't click RESUME or GET MATCHES unless ready
to initiate a scrape.

## Step 7 — Prepare the isolated DEV scheduler (off by default)

Create a new Worker named `anyjj-opens-scheduler-dev`. If that name already
exists, inspect its actual repository target before changing it; never replace
the existing production scheduler even if its name contains "dev."

Replace its Hello World code with
`cloudflare/opens-scheduler/worker.js` and deploy. It contains fixed DEV-only
manifest and dispatch URLs, checks the R2 configuration, and has no public
HTTP dispatch route. The existing production scheduler remains unchanged.

Create a **new** fine-grained GitHub personal access token for this scheduler,
with repository access limited to anyjiujitsudev.github.io, permission
Actions: Read and write (and the required automatic Metadata: Read). Do not
give it access to PROD. Add the token to the DEV scheduler Worker's Settings
-> Variables and secrets as a **Secret** named `GITHUB_TOKEN`. Do not place
credentials in GitHub files or chat.

Leave its Cron Triggers empty. When ready for a live test, add a Cron Trigger
`4,9,14,19,24,29,34,39,44,49,54,59 * * * *` (UTC minute marks) to the DEV
scheduler; it checks every five minutes and respects DEV's active refresh rate.
Remove the trigger after testing. The package's Wrangler config starts with
crons=[] (disabled). If using Wrangler to manage the Worker, enable/disable
the trigger in that config instead of mixing dashboard and CLI management.

## Backup and promotion

DEV's live export and rollback use the same OPENS workflow modes as PROD:
export downloads the latest snapshot as a seven-day artifact. To switch back
to repository mode, pause DEV, stop its scheduler, export the latest snapshot,
then commit the three exported files into opens/ and blank only the URL in
opens/live-data.json in the same commit. Keep other environment guard fields.

When promoting future code to PROD, never copy DEV's CSV or runtime JSON files,
`customization.js`, `opens/live-data.json`, DEV Scheduler Worker source/config,
or DEV-specific Wrangler configuration/secret values. Keep the PROD scheduler
and its existing workflow scheduling behavior. The frontend and Python guards
are backward-compatible with PROD's single-url selector; they become active
when the optional expected_* fields are present. If moving the guarded selector
design to PROD in future, set its own PROD-specific expected values.
MERCH can be transferred independently after January 1; the existing local
shirt link is presently a DEV-only change.

## Verification

Run offline tests from the repository root:
```sh
python -m unittest discover -s tests -v
node tests/live_data_js.mjs
node tests/dev_scheduler.mjs
```
Optional browser integration test: `python tests/browser_live_data.py` with
Playwright and a working Chromium browser installed. Real Cloudflare resources
must still be created and verified through the account; this archive does not
modify any live service. DEV and PROD share the account's usage/free-tier
allowances, so keep the DEV scheduler disabled when not testing.

Official references:
https://developers.cloudflare.com/r2/get-started/
https://developers.cloudflare.com/workers/configuration/cron-triggers/
https://docs.github.com/en/rest/actions/workflows
