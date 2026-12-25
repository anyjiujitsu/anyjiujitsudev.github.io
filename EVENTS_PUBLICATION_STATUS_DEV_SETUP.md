# DEV Muse publication feedback

## Purpose
The existing webhook acknowledges delivery, not successful publication. This
patch adds a separate authenticated status route, per-delivery R2 receipts,
and a marker for exhausted automatic publication attempts. No new bucket,
queue, Worker, secret, paid feature or scheduled scan is introduced. Existing
validation, CSV appending, import ledger, retention and queue behavior remain
in place. PROD and COMPS are not changed.

## Install
Pause new Muse approvals while installing. Use DEV only:
`anyjiujitsu/anyjiujitsudev.github.io`, branch `main`.

1. Upload the files in this ZIP to their **matching paths** in the DEV repo,
   including the existing GitHub workflow under the hidden `.github` folder.
   Do not replace the repository, event CSV, directory CSV or import ledger.
   Preserve the existing R2 archive secrets and `EVENTS_ARCHIVE_ENABLED=true`.
2. In Cloudflare Workers & Pages, open `anyjj-events-trigger-dev`.
   Replace the entire Worker editor code with
   `cloudflare/events-trigger/worker.js` from this package and deploy.
   Leave the existing bindings, secrets, queue settings and variable unchanged.
3. Open **the different Worker** `anyjj-events-intake-dev`. Replace its
   entire editor code with `cloudflare/events-intake/worker.js` and deploy.
   Keep the existing R2 binding, queue binding, Muse webhook secret and
   automation variable. Do not publish the Worker preview as a site.
4. Verify the existing authenticated POST /v2/ping still returns 200.
   Verify an authenticated status GET with a syntactically valid but nonexistent
   delivery ID returns 404/status_not_found. The same GET without the secret
   returns 401. The test delivery path remains isolated from publication.
5. Give Muse the contract below, then test new real DEV approvals (do not
   resend old held items or use a fabricated public event).
   One eligible future event should become published; a real event that
   triggers an existing validation guard should become held with a reason.
   If a legitimate duplicate arrives, it should become already_published
   only when the corresponding row is found in the website data.
   Confirm the GitHub Actions publication report, status receipt in R2,
   and public site result. Confirm Muse alerts once for the held event.
   Then test multiple approvals. Do not move to PROD yet.

## Muse contract
Endpoint:
```
GET https://anyjj-events-intake-dev.anynejiujitsu.workers.dev/v2/muse/approved/status?delivery_id=...&candidate_id=...
Authorization: Bearer <existing DEV webhook credential from vault>
```
Use URL encoding for both query values (especially the candidate ID).
Both IDs are required exactly once: the 64-character lowercase hex delivery
ID returned by the real approved POST, and the unchanged original candidate ID.
No additional parameters. Use the credential from the vault in the background
delivery task, never in the page/client, URL, or user-facing logs.

Example HTTP 200 JSON:
```json
{
  "ok": true,
  "environment": "dev",
  "candidate_id": "https://www.instagram.com/p/Example/",
  "delivery_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "publication_status": "held",
  "reason": "The event location differs from the gym directory.",
  "reason_codes": ["directory_location_conflict"]
}
```

- pending: received, awaiting publisher or a live website row, or
  verification is temporarily unavailable.
- published: approved row committed and the exact event identification fields
  confirmed in the CSV served by the DEV website.
- already_published: existing/previously processed row confirmed in that CSV.
- held: validation/correction required; reason and codes supplied.
- failed: a completed automatic retry chain exhausted its attempts while
  the approved delivery was still pending in R2. A later successful recovery
  receipt supersedes this marker. It does not delete or reject the event.

HTTP 400 = invalid parameters; 401 = authentication error; 404/status_not_found
= no record for this exact pair (including historical deliveries archived
before this patch); 405 = wrong method; 503 = temporarily unavailable or
configuration error. None of these alone proves a publication failure. Any
non-200, network error, invalid response, mismatched identifiers, wrong
environment, or unknown status leaves publication UNCONFIRMED. Do not
resubmit the event solely because a status request fails.

Use the agreed bounded checks at elapsed 30s, 1m, 2m, 5m and 10m after
successful approved delivery, stopping once a definitive status arrives.
Update the APPROVED row separately from delivery and IG publication.
Notify once on held/failed or once when still unconfirmed after 10 minutes.
Keep unconfirmed pending. Recheck opportunistically on next approval or
manual refresh; allow held/failed state refresh after explicit recovery.
Do not start a scheduled task. Silent published/already_published.
Keep both IDs and ignore delayed results from a superseded delivery.
Do not automatically recheck all pre-patch approved rows (no exact receipts
were written for those already-archived deliveries).

## Storage and failure semantics
`status/v2/<delivery-id>.json` holds only hashed candidate IDs and compact
outcomes, with the six public event identity fields for successful rows.
No caption, note, token, or raw candidate record. An existing immutable
receipt is preserved across archival retries. The publisher writes and
verifies it after the guarded Git commit (or verified no-op) and before
deleting the original. If receipt writing fails the inbox object stays
recoverable. Mixed batches get distinct outcomes per candidate.
The trigger may record `failed/v2/<delivery-id>.json` for completed chains
that exhaust dispatch attempts; committed receipts take precedence.
Network uncertainty, ongoing workflows, or delayed deployments remain
pending/unconfirmed rather than falsely reporting failure.

The status endpoint performs a read-only exact row check against the fixed
DEV public events.csv, with no bearer token passed to that site. Successful
verification confirms the published data, not a browser screenshot, user's
filters, or rendering. The public check is capped at 2 MiB and becomes
unconfirmed if the CSV exceeds this limit or cannot be read. The current
DEV baseline CSV is approximately 96 kB. No extra GitHub API polling by Muse.

Keep the existing 30-day lifecycle rule exclusively on `processed/v2/`.
Held files are retained. Compact status and failed receipts are not subject
to that rule; do not expire them while unresolved status checks may need
them. Review separate status retention later if wanted.

No changes to held-record resolution policy, directory synchronization,
competition/organizer normalization, batching, or PROD. Those are separate
follow-up tasks. Historical archived delivery outcomes are not backfilled
by this patch.

## Verification
65 offline Python tests, 26 intake/status Worker tests and 8 queue trigger
scenarios passed. Mocked R2 and published CSV tests validate the receipt
ordering, mixed outcomes, exact identity, auth, duplicate behavior, site
verification, and recovery precedence. Local tests do not demonstrate
deployed Cloudflare/GitHub behavior; complete the DEV integration test above.
