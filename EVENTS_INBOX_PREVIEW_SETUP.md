# ANY DEV — approved Muse inbox, read-only Python preview

Phase 2, after authenticated Muse delivery and duplicate receipt tests.
This package adds four files to DEV, including one hidden .github workflow.
It does not modify the website, directory.csv, events.csv, the existing
Cloudflare intake, COMPS, any scheduler, or any existing workflow.
Do not upload it to PROD.

## 1. GitHub DEV files

Merge at repository root, preserving folders:

- events_intake/inspect_inbox.py
- tests/test_events_intake.py
- .github/workflows/events-inbox-preview.yml
- EVENTS_INBOX_PREVIEW_SETUP.md

No existing files need deletion or replacement. The upload commit may cause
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
Expect batch_count=1, received_approved_events=1,
unique_candidate_ids=1 if one object is still present. A historical event
can legitimately be held; that is a successful read/validation, not a
failed workflow. This run never commits or updates anything.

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
  gym-name + city + state fallback. No fuzzy match or invented town.
  Conflicting host names / areas and shared ambiguous handles are held
  for data-quality investigation, not sent to another approval queue.
- Categories match the current DEV admin selector. Date must be a single
  explicit full-year date with no contradictory weekday; unsupported
  or relative date forms and known ranges are held. Calculate DAY and DATE.
  Copy matched directory name and city/state, with validated coordinates.
- Keep the approved event title, append the explicitly extracted start
  time to open-mat titles when absent (consistent with existing CSV).
  If title and date-text start times differ, hold. Do not try to infer
  prices, registration links or other unavailable fields; keep blanks.
- Hold past events using the current Eastern calendar date, restricted
  access notices, uncertain hosts, missing essential fields and unsafe
  spreadsheet-leading characters.
- Compare normalized date/type/venue/city/state/title against current
  events.csv, including equivalent 9AM and 9:00AM titles. Multiple posts
  advertising the same normalized event produce one proposed row.
  Different title at the same venue/date/category is conservatively held.
  True multiple sessions may need additional event-specific rules later.
- Group identical candidate IDs across batches. Hold materially conflicting
  revisions until correction/retraction rules are agreed.

This is not a persistent processed ledger. Every manual run evaluates
current R2 objects against the current repository CSVs. It scans at most
250 batches and 10,000 candidate occurrences for a preview. Future
publishing must add durable processing decisions, race-safe Git writes,
and safe exception handling. No data is modified by this package.

## 6. First real test expectations

The screenshot of the existing DEV test event shows a Giannetti Martial
Arts holiday open mat, with event date December 23, 2026. If that is the
actual complete event date, today's December 24 preview should match
the gym and hold the historical event. A discrepancy between a title
and date-text time may add a second hold reason. We will inspect the
actual report rather than assume the unseen full object contents.

Offline tests used synthetic events, plus a separate local check against
a saved DEV baseline (443 directory rows, 791 event rows). The workflow
will load the latest DEV checkout rather than that saved snapshot.
Actual R2 connectivity and normalization of the real test record remain
to be verified after credentials are configured.

Leave Muse recurring delivery off; no test data should be promoted to
production. Confirm credential rotation if prior screenshots exposed
tokens. Unlock future work only after the actual preview is verified.
