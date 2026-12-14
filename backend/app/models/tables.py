from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    permissions_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    users = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False)
    location: Mapped[str] = mapped_column(String(100), nullable=False, default="Chennai")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    role = relationship("Role", back_populates="users")


class MenuItem(Base):
    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    item_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    default_meal_slot: Mapped[str] = mapped_column(String(40), nullable=False)
    price_band: Mapped[str] = mapped_column(String(30), nullable=False, default="Standard")
    unit_cost_inr: Mapped[float] = mapped_column(Float, nullable=False)
    selling_price_inr: Mapped[float] = mapped_column(Float, nullable=False)
    shortage_penalty_inr: Mapped[float] = mapped_column(Float, nullable=False, default=15.0)
    waste_penalty_inr: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    shelf_life_hours: Mapped[float] = mapped_column(Float, nullable=False, default=4.0)
    is_perishable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DailyPreparation(Base):
    __tablename__ = "daily_preparation"
    __table_args__ = (
        UniqueConstraint(
            "service_date",
            "meal_slot",
            "menu_item_id",
            "location",
            name="uq_daily_prep_slot_item_loc",
        ),
        Index("ix_daily_prep_date_loc", "service_date", "location"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    service_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_slot: Mapped[str] = mapped_column(String(40), nullable=False)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), nullable=False)
    location: Mapped[str] = mapped_column(String(100), nullable=False, default="Chennai")
    source_type: Mapped[str] = mapped_column(String(100), nullable=False, default="College Canteens")
    source_name: Mapped[str] = mapped_column(String(200), nullable=False, default="Canteen Daily Log")
    units_prepared: Mapped[int] = mapped_column(Integer, nullable=False)
    shelf_life_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    menu_item = relationship("MenuItem")


class DailySale(Base):
    __tablename__ = "daily_sales"
    __table_args__ = (
        UniqueConstraint(
            "service_date",
            "meal_slot",
            "menu_item_id",
            "location",
            name="uq_daily_sales_slot_item_loc",
        ),
        Index("ix_daily_sales_date_item", "service_date", "menu_item_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    preparation_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("daily_preparation.id", ondelete="SET NULL"), nullable=True
    )
    service_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_slot: Mapped[str] = mapped_column(String(40), nullable=False)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), nullable=False)
    location: Mapped[str] = mapped_column(String(100), nullable=False, default="Chennai")
    source_type: Mapped[str] = mapped_column(String(100), nullable=False, default="College Canteens")
    source_name: Mapped[str] = mapped_column(String(200), nullable=False, default="Canteen Daily Log")
    units_prepared: Mapped[int] = mapped_column(Integer, nullable=False)
    units_sold: Mapped[int] = mapped_column(Integer, nullable=False)
    leftover_units: Mapped[int] = mapped_column(Integer, nullable=False)
    price_band: Mapped[str] = mapped_column(String(30), nullable=False, default="Standard")
    event_flag: Mapped[str] = mapped_column(String(100), nullable=False, default="None")
    day_type: Mapped[str] = mapped_column(String(50), nullable=False, default="Weekday")
    weather_condition: Mapped[str] = mapped_column(String(60), nullable=False, default="Clear")
    temperature_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rainfall_mm: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=0.0)
    is_reconciled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    validation_status: Mapped[str] = mapped_column(String(30), nullable=False, default="valid")
    validation_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_stockout_censored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    estimated_true_demand: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    estimated_lost_demand: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    data_origin: Mapped[str] = mapped_column(String(40), nullable=False, default="historical")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    menu_item = relationship("MenuItem")
    preparation = relationship("DailyPreparation")


