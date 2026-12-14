-- Smart Canteen Food Waste Planner — Production PostgreSQL Schema
-- Normalized 13-table relational schema matching SRS ML-05

CREATE TABLE IF NOT EXISTS roles (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) UNIQUE NOT NULL,
    description VARCHAR(255) NOT NULL DEFAULT '',
    permissions_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(150) UNIQUE NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    role_id INTEGER NOT NULL REFERENCES roles(id),
    location VARCHAR(100) NOT NULL DEFAULT 'Chennai',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ NULL
);

CREATE TABLE IF NOT EXISTS menu_items (
    id SERIAL PRIMARY KEY,
    item_code VARCHAR(40) UNIQUE NOT NULL,
    name VARCHAR(120) UNIQUE NOT NULL,
    category VARCHAR(50) NOT NULL,
    default_meal_slot VARCHAR(40) NOT NULL,
    price_band VARCHAR(30) NOT NULL DEFAULT 'Standard',
    unit_cost_inr DOUBLE PRECISION NOT NULL CHECK (unit_cost_inr >= 0),
    selling_price_inr DOUBLE PRECISION NOT NULL CHECK (selling_price_inr >= 0),
    shortage_penalty_inr DOUBLE PRECISION NOT NULL DEFAULT 15.0 CHECK (shortage_penalty_inr >= 0),
    waste_penalty_inr DOUBLE PRECISION NOT NULL DEFAULT 5.0 CHECK (waste_penalty_inr >= 0),
    shelf_life_hours DOUBLE PRECISION NOT NULL DEFAULT 4.0 CHECK (shelf_life_hours > 0),
    is_perishable BOOLEAN NOT NULL DEFAULT TRUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS daily_preparation (
    id SERIAL PRIMARY KEY,
    service_date DATE NOT NULL,
    meal_slot VARCHAR(40) NOT NULL,
    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id),
    location VARCHAR(100) NOT NULL DEFAULT 'Chennai',
    source_type VARCHAR(100) NOT NULL DEFAULT 'College Canteens',
    source_name VARCHAR(200) NOT NULL DEFAULT 'Canteen Daily Log',
    units_prepared INTEGER NOT NULL CHECK (units_prepared >= 0),
    shelf_life_checked BOOLEAN NOT NULL DEFAULT TRUE,
    notes TEXT NULL,
    created_by INTEGER NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_daily_prep_slot_item_loc UNIQUE (service_date, meal_slot, menu_item_id, location)
);

CREATE TABLE IF NOT EXISTS daily_sales (
    id SERIAL PRIMARY KEY,
    preparation_id INTEGER NULL REFERENCES daily_preparation(id) ON DELETE SET NULL,
    service_date DATE NOT NULL,
    meal_slot VARCHAR(40) NOT NULL,
    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id),
    location VARCHAR(100) NOT NULL DEFAULT 'Chennai',
    source_type VARCHAR(100) NOT NULL DEFAULT 'College Canteens',
    source_name VARCHAR(200) NOT NULL DEFAULT 'Canteen Daily Log',
    units_prepared INTEGER NOT NULL CHECK (units_prepared >= 0),
    units_sold INTEGER NOT NULL CHECK (units_sold >= 0),
    leftover_units INTEGER NOT NULL CHECK (leftover_units >= 0),
    price_band VARCHAR(30) NOT NULL DEFAULT 'Standard',
    event_flag VARCHAR(100) NOT NULL DEFAULT 'None',
    day_type VARCHAR(50) NOT NULL DEFAULT 'Weekday',
    weather_condition VARCHAR(60) NOT NULL DEFAULT 'Clear',
    temperature_c DOUBLE PRECISION NULL,
    rainfall_mm DOUBLE PRECISION NULL DEFAULT 0.0,
    is_reconciled BOOLEAN NOT NULL DEFAULT TRUE,
    validation_status VARCHAR(30) NOT NULL DEFAULT 'valid',
    validation_notes TEXT NULL,
    is_stockout_censored BOOLEAN NOT NULL DEFAULT FALSE,
    estimated_true_demand DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    estimated_lost_demand DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    data_origin VARCHAR(40) NOT NULL DEFAULT 'historical',
    notes TEXT NULL,
    collected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by INTEGER NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_daily_sales_slot_item_loc UNIQUE (service_date, meal_slot, menu_item_id, location)
);

