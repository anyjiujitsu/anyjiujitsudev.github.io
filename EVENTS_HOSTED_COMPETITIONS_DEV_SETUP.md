# ANY DEV — hosted competitions from Instagram

This update builds on the existing Smoothcomp and optional-organizer-profile
patches. It changes the Python reader used by the existing publisher only. It
supersedes the former non-directory competition restriction described in
EVENTS_HELD_RECOVERY_DEV_SETUP.md.

## Behavior

- For Comp, Comp (Invite), and Tournament, an exact, usable gym-directory
  match may still populate the verified venue and coordinates.
- If no reliable gym match exists, use the explicitly approved event city
  and New England state. Keep WHERE, LAT, and LON blank rather than inventing
  a gym or linking to the organizer's unrelated location. The existing site
  renders blank WHERE as HOSTED LOCATION.
- For a matched gym without valid coordinates, a competition can retain the
  verified gym name and leave coordinates blank.
- The event must be explicitly approved, have a safe title, a valid location
  and a single explicit event date. Existing date-range, past-event,
  weekday, start-time, same-day, archive, recovery and ledger guards remain.
- Non-competition events continue to require the existing verified directory
  match and valid gym coordinates.
- Both competition sources compare the existing normalized competition
  identity (title/known organizer alias, division, city, state, date).
  Exact duplicate rows and conflicting identities do not append again.
  Blank WHERE no longer makes unrelated competitions in one city on one date
  look like one gym venue. The conservative collision check for a real
  matched gym venue is retained. The existing calendar-source overlap policy
  still gives Instagram priority. Differently named competitions with no
  shared recognizable alias still require Muse's cross-source review.
- Smoothcomp discovery, source identity, revisions, organizer profile
  optionality, daily settings, existing status endpoints and approvals are
  unchanged. No source conversion or new endpoint is required.

## Install in DEV only

Let existing publisher runs finish. Merge these files at their exact paths
in anyjiujitsu/anyjiujitsudev.github.io on main and commit them:

- events_intake/inspect_inbox.py
- tests/test_events_intake.py
- tests/test_events_publish.py
- tests/test_events_recovery.py
- tests/test_competition_feed.py
- EVENTS_HOSTED_COMPETITIONS_DEV_SETUP.md

Do not replace events.csv, directory.csv, the import ledger, organizer
catalog, R2 data or archived receipts. No Cloudflare code or configuration
change is required. No change to PROD, IBJJF, COMPS, or daily scheduling.

## Verify one real held recovery at a time

Newbreed Grappling, Newtown CT, Sunday February 21, 2027 is a suitable first
test if still upcoming and not already on the DEV site. In Muse's existing
held row, use Return to REVIEW for correction. Preserve the original
Instagram candidate ID, source post URL, approved title, organizer, date,
city and state. Verify these fields before reapproving. No gym-directory entry
needs to be created. Click the normal ✓+ once to create a fresh single-event
recovery submission via the existing Instagram approved endpoint.

Muse must send the existing top-level recovery_of with the exact latest
held delivery ID for that candidate, and an actual fresh approved_at.
The new approval must follow its prior delivery. Do not guess a parent ID,
switch a previously held Instagram candidate to Smoothcomp, clear the
ledger or automatically replay a held decision. The known Smoothcomp
Newbreed discovery retains its existing seen exclusion.

If the real site row is already present, review the duplicate outcome
instead of forcing another row. Wait for publication status and check the
website. A unique eligible result should append one Comp row with blank WHERE
(displayed as HOSTED LOCATION), Newtown, Connecticut, Sunday, 02/21/2027.
Then test Underground VII, Rockland ME, Saturday January 23, 2027 using the
same recovery workflow and Comp (Invite) category.

The original held receipts stay immutable. New delivery IDs are checked by
the existing status mechanism. If the status is held again, inspect the
reason before any further action.

## Offline verification

Python and Worker regression tests pass, including simulated Newbreed and
Underground legacy directory holds, fresh recovery, archive receipts,
replays, optional organizer metadata, cross-source duplicates, invalid
location/date, ordinary gym rules, and same-day protections. The actual
live held archive contents and deployment are not verified by these tests.
