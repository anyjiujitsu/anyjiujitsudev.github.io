# ANY EVENTS — DEV automation and 30-day retention

## Install only in DEV

Upload the files in this package to the same paths on
`anyjiujitsu/anyjiujitsudev.github.io`, branch `main`. Merge directories, do
not replace them. Include the hidden `.github/workflows` directory.
This patch intentionally does **not** include events.csv, directory.csv,
the existing import ledger, any COMPS files, PROD code, or the previously
proposed host alias change. Do not overwrite the existing ledger.

There are two independently gated phases. Do not enable the Queue until
Phase 1 succeeds. Keep the current Muse approvals/webhook in place.

## Phase 1 — archive and retention

1. Upload the package. The existing publisher still defaults to **plan**.
   Its archive feature is disabled unless DEV repository variable
   `EVENTS_ARCHIVE_ENABLED` equals `true`.
2. In Cloudflare R2, create a separate **Object Read & Write** API token,
   scoped to **only** the private bucket `anyjj-events-inbox-dev`. Do not
   change the existing read-only reader token or the COMPS credentials.
   In the DEV GitHub repo > Settings > Secrets and variables > Actions,
   add these two repository secrets from that token's S3 credentials:
   - `EVENTS_R2_ARCHIVE_ACCESS_KEY_ID`
   - `EVENTS_R2_ARCHIVE_SECRET_ACCESS_KEY`
   Keep the values out of screenshots, chat, and files. If previously
   exposed secrets have not been rotated, rotate them before enabling.
3. In the same repository's Actions > Variables, add
   `EVENTS_ARCHIVE_ENABLED` = `true`.
4. Open EVENTS Muse inbox publisher (DEV only); run on main in **plan** mode.
   Review the counts and the new `retention_plan` (processed and held count
   **objects**, not events). Plan does not change the ledger, CSV, or R2.
5. After reviewing the plan, run **publish**. Verify that the Git commit
   step and the new **Archive verified DEV deliveries after commit** step
   succeed. Results appear in `retention_result`. A hold-only ledger change
   uses the repository workflow token and should not trigger a Pages build.
   Existing event rows are never rewritten or deleted.
6. In the R2 DEV bucket verify:
   - `approved/v2/` is empty after successful processing of all pending
     deliveries (unless a new delivery arrived while the workflow was running).
   - `processed/v2/` contains fully processed or duplicate deliveries.
   - `held/v2/` contains any delivery with one or more unresolved candidates,
     including mixed batches (the entire original is preserved).
   - `test/approved/v2/` is unchanged.
7. Only after verifying the archive locations, open the bucket's Settings >
   Object lifecycle rules and add a rule:
   - name: `expire-processed-events-after-30-days`
   - prefix: **`processed/v2/`**
   - action: expire/delete objects after **30 days**.
   Do not choose an empty prefix or the bucket-wide option. Do not set any
   expiration on approved/v2/, held/v2/, or test/. Cloudflare may remove
   expired objects asynchronously; the backup age begins at archival copy.
8. Run publish again: expect no new event rows or ledger changes if there
   are no new deliveries. Verify the website still shows all existing data.

The move is copy, byte verification, recheck source, delete original. The
original remains if verification or copying fails. It uses an immutable key
per delivery; do not manually overwrite pending or archived objects, or
run a second writer/cleanup script against those prefixes. Archive filenames
include a hash of the full stored record. The manifest is local to the
runner (not a published artifact); only counts and sanitized reports are
uploaded. A failed Git push prevents any archival.

The durable ledger's existing entries remain unchanged. Quarantined candidate
and source occurrence hashes are stored in a separate optional `holds`
field of the same ledger. This prevents a corrected/repeated record from
silently bypassing validation when its older conflicting delivery was moved
out of the active inbox. It is deliberately conservative: **held events
remain held until we implement or explicitly perform a reviewed resolution**.
Do not delete holds, resend changed records expecting latest-wins, or manually
remove archived batches to resolve conflicts. This patch does not add
a correction/cancellation UI. Keep the current approved Muse queue; storage
success is not the same as successful website publication.

