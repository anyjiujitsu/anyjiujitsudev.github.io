# ANY DEV — explicitly reapprove previously held Muse events

## 1. GitHub DEV update

Let existing publisher runs finish and avoid approving additional Muse events during this update. Upload the following files to their matching paths in **anyjiujitsu/anyjiujitsudev.github.io**, main; ideally one commit. If uploading separately, upload the new helper first, then the reader, then the publisher, then the tests and workflow.

- `events_intake/held_recovery.py` (new)
- `events_intake/inspect_inbox.py`
- `events_intake/publish_inbox.py`
- `tests/test_events_recovery.py` (new)
- `tests/events_intake_worker.mjs`
- `cloudflare/events-intake/worker.js`
- `.github/workflows/events-inbox-publish.yml`

Do **not** replace `.github/events-import-ledger.json`, `events.csv`, `directory.csv`, or any other project file. Existing ledger schema 1 is supported; the publisher itself adds the optional hashed `held_recoveries` index when necessary. Keep `EVENTS_ARCHIVE_ENABLED=true`. No change to the trigger Worker, R2 bucket, queues, lifecycle rules, secrets, production, or COMPS.

## 2. Deploy only the DEV intake Worker

Cloudflare → Workers & Pages → `anyjj-events-intake-dev` → Edit code → select Active Latest → replace the contents of `worker.js` with the complete file from `cloudflare/events-intake/worker.js` → Deploy. Preserve the existing bindings and secure credential. A GET of the root path returning `not_found` is normal. The existing authenticated ping and status routes are unchanged.

## 3. Muse integration contract (only after deployment)

Normal approvals, normal duplicate retries, and publication-status polling remain unchanged. For explicit recovery send the same authenticated v2.0 approved-only payload to the existing DEV endpoint:

`POST https://anyjj-events-intake-dev.anynejiujitsu.workers.dev/v2/muse/approved`

- Add a **top-level** field `recovery_of`: the exact lowercase 64-hex delivery ID of the earlier held delivery for this candidate.
- Exactly one event, `counts.approved=1`, `approval_status=approved`. Keep the original exact `candidate_id` and `source_url` (do not derive a new ID from changed text). Correct only the relevant event data. For a directory-only fix, the event data may stay the same.
- Set `approved_at` to the actual timestamp of the **new human ✓+ approval**, which must follow the prior delivery receipt and prior approval. Keep that timestamp and the exact payload and parent fixed across transport retries. A new human approval after a subsequent hold must get a new timestamp and link to that held delivery. Do not synthesize timestamps or approvals. Do not automatically retry a held business decision.
- Store the new returned `delivery_id` alongside the same candidate ID and preserve earlier delivery history. Continue existing bounded polling on the new pair using the existing authenticated GET `/v2/muse/approved/status?delivery_id=...&candidate_id=...`. Keep status and reasons separate from webhook delivery; preserve previous receipt history; ignore stale responses.
- Historical records may not have status receipts. If their earlier delivery ID is known and archived as held, the recovery can be explicitly approved. Never infer a parent from a name or guess an ID. If Muse cannot associate the ID, stop and report it.
- No change to the normal UI approval semantics, recurring tasks, Instagram operations, or production.

The publisher verifies a matching archived held record and the ledger, rejects old timestamps and already-attempted held recovery deliveries, and reruns all normal directory/date/duplicate checks. If there are conflicting active versions of the same candidate, wait for them to settle and reapprove one corrected record. Previously published candidates and source occurrences remain protected; a held record is not a mechanism for editing a published row.

## 4. Test one real recovery before doing more

Use **3X Jiu Jitsu — Holiday Open Mat: 10:30AM, Hudson NH, January 1, 2027** if still upcoming at test time.

1. Update the canonical DEV gym directory yourself if not already updated: rename the old 310 Jiujitsu entry and update its Instagram handle to the confirmed new handle. Preserve and verify address/coordinates and other directory data. The original archive is `5cd90db99274f0fe1f1f11e4fc696dc955d3be821b7eae33fb2c5be537bd8d98`. If Muse has a later held delivery for the same candidate, use that ID instead. Do not manually edit the ledger or move archive files.
2. Return that one event to REVIEW; verify the original identity, corrected event fields, and earlier delivery ID. Click ✓+ once. Wait for the publisher and site deployment.
3. Check the APPROVED row goes from delivered/pending to published, and verify exactly one new matching row on the DEV website. The publisher reports `recovery_revalidations: 1` for a valid recovery and `rows_to_append: 1` if it is unique and eligible. If held again, the row shows the reason.
4. Do not deliberately generate duplicate live submissions; offline tests cover replay and duplicate behavior.

Kairos: update the gym directory to its real new address/location and coordinates, then split the actual remaining upcoming sessions into separately approved occurrences. Preserve the original candidate ID for at most one corrected occurrence using recovery, and assign genuinely distinct stable candidate IDs to any other independently approved occurrences. Check the original flyer for dates/times, never invent them. The old range stays in held history. Newbreed: non-directory competition organizers remain held until a separate verified organizer policy is agreed. Normal exact-date/site safeguards are unchanged.

## Verification

Offline: 77 Python tests, 28 intake Worker tests, 8 queue trigger scenarios. A copy of the actual 3X held archive was validated against its filename checksum and simulated with the previous local directory; after a name/handle-only correction in memory it produced one eligible row. No live Cloudflare or GitHub deployment was performed, no secrets or production data were modified, and the copy of the directory is not a verification of the live directory.
