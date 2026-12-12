import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from housekeeping.intake import ExtractedItem, Extraction, GeminiExtractor
from housekeeping.storage import FirestoreStore, SQLiteStore
from main import create_app

NOW = datetime(2027, 1, 10, 6, tzinfo=UTC)


class Extractor:
    def __init__(self, *, failure=False):
        self.failure = failure
        self.calls = 0

    def extract(self, message):
        self.calls += 1
        if self.failure:
            raise httpx.ReadTimeout("provider timeout")
        if "towels" not in message:
            return Extraction(items=[], review_required=True)
        return Extraction(review_required=False, items=[
            ExtractedItem(kind="task", title="Deliver two towels", evidence="two towels"),
            ExtractedItem(kind="note", title="Clean after 2 pm", evidence="after 2 pm"),
        ])


@pytest.fixture
def store(tmp_path):
    if os.getenv("FIRESTORE_EMULATOR_HOST"):
        return FirestoreStore(os.getenv("FIRESTORE_PROJECT_ID", "demo-roomline"), None)
    return SQLiteStore(tmp_path / "roomline.db")


@pytest.fixture
def headers():
    return {"X-Board-ID": str(uuid4())}


@pytest.fixture
def client(store, headers):
    with TestClient(create_app(store, Extractor(), lambda: NOW)) as connection:
        connection.headers.update(headers)
        yield connection


def room(client, number):
    response = client.get("/api/board")
    assert response.status_code == 200
    return next(value for value in response.json()["rooms"] if value["number"] == number)


def test_frontend_pages_do_not_cache_build_asset_references(client, monkeypatch, tmp_path):
    html = '<script type="module" src="/assets/current-build.js"></script>'
    (tmp_path / "index.html").write_text(html, encoding="utf-8")
    monkeypatch.setattr("main.DIST", tmp_path)

    for path in ("/", "/guest", "/docs"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert response.text == html


def booking(event_id, kind, at, room_number="101"):
    return {"event_id": event_id, "type": kind, "room": room_number, "occurred_at": at}


def test_seed_priority_and_guest_list(client):
    board = client.get("/api/board").json()
    assert sorted(item["number"] for item in board["rooms"]) == [str(number) for number in range(101, 111)]
    assert board["hotel_date"] == "2027-01-10"
    assert [item["number"] for item in board["rooms"] if item["status"] == "dirty"] == ["102", "103", "107"]
    assert [item["number"] for item in board["rooms"] if item["status"] == "ready"][0] == "106"
    guest_numbers = {item["number"] for item in client.get("/api/guest/rooms").json()}
    assert "101" in guest_numbers and "102" not in guest_numbers


def test_legacy_rooms_keep_tasks_and_booking_history(client, store, headers):
    clean_id = room(client, "107")["cleaning_task_id"]
    board_path = f"boards/{headers['X-Board-ID']}"

    def write_legacy_records(transaction):
        legacy_room = transaction.get(f"{board_path}/rooms/202")
        legacy_task = transaction.get(f"{board_path}/tasks/{clean_id}")
        transaction.put(f"{board_path}/rooms/202", dict(legacy_room, number="202"))
        transaction.put(f"{board_path}/tasks/{clean_id}", dict(legacy_task, room="202"))
        transaction.put(f"{board_path}/booking_events/old-in", {
            "event": booking("old-in", "checkin", "2027-01-10T14:00:00Z", "202"), "outcome": "applied",
        })

    store.run(write_legacy_records)
    assert room(client, "107")["tasks"][0]["room"] == "107"
    result = client.post("/api/booking-events", json=booking("old-in", "checkin", "2027-01-10T14:00:00Z", "107"))
    assert result.json()["status"] == "duplicate"
    assert client.patch("/api/rooms/107/cleaner", json={"cleaner_id": "amina"}).status_code == 204
    response = client.post(f"/api/tasks/{clean_id}/complete?return_room=true")
    assert response.status_code == 200
    assert response.json()["room"]["number"] == "107"
    assert response.json()["room"]["status"] == "ready"
    assert response.json()["room"]["cleaner_id"] == "amina"
    assert room(client, "107")["status"] == "ready"


def test_room_actions_can_return_the_committed_change(client):
    stay_id = room(client, "108")["stay_id"]
    assignment = client.patch("/api/rooms/108/cleaner?return_room=true", json={"cleaner_id": "luis"})
    assert assignment.status_code == 200
    assert assignment.json()["room"]["cleaner_id"] == "luis"
    checkout = client.post("/api/rooms/108/checkout?return_room=true", json={"stay_id": stay_id})
    assert checkout.status_code == 200
    update = checkout.json()
    assert update["room"]["status"] == "dirty"
    assert update["task"]["id"] == update["room"]["cleaning_task_id"]
    assert update["task"]["room"] == "108"
    retry = client.post("/api/rooms/108/checkout?return_room=true", json={"stay_id": stay_id})
    assert retry.json() == update
    completion = client.post(f"/api/tasks/{update['task']['id']}/complete?return_room=true")
    assert completion.status_code == 200
    assert completion.json()["room"]["status"] == "ready"
    assert completion.json()["task"]["status"] == "completed"


def test_staff_can_check_in_a_guest_when_no_rooms_are_occupied(client):
    board = client.get("/api/board").json()
    for item in board["rooms"]:
        if item["status"] == "occupied":
            assert client.post(
                f"/api/rooms/{item['number']}/checkout", json={"stay_id": item["stay_id"]},
            ).status_code == 204
    assert client.get("/api/guest/rooms").json() == []

    checkin = {"request_id": str(uuid4()), "previous_stay_id": None}
    assert client.post("/api/rooms/102/checkin", json=checkin).status_code == 409
    assert client.post(
        "/api/rooms/106/checkin", json={**checkin, "previous_stay_id": "outdated-stay"},
    ).status_code == 409

    url = "/api/rooms/106/checkin?return_room=true"
    response = client.post(url, json=checkin)
    assert response.status_code == 200
    updated = response.json()["room"]
    assert updated["status"] == "occupied" and updated["stay_id"]
    assert updated["arrival_date"] is None
    assert client.post(url, json=checkin).json()["room"] == updated
    assert [item["number"] for item in client.get("/api/guest/rooms").json()] == ["106"]


def test_cleaner_checkout_and_complete_are_consistent_under_retries(client):
    stay = room(client, "101")["stay_id"]
    assert client.patch("/api/rooms/101/cleaner", json={"cleaner_id": "amina"}).status_code == 204

    def checkout(_):
        return client.post("/api/rooms/101/checkout", json={"stay_id": stay}).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(checkout, range(4))) == [204] * 4
    current = room(client, "101")
    assert current["status"] == "dirty"
    assert current["cleaner_id"] == "amina"
    assert [task["kind"] for task in current["tasks"]] == ["cleaning"]
    for _ in range(2):
        assert client.post(f"/api/tasks/{current['cleaning_task_id']}/complete").status_code == 204
    assert room(client, "101")["status"] == "ready"


