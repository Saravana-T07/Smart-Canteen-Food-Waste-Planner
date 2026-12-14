from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.tables import AuditLog, Role, User
from app.services.audit import log_audit


router = APIRouter(prefix="/auth", tags=["Module 1: Authentication & RBAC"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=4)

    @field_validator("email", mode="before")
    @classmethod
    def _clean_email(cls, v):
        return v.strip().lower() if isinstance(v, str) else v


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=6)
    role_name: str = Field(default="operator")
    location: str = Field(default="Chennai")

    @field_validator("email", mode="before")
    @classmethod
    def _clean_email(cls, v):
        return v.strip().lower() if isinstance(v, str) else v


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    role_name: Optional[str] = None
    location: Optional[str] = None
    is_active: Optional[bool] = None


class RoleCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    description: str = ""
    permissions_json: dict = Field(default_factory=dict)


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.email == payload.email.lower().strip())
        .first()
    )
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    role_name = user.role.name if user.role else "viewer"
    token = create_access_token(subject=user.email, role=role_name, user_id=user.id)

    log_audit(
        db,
        action="USER_LOGIN",
        entity_type="users",
        entity_id=str(user.id),
        user_id=user.id,
        details={"email": user.email, "role": role_name},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": role_name,
            "location": user.location,
        },
    }


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role.name if current_user.role else "viewer",
        "location": current_user.location,
        "is_active": current_user.is_active,
        "last_login_at": current_user.last_login_at.isoformat() if current_user.last_login_at else None,
    }


@router.get("/roles")
def list_roles(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    roles = db.query(Role).order_by(Role.id.asc()).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "description": r.description,
            "permissions_json": r.permissions_json,
        }
        for r in roles
    ]


@router.post("/roles", status_code=status.HTTP_201_CREATED)
def create_role(
    payload: RoleCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    existing = db.query(Role).filter(Role.name == payload.name.lower().strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Role already exists.")
    role = Role(
        name=payload.name.lower().strip(),
        description=payload.description,
        permissions_json=payload.permissions_json,
    )
    db.add(role)
    db.flush()
    log_audit(
        db,
        action="ROLE_CREATED",
        entity_type="roles",
        entity_id=str(role.id),
        user_id=current_user.id,
        details={"role_name": role.name},
    )
    db.commit()
    return {"id": role.id, "name": role.name, "description": role.description}


@router.get("/users")
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    users = db.query(User).options(joinedload(User.role)).order_by(User.id.asc()).all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role.name if u.role else "viewer",
            "location": u.location,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat(),
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        }
        for u in users
    ]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email is already registered.")
    role = db.query(Role).filter(Role.name == payload.role_name.lower().strip()).first()
    if not role:
        raise HTTPException(status_code=404, detail=f"Role '{payload.role_name}' not found.")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=role.id,
        location=payload.location,
        is_active=True,
    )
    db.add(user)
    db.flush()
    log_audit(
        db,
        action="USER_CREATED",
        entity_type="users",
        entity_id=str(user.id),
        user_id=current_user.id,
        details={"email": email, "role": role.name},
    )
    db.commit()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": role.name,
        "location": user.location,
        "is_active": user.is_active,
    }


@router.patch("/users/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    user = db.query(User).options(joinedload(User.role)).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.location is not None:
        user.location = payload.location
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.role_name is not None:
        role = db.query(Role).filter(Role.name == payload.role_name.lower().strip()).first()
        if not role:
            raise HTTPException(status_code=404, detail=f"Role '{payload.role_name}' not found.")
        user.role_id = role.id

    log_audit(
        db,
        action="USER_UPDATED",
        entity_type="users",
        entity_id=str(user.id),
        user_id=current_user.id,
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.name if user.role else "viewer",
        "location": user.location,
        "is_active": user.is_active,
    }


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = 80,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    logs = (
        db.query(AuditLog)
        .options(joinedload(AuditLog.user))
        .order_by(AuditLog.created_at.desc())
        .limit(min(limit, 200))
        .all()
    )
    return [
        {
            "id": l.id,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "user_email": l.user.email if l.user else "system",
            "details": l.details_json,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
