from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.common import Pagination


async def paginate(
    db: AsyncSession, query: Select, params: Pagination
) -> dict:
    total = await db.scalar(
        select(func.count()).select_from(query.order_by(None).subquery())
    )
    items = await db.scalars(query.offset(params.offset).limit(params.limit))
    return dict(
        items=items.all(),
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def apply_changes(entity, changes: dict) -> None:
    for field, value in changes.items():
        setattr(entity, field, value)
