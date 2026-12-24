"""ANY DEV Muse approved inbox: read-only normalization and deduplication preview."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = "anyjiujitsu/anyjiujitsudev.github.io"
BUCKET = "anyjj-events-inbox-dev"
SOURCE = "instagram-via-muse"
PREFIXES = {"test": "test/approved/v2/", "approved": "approved/v2/"}
ROOT = Path(__file__).resolve().parents[1]
EVENT_FIELDS = ["EVENT", "FOR", "WHERE", "CITY", "STATE", "DAY", "DATE", "MEMBER",
                "NONMEMBER", "PRESALE", "CASH", "VENMO", "SIGN UP", "LAT", "LON", "CREATED"]
GYM_FIELDS = ["STATE", "CITY", "NAME", "IG", "SAT", "SUN", "OTA", "CREATED", "LAT", "LON"]
CATEGORIES = ["Seminar", "Open Mat", "Women's Only", "Workshop", "Charity Event", "Comp",
              "Comp (Invite)", "Tournament", "Grand Opening", "Kids Event", "Open House", "Self Defense"]
STATES = {"MA": "Massachusetts", "CT": "Connecticut", "RI": "Rhode Island",
          "NH": "New Hampshire", "ME": "Maine", "VT": "Vermont"}
URL = re.compile(r"https://www\.instagram\.com/(?:p|reel|tv)/[A-Za-z0-9_-]+/")
HASH = re.compile(r"[a-f0-9]{64}")
ISO_DATE = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
US_DATE = re.compile(r"(?<![\d/])\d{1,2}/\d{1,2}/\d{4}(?![\d/])")
MONTHS = re.compile(r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,\s*|\s+)(\d{4})\b",re.I)
WEEKDAYS = re.compile(r"\b(Mon(?:day)?|Tue(?:sday)?|Wed(?:nesday)?|Thu(?:rsday)?|Fri(?:day)?|Sat(?:urday)?|Sun(?:day)?)\b",re.I)
TIME = re.compile(r"(?<!\d)(1[0-2]|[1-9])(?::([0-5]\d))?\s*([ap])\.?m\.?(?![a-z])",re.I)
TEXT_FIELDS = ["category", "event_name", "host_name", "instagram_handle", "city", "state",
               "event_date_text", "open_to_all", "source_url"]
MAX_OBJECT_BYTES = 8 * 1024 * 1024
MAX_BATCHES = 250
MAX_EVENTS = 10000


def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def text(value):
    return value.strip() if isinstance(value, str) else ""


def key(value):
    value = unicodedata.normalize("NFKC", text(value)).casefold()
    value = value.replace("’", "'")
    return " ".join(re.findall(r"[^\W_]+", value, flags=re.UNICODE))


def time_values(value):
    return [(int(a), int(b or "0"), c.upper() + "M") for a,b,c in TIME.findall(text(value))]


def title_key(value):
    value = TIME.sub(lambda m:f"{int(m[1])}:{m[2] or '00'}{m[3].upper()}M", text(value))
    return key(value)


def handle(value):
    return text(value).removeprefix("@").casefold()


def state(value):
    value = text(value)
    return STATES.get(value.upper()) or next((s for s in STATES.values() if key(s)==key(value)), "")


def safe_field(value):
    return bool(value) and len(value) <= 512 and not value.startswith(("=", "+", "-", "@")) and not any(ord(c) < 32 for c in value)


def mdy(d):
    return f"{d.month:02d}/{d.day:02d}/{d.year:04d}"


def parse_existing_date(value):
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            pass
    return None


def parse_event_date(value):
    """Only explicit, single, full-year dates; no inference from scan date."""
    s = text(value)
    dates = []
    try:
        dates += [date.fromisoformat(m.group()) for m in ISO_DATE.finditer(s)]
        dates += [datetime.strptime(m.group(), "%m/%d/%Y").date() for m in US_DATE.finditer(s)]
        for m in MONTHS.finditer(s):
            month = datetime.strptime(m[1][:3].title(), "%b").month
            dates.append(date(int(m[3]), month, int(m[2])))
    except ValueError:
        return None, "invalid_date"
    if not dates:
        return None, "missing_explicit_date"
    # Date ranges require individual candidates; do not choose one of two dates.
    if len(set(dates)) != 1 or re.search(r"\b\d{1,2}\s*[-–—]\s*\d{1,2}\s*,?\s*\d{4}\b", s) or re.search(r"\b\d{4}-\d\d-\d\d\s*(?:to|through|until|[-–—])\s*\d{1,2}\b",s,re.I):
        return None, "multiple_or_range_dates"
    d = dates[0]
    days = {m[1][:3].lower() for m in WEEKDAYS.finditer(s)}
    if days and days != {d.strftime("%a").lower()}:
        return None, "weekday_date_conflict"
    return d, None


def read_csv(path, required):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != required:
            raise ValueError(f"Unexpected CSV header: {path.name}")
        rows = list(reader)
    if any(None in r or any(v is None for v in r.values()) for r in rows):
        raise ValueError(f"Malformed CSV row: {path.name}")
    return rows


def select_gym(event, gyms):
    """Exact IG first. Exact named gym + location as fallback. Never fuzzy fill."""
    ig, host = handle(event.get("instagram_handle")), key(event.get("host_name"))
    city, raw_state = key(event.get("city")), text(event.get("state"))
    region = state(raw_state)
    if raw_state and not region:
        return None, None, "state_outside_region_or_unknown"
    by_ig = [g for g in gyms if ig and handle(g["IG"]) == ig]
    def fits(g):
        return (not city or key(g["CITY"]) == city) and (not region or state(g["STATE"]) == region)
    if by_ig:
        matches = [g for g in by_ig if fits(g)]
        if not matches:
            return None, None, "directory_location_conflict"
        if len(matches) != 1:
            return None, None, "ambiguous_directory_handle"
        # A recognized publishing account may advertise another host's event.
        if host and host != key(matches[0]["NAME"]):
            return None, None, "host_name_differs_from_directory"
        return matches[0], "instagram_handle", None
    if not (host and city and region):
        return None, None, "no_exact_directory_match"
    matches = [g for g in gyms if key(g["NAME"]) == host and fits(g)]
    if len(matches) == 1:
        return matches[0], "name_city_state", None
    return None, None, "ambiguous_directory_name" if matches else "no_exact_directory_match"


def row_key(row):
    return (key(row["EVENT"]), title_key(row["FOR"]), key(row["WHERE"]), key(row["CITY"]),
            key(state(row["STATE"]) or row["STATE"]), parse_existing_date(row["DATE"]))


def venue_key(row):
    k = row_key(row)
    return (k[0], *k[2:])


def normalize(event, gyms, today):
    reasons = []
    category = next((c for c in CATEGORIES if key(c) == key(event.get("category"))), "")
    if not category:
        reasons.append("unknown_category")
    name = text(event.get("event_name"))
    if not safe_field(name):
        reasons.append("missing_or_unsafe_event_name")
    d, issue = parse_event_date(event.get("event_date_text"))
    if issue:
        reasons.append(issue)
    elif d < today:
        reasons.append("past_event")
    gym, match_method, issue = select_gym(event, gyms)
    if issue:
        reasons.append(issue)
    approved_access = key(event.get("open_to_all"))
    if approved_access in {"no", "members only", "not open to all", "private", "invitation only"}:
        reasons.append("restricted_access")
    name_times = time_values(name)
    date_times = time_values(event.get("event_date_text"))
    if name_times and date_times and name_times[0] != date_times[0]:
        reasons.append("conflicting_start_times")
    if category == "Open Mat" and not name_times and date_times:
        h,m,ap = date_times[0]
        name += f": {h}:{m:02d}{ap}"
    if not safe_field(name) and "missing_or_unsafe_event_name" not in reasons:
        reasons.append("missing_or_unsafe_event_name")
    row = None
    if category and d and gym and safe_field(name):
        venue, city, region = text(gym["NAME"]), text(gym["CITY"]), state(gym["STATE"])
        if not all(safe_field(x) for x in [venue, city, region]):
            reasons.append("invalid_directory_location")
        else:
            row = dict.fromkeys(EVENT_FIELDS, "")
            row.update({"EVENT":category, "FOR":name, "WHERE":venue, "CITY":city, "STATE":region,
                        "DAY":d.strftime("%A"), "DATE":mdy(d), "CREATED":mdy(today)})
            # Copy only finite valid gym coordinates; missing coords remain blank but held.
            try:
                lat, lon = float(gym["LAT"]), float(gym["LON"])
                if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError()
                row.update(LAT=gym["LAT"], LON=gym["LON"])
            except (ValueError, TypeError):
                reasons.append("missing_or_invalid_gym_coordinates")
    return row, match_method, reasons


def validate_batch(record, object_key, mode):
    prefix = PREFIXES[mode]
    if not object_key.startswith(prefix) or not object_key.endswith(".json"):
        raise ValueError("wrong_prefix")
    identifier = object_key[len(prefix):-5]
    if not HASH.fullmatch(identifier):
        raise ValueError("invalid_object_id")
    if not isinstance(record, dict) or record.get("inbox_schema_version") != 2 or record.get("environment") != "dev" or record.get("mode") != mode or record.get("delivery_id") != identifier:
        raise ValueError("invalid_record_metadata")
    payload = record.get("payload")
    if not isinstance(payload,dict) or payload.get("schema_version")!="2.0" or payload.get("source")!=SOURCE:
        raise ValueError("invalid_payload")
    events = payload.get("events")
    counts = payload.get("counts")
    if not isinstance(events,list) or len(events)>500 or not isinstance(counts,dict) or type(counts.get("approved")) is not int or counts["approved"] != len(events):
        raise ValueError("invalid_approved_count")
    seen=set()
    for e in events:
        if not isinstance(e,dict) or e.get("approval_status")!="approved":
            raise ValueError("unapproved_event")
        cid, url = e.get("candidate_id"),e.get("source_url")
        if not isinstance(cid,str) or len(cid)>2048 or not isinstance(url,str) or not URL.fullmatch(url) or not (cid==url or cid.startswith(url+"|") and cid[len(url)+1:].strip()):
            raise ValueError("invalid_event_identity")
        if cid in seen:
            raise ValueError("duplicate_id_in_batch")
        seen.add(cid)
        if any(e.get(f) is not None and not isinstance(e[f],str) for f in TEXT_FIELDS):
            raise ValueError("invalid_event_field")
    return events


def inspect_records(records, gyms, existing, today, mode):
    by_id=defaultdict(list)
    rejected=[]
    total_received=0
    batch_count=0
    for object_key, record in records:
        batch_count += 1
        try:
            approved = validate_batch(record,object_key,mode)
        except ValueError as e:
            rejected.append({"object_sha256":digest(object_key),"reason":str(e)})
            continue
        total_received += len(approved)
        if total_received>MAX_EVENTS:
            raise ValueError("Too many events for one preview; reduce scope.")
        for e in approved:
            by_id[e["candidate_id"]].append(e)
    exact_existing=set()
    venue_existing=set()
    for r in existing:
        if parse_existing_date(r["DATE"]) is None:
            raise ValueError("Unparseable date in events.csv; review before importing.")
        exact_existing.add(row_key(r)); venue_existing.add(venue_key(r))
    results=[]
    eligible=defaultdict(list)
    for cid, occurrences in sorted(by_id.items()):
        # Metadata-only changes do not turn repeated IDs into new events.
        material = {tuple(key(e.get(f)) if f not in {"source_url","event_date_text"} else text(e.get(f)) for f in TEXT_FIELDS) for e in occurrences}
        e=occurrences[0]
        row,match,reasons=normalize(e,gyms,today)
        if len(material)>1:
            reasons.append("conflicting_versions_same_id")
        item={"candidate_sha256":digest(cid),"occurrences":len(occurrences),
              "directory_match":match,"status":"held","reasons":reasons,"normalized_preview":row}
        results.append(item)
        if row and not reasons:
            if row_key(row) in exact_existing:
                item["status"]="duplicate"
                item["reasons"].append("already_in_events_csv")
            elif venue_key(row) in venue_existing:
                item["reasons"].append("same_venue_date_category_existing")
            else:
                eligible[venue_key(row)].append(item)
    for items in eligible.values():
        # Distinct names at same venue/date/type can be true separate sessions,
        # but do not automatically treat them as such at this stage.
        keys={row_key(item["normalized_preview"]) for item in items}
        if len(keys)>1:
            for item in items:
                item["reasons"].append("possible_duplicate_same_venue_date_category")
            continue
        items[0]["status"]="ready"
        for item in items[1:]:
            item["status"]="duplicate"
            item["reasons"].append("same_event_other_candidate")
    statuses=Counter(r["status"] for r in results)
    return {
        "mode":"read_only_preview","environment":"dev","source_prefix":PREFIXES[mode],
        "as_of":today.isoformat(),"batch_count":batch_count,"rejected_batches":rejected,
        "received_approved_events":total_received,"unique_candidate_ids":len(by_id),
        "repeated_candidate_occurrences":total_received-len(by_id),
        "directory_matches":sum(bool(r["directory_match"]) for r in results),
        "counts":{k:statuses[k] for k in ("ready","duplicate","held")},
        "hold_reasons":dict(Counter(reason for r in results if r["status"]=="held" for reason in r["reasons"])),
        "events_csv_modified":False, "results":results
    }


def r2_records(mode):
    if os.environ.get("GITHUB_REPOSITORY") != REPO:
        raise ValueError("R2 preview is restricted to the ANY DEV repository.")
    account=os.environ.get("EVENTS_R2_ACCOUNT_ID","")
    access=os.environ.get("EVENTS_R2_ACCESS_KEY_ID","")
    secret=os.environ.get("EVENTS_R2_SECRET_ACCESS_KEY","")
    if not re.fullmatch(r"[a-f0-9]{32}",account) or not access or not secret:
        raise ValueError("Missing or invalid DEV inbox credentials.")
    import boto3
    from botocore.config import Config
    client=boto3.client("s3",endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
                        aws_access_key_id=access,aws_secret_access_key=secret,region_name="auto",
                        config=Config(signature_version="s3v4",connect_timeout=10,read_timeout=30,
                                      retries={"max_attempts":3,"mode":"standard"}))
    # This client performs LIST and GET only, no write or delete. The token itself is read-only.
    prefix=PREFIXES[mode]
    count=0
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=BUCKET,Prefix=prefix):
        for obj in page.get("Contents",[]):
            k=obj["Key"]
            if not k.startswith(prefix) or not k.endswith(".json"):
                continue
            count+=1
            if count>MAX_BATCHES:
                raise ValueError("Too many batches for one preview; reduce scope.")
            if obj["Size"]>MAX_OBJECT_BYTES:
                yield k,None
                continue
            body=client.get_object(Bucket=BUCKET,Key=k)["Body"]
            try:
                raw=body.read(MAX_OBJECT_BYTES+1)
            finally:
                body.close()
            try:
                record=json.loads(raw) if len(raw)<=MAX_OBJECT_BYTES else None
            except (ValueError,UnicodeError):
                record=None
            yield k,record


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",choices=PREFIXES,default="test")
    parser.add_argument("--output",default="/tmp/any-events-preview.json",type=Path)
    args=parser.parse_args()
    # Only write a JSON report outside the repository. Never modify its contents.
    output=args.output.resolve()
    if output.is_relative_to(ROOT) or output.suffix!=".json":
        parser.error("output must be a JSON file outside the repository")
    try:
        gyms=read_csv(ROOT/"directory.csv",GYM_FIELDS)
        events=read_csv(ROOT/"events.csv",EVENT_FIELDS)
        today=datetime.now(ZoneInfo("America/New_York")).date()
        report=inspect_records(r2_records(args.source),gyms,events,today,args.source)
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        summary={k:v for k,v in report.items() if k not in ("results","rejected_batches")}
        summary["rejected_batch_count"]=len(report["rejected_batches"])
        print(json.dumps(summary,indent=2))
        if not report["batch_count"] or report["rejected_batches"]:
            print("Preview requires a valid batch; no publication performed.",file=sys.stderr)
            return 1
        return 0
    except Exception as e:
        # SDK errors can contain request URLs; no raw payload, auth header or exception detail.
        print(f"Read-only preview failed: {type(e).__name__}. Check credentials, bucket and CSV schema.",file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