@pytest.mark.parametrize("checkout_source", ["staff", "booking"])
def test_checkout_removes_guest_items_from_the_active_room(client, checkout_source):
    guest_request = {
        "request_id": str(uuid4()), "room": "101", "message": "Can I have two towels and cleaning after 2 pm?",
    }
    assert client.post("/api/guest/requests", json=guest_request).json()["status"] == "converted"
    review_request = {"request_id": str(uuid4()), "room": "101", "message": "Could you arrange breakfast?"}
    assert client.post("/api/guest/requests", json=review_request).json()["status"] == "needs_review"

    occupied = room(client, "101")
    guest_task = next(task for task in occupied["tasks"] if task["kind"] == "task")
    assert any(task["kind"] == "note" for task in occupied["tasks"])
    if checkout_source == "staff":
        response = client.post("/api/rooms/101/checkout", json={"stay_id": occupied["stay_id"]})
        assert response.status_code == 204
    else:
        response = client.post("/api/booking-events", json=booking("leave-101", "checkout", NOW.isoformat()))
        assert response.json()["status"] == "applied"

    dirty = room(client, "101")
    assert dirty["status"] == "dirty"
    assert [(task["kind"], task["status"]) for task in dirty["tasks"]] == [("cleaning", "open")]
    assert client.post(f"/api/tasks/{guest_task['id']}/complete").status_code == 409
    assert client.post(f"/api/tasks/{dirty['cleaning_task_id']}/complete").status_code == 204
    ready = room(client, "101")
    assert ready["status"] == "ready"
    assert [(task["kind"], task["status"]) for task in ready["tasks"]] == [("cleaning", "completed")]
    assert [review["id"] for review in client.get("/api/board").json()["reviews"]] == [review_request["request_id"]]


def test_exact_butler_jsonl_fixture(client, store, headers):
    fixture = Path(__file__).resolve().parents[1] / "events.jsonl"
    events = [json.loads(line) for line in fixture.read_text(encoding="utf-8").splitlines()]
    response = client.post("/api/booking-events/batch", json={"events": events})
    assert response.status_code == 200
    assert [outcome["status"] for outcome in response.json()] == ["applied", "duplicate", "applied", "stale"]
    assert room(client, "101")["status"] == "dirty"
    assert room(client, "102")["status"] == "occupied"
    stored_tasks = store.run(
        lambda tx: tx.list(f"boards/{headers['X-Board-ID']}/tasks"), write=False,
    )
    assert len([task for task in stored_tasks if task["room"] == "101" and task["kind"] == "cleaning"]) == 1
    assert next(task for task in stored_tasks if task["id"] == "seed-102")["status"] == "cancelled"
    replay = client.post("/api/booking-events/batch", json={"events": events}).json()
    assert [outcome["status"] for outcome in replay] == ["duplicate"] * 4


