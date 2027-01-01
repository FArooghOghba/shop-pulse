"""Health check route for the OLTP source service."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from shop_pulse.api.deps import get_session

router = APIRouter(tags=["health"])


@router.get("/health")
def health(session: Annotated[Session, Depends(get_session)]) -> dict[str, str]:
    """Return service health after probing the configured database."""
    session.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
