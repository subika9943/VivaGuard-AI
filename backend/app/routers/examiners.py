from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import require_roles, serialize_user
from app.db.database import get_db
from app.models import ProctoringEvent, SessionParticipant, User, VivaSession

router = APIRouter(prefix="/api/examiners", tags=["Examiners"])


@router.get("/")
def list_examiners(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    examiners = db.query(User).filter(User.role == "examiner").order_by(User.full_name.asc()).all()
    return [serialize_user(e) for e in examiners]


@router.get("/overview")
def examiner_overview(
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    q = db.query(VivaSession)
    if current_user.role == "examiner":
        q = q.filter(VivaSession.examiner_id == current_user.id)
    sessions = q.all()
    session_ids = [s.id for s in sessions]

    total_participants = (
        db.query(SessionParticipant).filter(SessionParticipant.session_id.in_(session_ids)).count()
        if session_ids
        else 0
    )
    pending_alerts = (
        db.query(ProctoringEvent)
        .filter(
            ProctoringEvent.session_id.in_(session_ids),
            ProctoringEvent.review_status == "pending",
            ProctoringEvent.is_exempted_by_accessibility == False,  # noqa: E712
        )
        .count()
        if session_ids
        else 0
    )
    return {
        "total_sessions": len(sessions),
        "active_sessions": sum(1 for s in sessions if s.status == "active"),
        "scheduled_sessions": sum(1 for s in sessions if s.status == "scheduled"),
        "completed_sessions": sum(1 for s in sessions if s.status == "completed"),
        "total_participants": total_participants,
        "pending_alerts": pending_alerts,
    }
