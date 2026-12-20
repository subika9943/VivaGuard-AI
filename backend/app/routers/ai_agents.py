from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.database import get_db
from app.models import AIAgent, User
from app.schemas.schemas import AIAgentCreateRequest
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/api/ai-agents", tags=["PS3 AI Agents"])


@router.get("/")
def list_ai_agents(
    current_user: User = Depends(require_roles("admin", "examiner")),
    db: Session = Depends(get_db),
):
    agents = db.query(AIAgent).order_by(AIAgent.created_at.desc()).all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "agent_identifier": a.agent_identifier,
            "description": a.description,
            "agent_type": a.agent_type,
            "status": a.status,
            "last_active_at": a.last_active_at,
            "created_at": a.created_at,
            "permission_count": len(a.permissions),
        }
        for a in agents
    ]


@router.post("/", status_code=status.HTTP_201_CREATED)
def register_ai_agent(
    payload: AIAgentCreateRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    existing = db.query(AIAgent).filter(AIAgent.agent_identifier == payload.agent_identifier).first()
    if existing:
        raise HTTPException(status_code=400, detail="Agent identifier already exists.")

    agent = AIAgent(
        name=payload.name,
        agent_identifier=payload.agent_identifier,
        description=payload.description,
        agent_type=payload.agent_type,
        status="active",
        created_by=current_user.id,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    record_audit_log(
        db=db,
        action="ai_agent.register",
        resource_type="ai_agent",
        resource_id=str(agent.id),
        actor_user_id=current_user.id,
        details={"agent_identifier": agent.agent_identifier},
    )
    return {
        "id": agent.id,
        "name": agent.name,
        "agent_identifier": agent.agent_identifier,
        "agent_type": agent.agent_type,
        "status": agent.status,
    }


@router.patch("/{agent_id}/status")
def update_agent_status(
    agent_id: int,
    status_value: str,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if status_value not in ("active", "suspended", "revoked"):
        raise HTTPException(status_code=400, detail="Invalid agent status.")
    agent = db.query(AIAgent).filter(AIAgent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="AI agent not found.")
    agent.status = status_value
    db.commit()
    record_audit_log(
        db=db,
        action="ai_agent.status_change",
        resource_type="ai_agent",
        resource_id=str(agent.id),
        actor_user_id=current_user.id,
        details={"new_status": status_value},
    )
    return {"id": agent.id, "status": agent.status}
