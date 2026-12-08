from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import DB, Current
from app.models import Booking
from app.schemas.booking import (
    BookingCreate,
    BookingFilter,
    BookingInfo,
    BookingPatch,
)
from app.schemas.common import Id, Page
from app.services import bookings
from app.services.common import paginate

router = APIRouter(prefix="/bookings", tags=["Бронирования"])


@router.post("", status_code=201, response_model=BookingInfo)
async def create(data: BookingCreate, db: DB, session: Current):
    return await bookings.create(db, data, session.user_id)


@router.get("", response_model=Page[BookingInfo])
async def mine(
    db: DB, session: Current, params: Annotated[BookingFilter, Query()]
):
    query = bookings.bookings().where(Booking.user_id == session.user_id)
    return await paginate(db, bookings.filtered(query, params), params)


@router.get("/{booking_id}", response_model=BookingInfo)
async def detail(booking_id: Id, db: DB, session: Current):
    query = bookings.bookings().where(Booking.user_id == session.user_id)
    return await bookings.detail(db, query, booking_id)


@router.patch("/{booking_id}", response_model=BookingInfo)
async def edit(booking_id: Id, data: BookingPatch, db: DB, session: Current):
    booking = await bookings.locked_booking(db, booking_id, session.user_id)
    return await bookings.edit(db, booking, data)


@router.delete("/{booking_id}", status_code=204)
async def cancel(booking_id: Id, db: DB, session: Current) -> None:
    booking = await bookings.locked_booking(db, booking_id, session.user_id)
    await bookings.cancel(db, booking)
