from fastapi import APIRouter

router = APIRouter()


@router.get("/health", tags=["Сервис"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
