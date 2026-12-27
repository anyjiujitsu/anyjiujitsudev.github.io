# ANY DEV — approved Muse inbox, read-only Python preview

Phase 2 refinement, after successful delivery of the complete approved queue.
The original setup added four files. This refinement replaces only three:
the reader, its unit tests and this guide. Keep the installed GitHub Actions
workflow unchanged. It does not modify the website, directory.csv, events.csv,
the existing Cloudflare intake, COMPS, any scheduler, or any workflow.
Do not upload it to PROD.

## 1. GitHub DEV files

Merge at repository root, preserving folders:

- events_intake/inspect_inbox.py
- tests/test_events_intake.py
- .github/workflows/events-inbox-preview.yml
- EVENTS_INBOX_PREVIEW_SETUP.md

For the refinement, replace inspect_inbox.py, test_events_intake.py and
this guide only. The previous workflow already exists; no new credentials
or Cloudflare changes are needed. No files need deletion. The upload commit may cause
the normal one-time GitHub Pages deployment; the preview workflow itself
cannot write to Git or initiate that deployment.

## 2. Dedicated read-only R2 credential

In Cloudflare, navigate to R2 Object Storage > Overview > Manage API Tokens.

Create an Account API token with:

| Setting | Value |
| --- | --- |
| Token name | anyjj-events-inbox-reader-dev |
| Permission | Object Read only |
| Bucket access | Apply to specific buckets only |
| Selected bucket | anyjj-events-inbox-dev |
| TTL | Choose a practical expiration and plan rotation |
| IP filtering | Leave blank for GitHub-hosted runners |

Do NOT select Object Read & Write, the COMPS buckets, or any production
bucket. This reader does not need write/delete or admin access. The token
is independent of Muse's webhook bearer secret.

Copy the generated S3 Access Key ID and Secret Access Key securely. Never
send a screenshot of generated credentials or put them in ordinary notes,
chat, a repository, or a Wrangler variables file.

## 3. Add credentials to GitHub DEV

Use only anyjiujitsu/anyjiujitsudev.github.io.

Settings > Secrets and variables > Actions > Secrets > New repository secret:
- EVENTS_R2_ACCESS_KEY_ID = S3 Access Key ID
- EVENTS_R2_SECRET_ACCESS_KEY = S3 Secret Access Key

Settings > Secrets and variables > Actions > Variables > New repository variable:
- EVENTS_R2_ACCOUNT_ID = Cloudflare account ID (32 hex characters; not the token)

No bucket variable is required: the loader is locked to
anyjj-events-inbox-dev. No GitHub PAT is needed; the workflow uses GitHub's
checkout token with contents:read and does not persist that credential.

## 4. Run the preview

DEV GitHub Actions > EVENTS Muse inbox preview (DEV only) > Run workflow:
- Branch: main
- Source: test
- Run workflow.

This workflow is manual-only. The test source reads **only**
test/approved/v2/; approved source reads only approved/v2/ when explicitly
selected. It will not consume test deliveries into any actual publication.

In the completed run expand "Read DEV inbox and preview normalized rows".
For the three stored test deliveries, expect 3 batches, 16 received approved
occurrences, 11 unique IDs, 5 repeated occurrences, 11 directory matches,
1 resolved schedule correction and no rejected batches. On December 24,
using the saved DEV CSV baseline, expect 8 ready, 2 duplicates and
1 historical event held. Results depend on the live CSV and the date of
the preview. A historical event can legitimately be held; that is a
successful read/validation, not a failed workflow. This run never commits
or updates anything.

For details, download the run artifact events-inbox-preview-<run_id> and
open any-events-preview.json. It reports normalized CSV-column previews,
match methods, count totals, duplicate/hold decisions and SHA-256
candidate identifiers. The report does not include original captions,
notes, source URLs, webhook tokens, or S3 credentials. It contains only
normalized approved event information and diagnostics; do not publish
or commit the preview artifact. It expires after seven days.

