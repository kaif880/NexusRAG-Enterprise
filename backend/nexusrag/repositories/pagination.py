from collections.abc import Sequence

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


def select_page[Record](
    db: Session, query: Select[tuple[Record]], limit: int, offset: int,
) -> tuple[Sequence[Record], int]:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    return db.scalars(query.limit(limit).offset(offset)).all(), total
