from __future__ import annotations
import copy
import json
import unittest
from datetime import date
from events_intake import inspect_inbox as p

TODAY=date(2026,12,24)
def gym(name="Example Academy",city="Whitman",region="Massachusetts",ig="examplegym"):
    return dict(zip(p.GYM_FIELDS,[region,city,name,ig,"","","Y","","42.1","-70.9"]))

def event(n="One",**changes):
    url=f"https://www.instagram.com/p/{n}/"
    e={"candidate_id":url,"source_url":url,"approval_status":"approved","category":"Open Mat",
       "event_name":"Holiday Open Mat: 9AM","host_name":"Example Academy","instagram_handle":"@examplegym",
       "city":"Whitman","state":"MA","event_date_text":"Fri 2026-12-25, 9:00 AM","open_to_all":"Yes",
       "caption":"PRIVATE_CAPTION_DO_NOT_EXPORT","notes":"PRIVATE_NOTES_DO_NOT_EXPORT"}
    e.update(changes)
    return e

def record(events, n="a", mode="test"):
    id=n*64
    return p.PREFIXES[mode]+id+".json", {"inbox_schema_version":2,"environment":"dev","mode":mode,"delivery_id":id,
       "payload":{"schema_version":"2.0","source":p.SOURCE,"counts":{"approved":len(events)},"events":events}}

def inspect(events, existing=(), gyms=None):
    return p.inspect_records([record(events)],gyms if gyms is not None else [gym()],existing,TODAY,"test")