def test_booking_time_tie_and_conflicting_event_id(client):
    event = booking("in-1", "checkin", "2027-01-10T14:00:00Z")
    assert client.post("/api/booking-events", json=event).json()["status"] == "applied"
    offset_replay = dict(event, occurred_at="2027-01-10T19:30:00+05:30")
    assert client.post("/api/booking-events", json=offset_replay).json()["status"] == "duplicate"
    assert client.post("/api/booking-events", json=dict(event, room="102")).json()["status"] == "conflict"
    same_time = booking("out-1", "checkout", "2027-01-10T14:00:00Z")
    assert client.post("/api/booking-events", json=same_time).json()["status"] == "stale"
    older_stay = client.post("/api/rooms/101/checkout", json={"stay_id": "seed-101"})
    assert older_stay.status_code == 409
    assert room(client, "101")["status"] == "occupied"


def test_checkin_cancels_a_prior_clean_and_old_completion_cannot_mark_ready(client):
    cleaned_id = room(client, "103")["cleaning_task_id"]
    event = booking("in-3", "checkin", "2027-01-10T14:00:00Z", room_number="103")
    assert client.post("/api/booking-events", json=event).json()["status"] == "applied"
    assert client.post(f"/api/tasks/{cleaned_id}/complete").status_code == 409
    assert room(client, "103")["status"] == "occupied"


def test_validation_does_not_apply_partial_batches(client):
    valid = booking("e1", "checkout", "2027-01-10T14:00:00Z")
    invalid = booking("e2", "checkin", "2027-01-10T14:00:00")
    assert client.post("/api/booking-events/batch", json={"events": [valid, invalid]}).status_code == 422
    assert room(client, "101")["status"] == "occupied"
    assert client.patch("/api/rooms/101/cleaner", json={"cleaner_id": "missing"}).status_code == 422


def test_guest_mixed_intents_receive_one_task_and_one_note_even_on_retry(store, headers):
    extractor = Extractor()
    with TestClient(create_app(store, extractor, lambda: NOW), headers=headers) as client:
        payload = {"request_id": str(uuid4()), "room": "101", "message": "Can I have two towels and cleaning after 2 pm?"}
        first = client.post("/api/guest/requests", json=payload)
        assert first.json()["status"] == "converted"
        assert client.post("/api/guest/requests", json=payload).json() == first.json()
        assert extractor.calls == 1
        items = room(client, "101")["tasks"]
        assert [(item["kind"], item["title"]) for item in items] == [
            ("task", "Deliver two towels"), ("note", "Clean after 2 pm"),
        ]
        assert client.post(f"/api/tasks/{items[0]['id']}/complete").status_code == 204
        assert room(client, "101")["status"] == "occupied"


@pytest.mark.parametrize("provider_failure", [False, True])
def test_unclear_message_or_provider_failure_is_recoverable(store, headers, provider_failure):
    with TestClient(create_app(store, Extractor(failure=provider_failure), lambda: NOW), headers=headers) as client:
        payload = {"request_id": str(uuid4()), "room": "105", "message": "Can you sort out the thing from earlier?"}
        assert client.post("/api/guest/requests", json=payload).json()["status"] == "needs_review"
        assert client.get("/api/board").json()["reviews"][0]["message"] == payload["message"]
        assert room(client, "105")["tasks"] == []
        review_url = f"/api/guest/requests/{payload['request_id']}/review"
        resolution = {"items": [{"kind": "note", "title": "Confirm what help the guest needs"}]}
        for _ in range(2):
            assert client.post(review_url, json=resolution).json()["status"] == "reviewed"
        assert len(room(client, "105")["tasks"]) == 1
        assert client.get("/api/board").json()["reviews"] == []


