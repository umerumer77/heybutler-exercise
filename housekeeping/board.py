from collections import defaultdict
from collections.abc import Callable
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from .models import (
    Board,
    BoardRoom,
    BookingEvent,
    BookingResult,
    Checkin,
    Cleaner,
    GuestRequestRecord,
    GuestRoom,
    ROOM_STORAGE_IDS,
    Room,
    RoomUpdate,
    Task,
    utc_now,
)
from .storage import Store, Transaction

CLEANERS = [
    Cleaner(id="maya", name="Maya Patel", initials="MP"),
    Cleaner(id="luis", name="Luis Santos", initials="LS"),
    Cleaner(id="amina", name="Amina Okafor", initials="AO"),
]
CLEANER_IDS = frozenset(cleaner.id for cleaner in CLEANERS)
REVIEW_AFTER = timedelta(seconds=45)
MAX_BOOKING_EVENTS = 300


class DomainError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def save(transaction: Transaction, path: str, model: BaseModel) -> None:
    transaction.put(path, model.model_dump(mode="json"))


def room_path(board: str, number: str) -> str:
    return f"{board}/rooms/{ROOM_STORAGE_IDS.get(number, number)}"


def require_room(transaction: Transaction, board: str, number: str) -> Room:
    document = transaction.get(room_path(board, number))
    if document is None:
        raise DomainError(404, "Room not found.")
    return Room.model_validate(document)


def require_task(transaction: Transaction, board: str, task_id: str) -> Task:
    document = transaction.get(f"{board}/tasks/{task_id}")
    if document is None:
        raise DomainError(404, "Task not found.")
    return Task.model_validate(document)


def validate_cleaner(cleaner_id: str | None) -> None:
    if cleaner_id is not None and cleaner_id not in CLEANER_IDS:
        raise DomainError(422, "Choose a cleaner from the roster.")


