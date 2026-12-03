# Badge Access Event Pipeline

**Author:** Aimee Salazar Luna  
**DS 3022 Data Project 4, Fall 2026**

## How to run

I ran this project on a Mac with Python 3.11. Everything runs locally, so you do not need an AWS account. I used four terminals in VS Code and named them **Work**, **Emulator**, **Lambda**, and **API**.

### 1. Download the project and install the packages

In the Work terminal, run:

```bash
git clone https://github.com/AimeeLuna21/ds3022-events.git
cd ds3022-events
python3 -m venv .venv
source .venv/bin/activate
python -m pip install boto3 chalice 'moto[server]' pytest
```

Open the `ds3022-events` folder in VS Code so that new terminals start in the right folder. Each new terminal needs its own `source .venv/bin/activate` command.

### 2. Start the emulator

Open the Emulator terminal in `ds3022-events` and run:

```bash
source .venv/bin/activate
moto_server -p 9324
```

Moto runs the AWS services locally. Leave this terminal running.

### 3. Create the bucket and tables

Go back to the Work terminal. From `ds3022-events`, run:

```bash
cd project4
python kit/stack.py create
```

Wait for `CREATE_COMPLETE`. This creates the `ds3022-access-events` bucket and the `access` and `file_log` tables. Keep the Work terminal in `project4` for step 6.

### 4. Start the local Lambda service

Open the Lambda terminal in `ds3022-events` and run:

```bash
source .venv/bin/activate
cd project4
python kit/local_lambda.py
```

Wait for `Waiting for files ...` and leave this terminal running. This is where you can see what happens when a file is uploaded.

### 5. Start the API

Open the API terminal in `ds3022-events` and run:

```bash
source .venv/bin/activate
cd project4/access-events
chalice local --stage local --port 8000
```

Leave this terminal running. The API is available at `http://127.0.0.1:8000`.

### 6. Upload a sample file and run the project check

Go back to the Work terminal, which should still be in `project4`. Upload one sample file:

```bash
python kit/doors.py normal --files 1
```

Look for a `REPORT` with `status: ok` in the Lambda terminal. You can also open `http://127.0.0.1:8000/files` in your browser to see the file and how many events were accepted or rejected.

With the Emulator, Lambda, and API terminals still running, run this in the Work terminal:

```bash
python kit/check_project.py
```

The checker uploads its own files and checks how the pipeline and API handle them.

### 7. Run the tests

In the Work terminal, starting in `project4`, run:

```bash
cd access-events
pytest -q
```

The expected result is `14 passed`.

```bash
cd project4
python kit/check_project.py
```

## Architecture

![Architecture diagram showing how badge events are processed, retried, and replayed](docs/architecture.png)

When a reader uploads a JSON file to `ds3022-access-events`, the upload triggers `on_file`. The function checks each event, saves the valid ones in `access`, and records the result for the whole file in `file_log`. If an infrastructure error stops the file from being processed, the local Lambda service retries. After three failed attempts, it sends the message to `access-file-dlq`. Once I fix the problem, I can replay the message with `python kit/redrive.py --go`.

## Data model

| Pattern | Table | Partition key | Sort key | Operation |
|---|---|---|---|---|
| P1 building + day | `access` | `BUILDING#J10#DAY#2026-11-26` | `TIME#2026-11-26T13:39:00Z#EVENT#J10-25-20261126133900-e0cc` | Query, oldest first |
| P2 user, newest first | `access` | `USER#mst3k` | `TIME#2026-11-26T13:39:00Z#EVENT#J10-25-20261126133900-e0cc` | Query, newest first, `Limit=N` |
| P3 one event | `access` | `EVENT#J10-25-20261126133900-e0cc` | `DETAIL` | GetItem |

The example below shows the three items stored for one badge swipe.

```json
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
```

## Design decisions

1. **Keys.** My Session 1 design and the code pack both store three items for each event in the `access` table. P1 uses a `Query` for a building and UTC day, P2 uses a `Query` for a user with the newest events first, and P3 uses `GetItem` with the event ID. The starting `event_key` and `access_time` keys did not group events by building and day or by user, so those lookups would have needed a scan with that design. Three writes per event are worth it because each route can go straight to the items it needs.

