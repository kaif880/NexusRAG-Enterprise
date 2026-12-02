from fastapi import APIRouter, Request, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from nexusrag.errors import ApiError

router = APIRouter(tags=["Operations"])


@router.get("/ready", summary="Check database readiness")
def ready(request: Request, response: Response) -> dict[str, str]:
    database = request.app.state.database
    if database is None:
        raise ApiError(503, "database_unavailable", "The database is unavailable.")
    try:
        with database.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise ApiError(503, "database_unavailable", "The database is unavailable.") from None
    response.headers["Cache-Control"] = "no-store"
    return {"status": "ready"}
