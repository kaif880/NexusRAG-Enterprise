from fastapi import APIRouter, Response

from nexusrag.config.settings import API_VERSION, SERVICE_NAME
from nexusrag.schemas.health import HealthResponse

router = APIRouter(tags=["Operations"])


@router.get("/health", summary="Check API liveness")
async def get_health(response: Response) -> HealthResponse:
    """Confirm that the API process can handle a request."""
    response.headers["Cache-Control"] = "no-store"
    return HealthResponse(status="ok", service=SERVICE_NAME, version=API_VERSION)