3. **Idempotency.** When the same swipe comes in again with the same event ID, building, user, and normalized time, it creates the same three DynamoDB keys. An event repeated inside a file, in the same file uploaded again, or in a reader retry under a new file name overwrites the same three items. In C1 and C2, I09 stayed at 19 events, but `/files` stayed at 11 rows for the same file and went from 11 to 12 when the reader used a new file name.

4. **Data errors vs infrastructure errors.** In C3, the mixed file was marked `partial` because Lambda saved 10 valid events and rejected 6. The broken JSON file was marked `rejected` on the first attempt because another attempt would read the same unreadable file. In C4, the misspelled DynamoDB table name caused the write to raise an error, so the local Lambda runner retried and sent both messages to the dead-letter queue after three failed attempts. After I fixed the table name and replayed the messages, the two files saved 4 and 8 valid events.

5. **Time.** I store all timestamps in UTC so that sorting and grouping by day use the same time zone. An event at `2026-11-16T00:30:00+01:00` becomes `2026-11-15T23:30:00Z`, so it belongs to November 15 in the building query. A late upload still goes under the day the swipe happened because the building key uses `access_time` from the event instead of the upload time.


## Chaos round

| Card | Prediction | What I did | Numbers before → after | Explanation |
|---|---|---|---|---|
| C1 Same file twice | I expected the building count for that day to stay the same, `/files` to keep one row for that file, and Lambda to log a second `REPORT`. | Ran `python kit/doors.py normal --files 1`, then `python kit/doors.py again uploads/I09-38/20261130T141121-feb8.json`. | I09 on 2026-11-30: 19 → 19 events. `/files`: 11 → 11 rows. The file's `processed_at` changed from `14:11:22+00:00` to `14:18:23+00:00`. Lambda logged two `REPORT` lines for the same key. | In `access-events/app.py:38–41`, `model.items_for(e)` builds the same `PK` and `SK` for each repeated swipe, and `bw.put_item()` writes to those keys again. The file log write at `access-events/app.py:49` uses the same file key, so it updates `processed_at` in the existing row. |
| C4 Broken config, DLQ, redrive | I expected each file to fail three times with `ResourceNotFoundException` and then go to the dead-letter queue. I expected both files to process after I fixed the table name and replayed the messages. | Changed local `ACCESS_TABLE` to `acess`, restarted Lambda, and ran `python kit/doors.py normal --files 2`. After both messages went to the queue, I restored `access`, restarted Lambda, and ran `python kit/redrive.py --go`. | DLQ: 0 → 2 → 0 messages. Each file failed on all three attempts. After redrive, Lambda reported `ok` for both files, with 4 valid events for I09-60 and 8 for I09-23. | The wrong table name caused the batch write in `access-events/app.py:38–41` to fail. The local Lambda runner catches the exception at `kit/local_lambda.py:91` and sends the message to the dead-letter queue at line 94 after the third failure. The queue kept both messages so I could replay them after the fix. |
| C2 Reader retries | I expected the building count for that day to stay the same because the retry contains the same events. I expected `/files` to gain a row for the new file name. | Ran `python kit/doors.py retry uploads/I09-38/20261130T141121-feb8.json`. It uploaded `uploads/I09-38/20261130T142400-a254.json`. | I09 on 2026-11-30: 19 → 19 events. `/files`: 11 → 12 rows. Lambda logged `ok` with 11 valid events for the new file. | The retry contains the same swipes, so they overwrite the same event items. The new file key creates a separate row in `file_log`. |
| C3 Bad rows and broken JSON | I expected the mixed file to keep its valid events and be marked `partial`. I expected the broken JSON file to be marked `rejected` on the first attempt. | Ran `python kit/doors.py bad` and `python kit/doors.py broken`. | Mixed file: 16 events uploaded → 10 stored and 6 rejected, status `partial` on attempt 1. Broken JSON: status `rejected` on attempt 1. | Lambda saved the valid events from the mixed file. It could not read the broken file as JSON, so it logged the rejection and returned. Retrying would read the same broken file. |

![Lambda terminal during card C4](docs/chaos-c4.png)

