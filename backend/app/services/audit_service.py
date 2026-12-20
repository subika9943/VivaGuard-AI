from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from app.models import AuditLog, Notification


def record_audit_log(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: str = "",
    status: str = "success",
    actor_user_id: Optional[int] = None,
    actor_agent_id: Optional[int] = None,
    actor_type: str = "user",
    details: Optional[Dict[str, Any]] = None,
    ip_address: str = "",
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_agent_id=actor_agent_id,
        actor_type=actor_type,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        status=status,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def create_notification(
    db: Session,
    user_id: int,
    title: str,
    message: str,
    notification_type: str = "info",
    link: str = "",
) -> Notification:
    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type,
        link=link,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return notif
