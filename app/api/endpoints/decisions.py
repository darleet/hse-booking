from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import DB, Current
from app.schemas.booking import BookingFilter, BookingInfo, Decision
from app.schemas.common import Id, Page
from app.services import bookings
from app.services.common import paginate

router = APIRouter(prefix="/manager/bookings", tags=["Управление бронями"])


@router.get("", response_model=Page[BookingInfo])
async def list_bookings(
    db: DB, session: Current, params: Annotated[BookingFilter, Query()]
):
    query = bookings.filtered(bookings.managed(session.user_id), params)
    return await paginate(db, query, params)


@router.get("/{booking_id}", response_model=BookingInfo)
async def detail(booking_id: Id, db: DB, session: Current):
    return await bookings.detail(
        db, bookings.managed(session.user_id), booking_id
    )


@router.patch("/{booking_id}", response_model=BookingInfo)
async def decide(booking_id: Id, data: Decision, db: DB, session: Current):
    return await bookings.decide(db, booking_id, session.user_id, data.status)
