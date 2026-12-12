from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, UUID4

RoomStatus = Literal["occupied", "dirty", "ready"]
ROOM_STORAGE_IDS = {"106": "201", "107": "202", "108": "203", "109": "204", "110": "205"}
_ROOM_NUMBERS_BY_STORAGE_ID = {storage_id: number for number, storage_id in ROOM_STORAGE_IDS.items()}


def current_room_number(number: str) -> str:
    return _ROOM_NUMBERS_BY_STORAGE_ID.get(number, number)


RoomNumber = Annotated[str, StringConstraints(pattern=r"^\d{3}$"), AfterValidator(current_room_number)]
EventId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Room(BaseModel):
    number: RoomNumber
    floor: int
    category: str
    status: RoomStatus
    stay_id: str | None = None
    arrival_date: date | None = None
    cleaner_id: str | None = None
    cleaning_task_id: str | None = None
    last_booking_at: AwareDatetime | None = None
    last_booking_type: Literal["checkin", "checkout"] | None = None

    def has_active_stay(self, stay_id: str | None) -> bool:
        return self.status == "occupied" and stay_id is not None and self.stay_id == stay_id


class Cleaner(BaseModel):
    id: str
    name: str
    initials: str


class Task(BaseModel):
    id: str
    room: RoomNumber
    kind: Literal["cleaning", "task", "note"]
    title: str
    status: Literal["open", "completed", "cancelled"] = "open"
    source: Literal["checkout", "guest", "staff", "seed"]
    created_at: AwareDatetime
    stay_id: str | None = None
    request_id: UUID | None = None
    assignee_id: str | None = None


class RoomUpdate(BaseModel):
    room: Room
    task: Task | None = None


class GuestRequest(Input):
    request_id: UUID4
    room: RoomNumber
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=600)]


class GuestRoom(BaseModel):
    number: RoomNumber
    category: str


class GuestRequestRecord(BaseModel):
    id: UUID4
    room: RoomNumber
    stay_id: str
    message: str
    status: Literal["processing", "converted", "needs_review", "reviewed"]
    reason: str | None = None
    created_at: AwareDatetime
    task_ids: list[str] = Field(default_factory=list)


class GuestReceipt(BaseModel):
    id: UUID4
    status: Literal["processing", "converted", "needs_review", "reviewed"]
    created_items: int


class RequestItem(Input):
    kind: Literal["task", "note"]
    title: ShortText


class ReviewItem(RequestItem):
    assignee_id: str | None = Field(default=None, max_length=40)


class RequestReview(Input):
    items: list[ReviewItem] = Field(max_length=5)


class Assignment(Input):
    cleaner_id: str | None = Field(max_length=40)


class Checkin(Input):
    request_id: UUID4
    previous_stay_id: str | None = Field(max_length=150)


class Checkout(Input):
    stay_id: str = Field(min_length=1, max_length=150)


class BookingEvent(Input):
    event_id: EventId
    type: Literal["checkout", "checkin"]
    room: RoomNumber
    occurred_at: AwareDatetime

    def canonical(self) -> dict:
        return self.model_copy(
            update={"occurred_at": self.occurred_at.astimezone(UTC)}
        ).model_dump(mode="json")


class BookingBatch(Input):
    events: list[BookingEvent] = Field(min_length=1, max_length=50)


class BookingResult(BaseModel):
    event_id: str
    room: RoomNumber
    status: Literal["applied", "duplicate", "stale", "conflict", "unknown_room", "limit"]
    detail: str


class BoardRoom(BaseModel):
    number: RoomNumber
    floor: int
    category: str
    status: RoomStatus
    stay_id: str | None
    arrival_date: date | None
    arrives_today: bool
    cleaner_id: str | None
    cleaning_task_id: str | None
    tasks: list[Task]


class Board(BaseModel):
    hotel_date: date
    hotel_timezone: str
    cleaners: list[Cleaner]
    rooms: list[BoardRoom]
    reviews: list[GuestRequestRecord]


def utc_now() -> datetime:
    return datetime.now(UTC)
