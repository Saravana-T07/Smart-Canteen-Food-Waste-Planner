from datetime import date
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.models.tables import CostPolicy, Event, MenuItem, Role, User


INDIAN_MENU_CATALOG = [
    # Breakfast
    ("BF-IDLI", "Idli", "Breakfast", "Breakfast", "Budget", 12.0, 30.0, 18.0, 6.0, 4.0, True),
    ("BF-DOSA", "Dosa", "Breakfast", "Breakfast", "Standard", 18.0, 45.0, 27.0, 8.0, 3.0, True),
    ("BF-PONGAL", "Pongal", "Breakfast", "Breakfast", "Standard", 20.0, 45.0, 25.0, 9.0, 4.0, True),
    ("BF-VADA", "Vada", "Breakfast", "Breakfast", "Budget", 10.0, 25.0, 15.0, 5.0, 4.0, True),
    ("BF-UPMA", "Upma", "Breakfast", "Breakfast", "Budget", 14.0, 35.0, 21.0, 6.0, 4.0, True),
    ("BF-POORI", "Poori", "Breakfast", "Breakfast", "Standard", 18.0, 45.0, 27.0, 8.0, 3.5, True),
    # Lunch
    ("LN-MEALS", "Meals", "Lunch", "Lunch", "Standard", 42.0, 85.0, 43.0, 18.0, 4.0, True),
    ("LN-LEMON", "Lemon Rice", "Lunch", "Lunch", "Budget", 22.0, 50.0, 28.0, 10.0, 4.5, True),
    ("LN-CURD", "Curd Rice", "Lunch", "Lunch", "Budget", 20.0, 45.0, 25.0, 10.0, 3.0, True),
    ("LN-SAMBAR", "Sambar Rice", "Lunch", "Lunch", "Budget", 24.0, 55.0, 31.0, 11.0, 4.0, True),
    ("LN-VEGBIR", "Veg Biryani", "Lunch", "Lunch", "Standard", 40.0, 90.0, 50.0, 18.0, 4.5, True),
    ("LN-CHKBIR", "Chicken Biryani", "Lunch", "Lunch", "Premium", 68.0, 140.0, 72.0, 30.0, 4.0, True),
    ("LN-FRIED", "Fried Rice", "Lunch", "Lunch", "Standard", 38.0, 85.0, 47.0, 16.0, 4.0, True),
    # Snacks
    ("SN-SAMOSA", "Samosa", "Snacks", "Snacks", "Budget", 8.0, 20.0, 12.0, 4.0, 5.0, True),
    ("SN-BAJJI", "Bajji", "Snacks", "Snacks", "Budget", 8.0, 20.0, 12.0, 4.0, 3.5, True),
    ("SN-PAROTTA", "Parotta", "Snacks", "Snacks", "Standard", 20.0, 45.0, 25.0, 9.0, 5.0, True),
    ("SN-SANDW", "Sandwich", "Snacks", "Snacks", "Standard", 22.0, 50.0, 28.0, 11.0, 4.0, True),
    ("SN-PUFFS", "Puffs", "Snacks", "Snacks", "Budget", 11.0, 25.0, 14.0, 5.0, 6.0, True),
    # Beverages
    ("BV-TEA", "Tea", "Beverages", "Beverages", "Budget", 6.0, 15.0, 9.0, 3.0, 2.5, True),
    ("BV-COFFEE", "Coffee", "Beverages", "Beverages", "Budget", 8.0, 20.0, 12.0, 4.0, 2.5, True),
    ("BV-BADAM", "Badam Milk", "Beverages", "Beverages", "Standard", 15.0, 35.0, 20.0, 7.0, 4.0, True),
    ("BV-JUICE", "Juice", "Beverages", "Beverages", "Standard", 18.0, 40.0, 22.0, 9.0, 3.0, True),
]

COST_POLICIES = [
    (
        "CONSERVATIVE",
        "Conservative (Low Waste)",
        "Prioritizes minimizing perishable food waste; tolerates occasional late-slot stock-outs.",
        1.35,
        0.75,
        0.70,
        0.524,
        False,
    ),
    (
        "BALANCED",
        "Balanced (Newsvendor Optimal)",
        "Balances waste disposal cost against lost-sales margin and student satisfaction.",
        1.00,
        1.00,
        0.85,
        1.036,
        True,
    ),
    (
        "AGGRESSIVE",
        "Aggressive (High Service Level)",
        "Prioritizes preventing stock-outs on popular menu items during peak campus hours.",
        0.75,
        1.45,
        0.95,
        1.645,
        False,
    ),
]

