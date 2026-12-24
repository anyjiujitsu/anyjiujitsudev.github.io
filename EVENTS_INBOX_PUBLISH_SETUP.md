# ANY EVENTS — DEV approved inbox publisher

## 1. Install the patch in DEV only

Upload the six files in this ZIP to the corresponding paths on the main
branch of anyjiujitsu/anyjiujitsudev.github.io. Merge folders; do not replace
whole directories. Include the hidden .github directory (Cmd+Shift+. in
Finder). No deletions are needed. No existing CSV, directory data, COMPS
data, Worker code, or PROD file is included.

The empty .github/events-import-ledger.json is an initial-install file.
**Never overwrite or reset this file after a publication run.** It is a durable
record of previously processed candidate and event fingerprints, even if an
event is subsequently removed manually from events.csv. Ledger hashes are not
encryption and are not intended to conceal known event information; raw
captions, URLs and candidate IDs are not written to the ledger.

## 2. Send the first real DEV inbox delivery

Before sending, confirm with Muse that each approved occurrence has an
immutable candidate ID, including distinct occurrences split from one post.
An ID must remain stable after title polishing or a date correction. If IDs
are currently reconstructed from editable fields, have Muse persist IDs
without losing existing approval records and confirm before delivery.

Have Muse send the current approved list once to:

https://anyjj-events-intake-dev.anynejiujitsu.workers.dev/v2/muse/approved

Use the existing v2.0 contract, DEV webhook secret in Muse's vault, final
approved names, dates and times, and separate records for each approved
occurrence. Include previously uploaded approved items for duplicate testing.
Do not use the /test endpoint for this step. Do not change verdicts, remove
approved records, mark anything uploaded, publish to GitHub, or activate
recurring delivery. Request the receipt and number of approved events.

Do not copy test objects into approved/v2/. The publisher reads only
approved/v2/; the existing read-only test preview remains separate. Keep
the R2 bucket private and its reader credential read-only. If any previously
screenshot-exposed tokens have not been rotated, rotate them before delivery;
store the webhook value as a Worker Secret and in Muse's secure vault, not in
plaintext variables or code.

## 3. Run a DEV publication plan

Open DEV GitHub Actions > EVENTS Muse inbox publisher (DEV only).
Run workflow on main with mode **plan**. The default mode is plan.
Expand "Read approved DEV inbox and prepare publication". Review the counts
and, if needed, download the sanitized JSON report artifact. Check all
ready_to_append rows and reasons for held records before publication.

Plan does not write events.csv, update the ledger, push, deploy Pages, or
write R2. A test delivery alone produces no eligible real-inbox rows.
Malformed approved batches or an invalid/missing ledger stop publication
rather than partially importing unsafe data.

The previous date-only preview showed eight ready, two duplicates and one
past event. A local publication simulation using the same sample and the
December 24, 2026 2:52 PM ET clock gave five ready, two duplicates, four held
(three same-day start times passed and one past date), and seven new ledger
entries. The actual result depends on inbox contents, current CSV, and clock.
The publisher treats the five New England states' local event times as Eastern
time. Today's event is held if its time cannot be established reliably.
Future events without times can still be eligible. No existing event is
deleted or automatically rewritten.

## 4. Prepare DEV-only publishing credentials after the plan passes

Create a separate GitHub fine-grained personal access token with these settings:

- Name: anyjj-events-publisher-dev
- Owner: anyjiujitsu
- Repository access: only select repositories; anyjiujitsudev.github.io only
- Repository permissions: Contents read and write; Metadata read-only
  (automatic). No Actions write permission is needed.
- Choose a finite expiry appropriate to your maintenance schedule.

In the DEV repository, Settings > Secrets and variables > Actions > Secrets,
create EVENTS_GITHUB_PUBLISH_TOKEN and paste the token securely. Do not give
it to Muse, put it in a file, or reuse the COMPS scheduler token. The existing
EVENTS_R2_ACCOUNT_ID variable and EVENTS_R2_ACCESS_KEY_ID /
EVENTS_R2_SECRET_ACCESS_KEY secrets remain unchanged.

The separate token is necessary for CSV-changing commits to trigger the
normal GitHub Pages branch build. A commit containing only ledger additions
uses the workflow's repository token and does not request a Pages build.
GitHub repository policy and the Pages source configuration must permit the
existing DEV main-branch publishing flow; verify it rather than assuming.

## 5. Perform the first manual DEV publication

Run the same workflow on main with mode **publish** after reviewing the plan.
Publish recalculates using the most current data and Eastern clock, so the plan
is not a frozen transaction. The workflow appends only eligible CSV rows and
commits them together with the import ledger. It preserves all existing CSV
rows and their order. Its normal non-force push refuses a concurrent main
change; rerun a fresh plan if that occurs.

Inspect the actual push step, resulting commit, and Pages deployment. Confirm
the DEV EVENTS view shows the expected future records. The report's
git_push_performed and commit_sha are set only after a successful push.
csv_staged alone is not evidence of publication; if push status is uncertain,
inspect the remote repository and Actions before retrying.

Run publish a second time on the unchanged approved queue; expect zero new
rows, zero new ledger entries, no commit, and no Pages build. A ledger-only
commit can legitimately occur when an as-yet-unrecorded candidate matches an
existing CSV row; it should not request a Pages build.

## 6. Next phase (not enabled in this patch)

Do not enable recurring Muse delivery or scheduled publication until the
manual DEV end-to-end test and duplicate replay have passed. Only Muse makes
approval decisions; the publisher's held counts are data-validation exceptions,
not another approval queue. Later define monitoring, retries, correction/
cancellation handling, and R2 archive/retention before unattended operation.
The current reader is deliberately bounded (250 batches, 10,000 candidate
occurrences; 8 MiB per object). The ledger is bounded at 200,000 entries.
No automatic migration or deletion of inbox objects is included.

PROD, COMPS, and MERCH remain unchanged.
