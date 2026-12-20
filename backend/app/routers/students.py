from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.deps import require_roles, serialize_user
from app.db.database import get_db
from app.models import Answer, SessionParticipant, User, VivaSession

router = APIRouter(prefix="/api/students", tags=["Students"])


@router.get("/")
def list_students(
    current_user: User = Depends(require_roles("admin", "examiner")),
    db: Session = Depends(get_db),
):
    students = db.query(User).filter(User.role == "student").order_by(User.full_name.asc()).all()
    return [serialize_user(s) for s in students]


@router.get("/my-sessions")
def get_my_viva_sessions(
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    participations = (
        db.query(SessionParticipant)
        .filter(SessionParticipant.student_id == current_user.id)
        .all()
    )
    results = []
    for p in participations:
        s: VivaSession = p.session
        answered_count = (
            db.query(Answer)
            .filter(Answer.session_id == s.id, Answer.student_id == current_user.id)
            .count()
        )
        results.append(
            {
                "participant_id": p.id,
                "session_id": s.id,
                "title": s.title,
                "subject": s.subject,
                "topic": s.topic,
                "description": s.description,
                "duration_minutes": s.duration_minutes,
                "extra_time_minutes": p.extra_time_minutes,
                "question_count": len(p.randomized_question_ids) or s.question_count,
                "answered_count": answered_count,
                "session_status": s.status,
                "participant_status": p.status,
                "require_dual_camera": s.require_dual_camera,
                "score": p.score,
                "joined_at": p.joined_at,
                "completed_at": p.completed_at,
            }
        )
    return results


@router.post("/consent")
def record_student_consent(
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    if not current_user.student_profile:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    current_user.student_profile.consent_given = True
    current_user.student_profile.consent_timestamp = datetime.now(timezone.utc)
    db.commit()
    return {"consent_given": True, "consent_timestamp": current_user.student_profile.consent_timestamp}