INDIAN_FESTIVALS_2026_2027 = [
    ("Pongal Harvest Festival", "Festival", "Pongal", date(2026, 1, 14), date(2026, 1, 16), 0.55, "Reduced campus occupancy during Pongal holidays"),
    ("Holi Festival", "Festival", "Holi", date(2026, 3, 4), date(2026, 3, 4), 0.70, "Festival holiday pattern"),
    ("Eid-ul-Fitr", "Festival", "Eid", date(2026, 3, 20), date(2026, 3, 20), 1.15, "Higher Biryani & festive beverage demand"),
    ("Tamil New Year (Puthandu)", "Festival", "Tamil New Year", date(2026, 4, 14), date(2026, 4, 14), 0.65, "Public holiday across Tamil Nadu campuses"),
    ("Onam Festival", "Festival", "Onam", date(2026, 8, 26), date(2026, 8, 26), 1.10, "Special campus lunch demand"),
    ("Navratri / Dussehra", "Festival", "Navratri", date(2026, 10, 11), date(2026, 10, 20), 0.85, "Fasting/vegetarian shift; lower non-veg demand"),
    ("Diwali Festival", "Festival", "Diwali", date(2026, 11, 8), date(2026, 11, 9), 0.50, "Deepavali holiday reduced campus footfall"),
    ("Christmas Day", "Festival", "Christmas", date(2026, 12, 25), date(2026, 12, 25), 0.60, "Winter vacation / public holiday"),
    ("Pongal Harvest Festival 2027", "Festival", "Pongal", date(2027, 1, 14), date(2027, 1, 16), 0.55, "Annual Pongal holiday window"),
    ("Tamil New Year 2027", "Festival", "Tamil New Year", date(2027, 4, 14), date(2027, 4, 14), 0.65, "Puthandu public holiday"),
]


def seed_reference_data(db: Session) -> None:
    """Seed structural reference data only (roles, initial admin, menu catalog, cost policies, festival calendar).
    Does NOT inject fake/random daily sales records.
    """
    settings = get_settings()

    role_defs = [
        ("admin", "Full system administration, user/role management, ML training, and data governance", {"all": True}),
        ("manager", "Canteen manager: forecasts, overrides, cost simulation, events, and reports", {"forecast": True, "override": True, "events": True, "reports": True}),
        ("operator", "Daily data entry, CSV upload, validation, and weather logging", {"data_entry": True, "csv_import": True}),
        ("viewer", "Read-only analytics and report viewing", {"read_only": True}),
    ]
    roles_by_name = {}
    for name, desc, perms in role_defs:
        role = db.query(Role).filter(Role.name == name).first()
        if not role:
            role = Role(name=name, description=desc, permissions_json=perms)
            db.add(role)
            db.flush()
        roles_by_name[name] = role

    admin_email_norm = settings.admin_email.strip().lower()
    admin_user = db.query(User).filter(User.email == admin_email_norm).first()
    if not admin_user:
        if settings.admin_password:
            admin_user = User(
                email=admin_email_norm,
                full_name=settings.admin_full_name,
                hashed_password=hash_password(settings.admin_password),
                role_id=roles_by_name["admin"].id,
                location="Chennai",
                is_active=True,
            )
            db.add(admin_user)
    elif settings.admin_password:
        # Repair unusable empty-password admin account created under blank dev env
        admin_user.hashed_password = hash_password(settings.admin_password)

    for code, name, cat, slot, pband, ucost, sprice, spen, wpen, shelf, perish in INDIAN_MENU_CATALOG:
        exists = db.query(MenuItem).filter(MenuItem.item_code == code).first()
        if not exists:
            db.add(
                MenuItem(
                    item_code=code,
                    name=name,
                    category=cat,
                    default_meal_slot=slot,
                    price_band=pband,
                    unit_cost_inr=ucost,
                    selling_price_inr=sprice,
                    shortage_penalty_inr=spen,
                    waste_penalty_inr=wpen,
                    shelf_life_hours=shelf,
                    is_perishable=perish,
                    is_active=True,
                )
            )

    for pcode, pname, pdesc, w_wt, s_wt, sl, z_val, is_def in COST_POLICIES:
        exists = db.query(CostPolicy).filter(CostPolicy.policy_code == pcode).first()
        if not exists:
            db.add(
                CostPolicy(
                    policy_code=pcode,
                    name=pname,
                    description=pdesc,
                    waste_cost_weight=w_wt,
                    shortage_penalty_weight=s_wt,
                    target_service_level=sl,
                    safety_stock_z=z_val,
                    is_default=is_def,
                )
            )

    for title, etype, fname, sdate, edate, mult, notes in INDIAN_FESTIVALS_2026_2027:
        exists = (
            db.query(Event)
            .filter(Event.title == title, Event.event_date == sdate)
            .first()
        )
        if not exists:
            db.add(
                Event(
                    title=title,
                    event_type=etype,
                    festival_name=fname,
                    event_date=sdate,
                    end_date=edate,
                    location="All",
                    demand_multiplier=mult,
                    is_active=True,
                    is_cancelled=False,
                    source="Indian Festival Calendar",
                    notes=notes,
                )
            )
    print("ADMIN EMAIL =", admin_email_norm)
    print("ADMIN USER EXISTS =", admin_user is not None)
    db.commit()
