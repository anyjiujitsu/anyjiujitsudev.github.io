# EVENTS IBJJF discovery — DEV / Muse QA

This is separate from the IBJJF COMPS live bracket tracker. It adds a second
calendar source only. The existing Smoothcomp feed URL, storage, scheduler,
approval route and credentials remain in place. No live CSV or ledger is in this
package. PROD is not changed.

## Install and activate (DEV only)

1. Upload the ZIP's contents to the root of
   https://github.com/anyjiujitsu/anyjiujitsudev.github.io on main, preserving
   folders, including the hidden .github directory. Commit the changes.
2. Cloudflare > Workers & Pages > anyjj-events-intake-dev > Edit code. Replace
   the entire worker.js with cloudflare/events-intake/worker.js from this
   package and Deploy. Do not edit any bindings, credentials, trigger Worker,
   PROD Worker, or existing environment variables.
3. GitHub Actions > EVENTS IBJJF discovery feed (DEV only) > Run workflow >
   main > Run workflow. Wait for a green run and check the summary. No events
   are published by this workflow. It writes only discovery/v1/ibjjf.json and
   reads it back in the existing private anyjj-events-inbox-dev R2 bucket.
4. In GitHub Settings > Secrets and variables > Actions > Variables, add
   repository variable EVENTS_IBJJF_DISCOVERY_DAILY = true. The existing
   EVENTS_DISCOVERY_DAILY = true remains unchanged. The separate IBJJF job
   runs at 04:25 UTC (11:25 PM EST / 12:25 AM EDT), while Smoothcomp stays
   at 04:17 UTC. GitHub schedules can be delayed; alert on a missed refresh.
5. In Muse configure and test the separate IBJJF source with the existing
   secure QA credential as described below, then enable it as part of the
   existing 1 AM ET discovery task. Do not create another Muse task.

## Discovery contract

GET https://anyjj-events-intake-dev.anynejiujitsu.workers.dev/v2/muse/competitions/ibjjf/feed

Use the same authenticated Bearer token already securely configured for
Smoothcomp. No query string. Expected HTTP 200:
environment dev, schema_version 1.0, source ibjjf, generated_at, as_of,
calendar_count, regional_count, counts, items, coverage, unresolved_locations.
An empty items array with regional_count 0 and verified positive coverage
is a successful scan. Missing, malformed or stale data is an error, not an
empty result. Worker rejects snapshots older than 36 hours; at the nightly
run a feed older than 6 hours should also warn as a missed nightly refresh.
Unresolved locations should be reported, even if there are zero regional items.

Source: official public IBJJF calendar JSON
https://ibjjf.com/api/v1/events/calendar.json and upcoming JSON
https://ibjjf.com/api/v1/events/upcomings.json. Calendar numeric IDs join
upcoming entries by the numeric ID in their official logo URL; title, city,
date interval and page slug must agree. State and country come from the
upcoming list, not competition names. Confirmed calendar-only venues are
matched by exact city/venue (including known verified Boston, Las Vegas and
Long Beach venues). Unpublished records at a known regional venue are POSSIBLE.
Unknown North American venues are reported; if the city is a plausible New
England city they also enter POSSIBLE with missing state, requiring human
correction. No invented venue or state. A new or unverified place may need human
review, not automatically be classified as New England.

All separate advertised registrations with separate calendar IDs retain
separate candidate IDs. Multi-day competitions use each official start date.
Standard International Opens are normalized to ANY's existing IBJJF [city /
season] Open (GI), (NO GI), (KIDS), (KIDS NO GI) naming; the full original
title remains in source_title. Other names are preserved. Same event title,
division, date, city/state compares to events.csv, including established
short IBJJF names; fuzzy/uncertain differences remain for review. One
calendar ID is ibjjf:<numeric ID>. revision changes with source metadata,
not the comparison decision. If an event page is not yet live, listing_url
is the actual calendar page. This internal source link is not a registration
link or additional published CSV field. IBJJF's official profile is
https://www.instagram.com/ibjjf/ (linked on the IBJJF website).

## Approval contract

Same routes and field contract as Smoothcomp; distinguish source by source
and candidate_id, not by Instagram. For an IBJJF candidate or possible:

POST /v2/muse/competitions/validate (no writes) OR
POST /v2/muse/competitions/approved (only explicit human check-plus).

{
  "environment":"dev",
  "schema_version":"1.0",
  "source":"ibjjf",
  "candidate_id":"<actual ibjjf:numeric ID>",
  "listing_url":"<exact listing_url from feed>",
  "revision":"<exact revision from feed>",
  "category":"Comp",
  "approval_status":"preview",
  "fields":{
    "event_name":"<event name>",
    "instagram_link":"https://www.instagram.com/ibjjf/",
    "event_date":"<YYYY-MM-DD>",
    "city":"<city>",
    "state":"<two-letter New England state>"
  }
}

Validation returns 200, stored:false, queued:false; omit approved_at and
recovery_of. Approval changes approval_status to approved and supplies
approved_at as the actual human approval timestamp (with timezone).
Use recovery_of only for explicit recovery of an earlier held delivery.
Preserve exact immutable payload across transport retries. Do not synthesize
a candidate ID or approval timestamp. Optional instagram_link may be null.
The existing status endpoint accepts the returned delivery ID and candidate ID.
Poll at 30s, 1m, 2m, 5m, 10m, as for Smoothcomp. Do not mark completed
until published or already published, or a deliberate human resolution.
Delivery success alone is not publication success.

Do not send IBJJF records through the Instagram endpoint. Preserve source,
listing_url, revision, candidate ID and previous delivery IDs. Source-only
changes must never overwrite a human approval or create a second card.
Do not interpret disappearance as cancellation. Cross-check all QA records,
including seen/declined/completed and different source IDs, before creating a
new card. Distinguish divisions. Keep competition records excluded from
Instagram recognition training. Do not re-submit already published entries.

## Tests and current source observation

Local offline: 123 Python tests and 42 Node test entries (including queue
trigger scenarios) passed. A direct public source replay on Dec 27, 2026 ET
against current DEV events.csv gave 879 total calendar records, 85 upcoming,
77 published-detail entries, 51 verified upcoming US locations, 0 upcoming
New England events, 0 unresolved North American locations. This is a
successful empty regional result, not a scrape failure. The actual source
could change before tonight. No real IBJJF approval was published or sent
during development; the full publication and status path was demonstrated
with clearly synthetic, offline fixtures, not fake records inserted into QA.

The workflow uses existing private archive access credentials; no new paid
services are needed. Do not upload any of the local source data, fixtures
outside tests, or events.csv. The first real IBJJF publication remains to
be confirmed once a genuine New England event appears.
