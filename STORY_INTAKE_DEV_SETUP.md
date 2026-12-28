# ANY EVENTS — Story intake (DEV only)

Base: Dec 27 DEV IBJJF discovery changed-files release. This patch adds a
Story-specific authenticated envelope to the existing DEV approved inbox.
No production code, schedules, Worker bindings, credentials, existing CSVs,
import ledgers, or manual admin functionality are changed. PROD Story
publication remains disabled. This is an offline-tested patch, not a deployment.

## Deploy (DEV only)

1. Upload the changed paths in this ZIP to
   `anyjiujitsu/anyjiujitsudev.github.io` on main, preserving directory
   structure. Do not upload to the production repository. No CSV or ledger
   file is included. Keep discovery schedules disabled as currently configured.
2. In Cloudflare, open **anyjj-events-intake-dev** (not trigger-dev, not prod)
   → Edit code. Replace its Worker code with
   `cloudflare/events-intake/worker.js` from this ZIP, then save/deploy.
   Verify the existing DEV secret and bindings were preserved; do not change
   automation, archive, or competition flags. There is no new binding/secret.
3. Only after both changes are deployed, configure Muse QA Story deliveries
   to use the separate envelope described below. Do not change the existing
   Instagram feed, competition, Story capture, or PROD configuration.
4. With a genuine, unambiguous, explicitly approved QA Story candidate, send
   the Story envelope once to `POST /v2/muse/approved/test` using the existing
   DEV connection. Expected response: HTTP 201 (new) or 200 (identical retry),
   environment dev, mode test, stage received, and approved count 1. This
   stores private evidence but does not trigger the publisher.
5. Run **EVENTS Muse inbox preview (DEV only)** with source **test** and check
   the sanitized preview for the expected normalized row and no date/host
   conflict. Earlier test batches may also appear in the report; distinguish
   this candidate by its hash. Preview never writes events.csv.
6. When the user explicitly authorizes a live DEV test, submit only that
   approved candidate on the normal DEV approval/recovery path
   (`POST /v2/muse/approved`). The existing automation invokes the DEV
   publisher if enabled. Check its run, DEV site, and Muse publication
   confirmation via the existing authenticated status endpoint. Do not
   manually dispatch a second publisher just because a receipt is pending.

## Muse contract (QA only)

Use existing approved-only schema 2.0 with the following Story distinctions:
- Top-level `source: "instagram-story-via-muse"`. Ordinary posts and reels
  remain `instagram-via-muse`. Separate Story and ordinary-post batches;
  neither accepts the other's source identities. DEV envelope does not add
  a top-level environment field; the DEV authenticated Worker fixes the
  environment in its receipt.
- `candidate_id: "story:<handle>:<YYYY-MM-DD>:<slug>"`, using the frozen ID
  already assigned by Muse. Handle: lowercase ASCII letters/digits/dot/
  underscore, 1–30 characters; date: valid ISO date; slug: 1–256 lowercase
  ASCII letters/digits, with hyphens/underscores permitted after the first
  character. Preserve the original ID across corrections, approvals, retries
  and recovery, including its original date portion.
- `media_type: "story"`, `scraped_from: "[STORY_SCRAPE]"`; caption and
  post_created_at may remain null. The profile URL must be
  `https://www.instagram.com/<handle>/` with no query, fragment, or extra
  path. Profile, frozen ID handle and instagram_handle must match (optional
  @ prefix in instagram_handle). A repost whose header and organizing account
  differ must be manually resolved; do not silently invent attribution.
- `approval_status: "approved"` and a valid ISO timestamp with timezone
  `approved_at` are required; actual user approval is still required.
- Use one occurrence per event, explicit full-year date in event_date_text
  (e.g. YYYY-MM-DD plus verified weekday/time); no inferred date from ID.
  Existing gym/location, time, date, ledger, and duplicate validation remains.
  Same-gym/same-date/same-category distinct sessions are still held for
  conservative duplicate review; separate accepted IDs do not waive it.
- Exact retries preserve the existing candidate and approval identity and
  receive the normal idempotent receipt. Date or title correction after
  rejection requires fresh review and approval. If a prior delivery was
  accepted and archived as held, use the existing single-candidate
  recovery_of protocol and prior delivery ID with a fresh approval timestamp.

## FAA example — do not automatically retry

The supplied candidate
`story:faa_ct:2027-01-01:holiday-open-mat-1000am-saturday`
was rejected before storage with HTTP 422. Its profile URL is now structurally
valid in a Story envelope. But `Sat 1/1/27 10:00AM-12:00PM` is ambiguous:
January 1, 2027 is Friday; Saturday is January 2, and the flyer also says
New Year's Day is closed. Existing publisher logic holds the short-year text
and a full-year weekday/date contradiction. Verify the organizer's actual
date, edit the event, and explicitly reapprove with a fresh timestamp.
Keep the original candidate ID exactly. The Jan 2 example tested offline
is hypothetical, not confirmed by the organizer. Because the old webhook
returned 422 before storage and issued no delivery ID, no recovery_of is
needed for that failed attempt. Do not submit unless the user verifies
the date and authorizes the new approval.

## Offline test results

98 event intake, publisher, retention, receipt and recovery Python tests;
25 competition/discovery Python tests; 45 Node Worker test entries,
including the trigger suite; all passed. The unrelated full test discovery
could not load the COMPS live-tracking test module because requests is
not installed in the local executor. No remote requests or writes performed.

Rollback: restore only the previous DEV Worker and Python reader/test files
from the Dec 27 DEV baseline, and revert Muse QA Story envelope changes.
No automatic data removal or ledger resets.
