from fastapi import APIRouter

from app.api.endpoints import auth, bookings, decisions, hotels, rooms

router = APIRouter()
router.include_router(auth.router)
router.include_router(hotels.router)
router.include_router(rooms.router)
router.include_router(bookings.router)
router.include_router(decisions.router)


@router.get("/health", tags=["Сервис"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