## 5. Current normalization policy (conservative preview, not publication)

- Validate container environment, mode, delivery ID/path, schema, source,
  count and approval flag. Reject malformed batches, including mixed
  approval states. Report rejected batches without raw content.
- Use exact Instagram handle + compatible location first, and exact
  gym-name + city + state fallback. An otherwise identical host name
  with optional BJJ sport descriptors may match only when exact handle,
  explicit city and state all agree; no fuzzy name matching. Missing or
  explicitly unknown location can be filled from a unique handle and
  matching host. Conflicting hosts / areas and shared ambiguous handles
  remain held for data-quality investigation, not another approval queue.
- Categories match the current DEV admin selector. Date must be a single
  explicit full-year date with no contradictory weekday; unsupported
  or relative date forms and known ranges are held. Calculate DAY and DATE.
  Copy matched directory name and city/state, with validated coordinates.
- Preserve the final approved event title verbatim. Never append a time
  or rewrite manual edits. Parse explicit time ranges using the start,
  not the end (e.g. 5:00–7:00 PM starts at 5 PM). Ambiguous ranges and
  conflicts with stated title times are held. Do not infer prices,
  registration links or other unavailable fields; keep blanks.
- Hold past events using the current Eastern calendar date, uncertain hosts,
  missing essential fields and unsafe spreadsheet-leading characters.
- Muse manual approval is authoritative for editorial access decisions.
  The event-specific `open_to_all` field is informational only: it is retained
  in the incoming record, but does not gate publication or create material
  version conflicts. Historical holds still require explicit reapproval
  through held-event recovery. Gym directory OTA is unchanged.
- Compare normalized date/type/venue/city/state/title against current
  events.csv, including equivalent 9AM and 9:00AM titles. Multiple posts
  advertising the same normalized event produce one proposed row.
  Different title at the same venue/date/category is conservatively held.
  True multiple sessions may need additional event-specific rules later.
- Group identical candidate IDs across batches. Resolve a narrow schedule
  correction only if a later server-dated receipt has the same approval
  timestamp and material fields except date text, and its valid individual
  date/start uniquely matches the title time in the older multi-session
  schedule. If the earlier schedule has two matching start times, or a
  genuine name/location/date change or invalid newer schedule, hold the
  conflicting versions. No unrestricted latest-wins or automatic edits
  to already published events. The result is independent of R2 listing
  order. Distinct stable IDs and dates from a flyer remain separate.
- Muse must keep candidate IDs stable once assigned, including when names
  are manually edited. The current split-event samples include name/date
  text in IDs; confirm these are persisted identities rather than rebuilt
  on every export before enabling publication.

This is not a persistent processed ledger. Every manual run evaluates
current R2 objects against the current repository CSVs. It scans at most
250 batches and 10,000 candidate occurrences for a preview. Future
publishing must add durable processing decisions, race-safe Git writes,
and safe exception handling. No data is modified by this package.

## 6. Refinement validation

31 synthetic unit tests pass, including name variants, time ranges, stable
title preservation, distinct same-flyer dates, ambiguity safeguards and
order-independent schedule correction. Replayed the three actual DEV test
deliveries locally against the saved DEV baseline (443 directory rows,
791 event rows), and verified all six permutations of delivery order.
All 11 candidates matched directory entries. At the December 24 date
boundary the results were 8 ready, 2 duplicates, 1 historical hold;
the old multi-session schedule is resolved once.

This is still strictly read-only. Ready means eligible for preview on
the specified Eastern calendar date, not a published event or a guarantee
that today's session has not already ended. The current check is date-only.
No test data is promoted to the real approved inbox. No CSV writes or
scheduled jobs are part of this package. Keep Muse recurring delivery off.

Run the existing DEV preview workflow against the test source to verify
the live R2/CSV combination. Do not use PROD. Before publishing, confirm
persisted split IDs, credential rotations if applicable, publication
idempotency, and a real DEV delivery separate from test records.