class WasteRecord(Base):
    __tablename__ = "waste_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    daily_sales_id: Mapped[int] = mapped_column(
        ForeignKey("daily_sales.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    service_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_slot: Mapped[str] = mapped_column(String(40), nullable=False)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), nullable=False)
    location: Mapped[str] = mapped_column(String(100), nullable=False, default="Chennai")
    leftover_units: Mapped[int] = mapped_column(Integer, nullable=False)
    waste_cost_inr: Mapped[float] = mapped_column(Float, nullable=False)
    disposal_reason: Mapped[str] = mapped_column(String(120), nullable=False, default="End-of-slot perishable disposal")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    recorded_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)

    menu_item = relationship("MenuItem")
    daily_sale = relationship("DailySale")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    festival_name: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    event_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    location: Mapped[str] = mapped_column(String(100), nullable=False, default="All")
    demand_multiplier: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_cancelled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source: Mapped[str] = mapped_column(String(80), nullable=False, default="Academic Calendar")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class WeatherData(Base):
    __tablename__ = "weather_data"
    __table_args__ = (
        UniqueConstraint("location", "weather_date", "meal_slot", name="uq_weather_loc_date_slot"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    location: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    weather_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_slot: Mapped[str] = mapped_column(String(40), nullable=False, default="All")
    temperature_c: Mapped[float] = mapped_column(Float, nullable=False)
    humidity_pct: Mapped[float] = mapped_column(Float, nullable=False, default=65.0)
    rainfall_mm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    weather_condition: Mapped[str] = mapped_column(String(80), nullable=False, default="Clear")
    source: Mapped[str] = mapped_column(String(50), nullable=False, default="manual")
    raw_payload_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CostPolicy(Base):
    __tablename__ = "cost_policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    policy_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    waste_cost_weight: Mapped[float] = mapped_column(Float, nullable=False)
    shortage_penalty_weight: Mapped[float] = mapped_column(Float, nullable=False)
    target_service_level: Mapped[float] = mapped_column(Float, nullable=False)
    safety_stock_z: Mapped[float] = mapped_column(Float, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_type: Mapped[str] = mapped_column(String(60), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(80), nullable=False)
    training_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    date_range_start: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    date_range_end: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    mae: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rmse: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    mape: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    r2_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_best: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hyperparameters_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    feature_columns_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    artifact_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    trained_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)


class ForecastResult(Base):
    __tablename__ = "forecast_results"
    __table_args__ = (
        Index("ix_forecast_target_item_loc", "target_date", "menu_item_id", "location"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"), nullable=False)
    target_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_slot: Mapped[str] = mapped_column(String(40), nullable=False)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), nullable=False)
    location: Mapped[str] = mapped_column(String(100), nullable=False, default="Chennai")
    predicted_demand: Mapped[float] = mapped_column(Float, nullable=False)
    censoring_adjusted_demand: Mapped[float] = mapped_column(Float, nullable=False)
    lower_bound: Mapped[float] = mapped_column(Float, nullable=False)
    upper_bound: Mapped[float] = mapped_column(Float, nullable=False)
    uncertainty_std: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recommended_prep_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    safety_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    policy_code: Mapped[str] = mapped_column(String(30), nullable=False, default="BALANCED")
    expected_waste_units: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    expected_waste_cost_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    expected_lost_sale_cost_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    expected_revenue_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    expected_net_profit_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    effective_prep_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    data_origin: Mapped[str] = mapped_column(String(40), nullable=False, default="forecast")
    trigger_reason: Mapped[str] = mapped_column(String(100), nullable=False, default="manual_forecast")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    menu_item = relationship("MenuItem")
    model_version = relationship("ModelVersion")


class ManagerOverride(Base):
    __tablename__ = "manager_overrides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    forecast_result_id: Mapped[int] = mapped_column(
        ForeignKey("forecast_results.id", ondelete="CASCADE"), nullable=False
    )
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    meal_slot: Mapped[str] = mapped_column(String(40), nullable=False)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), nullable=False)
    override_type: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_value: Mapped[float] = mapped_column(Float, nullable=False)
    new_value: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    manager_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    menu_item = relationship("MenuItem")
    manager = relationship("User")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    details_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ip_address: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    user = relationship("User")
