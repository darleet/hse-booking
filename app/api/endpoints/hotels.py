from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.api.dependencies import DB, Current
from app.models import Hotel, HotelManager, User
from app.schemas.auth import Profile
from app.schemas.common import Id, Page, Pagination
from app.schemas.hotel import (
    HotelCreate,
    HotelInfo,
    HotelPatch,
    ManagedHotel,
    ManagerCreate,
)
from app.services import hotels
from app.services.common import apply_changes, paginate

router = APIRouter(tags=["Отели"])
Params = Annotated[Pagination, Query()]
manager_path = "/manager/hotels/{hotel_id}"


@router.get("/hotels", response_model=Page[HotelInfo])
async def list_hotels(db: DB, params: Params):
    return await paginate(
        db, select(Hotel).filter_by(deleted_at=None).order_by(Hotel.id), params
    )


@router.get("/hotels/{hotel_id}", response_model=HotelInfo)
async def detail(hotel_id: Id, db: DB):
    return await hotels.get_hotel(db, hotel_id)


@router.post("/hotels", status_code=201, response_model=HotelInfo)
async def create(data: HotelCreate, db: DB, session: Current):
    hotel = Hotel(owner_id=session.user_id, **data.model_dump())
    db.add(hotel)
    await db.commit()
    return hotel


@router.get("/manager/hotels", response_model=Page[ManagedHotel])
async def managed(db: DB, session: Current, params: Params):
    query = (
        select(Hotel)
        .where(Hotel.deleted_at.is_(None), hotels.managed_by(session.user_id))
        .order_by(Hotel.id)
    )
    page = await paginate(db, query, params)
    page["items"] = [
        dict(
            **HotelInfo.model_validate(h).model_dump(),
            is_owner=h.owner_id == session.user_id,
        )
        for h in page["items"]
    ]
    return page


@router.patch(manager_path, response_model=HotelInfo)
async def edit(hotel_id: Id, data: HotelPatch, db: DB, session: Current):
    hotel = await hotels.managed_hotel(db, hotel_id, session.user_id)
    apply_changes(hotel, data.model_dump(exclude_unset=True))
    await db.commit()
    return hotel


@router.delete(manager_path, status_code=204)
async def delete(hotel_id: Id, db: DB, session: Current) -> None:
    hotel = await hotels.managed_hotel(
        db, hotel_id, session.user_id, owner_only=True
    )
    await hotels.delete_hotel(db, hotel)


@router.get(manager_path + "/managers", response_model=Page[Profile])
async def managers(hotel_id: Id, db: DB, session: Current, params: Params):
    await hotels.managed_hotel(db, hotel_id, session.user_id, lock=False)
    query = (
        select(User)
        .join(HotelManager)
        .where(HotelManager.hotel_id == hotel_id)
        .order_by(User.id)
    )
    return await paginate(db, query, params)


@router.post(
    manager_path + "/managers", status_code=201, response_model=Profile
)
async def appoint(hotel_id: Id, data: ManagerCreate, db: DB, session: Current):
    hotel = await hotels.managed_hotel(
        db, hotel_id, session.user_id, owner_only=True
    )
    return await hotels.assign(db, hotel, data.login)


@router.delete(manager_path + "/managers/{user_id}", status_code=204)
async def remove(hotel_id: Id, user_id: Id, db: DB, session: Current) -> None:
    await hotels.managed_hotel(db, hotel_id, session.user_id, owner_only=True)
    assignment = await db.get(HotelManager, (user_id, hotel_id))
    if not assignment:
        raise HTTPException(404, "Управляющий не найден")
    await db.delete(assignment)
    await db.commit()
