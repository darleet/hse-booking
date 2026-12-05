from fastapi import APIRouter

from app.api.endpoints import auth, hotels, rooms

router = APIRouter()
router.include_router(auth.router)


@router.get("/health", tags=["Сервис"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


router.include_router(hotels.router)

router.include_router(rooms.router)
