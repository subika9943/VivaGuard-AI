
from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, serialize_user
from app.core.rate_limit import rate_limit_auth
from app.core.security import create_access_token, hash_password, verify_password
from app.db.database import get_db
from app.models import AccessibilitySetting, StudentProfile, User
from app.schemas.schemas import (
    LoginRequest,
    RegisterStudentRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
settings = get_settings()


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_auth)],
)
def register_student(
    payload: RegisterStudentRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    existing = db.query(User).filter(
        or_(
            User.email == payload.email,
            User.username == payload.username,
        )
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email or username is already registered.",
        )

    existing_roll = db.query(StudentProfile).filter(
        StudentProfile.student_code == payload.roll_number
    ).first()

    if existing_roll:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Roll number is already registered.",
        )

    try:
        user = User(
            email=payload.email,
            username=payload.username,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name,
            role="student",
            is_active=True,
        )

        db.add(user)
        db.flush()

        db.add(
            StudentProfile(
                user_id=user.id,
                student_code=payload.roll_number,
                degree=payload.degree,
                department=payload.department,
                semester=payload.semester,
            )
        )

        db.add(
            AccessibilitySetting(
                student_id=user.id,
                approval_status="approved",
            )
        )

        db.commit()
        db.refresh(user)

        record_audit_log(
            db=db,
            action="auth.register_student",
            resource_type="user",
            resource_id=str(user.id),
            actor_user_id=user.id,
            ip_address=request.client.host if request.client else "",
        )

        return serialize_user(user)

    except Exception:
        db.rollback()
        raise


@router.post(
    "/login",
    response_model=dict,
    dependencies=[Depends(rate_limit_auth)],
)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    identifier = payload.identifier.strip()

    user = (
        db.query(User)
        .filter(
            or_(
                User.email == identifier,
                User.username == identifier,
            )
        )
        .first()
    )

    if not user or not verify_password(
        payload.password,
        user.hashed_password,
    ):
        record_audit_log(
            db=db,
            action="auth.login_failed",
            resource_type="user",
            resource_id=identifier,
            status="denied",
            actor_type="system",
            ip_address=request.client.host if request.client else "",
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    token = create_access_token(
        subject=str(user.id),
        role=user.role,
    )

    record_audit_log(
        db=db,
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        ip_address=request.client.host if request.client else "",
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        "user": serialize_user(user),
    }


@router.get("/me")
def get_me(
    current_user: User = Depends(get_current_user),
):
    return serialize_user(current_user)


@router.put("/me")
def update_my_profile(
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name

    if current_user.student_profile:
        if payload.department is not None:
            current_user.student_profile.department = payload.department

        if payload.semester is not None:
            current_user.student_profile.semester = payload.semester

    if current_user.examiner_profile:
        if payload.department is not None:
            current_user.examiner_profile.department = payload.department

        if payload.specialization is not None:
            current_user.examiner_profile.specialization = payload.specialization

    db.commit()
    db.refresh(current_user)

    return serialize_user(current_user)


@router.post("/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record_audit_log(
        db=db,
        action="auth.logout",
        resource_type="user",
        resource_id=str(current_user.id),
        actor_user_id=current_user.id,
        ip_address=request.client.host if request.client else "",
    )

    return {"message": "Logged out successfully."}