class Housekeeping:
    def __init__(
        self, store: Store, timezone: ZoneInfo, clock: Callable[[], datetime] = utc_now
    ):
        self.store = store
        self.timezone = timezone
        self.clock = clock

    def today(self) -> date:
        return self.clock().astimezone(self.timezone).date()

    def ensure_board(self, board: str) -> None:
        if self.store.exists(board):
            return

        now = self.clock()
        today = now.astimezone(self.timezone).date()

        def seed(transaction: Transaction) -> None:
            if transaction.get(board) is not None:
                return
            starting_rooms = [
                ("101", 1, "Deluxe King", "occupied", None, None),
                ("102", 1, "Standard Queen", "dirty", today, "maya"),
                ("103", 1, "Deluxe Twin", "dirty", today, None),
                ("104", 1, "Standard Queen", "ready", None, None),
                ("105", 1, "Junior Suite", "occupied", None, None),
                ("106", 2, "Deluxe King", "ready", today, None),
                ("107", 2, "Standard Twin", "dirty", None, "luis"),
                ("108", 2, "Corner Suite", "occupied", None, None),
                ("109", 2, "Standard Queen", "ready", today + timedelta(days=1), None),
                ("110", 2, "Deluxe Twin", "occupied", None, None),
            ]
            for number, floor, category, status, arrival, cleaner in starting_rooms:
                room = Room(
                    number=number, floor=floor, category=category, status=status,
                    arrival_date=arrival, cleaner_id=cleaner,
                    stay_id=f"seed-{number}" if status == "occupied" else None,
                )
                if room.status == "dirty":
                    start_cleaning(transaction, board, room, f"seed-{number}", now, source="seed")
                save(transaction, room_path(board, number), room)
            transaction.put(board, {"guest_requests": 0, "booking_events": 0})

        self.store.run(seed)

    def guest_rooms(self, board: str) -> list[GuestRoom]:
        self.ensure_board(board)

        def read(transaction: Transaction) -> list[GuestRoom]:
            rooms = [Room.model_validate(data) for data in transaction.list(f"{board}/rooms")]
            return [
                GuestRoom(number=room.number, category=room.category)
                for room in sorted(rooms, key=lambda room: room.number)
                if room.status == "occupied"
            ]

        return self.store.run(read, write=False)

    def board(self, board: str) -> Board:
        self.ensure_board(board)
        today = self.today()
        now = self.clock()

        def read(transaction: Transaction) -> Board:
            rooms = [Room.model_validate(data) for data in transaction.list(f"{board}/rooms")]
            tasks_by_room: dict[str, list[Task]] = defaultdict(list)
            for data in transaction.list(f"{board}/tasks"):
                task = Task.model_validate(data)
                tasks_by_room[task.room].append(task)

            cards = [
                BoardRoom(
                    **room.model_dump(exclude={"last_booking_at", "last_booking_type"}),
                    arrives_today=room.arrival_date == today,
                    tasks=sorted(
                        (
                            task for task in tasks_by_room[room.number]
                            if task.id == room.cleaning_task_id
                            or (task.kind != "cleaning" and room.has_active_stay(task.stay_id))
                        ),
                        key=lambda task: (task.status != "open", task.created_at, task.id),
                    ),
                )
                for room in sorted(rooms, key=lambda room: (room.arrival_date != today, room.number))
            ]
            reviews = []
            for data in transaction.list(f"{board}/guest_requests"):
                request = review_if_expired(GuestRequestRecord.model_validate(data), now)
                if request.status == "needs_review":
                    reviews.append(request)
            return Board(
                hotel_date=today,
                hotel_timezone=self.timezone.key,
                cleaners=CLEANERS,
                rooms=cards,
                reviews=sorted(reviews, key=lambda request: request.created_at),
            )

        return self.store.run(read, write=False)

    def assign(self, board: str, number: str, cleaner_id: str | None) -> RoomUpdate:
        self.ensure_board(board)
        validate_cleaner(cleaner_id)

        def write(transaction: Transaction) -> RoomUpdate:
            room = require_room(transaction, board, number)
            room.cleaner_id = cleaner_id
            save(transaction, room_path(board, number), room)
            return RoomUpdate(room=room)

        return self.store.run(write)

    def checkin(self, board: str, number: str, checkin: Checkin) -> RoomUpdate:
        self.ensure_board(board)
        now = self.clock()
        stay_id = f"staff-checkin-{checkin.request_id}"

        def write(transaction: Transaction) -> RoomUpdate:
            room = require_room(transaction, board, number)
            if room.stay_id == stay_id:
                return RoomUpdate(room=room)
            if room.status != "ready":
                raise DomainError(409, "Only ready rooms can be checked in. Refresh the board.")
            if room.stay_id != checkin.previous_stay_id:
                raise DomainError(409, "The room’s stay has changed. Refresh the board.")
            self._occupy(transaction, board, room, stay_id, now)
            # Keep an existing booking watermark if the demo has already replayed a later date.
            room.last_booking_at = max(now, room.last_booking_at or now)
            room.last_booking_type = "checkin"
            save(transaction, room_path(board, room.number), room)
            return RoomUpdate(room=room)

        return self.store.run(write)

    def checkout(self, board: str, number: str, stay_id: str) -> RoomUpdate:
        self.ensure_board(board)
        now = self.clock()

        def write(transaction: Transaction) -> RoomUpdate:
            room = require_room(transaction, board, number)
            if room.stay_id != stay_id:
                raise DomainError(409, "The room’s stay has changed. Refresh the board.")
            if room.status != "occupied":
                task = require_task(transaction, board, room.cleaning_task_id) if room.cleaning_task_id else None
                return RoomUpdate(room=room, task=task)
            task = start_cleaning(transaction, board, room, f"staff-{stay_id}", now)
            if room.last_booking_at is None or now > room.last_booking_at:
                room.last_booking_at = now
                room.last_booking_type = "checkout"
            save(transaction, room_path(board, number), room)
            return RoomUpdate(room=room, task=task)

        return self.store.run(write)

    def complete(self, board: str, task_id: str) -> RoomUpdate:
        self.ensure_board(board)

        def write(transaction: Transaction) -> RoomUpdate:
            task = require_task(transaction, board, task_id)
            room = require_room(transaction, board, task.room)
            if task.status == "completed":
                return RoomUpdate(room=room, task=task)
            if task.status != "open" or task.kind == "note":
                raise DomainError(409, "This item is no longer an open task.")
            if task.kind == "cleaning":
                if room.status != "dirty" or room.cleaning_task_id != task.id:
                    raise DomainError(409, "This room has a newer cleaning status. Refresh the board.")
                room.status = "ready"
                save(transaction, room_path(board, room.number), room)
            elif not room.has_active_stay(task.stay_id):
                raise DomainError(409, "This task belongs to a stay that has ended.")
            task.status = "completed"
            save(transaction, f"{board}/tasks/{task.id}", task)
            return RoomUpdate(room=room, task=task)

        return self.store.run(write)

    def booking_event(self, board: str, event: BookingEvent) -> BookingResult:
        self.ensure_board(board)
        fingerprint = event.canonical()
        now = self.clock()
        event_path = f"{board}/booking_events/{event.event_id}"

        def write(transaction: Transaction) -> BookingResult:
            def result(status, detail: str) -> BookingResult:
                return BookingResult(event_id=event.event_id, room=event.room, status=status, detail=detail)

            prior = transaction.get(event_path)
            if prior is not None:
                if BookingEvent.model_validate(prior["event"]).canonical() == fingerprint:
                    return result("duplicate", "Event already recorded.")
                return result("conflict", "This event ID already belongs to a different update.")

            data = transaction.get(room_path(board, event.room))
            if data is None:
                return result("unknown_room", "No room matches this update.")
            room = Room.model_validate(data)
            metadata = transaction.get(board)
            assert metadata is not None
            if metadata["booking_events"] >= MAX_BOOKING_EVENTS:
                return result("limit", "This demo board has reached its booking update limit.")

            # A check-in wins a timestamp tie so an arriving guest never ends up in a dirty room.
            incoming = (event.occurred_at, event.type == "checkin")
            if room.last_booking_at and incoming <= (
                room.last_booking_at, room.last_booking_type == "checkin"
            ):
                outcome = result("stale", "An equal or newer booking update is already on the room.")
            else:
                if event.type == "checkin":
                    self._occupy(transaction, board, room, f"booking-{event.event_id}", event.occurred_at)
                elif room.status != "dirty":
                    start_cleaning(transaction, board, room, f"event-{event.event_id}", now)
                room.last_booking_at = event.occurred_at
                room.last_booking_type = event.type
                save(transaction, room_path(board, room.number), room)
                outcome = result("applied", f"Room {room.number} is {room.status}.")
            transaction.put(event_path, {"event": fingerprint, "outcome": outcome.status})
            transaction.put(board, {**metadata, "booking_events": metadata["booking_events"] + 1})
            return outcome

        return self.store.run(write)

    def _occupy(
        self, transaction: Transaction, board: str, room: Room, stay_id: str, occurred_at: datetime,
    ) -> None:
        cancel_cleaning(transaction, board, room)
        room.status = "occupied"
        room.stay_id = stay_id
        room.cleaner_id = None
        if room.arrival_date and room.arrival_date <= occurred_at.astimezone(self.timezone).date():
            room.arrival_date = None


def start_cleaning(
    transaction: Transaction, board: str, room: Room, task_id: str, now: datetime,
    *, source: str = "checkout",
) -> Task:
    task = Task(
        id=task_id, room=room.number, kind="cleaning", title="Clean room after checkout",
        source=source, created_at=now, stay_id=room.stay_id,
    )
    save(transaction, f"{board}/tasks/{task.id}", task)
    room.status = "dirty"
    room.cleaning_task_id = task.id
    return task


def cancel_cleaning(transaction: Transaction, board: str, room: Room) -> None:
    if room.cleaning_task_id:
        task = require_task(transaction, board, room.cleaning_task_id)
        if task.status == "open":
            task.status = "cancelled"
            save(transaction, f"{board}/tasks/{task.id}", task)
    room.cleaning_task_id = None


def review_if_expired(request: GuestRequestRecord, now: datetime) -> GuestRequestRecord:
    if request.status == "processing" and now - request.created_at >= REVIEW_AFTER:
        return request.model_copy(update={
            "status": "needs_review", "reason": "Automatic processing took too long.",
        })
    return request
