# ANY — Muse approved-event intake (DEV, phase 1, schema 2.0)

## Purpose and boundaries

This revision supersedes the original pre-approval candidate intake package.
Muse owns Instagram discovery, the user approval/decline queue, its learning
feedback, and eventual Instagram post scheduling. ANY receives only explicitly
approved events. Python will later validate, normalize, match against the gym
directory and deduplicate before committing valid events.csv changes.
No second approval queue is required.

This four-file package only adds or replaces the new intake Worker source,
its Wrangler configuration, tests and this guide. It does not change existing
site files, CSVs, COMPS, its schedulers, or GitHub Actions. No files need deleting.
If the previous intake package was already uploaded, replace its corresponding
files; use only this revised Worker and contract for the new DEV endpoint.

## 1. DEV storage

Cloudflare dashboard > R2 Object Storage > Create bucket:
- Name: `anyjj-events-inbox-dev`
- Storage class: Standard
- Location: Automatic
- Public access: disabled (no public URL or custom domain).

Keep this separate from COMPS and PROD. Reuse this dedicated DEV inbox if
already created. No bucket deletion or migration is needed.

## 2. DEV Worker

Create a separate Hello World Worker named `anyjj-events-intake-dev`.
Replace the full worker.js with cloudflare/events-intake/worker.js in this package.
Deploy. If you already created the intake Worker, replace its previous code.
No cron, GitHub token, or separate R2 API token required for this Worker.

Expected hostname: `anyjj-events-intake-dev.anynejiujitsu.workers.dev`.
The code deliberately refuses other hosts. If the actual hostname differs,
stop and update the explicit hostname in source and tests before deploying.

Settings > Bindings > Add binding > R2 bucket:
- Variable name: `EVENTS_INBOX`
- Bucket: `anyjj-events-inbox-dev`

The Wrangler file records the same configuration.

## 3. Webhook secret

Generate a fresh 32-byte random secret in Mac Terminal and copy it directly
to the clipboard without displaying it:

    openssl rand -hex 32 | pbcopy

In the DEV intake Worker's Settings > Variables and secrets, create a **Secret**
named `MUSE_WEBHOOK_TOKEN` and paste the clipboard value. Save/deploy.
Enter that same value into Muse's secure vault using its secure entry form,
not chat. If retaining it, use a password manager; clear the clipboard
after setup (e.g. `printf '' | pbcopy`).
If already created for this intake Worker, the dedicated DEV secret may be
reused unless it was disclosed. Never reuse a COMPS or PROD credential.
Never place this value in GitHub, a ZIP, chat, URLs, screenshots or logs.

## 4. Endpoints

All routes require HTTPS, POST and Authorization: Bearer <secret>.

- `https://anyjj-events-intake-dev.anynejiujitsu.workers.dev/v2/ping`:
  readiness only; no R2 write.
- `https://anyjj-events-intake-dev.anynejiujitsu.workers.dev/v2/muse/approved/test`:
  approved JSON batch; writes exclusively to private `test/approved/v2/`.
- `https://anyjj-events-intake-dev.anynejiujitsu.workers.dev/v2/muse/approved`:
  approved JSON batch; writes to private `approved/v2/`. Use only after
  the test is verified. This does NOT publish to the website.

The old /v1/muse route is not accepted. No public GET/list/read/delete
or CORS endpoints. The bucket stays private.

## 5. Muse handoff contract (schema 2.0)

Use Content-Type: application/json (UTF-8). Example using a fictional event:

```json
{
  "schema_version": "2.0",
  "source": "instagram-via-muse",
  "run_date": "2026-12-23",
  "generated_at": "2026-12-23T22:17:00-05:00",
  "counts": {"approved": 1},
  "events": [
    {
      "candidate_id": "https://www.instagram.com/p/Example123/",
      "approval_status": "approved",
      "approved_at": "2026-12-23T22:00:00-05:00",
      "section": "match",
      "category": "Open Mat",
      "event_name": "Example holiday open mat",
      "host_name": "Example Academy",
      "instagram_handle": "@exampleacademy",
      "city": null,
      "state": null,
      "event_date_text": "December 24, 10 AM",
      "open_to_all": "Not stated",
      "notes": null,
      "source_url": "https://www.instagram.com/p/Example123/",
      "scraped_from": "[EVENTS_DAILY]",
      "caption": "Example caption.",
      "post_created_at": null,
      "media_type": "image"
    }
  ]
}
```

Rules:
- Source ONLY the existing user-approved queue. Do not export new AI matches,
  possibles awaiting verdicts, declined records, or records whose approval
  has been revoked before a new delivery. The webhook trusts the authenticated
  Muse sender's explicit approval field; it does not independently verify
  the user's interaction with Muse.
- Every event MUST have approval_status exactly "approved". The entire batch
  is rejected if just one event lacks that value. Original section (match
  or possible) is optional provenance, not a verdict.
- Keep approved_at as the real approval timestamp (ISO time with seconds
  and UTC offset or Z) when recorded. Use null or omit if unavailable;
  never substitute the scrape or delivery time. Existing approved events
  without historical timestamps do not require re-approval.
- All six envelope fields are required; source/schema_version exact.
  run_date is YYYY-MM-DD; generated_at has seconds and UTC offset or Z.
  counts.approved equals exactly the number of items in events.
  Do not send the previous pre-verdict counts/matched/possible envelope.