## Phase 2 — Queue-driven automatic publishing

After phase 1, create two DEV queues in Cloudflare > Queues:
- `anyjj-events-publish-dev`
- `anyjj-events-publish-dev-dlq`

Create a separate Worker `anyjj-events-trigger-dev`, do not edit the intake
Worker or either COMPS Worker. Use `cloudflare/events-trigger/worker.js`.
Its Wrangler config is included for reference or CLI deployment. Configure
these exact bindings in the dashboard if deploying manually:

- R2: `EVENTS_INBOX` → `anyjj-events-inbox-dev`.
- Queue producer: `EVENTS_TRIGGER_QUEUE` → `anyjj-events-publish-dev`
  (for delayed run verification and bounded recovery).
- Consumer of `anyjj-events-publish-dev`: batch size 10, timeout 60 sec,
  maximum concurrency 1, max retries 5, dead-letter queue
  `anyjj-events-publish-dev-dlq`.
- Text variable: `EVENTS_AUTOMATION_ENABLED` = `false` initially.
- No HTTP route or cron. Disable workers.dev / preview URLs.

Create a new fine-grained GitHub PAT with access only to the DEV repository,
Actions: Read & Write (Metadata read-only). Use a finite expiration. Store it
only in the new Worker as secret `EVENTS_ACTIONS_TOKEN`. No Contents write
permission is needed; the existing publisher retains that responsibility.
Do not reuse the COMPS scheduler or events CSV publishing token.

Confirm the workflow is on main, `EVENTS_ARCHIVE_ENABLED=true`, no pending
failed archive work, and both queues/Worker configured. Set
`EVENTS_AUTOMATION_ENABLED=true`. **Only then** add the event notification
in R2 bucket Settings > Event notifications:
- source bucket: `anyjj-events-inbox-dev`
- destination: `anyjj-events-publish-dev`
- event type: Object create (not deletion)
- prefix: **`approved/v2/`**
- suffix: **`.json`**

Never use an empty prefix; test, held, and processed writes must not create
publication triggers. No notification rule is needed on any other bucket.

Approve one genuinely future event in Muse. No manual workflow run. Verify
R2 arrival, queue metrics, Actions run (mode publish), publication/ledger,
archive results and the DEV website. Then approve two distinct future
events close together and check batching. The queue can group up to ten
notifications or wait up to 60 seconds, but is not a guarantee that all
approvals during a session result in exactly one deployment. GitHub Actions
uses its existing concurrency guard and no-op behavior.

After dispatch, the consumer schedules delayed verification only for that
delivery batch; it stops when its pending keys have been archived. It can
make up to three dispatch attempts per verification chain and checks
ongoing runs up to 15 times; failures are retried and may reach the DLQ.
GitHub's dispatch endpoint API version 2026-03-10 returns the run ID.
A failed dispatch / uncertain response can cause more than one workflow
run. The importer and ledger prevent duplicate CSV additions. A successful
dispatch alone is not proof of publication. Held archive is an exception,
not a published event. Check the publisher report and Pages status.

R2 is the durable source of pending deliveries even if a queue message
expires, a notification fails, or the PAT expires. Monitor the queue/DLQ
and workflow failures. For recovery, disable the R2 notification temporarily,
run the existing manual plan then publish on main, inspect results and
re-enable once healthy. Do not purge unresolved R2 files. There is no idle
polling or recurring scheduler. Backlogs exceeding the existing 250-object
or 10,000-event read limits require deliberate recovery, not dropping data.
Before PROD rollout test credential expiry, failed dispatch/push/copy, and
recovery; real services have not been exercised by the offline tests.

## Offline checks

57 Python tests against the existing DEV publisher and normalization
baseline; 6 mocked Queue scenarios. No real GitHub or Cloudflare changes
were performed in building this package. Existing PROD and COMPS unchanged.