## API

I ran these five requests with the local API running on port `8000`.

### 1. List events for a building and day

```bash
curl -sS 'http://127.0.0.1:8000/buildings/I09/access?date=2026-11-30'
```

The API returned 31 events, oldest first. I kept the original count and included only the first event below.

```json
{
  "building_code": "I09",
  "date": "2026-11-30",
  "count": 31,
  "events": [
    {
      "event_id": "I09-17-20261130130408-35bb",
      "building_code": "I09",
      "building_door_id": "17",
      "user_identity": "hv3ph",
      "access_time": "2026-11-30T13:04:08Z",
      "result": "denied"
    }
  ]
}
```

### 2. List granted entries after hours

```bash
curl -sS 'http://127.0.0.1:8000/buildings/I09/after-hours?date=2026-11-30'
```

There were no granted entries after hours for this building and date.

```json
{"building_code":"I09","date":"2026-11-30","count":0,"events":[]}
```

### 3. Get a user's two most recent events

```bash
curl -sS 'http://127.0.0.1:8000/users/ge6yqv/access?limit=2'
```

The API returned events from two buildings, newest first.

```json
{
  "user_identity": "ge6yqv",
  "count": 2,
  "events": [
    {
      "event_id": "I09-23-20261130142819-4fb9",
      "building_code": "I09",
      "building_door_id": "23",
      "user_identity": "ge6yqv",
      "access_time": "2026-11-30T14:28:19Z",
      "result": "granted"
    },
    {
      "event_id": "A01-28-20261130140142-b80d",
      "building_code": "A01",
      "building_door_id": "28",
      "user_identity": "ge6yqv",
      "access_time": "2026-11-30T14:01:42Z",
      "result": "granted"
    }
  ]
}
```

### 4. Get one event by ID

```bash
curl -sS 'http://127.0.0.1:8000/events/I09-38-20261130131701-3131'
```

```json
{
  "event_id": "I09-38-20261130131701-3131",
  "building_code": "I09",
  "building_door_id": "38",
  "user_identity": "ge6yqv",
  "access_time": "2026-11-30T13:17:01Z",
  "result": "granted"
}
```

### 5. View the file log

```bash
curl -sS 'http://127.0.0.1:8000/files'
```

I shortened the response to the first file. It had 8 valid events and no rejected events.

```json
[
  {
    "file_key": "check/A01-23/f2.json",
    "processed_at": "2026-11-30T15:39:04+00:00",
    "status": "ok",
    "valid": 8,
    "rejected": 0,
    "reasons": []
  }
]
```

## Tests

I ran `pytest -q` from `project4/access-events`. The suite has 14 tests covering validation rules R1–R6, idempotency, and the API routes.

To confirm the tests catch a broken rule, I temporarily commented out the R3 door ID check in `chalicelib/validate.py`. The test `test_rules[change2-R3]` failed because the invalid door ID `"7"` was accepted and `reason` was `None`; the assertion raised `AttributeError: 'NoneType' object has no attribute 'startswith'`. I restored the R3 check and ran `pytest -q` again: **14 passed**.

![check_project.py output](docs/check-project.png)

## Reflection

Before November 19, I didn’t know what made a Lambda function run. In this project, I saw that uploading a JSON file to S3 automatically started the function. I also saw what happens when processing fails. In C4, I misspelled the table name, and both files failed three times. The dead-letter queue kept their messages so I could replay them after fixing the name.

Both projects taught me to expect duplicate data. In Project 3, Kafka could resend Coinbase trades, and my processing flow removed duplicates later. In Project 4, uploading the same file again wrote the swipes to the same DynamoDB keys, so the building count stayed at 19.

I’d use Project 3’s approach for a continuous feed of trades that I want to save and analyze in batches. I’d use Project 4’s approach for badge readers that upload files every few minutes, since each upload can start processing as soon as it arrives.

## Acknowledgements

I used the starter kit and the Session 2 code pack provided by my professor. My classmates gave me feedback as I worked through the project.

I used ChatGPT to understand what the code was doing and troubleshoot setup issues. I checked my understanding by running the pipeline myself and comparing the explanations with my Lambda logs, API responses, and test results.
