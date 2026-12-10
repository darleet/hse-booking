from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.router import router
from app.db.session import engine
from app.services import events


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        if events.redis is not None:
            await events.redis.aclose()
        await engine.dispose()


app = FastAPI(title="HSE Booking", lifespan=lifespan)
app.include_router(router, prefix="/api/v1")


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Не возвращаем введенные пароли и токены при ошибках валидации
    detail = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": detail})