def test_review_assigns_tasks_without_changing_the_rooms_cleaner(client):
    payload = {"request_id": str(uuid4()), "room": "105", "message": "Can you sort out the thing from earlier?"}
    assert client.post("/api/guest/requests", json=payload).json()["status"] == "needs_review"
    assert client.patch("/api/rooms/105/cleaner", json={"cleaner_id": "luis"}).status_code == 204
    url = f"/api/guest/requests/{payload['request_id']}/review"
    task = {"kind": "task", "title": "Deliver fresh pillowcases", "assignee_id": "maya"}
    note = {"kind": "note", "title": "Guest is out until 2 pm"}

    for invalid in ({**task, "assignee_id": "unknown"}, {**note, "assignee_id": "maya"}):
        assert client.post(url, json={"items": [task, invalid]}).status_code == 422
        assert room(client, "105")["tasks"] == []

    resolution = {"items": [task, note]}
    first = client.post(url, json=resolution)
    assert first.status_code == 200
    assert first.json()["created_items"] == 2
    assert client.post(url, json=resolution).json() == first.json()
    current = room(client, "105")
    assert current["cleaner_id"] == "luis"
    assert [(item["kind"], item["assignee_id"]) for item in current["tasks"]] == [("task", "maya"), ("note", None)]


def test_interrupted_automatic_processing_surfaces_for_staff(store, headers):
    now = NOW

    class InterruptedExtractor:
        def extract(self, _message):
            raise RuntimeError("worker interrupted")

    with TestClient(
        create_app(store, InterruptedExtractor(), lambda: now),
        headers=headers, raise_server_exceptions=False,
    ) as client:
        payload = {"request_id": str(uuid4()), "room": "101", "message": "Can I have an extra blanket?"}
        assert client.post("/api/guest/requests", json=payload).status_code == 500
        now += timedelta(seconds=46)
        assert client.get("/api/board").json()["reviews"][0]["message"] == payload["message"]
        url = f"/api/guest/requests/{payload['request_id']}/review"
        assert client.post(url, json={"items": []}).json()["status"] == "reviewed"


def test_board_id_isolation_and_closed_room_rejection(client):
    payload = {"request_id": str(uuid4()), "room": "102", "message": "Could I have an extra pillow?"}
    assert client.post("/api/guest/requests", json=payload).status_code == 409
    current = room(client, "101")
    assert client.post("/api/rooms/101/checkout", json={"stay_id": current["stay_id"]}).status_code == 204
    other_board = client.get("/api/board", headers={"X-Board-ID": str(uuid4())}).json()
    assert next(item for item in other_board["rooms"] if item["number"] == "101")["status"] == "occupied"


def test_gemini_transport_schema_and_source_validation():
    def respond(request):
        assert request.headers["x-goog-api-key"] == "example-test-key"
        assert request.url.path.endswith("gemini-3.5-flash-lite:generateContent")
        config = json.loads(request.content)["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        body = {"review_required": False, "items": [
            {"kind": "task", "title": "Bring an extra pillow", "evidence": "extra pillow"},
        ]}
        return httpx.Response(200, json={"candidates": [{
            "finishReason": "STOP", "content": {"parts": [{"text": json.dumps(body)}]},
        }]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        extractor = GeminiExtractor(("example-test-key",), "gemini-3.5-flash-lite", client)
        assert extractor.extract("Could I have an extra pillow?").items[0].kind == "task"
        with pytest.raises(ValueError, match="source text"):
            extractor.extract("Could I have an extra blanket?")


def test_gemini_uses_next_key_after_explicit_credential_rejection():
    calls = []

    def respond(request):
        key = request.headers["x-goog-api-key"]
        calls.append(key)
        if key in ("invalid-key", "expired-key"):
            return httpx.Response(400, json={"error": {"details": [{
                "@type": "type.googleapis.com/google.rpc.ErrorInfo",
                "reason": "API_KEY_INVALID" if key == "invalid-key" else "API_KEY_EXPIRED",
            }]}})
        return httpx.Response(200, json={"candidates": [{
            "finishReason": "STOP",
            "content": {"parts": [{"text": '{"review_required":true,"items":[]}'}]},
        }]})

    keys = ("invalid-key", "expired-key", "valid-key", "reserve-key")
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        extractor = GeminiExtractor(keys, "gemini-3.5-flash-lite", client)
        for _ in range(2):
            assert extractor.extract("Can you help?").review_required
    assert calls == ["invalid-key", "expired-key", "valid-key", "valid-key"]


def test_gemini_quota_is_sent_to_staff_review_with_original_message(store, headers):
    calls = []

    def respond(request):
        calls.append(request.headers["x-goog-api-key"])
        return httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED"}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        extractor = GeminiExtractor(("primary-key", "backup-key"), "gemini-3.5-flash-lite", transport)
        with TestClient(create_app(store, extractor, lambda: NOW), headers=headers) as client:
            message = "Could I have an extra blanket?"
            payload = {"request_id": str(uuid4()), "room": "101", "message": message}
            assert client.post("/api/guest/requests", json=payload).json()["status"] == "needs_review"
            review = client.get("/api/board").json()["reviews"][0]
            assert review["message"] == message
            assert "usage limit" in review["reason"]
    assert calls == ["primary-key"]
