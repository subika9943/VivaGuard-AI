from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.db.database import get_db
from app.models import AccessibilitySetting, SessionParticipant, User
from app.schemas.schemas import AccessibilityUpdateRequest
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/api/accessibility", tags=["Accessibility Accommodations"])


def _serialize_accessibility(item: AccessibilitySetting) -> dict:
    return {
        "id": item.id,
        "student_id": item.student_id,
        "student_name": item.student.full_name if item.student else "",
        "eye_contact_exemption": item.eye_contact_exemption,
        "head_movement_exemption": item.head_movement_exemption,
        "head_movement_tolerance": item.head_movement_tolerance,
        "extra_time_minutes": item.extra_time_minutes,
        "large_font_mode": item.large_font_mode,
        "high_contrast_mode": item.high_contrast_mode,
        "screen_reader_optimized": item.screen_reader_optimized,
        "keyboard_nav_enhanced": item.keyboard_nav_enhanced,
        "approval_status": item.approval_status,
        "approved_by": item.approved_by,
        "accommodation_notes": item.accommodation_notes,
        "updated_at": item.updated_at,
    }


@router.get("/me")
def get_my_accessibility(
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    item = db.query(AccessibilitySetting).filter(AccessibilitySetting.student_id == current_user.id).first()
    if not item:
        item = AccessibilitySetting(student_id=current_user.id, approval_status="approved")
        db.add(item)
        db.commit()
        db.refresh(item)
    return _serialize_accessibility(item)


@router.put("/me")
def update_my_ui_accessibility(
    payload: AccessibilityUpdateRequest,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    """Students can toggle UI accessibility (font, contrast, screen reader, keyboard nav) and request exam exemptions."""
    item = db.query(AccessibilitySetting).filter(AccessibilitySetting.student_id == current_user.id).first()
    if not item:
        item = AccessibilitySetting(student_id=current_user.id)
        db.add(item)

    # UI preferences take effect immediately
    for ui_field in ("large_font_mode", "high_contrast_mode", "screen_reader_optimized", "keyboard_nav_enhanced"):
        val = getattr(payload, ui_field)
        if val is not None:
            setattr(item, ui_field, val)

    # Proctoring exemptions or extra time requested by student require examiner/admin approval
    requested_exemption = False
    for exam_field in ("eye_contact_exemption", "head_movement_exemption", "extra_time_minutes", "accommodation_notes"):
        val = getattr(payload, exam_field)
        if val is not None:
            setattr(item, exam_field, val)
            if exam_field != "accommodation_notes":
                requested_exemption = True

    if requested_exemption:
        item.approval_status = "pending"

    db.commit()
    db.refresh(item)
    record_audit_log(
        db=db,
        action="accessibility.student_update",
        resource_type="accessibility_setting",
        resource_id=str(item.id),
        actor_user_id=current_user.id,
        details={"requested_exemption": requested_exemption},
    )
    return _serialize_accessibility(item)


@router.get("/")
def list_all_accessibility_settings(
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    items = db.query(AccessibilitySetting).all()
    return [_serialize_accessibility(i) for i in items]


@router.put("/student/{student_id}")
def examiner_update_accessibility(
    student_id: int,
    payload: AccessibilityUpdateRequest,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    student = db.query(User).filter(User.id == student_id, User.role == "student").first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    item = db.query(AccessibilitySetting).filter(AccessibilitySetting.student_id == student_id).first()
    if not item:
        item = AccessibilitySetting(student_id=student_id)
        db.add(item)

    for field in (
        "eye_contact_exemption",
        "head_movement_exemption",
        "head_movement_tolerance",
        "extra_time_minutes",
        "large_font_mode",
        "high_contrast_mode",
        "screen_reader_optimized",
        "keyboard_nav_enhanced",
        "approval_status",
        "accommodation_notes",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(item, field, val)

    if payload.approval_status is None:
        item.approval_status = "approved"
    item.approved_by = current_user.id

    # Propagate approved extra time to enrolled viva participants
    if item.approval_status == "approved":
        parts = db.query(SessionParticipant).filter(SessionParticipant.student_id == student_id).all()
        for p in parts:
            p.extra_time_minutes = item.extra_time_minutes

    db.commit()
    db.refresh(item)
    record_audit_log(
        db=db,
        action="accessibility.accommodation_updated",
        resource_type="accessibility_setting",
        resource_id=str(item.id),
        actor_user_id=current_user.id,
        details={
            "student_id": student_id,
            "approval_status": item.approval_status,
            "eye_contact_exemption": item.eye_contact_exemption,
            "head_movement_exemption": item.head_movement_exemption,
            "extra_time_minutes": item.extra_time_minutes,
        },
    )
    return _serialize_accessibility(item)
