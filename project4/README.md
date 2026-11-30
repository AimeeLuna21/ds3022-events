# TODO: your project title

**Author:** TODO
**DS 3022 Data Project 4, Fall 2026**

> There is no interview for this project: this README is where you explain and defend your pipeline. Fill in the title, your name and every italic placeholder, then delete this note. Keep the headings: `kit/check_project.py` looks for them.

## How to run

_(replace: the exact commands, in order, from a fresh clone of your repository. A classmate will follow them on Thu 03 Dec without asking you. Include the virtual environment, the four terminals (emulator, `kit/stack.py create`, `kit/local_lambda.py`, `chalice local`), uploading files with `kit/doors.py`, the check and the tests:)_

```bash
cd project4
python kit/check_project.py
```

## Architecture

_(replace: a diagram (an image in docs/ or a text diagram) of reader files → bucket → trigger → `on_file` → your table(s) → routes, plus the error path (retries, dead-letter queue, redrive). Use your own names.)_

## Data model

| Pattern | Table | Partition key | Sort key | Operation |
|---|---|---|---|---|
| P1 building + day | `access` | `BUILDING#J10#DAY#2026-11-26` | `TIME#2026-11-26T13:39:00Z#EVENT#J10-25-20261126133900-e0cc` | Query, oldest first |
| P2 user, newest first | `access` | `USER#mst3k` | `TIME#2026-11-26T13:39:00Z#EVENT#J10-25-20261126133900-e0cc` | Query, newest first, `Limit=N` |
| P3 one event | `access` | `EVENT#J10-25-20261126133900-e0cc` | `DETAIL` | GetItem |
[
  {
    "PK": "BUILDING#J10#DAY#2026-11-26",
    "SK": "TIME#2026-11-26T13:39:00Z#EVENT#J10-25-20261126133900-e0cc",
    "event_id": "J10-25-20261126133900-e0cc",
    "building_code": "J10",
    "building_door_id": "25",
    "user_identity": "mst3k",
    "access_time": "2026-11-26T13:39:00Z",
    "result": "granted"
  },
  {
    "PK": "USER#mst3k",
    "SK": "TIME#2026-11-26T13:39:00Z#EVENT#J10-25-20261126133900-e0cc",
    "event_id": "J10-25-20261126133900-e0cc",
    "building_code": "J10",
    "building_door_id": "25",
    "user_identity": "mst3k",
    "access_time": "2026-11-26T13:39:00Z",
    "result": "granted"
  },
  {
    "PK": "EVENT#J10-25-20261126133900-e0cc",
    "SK": "DETAIL",
    "event_id": "J10-25-20261126133900-e0cc",
    "building_code": "J10",
    "building_door_id": "25",
    "user_identity": "mst3k",
    "access_time": "2026-11-26T13:39:00Z",
    "result": "granted"
  }
]

## Design decisions

Answer each in 2-4 sentences, in your own words, with your own numbers.

1. **Keys.** _(replace: why these keys answer P1, P2 and P3 without a Scan. What does a write cost (how many items per event), and why is that worth it? Why was the starting key (event_key + access_time) not enough?)_
2. **Hot partitions.** _(replace: which partition gets the most writes at 08:30 on a Monday? What would you change if the university had 100 times more readers?)_
3. **Idempotency.** _(replace: what makes two events "the same"? What happens, item by item, on a re-uploaded file, a reader retry and an event repeated inside one file?)_
4. **Data errors vs infrastructure errors.** _(replace: which problems you record and return, which you let raise, and why. Give one example of each from your chaos round.)_
5. **Time.** _(replace: why you store UTC, what happens to an event at 00:30+01:00, and how late events (card C6) end up on the right day.)_
6. **Cost and limits.** _(replace: at 1 million events a day in files of 50 events, about how many Lambda invocations a month, and what they cost (use the AWS pricing page; cite it). How many DynamoDB writes does your design make, and what do they cost on demand? When would you stop using Lambda for this?)_

## Chaos round

| Card | Prediction | What I did | Numbers before → after | Explanation |
|---|---|---|---|---|
| C1 Same file twice | I expected the building/day count to stay the same after the re-upload, `/files` to keep one row for the file, and Lambda to log a second `REPORT`. | Ran `python kit/doors.py normal --files 1`, then `python kit/doors.py again uploads/I09-38/20261130T141121-feb8.json`. | I09 on 2026-11-30: 19 → 19 events; `/files`: 11 → 11 rows; `processed_at`: 14:11:22+00:00 → 14:18:23+00:00; Lambda showed two `REPORT` lines. | The event’s keys are based on its data, so processing it again overwrites the same event items. The file log uses the file key, so the repeat upload updates that row’s `processed_at` instead of adding another row. |
| C4 Broken config, DLQ, redrive | I expected the misspelled table name to cause three `ResourceNotFoundException` attempts for each file, then send both messages to the DLQ. After correcting the name and redriving, I expected both files to process successfully. | Changed local `ACCESS_TABLE` to `acess`, uploaded two files with `python kit/doors.py normal --files 2`, restored `access`, restarted Lambda, then ran `python kit/redrive.py --go`. | DLQ: 0 → 2 → 0; each file had 3 failed attempts; after redrive Lambda reported `ok`: 4 valid events for I09-60 and 8 for I09-23. | The wrong table name caused a DynamoDB infrastructure error, so the exception propagated and Lambda retried each file before sending it to the DLQ. After the table name was fixed, redrive replayed both events successfully; the DLQ preserved them for recovery. |
| C2 Reader retries | I expected the building/day count to stay the same because the retry contains the same events, while `/files` gains a row for the new file name. | Ran `python kit/doors.py retry uploads/I09-38/20261130T141121-feb8.json`; it uploaded `uploads/I09-38/20261130T142400-a254.json`. | I09 on 2026-11-30: 19 → 19 events; `/files`: 11 → 12 rows; new file status `ok`, 11 valid; Lambda logged a `REPORT` for the new key. | The retry has a new file name but the same events, so their deterministic keys overwrite the existing event items. Because `file_log` is keyed by file name, the retry creates a separate log row. |


![Lambda terminal during card C4](docs/chaos-c4.png)

## API

_(replace: one example call and a shortened response for each of the five routes, taken from your own running API.)_

## Tests

I ran `pytest -q` from `project4/access-events`. The suite has 14 tests covering validation rules R1–R6, idempotency, and the API routes.

To confirm the tests catch a broken rule, I temporarily commented out the R3 door ID check in `chalicelib/validate.py`. The test `test_rules[change2-R3]` failed because the invalid door ID `"7"` was accepted and `reason` was `None`; the assertion raised `AttributeError: 'NoneType' object has no attribute 'startswith'`. I restored the R3 check and ran `pytest -q` again: **14 passed**.

![check_project.py output](docs/check-project.png)

## Reflection

_(replace: about 150 words, first person. What did you learn about event-driven and serverless systems that you did not know before Thu 19 Nov? Compare this pipeline with Project 2 or Project 3: when would you choose each style?)_

## Acknowledgements

_(replace: everyone who helped you and how (classmates, instructor, online sources), code you reused (for example from s3_lambda/ in this repository), and any AI assistance: what for, and how you checked the result. Write "None" if there is nothing to declare.)_
