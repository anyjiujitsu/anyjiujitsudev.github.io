# Smoothcomp competition preview · QA

Place the files in the DEV repository root with the folder structure intact, including the hidden .github/workflows folder. No new credentials, package installs or Cloudflare changes are required. GitHub Actions uses the repository’s normal allowance.

On main, choose Actions → EVENTS Smoothcomp preview (DEV only) → Run workflow. Open the run summary or download smoothcomp-qa-preview for preview.md and discovery.json. The preview performs one GET of the public upcoming calendar. If access is blocked or the calendar cannot be read, investigate the failed run before relying on the results. For an offline replay, save the original calendar page source and run the script with --html path/to/calendar.html.

## Review

- Candidates have an organizer link and no detected match in the two checks below. Check against current Muse history before considering any import.
- Possible matches need review for organizer, venue, dates, sport or duplication. The report shows the reason.
- Previously seen includes known QA discoveries absent from the site. The initial qa_seen.csv contains only the Newbreed Connecticut event from the archived Muse hold. Its public Smoothcomp ID is cross-referenced manually. This is not a live Muse history feed. Add confirmed prior matches using source ID, normalized name, ISO start date, venue city and state code. Keep private Muse data out of this file.
- Already listed compares Comp and Comp (Invite) rows in the checkout’s events.csv. The identity includes organizer or title, normalized name, division, date, city and state. Same-organizer date changes within 14 days and venue changes on the same day are flagged for review. Changes to a known source ID in qa_seen.csv also require review.
- Each separate listing keeps its own event ID. Gi, No Gi, Kids and Adults labels are retained where supplied. A single event offering multiple bracket categories stays together. Multi-day events use the start date. A narrow coordinate check corrects Boston to Hanover at Starland. Known venue points also resolve missing states for Tiverton and Farmingdale. Other incomplete locations may need manual review. Calendar city labels and coordinates can be imprecise. Only records available on the public calendar can be evaluated.

## Configuration and testing

Maintain competition_organizers.csv in the root. IG is a username without a URL. Separate optional name aliases with a vertical bar. Use the actual organizer account. Blank IG leaves a new event in Possible matches. The organizer directory is independent of the gym list. The bundled tests use the initial Grappling Industries and Tap Cancer Out mappings.

Run from the repository root with Python 3.12.

    python -m unittest discover -s tests -p test_competition_discovery.py -v
    python competition_discovery/smoothcomp.py

The JSON contains all decisions for auditing. Each fields object holds the five proposed review fields. Source ID, original title, city and decision metadata stay outside it. The report is not an approved webhook payload. No background schedule, approval, delivery, file commit, R2 write, publication or production connection is included. Repeat previews show the same candidates until the comparison data changes. Future Muse integration must reconcile existing records and retain the source ID to avoid repeat submissions.