class TestInbox(unittest.TestCase):
    def test_preview_normalizes_exact_directory_row(self):
        r=inspect([event(city=None,state=None)])
        self.assertEqual(r["counts"],{"ready":1,"duplicate":0,"held":0})
        self.assertEqual(r["directory_matches"],1)
        row=r["results"][0]["normalized_preview"]
        self.assertEqual(list(row),p.EVENT_FIELDS)
        self.assertEqual((row["WHERE"],row["CITY"],row["STATE"],row["DAY"],row["DATE"],row["CREATED"]),
                         ("Example Academy","Whitman","Massachusetts","Friday","12/25/2026","12/24/2026"))
        self.assertEqual(row["LAT"],"42.1")
        self.assertEqual(row["MEMBER"],"")
        self.assertFalse(r["events_csv_modified"])
        self.assertNotIn("PRIVATE_CAPTION",json.dumps(r))
        self.assertNotIn("PRIVATE_NOTES",json.dumps(r))
        self.assertNotIn("instagram.com",json.dumps(r))

    def test_past_still_shows_normalized_preview_but_is_held(self):
        r=inspect([event(event_date_text="Wed 2026-12-23, 9:00 AM")])
        self.assertEqual(r["counts"]["held"],1)
        self.assertEqual(r["hold_reasons"],{"past_event":1})
        self.assertEqual(r["results"][0]["normalized_preview"]["DATE"],"12/23/2026")

    def test_exact_existing_duplicate_ignores_time_format(self):
        row=inspect([event()])["results"][0]["normalized_preview"]
        row["FOR"]="Holiday Open Mat: 9:00AM"
        row["DATE"]="12/25/2026"
        r=inspect([event()],existing=[row])
        self.assertEqual(r["counts"]["duplicate"],1)

    def test_similar_existing_event_held(self):
        row=inspect([event()])["results"][0]["normalized_preview"]
        row["FOR"]="Christmas Open Mat"
        r=inspect([event()],existing=[row])
        self.assertIn("same_venue_date_category_existing",r["hold_reasons"])

    def test_two_posts_same_event(self):
        r=inspect([event("One"),event("Two",event_name="Holiday Open Mat: 9:00 AM")])
        self.assertEqual(r["counts"],{"ready":1,"duplicate":1,"held":0})

    def test_two_possible_sessions_same_venue_held(self):
        r=inspect([event("One"),event("Two",event_name="Holiday Open Mat: 3PM",event_date_text="Fri 2026-12-25, 3 PM")])
        self.assertEqual(r["counts"]["held"],2)
        self.assertIn("possible_duplicate_same_venue_date_category",r["hold_reasons"])

    def test_repeated_id_across_objects(self):
        e=event()
        r=p.inspect_records([record([e],"a"),record([dict(e,caption="Updated metadata")],"b")],[gym()],[],TODAY,"test")
        self.assertEqual(r["counts"]["ready"],1)
        self.assertEqual(r["received_approved_events"],2)
        self.assertEqual(r["repeated_candidate_occurrences"],1)

    def test_corrected_identity_held_until_correction_policy(self):
        e=event()
        r=p.inspect_records([record([e],"a"),record([dict(e,event_name="New Name")],"b")],[gym()],[],TODAY,"test")
        self.assertIn("conflicting_versions_same_id",r["hold_reasons"])
        self.assertEqual(r["counts"]["ready"],0)

    def test_unknown_categories_and_locations(self):
        r=inspect([event(category="unknown",instagram_handle="unmatched",host_name="Elsewhere")])
        self.assertIn("no_exact_directory_match",r["hold_reasons"])
        self.assertIn("unknown_category",r["hold_reasons"])
        self.assertIsNone(r["results"][0]["normalized_preview"])

    def test_handle_location_conflict(self):
        r=inspect([event(city="Boston")])
        self.assertIn("directory_location_conflict",r["hold_reasons"])

    def test_same_handle_multiple_locations(self):
        g=[gym(),gym(city="Boston")]
        r=inspect([event(city=None)],gyms=g)
        self.assertIn("ambiguous_directory_handle",r["hold_reasons"])
        r=inspect([event()],gyms=g)
        self.assertEqual(r["counts"]["ready"],1)

    def test_exact_name_city_state_fallback(self):
        r=inspect([event(instagram_handle=None)])
        self.assertEqual(r["results"][0]["directory_match"],"name_city_state")
        self.assertEqual(r["counts"]["ready"],1)

    def test_different_host_account(self):
        r=inspect([event(host_name="Other Academy")])
        self.assertIn("host_name_differs_from_directory",r["hold_reasons"])

    def test_no_date_guessing(self):
        for s in ["Tomorrow 9 AM","Dec 25","2026-02-30","Tue 2026-12-25","2026-12-25 to 2026-12-26","Dec 25–26, 2026"]:
            with self.subTest(s=s):
                self.assertEqual(inspect([event(event_date_text=s)])["counts"]["held"],1)
        self.assertEqual(p.parse_event_date("December 25, 2026, 9AM"),(date(2026,12,25),None))
        self.assertEqual(p.parse_event_date("12/25/2026"),(date(2026,12,25),None))

    def test_conflicting_time_and_title(self):
        r=inspect([event(event_date_text="Fri 2026-12-25, 5 PM")])
        self.assertIn("conflicting_start_times",r["hold_reasons"])
        r=inspect([event(event_name="Holiday Open Mat")])
        self.assertEqual(r["results"][0]["normalized_preview"]["FOR"],"Holiday Open Mat: 9:00AM")

    def test_restricted_or_unsafe_values_held(self):
        r=inspect([event(open_to_all="No",event_name="=HYPERLINK(1)")])
        self.assertIn("restricted_access",r["hold_reasons"])
        self.assertIn("missing_or_unsafe_event_name",r["hold_reasons"])

    def test_no_unapproved_rows_even_in_mixed_batch(self):
        r=inspect([event("One"),event("Two",approval_status="pending")])
        self.assertEqual(r["unique_candidate_ids"],0)
        self.assertEqual(r["rejected_batches"][0]["reason"],"unapproved_event")

    def test_wrong_prefix_never_consumed(self):
        r=p.inspect_records([record([event()],mode="test")],[gym()],[],TODAY,"approved")
        self.assertEqual(r["rejected_batches"][0]["reason"],"wrong_prefix")
        self.assertEqual(r["counts"]["ready"],0)

    def test_bad_count_or_environment(self):
        k,b=record([event()])
        b["payload"]["counts"]["approved"]=2
        self.assertRaises(ValueError,p.validate_batch,b,k,"test")
        b["payload"]["counts"]["approved"]=1
        b["environment"]="prod"
        self.assertRaises(ValueError,p.validate_batch,b,k,"test")

    def test_invalid_gym_coordinates(self):
        g=gym(); g["LAT"]="NaN"
        r=inspect([event()],gyms=[g])
        self.assertIn("missing_or_invalid_gym_coordinates",r["hold_reasons"])

if __name__=="__main__":
    unittest.main()
