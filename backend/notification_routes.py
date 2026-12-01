"""Narrowly scoped scheduler API."""

import hmac

from typing import Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
)
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.notification_config import (
    read_notification_settings,
)
from backend.notifications import (
    acknowledge_delivery,
    claim_interactions,
)


router = APIRouter(prefix="/scheduler")


def require_scheduler(
    authorization: str | None = Header(
        default=None
    ),
):
    try:
        settings = read_notification_settings()

    except ValueError:
        raise HTTPException(
            status_code=503,
            detail="Scheduler unavailable",
        ) from None

    if not settings.enabled:
        raise HTTPException(
            status_code=503,
            detail="Scheduler unavailable",
        )

    expected = (
        "Bearer " + settings.scheduler_token
    ).encode("utf-8")

    supplied = (
        authorization or ""
    ).encode("utf-8")

    if not hmac.compare_digest(
        supplied, expected
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid scheduler credential",
        )

    return settings


class DeliveryAcknowledgement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: UUID

    outcome: Literal[
        "sent",
        "pre_send_failure",
        "ambiguous",
    ]


@router.post("/claim")
def claim(
    settings=Depends(require_scheduler),
    db: Session = Depends(get_db),
):
    try:
        return {
            "delivery": claim_interactions(
                db, settings
            )
        }

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=503,
            detail="Scheduler temporarily unavailable",
        ) from None


@router.post("/acknowledge")
def acknowledge(
    payload: DeliveryAcknowledgement,
    settings=Depends(require_scheduler),
    db: Session = Depends(get_db),
):
    try:
        accepted = acknowledge_delivery(
            db,
            payload.claim_id,
            payload.outcome,
        )

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=503,
            detail="Scheduler temporarily unavailable",
        ) from None

    if not accepted:
        raise HTTPException(
            status_code=404,
            detail="Unknown delivery claim",
        )

    return {"status": "accepted"}
