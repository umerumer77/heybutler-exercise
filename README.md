# Roomline

A mobile housekeeping board and guest request form for the Butler AI engineering exercise. The bare deployment URL gives a new browser its own board of ten fictional rooms numbered 101–110. Use **Copy board link** to open the same board in a second browser. The **Guest view** link carries the same board ID, so requests from that link appear on the staff board.

For a reviewer walkthrough and the design rationale, see the [live assignment guide](https://heybutler-exercise.vercel.app/docs) or its [Markdown source](docs/assignment.md).

## Run locally

Use Python 3.12 or newer and Node 22.12 or newer. In one terminal, install the backend dependencies and run the API.

```powershell
python -m pip install -r requirements-dev.txt
python -m uvicorn main:app --reload
```

In a second terminal, start Vite.

```powershell
npm ci
npm run dev
```

Open the Vite URL. For local SQLite storage, use `STORAGE_BACKEND=sqlite`. The database file is `.data/roomline.db`.

To test Firestore locally, use `.env.local`. If the file is missing, copy it from `.env.example`. Set `STORAGE_BACKEND=firestore` and `FIRESTORE_PROJECT_ID`, then paste the full downloaded service account JSON between the single quotes in `FIRESTORE_SERVICE_ACCOUNT_JSON`. The JSON can stay on multiple lines. Keep the file private.

Set `GEMINI_API_KEY_1` to enable automatic extraction. Slots 2 through 4 are optional backups for invalid or expired credentials. Gemini limits apply per project. If Gemini reaches its quota, the original message goes to **Needs review**. Missing keys and other Gemini failures also send the message to staff review. Restart FastAPI after editing `.env.local`.

## Try the workflows

1. Open **Guest view**, choose occupied room 101 and ask for two towels and cleaning after 2 pm. The room shows the resulting task and note. A vague message goes to **Needs review**, where staff can add tasks or notes.
2. On the staff board, open room 101 and check out the guest. Choose a cleaner from the dropdown to save the assignment automatically. Use **Mark cleaned** to move the room from Dirty to Ready. Open a Ready room and select **Check in guest** to make it available in Guest view.
3. Today's arrivals appear first within each status group. Use **Arrivals only** to see them together. The date uses the property's configured timezone.

## Replay booking events through the API

A hotel reservation system sends one JSON event per request to `POST /api/booking-events`. With the local app running, replay Butler's four example deliveries from the project folder. The command prints a link to the test board.

```powershell
$boardId = [guid]::NewGuid().ToString()
$headers = @{ 'X-Board-ID' = $boardId }
Get-Content -LiteralPath '.\events.jsonl' | ForEach-Object {
    Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/booking-events' `
        -Headers $headers -ContentType 'application/json' -Body $_
}
"http://127.0.0.1:5173/?board=$boardId"
```

The outcomes are Applied, Duplicate, Applied and Stale. Room 101 is Dirty with one cleaning task. Room 102 is Occupied. Sending the same events to the same board again returns four duplicates. The API also accepts a JSON object with an `events` array at `POST /api/booking-events/batch`.

## Verify

```powershell
python -m pytest -q
npm run build
```

The API tests can also run against a local Firestore emulator. Set `FIRESTORE_EMULATOR_HOST` and `FIRESTORE_PROJECT_ID` before running pytest. Use a fresh emulator database and keep the Gemini API key unset during tests.

## Deploy to Vercel

1. Create a Firebase project and a Firestore Standard database. Apply the rules in `firestore.rules` to the **demo project** so Firestore client SDKs cannot read or write the data directly. Use a dedicated runtime service account with the required Firestore data access in that project.
2. Add `STORAGE_BACKEND=firestore`, `FIRESTORE_PROJECT_ID`, `FIRESTORE_SERVICE_ACCOUNT_JSON`, and `GEMINI_API_KEY_1` to the Vercel project's server environment. Keep credentials out of `VITE_*` variables and version control. For a demo accessible to UK reviewers, use keys from a Gemini API project on the paid tier. See the [Gemini API terms](https://aistudio.google.com/docs/terms#use-restrictions). Set `HOTEL_TIMEZONE` if needed.
3. Import the root directory as a **FastAPI** project. Vercel installs Python dependencies from `requirements.txt` and runs the Vite build configured in `vercel.json`. FastAPI serves the dashboard at `/`, the guest form at `/guest`, the assignment guide at `/docs`, and the API under `/api`.
4. Check the production URL from a signed-out browser on desktop and phone. Test a fresh guest request, the four booking events, and a room checkout. Use the production URL for the submission.

## Decisions and trade-offs

- FastAPI owns the room transitions. A Firestore transaction commits room changes, the associated cleaning task and the booking event record together. Booking events use a stable provider ID and an occurrence-time watermark per room. A check-in takes precedence when timestamps tie.
- The API persists the original guest message before calling Gemini. A request ID deduplicates browser retries. If processing fails or is interrupted, staff can review the original. A stay identifier prevents requests and stale checkout actions from being attached to a later stay.
- The public exercise uses fictional data and one isolated board per browser. Gemini calls have per-board and shared daily limits. A live hotel deployment would use verified stay links, staff authentication, role permissions and integration-specific webhook authentication.
- The next integration would replace the demo room picker with a signed stay link and feed provider booking events into the same transition logic.
- Codex assisted with implementation, test cases and browser verification. Gemini runs inside the application to extract guest requests.