- candidate_id and source_url are required. Preserve original stable IDs.
  Canonical source_url is https://www.instagram.com/p/<shortcode>/,
  /reel/<shortcode>/ or /tv/<shortcode>/ (no query/fragment).
  For a single event candidate_id equals that URL; for multiple events
  from one post it starts with that URL followed by a pipe and stable
  distinguishing event identity. Do not regenerate IDs when editing fields.
- Missing extracted fields may be null or omitted. Preserve raw event_date_text,
  caption, notes, source URL, host etc. Do not guess missing location/date.
  Include actual caption, post_created_at and media_type if available;
  media_type can be image, video, carousel or reel. Never send descriptive
  placeholder strings from the original sample.
- Do not repeat the same candidate_id within a batch.
- 1 MiB UTF-8 request limit, up to 500 events per batch; per-string
  limits are defined in worker.js. If needed, split into smaller batches
  and count each independently. Skip the scheduled POST entirely if there
  are no approved, undelivered records. Empty batches are accepted for testing.
- Unknown extra fields rejected; future changes require an agreed contract.

## 6. Muse delivery state (independent of approval and Instagram posting)

Maintain approval and delivery separately on your existing approved cards:
- Approved = user verdict, retained for learning, future Instagram scheduling.
- Awaiting delivery = approved and not yet acknowledged by this DEV inbox.
- Delivered to DEV inbox = valid webhook receipt (not website publication).
- Delivery error = delivery not acknowledged; retain the event and retry safely.

Build a batch of approved and awaiting-delivery records after verdicts.
Track the exact immutable batch membership and contents until acknowledged.
Use per-environment delivery state. A DEV receipt must not mark a PROD handoff
complete. A test receipt must not change the real delivery status. Keep the
original approved cards intact; do not archive/delete them merely because
the webhook receives them.

On HTTP 201 or 200, verify the JSON receipt has ok:true, environment:"dev",
mode:"approved" (for real deliveries), stage:"received", expected approved
count and a valid 64-character hexadecimal delivery_id. Save the receipt and
mark ONLY that batch's IDs delivered. The mode is "test" for test delivery.
A matching duplicate receipt is a successful idempotent acknowledgement.
Never treat a successful receipt as proof of a CSV commit or website publish.

Use retry backoff for network uncertainty, 429 and 503. After validation
failure (400/413/415/422) correct the batch before retrying. Investigate 401
or 404/405 instead of endlessly retrying. Retain event IDs and delivery log,
with status, timestamps, mode, count, delivery ID; never log the token or full
Authorization header. A newly approved event should not be delayed behind an
unrelated rejected batch.

Retry the exact same content/run_date for uncertain delivery. Changes to
generated_at or ordering alone do not change the delivery ID. Substantive
changes or a new run date create a new immutable batch. A pending uncertain
batch should not be mutated. If an already delivered event is corrected or
approval is revoked, leave it in Muse's history and flag the change for
manual handling until a downstream correction/retraction workflow exists.
The webhook does not update or delete previously received batches.

## 7. Verification before scheduled real handoff

1. In Muse, authorize a one-time standing permission for the DEV test endpoint
   and enter the secret through its vault, never through a chat message.
2. Authenticated ping should return 200, environment dev.
3. Send one or two actual records from the approved queue, or a clearly
   synthetic approved test record (not an actual new approval).
   Use the test endpoint. Do not label previously unreviewed candidates as
   approved. Test delivery must not change real delivery state.
4. Verify response HTTP 201, ok:true, mode:test, stage:received and correct
   approved count. R2 dashboard should show exactly one matching
   test/approved/v2/<delivery_id>.json record.
5. Repeat the exact same batch. Expect HTTP 200, duplicate:true and same ID,
   with no new R2 object.
6. Intentionally send a synthetic pending or declined event to the test
   endpoint (this is a negative test, not an actual approved card).
   Expect HTTP 422 and no new object.
7. Only after the test is verified, agree to enable the real DEV endpoint
   for routine approved-only delivery. Automatic website publication waits
   for the subsequent independent Python importer.

## 8. Next development phase (not installed by this package)

Python should consume only `approved/v2/` (never the test prefix or old
raw-candidate prefix) through a separate DEV bucket-only read credential.
It must revalidate approval_status before using any R2 record, then:
- Deduplicate across runs using source + candidate_id, and across different
  Instagram posts referring to the same actual event.
- Use ANY directory and existing events.csv for host, normalized location,
  event classification and date/day.
- Hold invalid, ambiguous, historical or missing required fields in an
  exception report; never fabricate values or auto-publish uncertain rows.
  No second general approval queue. Exception review is for data quality.
- Keep durable import decisions and make retries idempotent even after a
  lost receipt or workflow restart.
- Use safe Git synchronization to preserve concurrent manual events.csv
  edits; only commit when usable new rows exist, and avoid COMPS deployments.
- Distinguish delivered, imported, duplicate, and held; no claims of
  published before validation/commit and eventual Pages deployment.
- Plan explicit correction/retraction handling before automatically editing
  already published events. Never remove events because they are missing
  from a new batch.

No GitHub workflow is added yet. Uploading the source package to GitHub may
trigger the normal one-time site deployment. Webhook deliveries themselves
do not initiate a site deployment or GitHub workflow. DEV only, no PROD
activation. Monitor usage and retention after importer verification.

## Local verification

    node --test tests/events_intake_worker.mjs

The tests simulate requests, auth and atomic R2 writes. They do not prove
actual Cloudflare deployment, secret setup or Muse's unattended operation.
The submitted pre-approval sample did not establish actual approval
verdicts; no real candidate has been assigned an approval in this package.
All included test events are synthetic.
