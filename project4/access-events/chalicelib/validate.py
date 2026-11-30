"""Data-quality rules R1 to R6 for one access event (BRIEF.md, "The rules").

check() returns (normalised_event, None) for a valid event, or (None, reason) for a
rejected one. Start every reason with the rule number ("R4 bad user_identity"): your
tests and your file_log use it.
"""
import re
from datetime import datetime, timedelta, timezone  # noqa: F401  (you will need them)

FIELDS = ["event_id", "building_code", "building_door_id", "user_identity", "access_time", "result"]
BUILDINGS = {"A01", "B02", "C03", "D04", "E05", "F06", "G07", "H08", "I09", "J10"}
USER_ID = re.compile(r"^[a-z]{2,3}[0-9][a-z]{1,3}$")
MAX_FUTURE = timedelta(minutes=5)


def check(event, now=None):
    now = now or datetime.now(timezone.utc)
    if not isinstance(event, dict):
        return None, "R1 not an object"
    for f in FIELDS:                                                        # R1 (given)
        if event.get(f) in (None, ""):
            return None, f"R1 missing {f}"
        
    
    building_code = event["building_code"]
    if not isinstance(building_code, str) or building_code not in BUILDINGS:
        return None, "R2 invalid building_code"


    building_door_id = event["building_door_id"]
    if (
        not isinstance(building_door_id, str)
        or not building_door_id.isascii()
        or not building_door_id.isdigit()
        or not 10 <= int(building_door_id) <= 69
    ):
        return None, "R3 invalid building_door_id"
    
    

    user_identity = event["user_identity"]
    if not isinstance(user_identity, str) or USER_ID.fullmatch(user_identity) is None:
        return None, "R4 invalid user_identity"
    

        raw_access_time = event["access_time"]
    if not isinstance(raw_access_time, str):
        return None, "R5 invalid access_time"

    try:
        parsed_time = datetime.fromisoformat(raw_access_time.replace("Z", "+00:00"))
    except ValueError:
        return None, "R5 invalid access_time"

    if parsed_time.tzinfo is None or parsed_time.utcoffset() is None:
        return None, "R5 access_time must include a time zone"

    if parsed_time > now + MAX_FUTURE:
        return None, "R5 access_time is too far in the future"
    
    # TODO C6: return a normalised copy: the six fields only, as text, access_time converted to UTC
    #          in the form YYYY-MM-DDTHH:MM:SSZ (2026-11-16T00:30:00+01:00 -> 2026-11-15T23:30:00Z)
    
    clean = {field: str(event[field]) for field in FIELDS}
    return clean, None


def split(document, now=None):
    """Given: {"reader", "uploaded_at", "events": [...]} -> (valid, rejected [{index, reason}])."""
    if not isinstance(document, dict) or not isinstance(document.get("events"), list):
        return [], [{"index": None, "reason": "no 'events' list"}]
    valid, rejected = [], []
    for i, e in enumerate(document["events"]):
        clean, reason = check(e, now)
        if reason:
            rejected.append({"index": i, "reason": reason})
        else:
            valid.append(clean)
    return valid, rejected
