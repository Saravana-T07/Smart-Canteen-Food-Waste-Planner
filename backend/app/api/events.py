from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.tables import Event, User
from app.services.audit import log_audit
from app.services.forecasting import recalculate_forecasts_for_event_change


router = APIRouter(prefix="/events", tags=["Module 8: Event & Festival Calendar"])


class EventCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    event_type: str
    festival_name: Optional[str] = None
    event_date: date
    end_date: Optional[date] = None
    location: str = "All"
    demand_multiplier: float = Field(ge=0.0, le=3.0, default=1.15)
    source: str = "Academic Calendar"
    notes: Optional[str] = None


class EventUpdate(BaseModel):
    title: Optional[str] = None
    event_type: Optional[str] = None
    event_date: Optional[date] = None
    end_date: Optional[date] = None
    location: Optional[str] = None
    demand_multiplier: Optional[float] = Field(default=None, ge=0.0, le=3.0)
    is_active: Optional[bool] = None
    is_cancelled: Optional[bool] = None
    notes: Optional[str] = None


def _serialize_event(ev: Event) -> dict:
    return {
        "id": ev.id,
        "title": ev.title,
        "event_type": ev.event_type,
        "festival_name": ev.festival_name,
        "event_date": ev.event_date.isoformat(),
        "end_date": ev.end_date.isoformat() if ev.end_date else ev.event_date.isoformat(),
        "location": ev.location,
        "demand_multiplier": ev.demand_multiplier,
        "is_active": ev.is_active,
        "is_cancelled": ev.is_cancelled,
        "source": ev.source,
        "notes": ev.notes,
        "updated_at": ev.updated_at.isoformat() if ev.updated_at else None,
    }


@router.get("")
def list_events(
    include_cancelled: bool = True,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(Event)
    if not include_cancelled:
        q = q.filter(Event.is_cancelled.is_(False))
    events = q.order_by(Event.event_date.asc()).all()
    return [_serialize_event(ev) for ev in events]


@router.post("", status_code=201)
def create_event(
    payload: EventCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    ev = Event(
        title=payload.title.strip(),
        event_type=payload.event_type.strip(),
        festival_name=payload.festival_name,
        event_date=payload.event_date,
        end_date=payload.end_date or payload.event_date,
        location=payload.location,
        demand_multiplier=payload.demand_multiplier,
        is_active=True,
        is_cancelled=False,
        source=payload.source,
        notes=payload.notes,
        created_by=current_user.id,
    )
    db.add(ev)
    db.flush()
    log_audit(
        db,
        action="EVENT_CREATED",
        entity_type="events",
        entity_id=str(ev.id),
        user_id=current_user.id,
        details={"title": ev.title, "event_date": ev.event_date.isoformat(), "multiplier": ev.demand_multiplier},
    )
    db.commit()
    db.refresh(ev)

    recalculated = recalculate_forecasts_for_event_change(
        db,
        event_date=ev.event_date,
        location=ev.location,
        trigger_reason="event_created",
        user_id=current_user.id,
    )
    return {
        "event": _serialize_event(ev),
        "recalculated_forecasts_count": len(recalculated),
    }


@router.patch("/{event_id}")
def update_event(
    event_id: int,
    payload: EventUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    ev = db.query(Event).filter(Event.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")

    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(ev, k, v)

    log_audit(
        db,
        action="EVENT_UPDATED",
        entity_type="events",
        entity_id=str(ev.id),
        user_id=current_user.id,
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    db.refresh(ev)

    trigger = "event_cancelled" if ev.is_cancelled else "event_updated"
    recalculated = recalculate_forecasts_for_event_change(
        db,
        event_date=ev.event_date,
        location=ev.location,
        trigger_reason=trigger,
        user_id=current_user.id,
    )
    return {
        "event": _serialize_event(ev),
        "recalculated_forecasts_count": len(recalculated),
    }


@router.post("/{event_id}/cancel")
def cancel_event(
    event_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    """Cancel a planned event and automatically adjust affected forecasts (AT-02)."""
    ev = db.query(Event).filter(Event.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")

    ev.is_cancelled = True
    ev.is_active = False
    log_audit(
        db,
        action="EVENT_CANCELLED",
        entity_type="events",
        entity_id=str(ev.id),
        user_id=current_user.id,
        details={"title": ev.title, "event_date": ev.event_date.isoformat()},
    )
    db.commit()
    db.refresh(ev)

    recalculated = recalculate_forecasts_for_event_change(
        db,
        event_date=ev.event_date,
        location=ev.location,
        trigger_reason="event_cancelled",
        user_id=current_user.id,
    )
    return {
        "event": _serialize_event(ev),
        "recalculated_forecasts_count": len(recalculated),
        "forecasts": recalculated,
    }
