"""Your key design: how one event becomes DynamoDB item(s), and the keys each route queries.

The three access patterns (BRIEF.md) must each be answered by a Query or a GetItem,
never a Scan:
  P1  every access to building B on UTC day D, oldest first
  P2  the latest N accesses of user U, newest first
  P3  one event by its event_id


  One table: access. Its partition key is PK (String) and its sort key is SK (String).
  Each event is stored as three items, one for each access pattern.
  P1 example (building J10, UTC date 2026-11-26):
     PK = BUILDING#J10#DAY#2026-11-26
     SK = TIME#2026-11-26T13:39:00Z#EVENT#<event_id>
     Query by PK in ascending sort-key order.
  P2 example (user mst3k):
     PK = USER#mst3k
     SK = TIME#<UTC access_time>#EVENT#<event_id>
     Query by PK in descending sort-key order, with Limit=N.
  P3:
     PK = EVENT#<event_id>
     SK = DETAIL
     GetItem using both key attributes.
  The event ID at the end of the time sort key distinguishes events at the same time.
  Re-uploading an event produces the same keys, so it overwrites the same items.

"""
FIELDS = ["event_id", "building_code", "building_door_id", "user_identity", "access_time", "result"]


def items_for(event):
    """Return the three DynamoDB items for one normalized event."""
    event_id = event["event_id"]
    access_time = event["access_time"]
    event_fields = {field: event[field] for field in FIELDS}
    time_sort_key = f"TIME#{access_time}#EVENT#{event_id}"

    return [
        {
            **event_fields,
            "PK": f"BUILDING#{event['building_code']}#DAY#{access_time[:10]}",
            "SK": time_sort_key,
        },
        {
            **event_fields,
            "PK": f"USER#{event['user_identity']}",
            "SK": time_sort_key,
        },
        {
            **event_fields,
            "PK": f"EVENT#{event_id}",
            "SK": "DETAIL",
        },
    ]

def public(item):
    
    """The event as the API returns it: the six FIELDS only, without your key attributes."""
    
    return {f: item[f] for f in FIELDS if f in item}
