import logging
import os
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, Path as PathParameter, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import UUID4

from housekeeping.board import DomainError, Housekeeping
from housekeeping.intake import Extractor, GeminiExtractor, GuestIntake
from housekeeping.models import (
    Assignment, Board, BookingBatch, BookingEvent, BookingResult, Checkin, Checkout, GuestReceipt,
    GuestRequest, GuestRoom, RequestReview, RoomNumber, RoomUpdate, utc_now,
)
from housekeeping.storage import FirestoreStore, SQLiteStore, Store

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
logger = logging.getLogger(__name__)


def build_store() -> Store:
    deployed = os.getenv("VERCEL") == "1"
    backend = os.getenv("STORAGE_BACKEND", "firestore" if deployed else "sqlite")
    if backend == "firestore":
        return FirestoreStore(os.getenv("FIRESTORE_PROJECT_ID"), os.getenv("FIRESTORE_SERVICE_ACCOUNT_JSON"))
    if backend == "sqlite" and not deployed:
        return SQLiteStore(Path(os.getenv("SQLITE_PATH", str(ROOT / ".data" / "roomline.db"))))
    raise RuntimeError("Choose Firestore for deployment or SQLite for local development.")


def board_path(x_board_id: Annotated[UUID4, Header()]) -> str:
    return f"boards/{x_board_id}"


BoardPath = Annotated[str, Depends(board_path)]
TaskId = Annotated[str, PathParameter(pattern=r"^[A-Za-z0-9_-]{1,160}$")]


def room_action_response(update: RoomUpdate, return_room: bool) -> Response:
    if return_room:
        return JSONResponse(update.model_dump(mode="json"))
    return Response(status_code=204)


def create_app(
    store: Store | None = None,
    extractor: Extractor | None = None,
    clock: Callable[[], datetime] = utc_now,
    timezone: str | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        housekeeping = Housekeeping(
            store if store is not None else build_store(),
            ZoneInfo(timezone or os.getenv("HOTEL_TIMEZONE", "Asia/Kolkata")),
            clock,
        )
        with httpx.Client(timeout=httpx.Timeout(12.0, connect=4.0)) as client:
            active_extractor = extractor
            if active_extractor is None:
                primary = os.getenv("GEMINI_API_KEY_1", "").strip() or os.getenv("GEMINI_API_KEY", "").strip()
                backups = [os.getenv(f"GEMINI_API_KEY_{slot}", "").strip() for slot in range(2, 5)]
                keys = tuple(dict.fromkeys(key for key in (primary, *backups) if key))
                if keys:
                    active_extractor = GeminiExtractor(
                        keys, os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"), client,
                    )
            application.state.housekeeping = housekeeping
            application.state.intake = GuestIntake(
                housekeeping, active_extractor, max(0, int(os.getenv("GEMINI_DAILY_LIMIT", "100"))),
            )
            yield

    application = FastAPI(
        title="Roomline Housekeeping",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    @application.middleware("http")
    async def response_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @application.exception_handler(DomainError)
    async def domain_error(_request: Request, error: DomainError):
        return JSONResponse(status_code=error.status_code, content={"detail": str(error)})

    @application.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError):
        issue = error.errors()[0]
        field = ".".join(str(part) for part in issue["loc"] if part != "body")
        return JSONResponse(status_code=422, content={"detail": f"{field}: {issue['msg']}"})

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/api/board")
    def get_board(request: Request, board: BoardPath) -> Board:
        return request.app.state.housekeeping.board(board)

    @application.get("/api/guest/rooms")
    def guest_rooms(request: Request, board: BoardPath) -> list[GuestRoom]:
        return request.app.state.housekeeping.guest_rooms(board)

    @application.patch("/api/rooms/{number}/cleaner", status_code=204, responses={200: {"model": RoomUpdate}})
    def assign(
        request: Request, board: BoardPath, number: RoomNumber, assignment: Assignment,
        return_room: bool = False,
    ) -> Response:
        update = request.app.state.housekeeping.assign(board, number, assignment.cleaner_id)
        return room_action_response(update, return_room)

    @application.post("/api/rooms/{number}/checkin", status_code=204, responses={200: {"model": RoomUpdate}})
    def checkin(
        request: Request, board: BoardPath, number: RoomNumber, payload: Checkin,
        return_room: bool = False,
    ) -> Response:
        update = request.app.state.housekeeping.checkin(board, number, payload)
        return room_action_response(update, return_room)

    @application.post("/api/rooms/{number}/checkout", status_code=204, responses={200: {"model": RoomUpdate}})
    def checkout(
        request: Request, board: BoardPath, number: RoomNumber, payload: Checkout,
        return_room: bool = False,
    ) -> Response:
        update = request.app.state.housekeeping.checkout(board, number, payload.stay_id)
        return room_action_response(update, return_room)

    @application.post("/api/tasks/{task_id}/complete", status_code=204, responses={200: {"model": RoomUpdate}})
    def complete(request: Request, board: BoardPath, task_id: TaskId, return_room: bool = False) -> Response:
        update = request.app.state.housekeeping.complete(board, task_id)
        return room_action_response(update, return_room)

    @application.post("/api/booking-events")
    def booking_event(request: Request, board: BoardPath, event: BookingEvent) -> BookingResult:
        return request.app.state.housekeeping.booking_event(board, event)

    @application.post("/api/booking-events/batch")
    def booking_batch(request: Request, board: BoardPath, batch: BookingBatch) -> list[BookingResult]:
        return [request.app.state.housekeeping.booking_event(board, event) for event in batch.events]

    @application.post("/api/guest/requests")
    def guest_request(request: Request, board: BoardPath, submission: GuestRequest) -> GuestReceipt:
        return request.app.state.intake.submit(board, submission)

    @application.post("/api/guest/requests/{request_id}/review")
    def review(request: Request, board: BoardPath, request_id: UUID4, decision: RequestReview) -> GuestReceipt:
        return request.app.state.intake.review(board, request_id, decision.items)

    @application.get("/", include_in_schema=False)
    @application.get("/guest", include_in_schema=False)
    @application.get("/docs", include_in_schema=False)
    def frontend():
        index = DIST / "index.html"
        if index.is_file():
            return FileResponse(index, headers={"Cache-Control": "no-store"})
        logger.info("No built frontend found at %s", DIST)
        return JSONResponse(
            status_code=503, content={"detail": "Open the Vite development URL or run npm run build."},
        )

    if (DIST / "assets").is_dir():
        application.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
    return application


# Keep shell and deployment variables first, then apply local file defaults.
load_dotenv(ROOT / ".env.local")
load_dotenv(ROOT / ".env")
app = create_app()
