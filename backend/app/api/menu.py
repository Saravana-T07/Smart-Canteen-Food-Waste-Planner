from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.models.tables import MenuItem, User
from app.services.audit import log_audit


router = APIRouter(prefix="/menu", tags=["Indian Menu Catalog & Reference Config"])


class MenuItemCreate(BaseModel):
    item_code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    category: str
    default_meal_slot: str
    price_band: str = "Standard"
    unit_cost_inr: float = Field(ge=0)
    selling_price_inr: float = Field(ge=0)
    shortage_penalty_inr: float = Field(ge=0, default=15.0)
    waste_penalty_inr: float = Field(ge=0, default=5.0)
    shelf_life_hours: float = Field(gt=0, default=4.0)
    is_perishable: bool = True


class MenuItemUpdate(BaseModel):
    unit_cost_inr: Optional[float] = Field(default=None, ge=0)
    selling_price_inr: Optional[float] = Field(default=None, ge=0)
    shortage_penalty_inr: Optional[float] = Field(default=None, ge=0)
    waste_penalty_inr: Optional[float] = Field(default=None, ge=0)
    shelf_life_hours: Optional[float] = Field(default=None, gt=0)
    is_active: Optional[bool] = None


@router.get("/config")
def get_domain_config():
    settings = get_settings()
    return {
        "target_locations": settings.target_locations,
        "allowed_sources": settings.allowed_sources,
        "meal_slots": ["Breakfast", "Lunch", "Snacks", "Beverages"],
        "price_bands": ["Budget", "Standard", "Premium"],
        "day_types": [
            "Weekday",
            "Weekend",
            "Exam",
            "Festival",
            "Public Holiday",
            "College Event",
            "Sports Meet",
            "Semester Reopening",
            "Convocation",
            "Closure",
        ],
        "indian_festivals": [
            "Pongal",
            "Diwali",
            "Holi",
            "Eid",
            "Navratri",
            "Christmas",
            "Onam",
            "Tamil New Year",
        ],
    }


@router.get("")
def list_menu_items(
    category: Optional[str] = None,
    meal_slot: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(MenuItem)
    if category and category != "All":
        q = q.filter(MenuItem.category == category)
    if meal_slot and meal_slot != "All":
        q = q.filter(MenuItem.default_meal_slot == meal_slot)
    items = q.order_by(MenuItem.id.asc()).all()
    return [
        {
            "id": m.id,
            "item_code": m.item_code,
            "name": m.name,
            "category": m.category,
            "default_meal_slot": m.default_meal_slot,
            "price_band": m.price_band,
            "unit_cost_inr": m.unit_cost_inr,
            "selling_price_inr": m.selling_price_inr,
            "shortage_penalty_inr": m.shortage_penalty_inr,
            "waste_penalty_inr": m.waste_penalty_inr,
            "shelf_life_hours": m.shelf_life_hours,
            "is_perishable": m.is_perishable,
            "is_active": m.is_active,
        }
        for m in items
    ]


@router.post("", status_code=201)
def create_menu_item(
    payload: MenuItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    if db.query(MenuItem).filter((MenuItem.item_code == payload.item_code) | (MenuItem.name == payload.name)).first():
        raise HTTPException(status_code=400, detail="Menu item code or name already exists.")
    item = MenuItem(**payload.model_dump())
    db.add(item)
    db.flush()
    log_audit(
        db,
        action="MENU_ITEM_CREATED",
        entity_type="menu_items",
        entity_id=str(item.id),
        user_id=current_user.id,
        details={"name": item.name, "code": item.item_code},
    )
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{item_id}")
def update_menu_item(
    item_id: int,
    payload: MenuItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    item = db.query(MenuItem).filter(MenuItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found.")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(item, k, v)
    log_audit(
        db,
        action="MENU_ITEM_UPDATED",
        entity_type="menu_items",
        entity_id=str(item.id),
        user_id=current_user.id,
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    db.refresh(item)
    return item
