from datetime import datetime, timezone
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.deps import require_roles, serialize_user
from app.core.security import hash_password
from app.db.database import get_db
from app.models import (
    AccessibilitySetting,
    AIAgent,
    AuditLog,
    ExaminerProfile,
    PermissionRequest,
    ProctoringEvent,
    StudentProfile,
    SystemSetting,
    User,
    VivaSession,
)
from app.schemas.schemas import AdminCreateUserRequest, SystemSettingUpdateRequest, UserUpdateRequest
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/api/users", tags=["Users & Admin"])


@router.get("/admin/overview")
def admin_dashboard_overview(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    total_students = db.query(User).filter(User.role == "student").count()
    total_examiners = db.query(User).filter(User.role == "examiner").count()
    active_sessions = db.query(VivaSession).filter(VivaSession.status == "active").count()
    completed_sessions = db.query(VivaSession).filter(VivaSession.status == "completed").count()
    suspicious_alerts = db.query(ProctoringEvent).filter(ProctoringEvent.is_exempted_by_accessibility == False).count()  # noqa: E712
    pending_alerts = db.query(ProctoringEvent).filter(ProctoringEvent.review_status == "pending", ProctoringEvent.is_exempted_by_accessibility == False).count()  # noqa: E712
    total_agents = db.query(AIAgent).count()
    active_agents = db.query(AIAgent).filter(AIAgent.status == "active").count()
    pending_permissions = db.query(PermissionRequest).filter(PermissionRequest.status == "pending").count()

    recent_audits = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(10).all()

    return {
        "stats": {
            "total_students": total_students,
            "total_examiners": total_examiners,
            "active_viva_sessions": active_sessions,
            "completed_sessions": completed_sessions,
            "suspicious_activity_alerts": suspicious_alerts,
            "pending_alerts": pending_alerts,
            "total_ai_agents": total_agents,
            "active_ai_agents": active_agents,
            "pending_permission_requests": pending_permissions,
        },
        "system_health": {
            "api_status": "healthy",
            "database_status": "connected",
            "websocket_hub": "online",
            "cv_engine": "opencv_ready",
        },
        "recent_activities": [
            {
                "id": a.id,
                "actor_type": a.actor_type,
                "action": a.action,
                "resource_type": a.resource_type,
                "status": a.status,
                "details": a.details,
                "created_at": a.created_at,
            }
            for a in recent_audits
        ],
    }


@router.get("/")
def list_users(
    role: str | None = Query(default=None),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    q = db.query(User)
    if role:
        q = q.filter(User.role == role)
    users = q.order_by(User.created_at.desc()).all()
    return [serialize_user(u) for u in users]


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminCreateUserRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    existing = db.query(User).filter(or_(User.email == payload.email, User.username == payload.username)).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email or username already exists.")

    user = User(
        email=payload.email,
        username=payload.username,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()

    year = datetime.now(timezone.utc).year
    suffix = str(uuid.uuid4())[:6].upper()
    if payload.role == "student":
        db.add(StudentProfile(user_id=user.id, student_code=f"STU-{year}-{suffix}", department=payload.department, semester=payload.semester))
        db.add(AccessibilitySetting(student_id=user.id, approval_status="approved"))
    elif payload.role == "examiner":
        db.add(ExaminerProfile(user_id=user.id, employee_id=f"EXM-{year}-{suffix}", department=payload.department, specialization=payload.specialization))

    db.commit()
    db.refresh(user)
    record_audit_log(db, "admin.create_user", "user", str(user.id), actor_user_id=current_user.id, details={"role": user.role})
    return serialize_user(user)


@router.patch("/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if user.student_profile:
        if payload.department is not None:
            user.student_profile.department = payload.department
        if payload.semester is not None:
            user.student_profile.semester = payload.semester
    if user.examiner_profile:
        if payload.department is not None:
            user.examiner_profile.department = payload.department
        if payload.specialization is not None:
            user.examiner_profile.specialization = payload.specialization
    db.commit()
    db.refresh(user)
    record_audit_log(db, "admin.update_user", "user", str(user.id), actor_user_id=current_user.id)
    return serialize_user(user)


@router.delete("/{user_id}")
def delete_user(
    user_id: int,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own active admin account.")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    db.delete(user)
    db.commit()
    record_audit_log(db, "admin.delete_user", "user", str(user_id), actor_user_id=current_user.id)
    return {"message": "User deleted."}


@router.get("/settings/system")
def get_system_settings(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    items = db.query(SystemSetting).order_by(SystemSetting.key.asc()).all()
    return [
        {
            "key": s.key,
            "value": s.value,
            "description": s.description,
            "updated_at": s.updated_at,
        }
        for s in items
    ]


@router.put("/settings/system/{key}")
def update_system_setting(
    key: str,
    payload: SystemSettingUpdateRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    item = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if not item:
        item = SystemSetting(key=key, value=payload.value, description=payload.description or "", updated_by=current_user.id)
        db.add(item)
    else:
        item.value = payload.value
        if payload.description is not None:
            item.description = payload.description
        item.updated_by = current_user.id
    db.commit()
    db.refresh(item)
    record_audit_log(db, "admin.update_system_setting", "system_setting", key, actor_user_id=current_user.id, details={"value": payload.value})
    return {"key": item.key, "value": item.value, "description": item.description, "updated_at": item.updated_at}