CREATE TABLE IF NOT EXISTS waste_records (
    id SERIAL PRIMARY KEY,
    daily_sales_id INTEGER UNIQUE NOT NULL REFERENCES daily_sales(id) ON DELETE CASCADE,
    service_date DATE NOT NULL,
    meal_slot VARCHAR(40) NOT NULL,
    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id),
    location VARCHAR(100) NOT NULL DEFAULT 'Chennai',
    leftover_units INTEGER NOT NULL CHECK (leftover_units >= 0),
    waste_cost_inr DOUBLE PRECISION NOT NULL CHECK (waste_cost_inr >= 0),
    disposal_reason VARCHAR(120) NOT NULL DEFAULT 'End-of-slot perishable disposal',
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    recorded_by INTEGER NULL REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS events (
    id SERIAL PRIMARY KEY,
    title VARCHAR(160) NOT NULL,
    event_type VARCHAR(60) NOT NULL,
    festival_name VARCHAR(80) NULL,
    event_date DATE NOT NULL,
    end_date DATE NULL,
    location VARCHAR(100) NOT NULL DEFAULT 'All',
    demand_multiplier DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_cancelled BOOLEAN NOT NULL DEFAULT FALSE,
    source VARCHAR(80) NOT NULL DEFAULT 'Academic Calendar',
    notes TEXT NULL,
    created_by INTEGER NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS weather_data (
    id SERIAL PRIMARY KEY,
    location VARCHAR(100) NOT NULL,
    weather_date DATE NOT NULL,
    meal_slot VARCHAR(40) NOT NULL DEFAULT 'All',
    temperature_c DOUBLE PRECISION NOT NULL,
    humidity_pct DOUBLE PRECISION NOT NULL DEFAULT 65.0,
    rainfall_mm DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    weather_condition VARCHAR(80) NOT NULL DEFAULT 'Clear',
    source VARCHAR(50) NOT NULL DEFAULT 'manual',
    raw_payload_json JSONB NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_weather_loc_date_slot UNIQUE (location, weather_date, meal_slot)
);

CREATE TABLE IF NOT EXISTS cost_policies (
    id SERIAL PRIMARY KEY,
    policy_code VARCHAR(30) UNIQUE NOT NULL,
    name VARCHAR(80) NOT NULL,
    description VARCHAR(255) NOT NULL,
    waste_cost_weight DOUBLE PRECISION NOT NULL,
    shortage_penalty_weight DOUBLE PRECISION NOT NULL,
    target_service_level DOUBLE PRECISION NOT NULL,
    safety_stock_z DOUBLE PRECISION NOT NULL,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS model_versions (
    id SERIAL PRIMARY KEY,
    model_name VARCHAR(100) NOT NULL,
    model_type VARCHAR(60) NOT NULL,
    version_tag VARCHAR(80) NOT NULL,
    training_rows INTEGER NOT NULL DEFAULT 0,
    date_range_start DATE NULL,
    date_range_end DATE NULL,
    mae DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    rmse DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    mape DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    r2_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    is_best BOOLEAN NOT NULL DEFAULT FALSE,
    hyperparameters_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    feature_columns_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    artifact_path VARCHAR(255) NULL,
    trained_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    trained_by INTEGER NULL REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS forecast_results (
    id SERIAL PRIMARY KEY,
    model_version_id INTEGER NOT NULL REFERENCES model_versions(id),
    target_date DATE NOT NULL,
    meal_slot VARCHAR(40) NOT NULL,
    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id),
    location VARCHAR(100) NOT NULL DEFAULT 'Chennai',
    predicted_demand DOUBLE PRECISION NOT NULL,
    censoring_adjusted_demand DOUBLE PRECISION NOT NULL,
    lower_bound DOUBLE PRECISION NOT NULL,
    upper_bound DOUBLE PRECISION NOT NULL,
    uncertainty_std DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    recommended_prep_qty INTEGER NOT NULL,
    safety_stock INTEGER NOT NULL DEFAULT 0,
    policy_code VARCHAR(30) NOT NULL DEFAULT 'BALANCED',
    expected_waste_units DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    expected_waste_cost_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    expected_lost_sale_cost_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    expected_revenue_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    expected_net_profit_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    effective_prep_qty INTEGER NOT NULL,
    data_origin VARCHAR(40) NOT NULL DEFAULT 'forecast',
    trigger_reason VARCHAR(100) NOT NULL DEFAULT 'manual_forecast',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS manager_overrides (
    id SERIAL PRIMARY KEY,
    forecast_result_id INTEGER NOT NULL REFERENCES forecast_results(id) ON DELETE CASCADE,
    target_date DATE NOT NULL,
    meal_slot VARCHAR(40) NOT NULL,
    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id),
    override_type VARCHAR(40) NOT NULL,
    previous_value DOUBLE PRECISION NOT NULL,
    new_value DOUBLE PRECISION NOT NULL,
    reason TEXT NOT NULL,
    manager_id INTEGER NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NULL REFERENCES users(id),
    action VARCHAR(80) NOT NULL,
    entity_type VARCHAR(80) NOT NULL,
    entity_id VARCHAR(80) NULL,
    details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address VARCHAR(60) NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_daily_sales_date_item ON daily_sales(service_date, menu_item_id);
CREATE INDEX IF NOT EXISTS ix_daily_prep_date_loc ON daily_preparation(service_date, location);
CREATE INDEX IF NOT EXISTS ix_forecast_target_item_loc ON forecast_results(target_date, menu_item_id, location);
CREATE INDEX IF NOT EXISTS ix_events_date ON events(event_date);
CREATE INDEX IF NOT EXISTS ix_audit_logs_created_at ON audit_logs(created_at DESC);
