from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.api.dependencies import DB, Current, OptionalSession
from app.models import Room, RoomType, RoomView
from app.schemas.common import Id, Page, Pagination
from app.schemas.room import (
    RoomCreate,
    RoomFilters,
    RoomInfo,
    RoomPatch,
    Search,
    TypeInfo,
)
from app.services import recommendations, rooms
from app.services.common import apply_changes, paginate
from app.services.hotels import managed_hotel

router = APIRouter(tags=["Номера"])
manager_path = "/manager/hotels/{hotel_id}/rooms"


@router.get("/room-types", response_model=Page[TypeInfo])
async def types(db: DB, params: Annotated[Pagination, Query()]):
    return await paginate(db, select(RoomType).order_by(RoomType.id), params)


@router.get("/rooms", response_model=Page[RoomInfo])
async def search(db: DB, params: Annotated[Search, Query()]):
    return await paginate(db, rooms.search(params), params)


@router.get("/recommendations", response_model=Page[RoomInfo])
async def recommend(
    db: DB, session: Current, params: Annotated[RoomFilters, Query()]
):
    query = recommendations.ranked_rooms(params, session.user_id)
    return await paginate(db, query, params)


@router.get("/rooms/{room_id}", response_model=RoomInfo)
async def detail(room_id: Id, db: DB, session: OptionalSession):
    room = await db.scalar(
        rooms.rooms().where(Room.id == room_id, Room.is_active)
    )
    if not room:
        raise HTTPException(404, "Номер не найден")
    if session:
        db.add(RoomView(room_id=room_id, user_id=session.user_id))
        await db.commit()
    return room


@router.get(manager_path, response_model=Page[RoomInfo])
async def managed(
    hotel_id: Id,
    db: DB,
    session: Current,
    params: Annotated[Pagination, Query()],
):
    await managed_hotel(db, hotel_id, session.user_id, lock=False)
    query = rooms.rooms().where(Room.hotel_id == hotel_id).order_by(Room.id)
    return await paginate(db, query, params)


@router.post(manager_path, status_code=201, response_model=RoomInfo)
async def create(hotel_id: Id, db: DB, session: Current, data: RoomCreate):
    await managed_hotel(db, hotel_id, session.user_id)
    return await rooms.save(db, Room(hotel_id=hotel_id, **data.model_dump()))


@router.patch("/manager/rooms/{room_id}", response_model=RoomInfo)
async def edit(room_id: Id, db: DB, session: Current, data: RoomPatch):
    room = await rooms.for_edit(db, room_id, session.user_id)
    apply_changes(room, data.model_dump(exclude_unset=True))
    return await rooms.save(db, room)
