from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.database import get_db
from app.models import AuditLog, User

router = APIRouter(prefix="/api/audit-logs", tags=["Audit Logs"])


@router.get("/")
def list_audit_logs(
    actor_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(require_roles("admin", "examiner")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if actor_type:
        q = q.filter(AuditLog.actor_type == actor_type)
    if status_filter:
        q = q.filter(AuditLog.status == status_filter)
    logs = q.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "actor_user_id": l.actor_user_id,
            "actor_agent_id": l.actor_agent_id,
            "actor_type": l.actor_type,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "status": l.status,
            "details": l.details,
            "ip_address": l.ip_address,
            "created_at": l.created_at,
        }
        for l in logs
    ]
