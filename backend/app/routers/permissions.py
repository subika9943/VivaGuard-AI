from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.database import get_db
from app.models import AIAgent, AgentPermission, PermissionRequest, User
from app.permissions.engine import permission_manager
from app.schemas.schemas import AgentActionRequest, AgentPolicyUpsertRequest, PermissionDecisionRequest
from app.services.audit_service import record_audit_log
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/api/permissions", tags=["PS3 Agent Permissions"])


@router.get("/policies")
def list_agent_policies(
    agent_id: int | None = Query(default=None),
    current_user: User = Depends(require_roles("admin", "examiner")),
    db: Session = Depends(get_db),
):
    q = db.query(AgentPermission)
    if agent_id is not None:
        q = q.filter(AgentPermission.agent_id == agent_id)
    perms = q.order_by(AgentPermission.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "agent_id": p.agent_id,
            "agent_name": p.agent.name if p.agent else "",
            "resource": p.resource,
            "action": p.action,
            "policy": p.policy,
            "scope_constraints": p.scope_constraints,
            "expires_at": p.expires_at,
            "is_active": p.is_active,
            "created_at": p.created_at,
        }
        for p in perms
    ]


@router.put("/policies/{agent_id}")
def upsert_agent_policy(
    agent_id: int,
    payload: AgentPolicyUpsertRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    agent = db.query(AIAgent).filter(AIAgent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="AI agent not found.")

    perm = (
        db.query(AgentPermission)
        .filter(
            AgentPermission.agent_id == agent_id,
            AgentPermission.resource == payload.resource,
            AgentPermission.action == payload.action,
        )
        .first()
    )
    expires_at = (
        datetime.now(timezone.utc) + timedelta(hours=payload.expires_hours)
        if payload.expires_hours
        else None
    )
    if perm:
        perm.policy = payload.policy
        perm.scope_constraints = payload.scope_constraints
        perm.expires_at = expires_at
        perm.is_active = True
        perm.granted_by = current_user.id
    else:
        perm = AgentPermission(
            agent_id=agent_id,
            resource=payload.resource,
            action=payload.action,
            policy=payload.policy,
            scope_constraints=payload.scope_constraints,
            expires_at=expires_at,
            granted_by=current_user.id,
            is_active=True,
        )
        db.add(perm)

    db.commit()
    db.refresh(perm)
    record_audit_log(
        db=db,
        action="permissions.policy_upsert",
        resource_type="agent_permission",
        resource_id=str(perm.id),
        actor_user_id=current_user.id,
        actor_agent_id=agent_id,
        details={"resource": payload.resource, "action": payload.action, "policy": payload.policy},
    )
    return {"id": perm.id, "agent_id": perm.agent_id, "resource": perm.resource, "action": perm.action, "policy": perm.policy}


@router.post("/execute")
async def execute_agent_action(
    payload: AgentActionRequest,
    current_user: User = Depends(require_roles("admin", "examiner")),
    db: Session = Depends(get_db),
):
    """
    Validates an AI agent action through the PS3 Permission Control Layer.
    Never allows bypassing policy enforcement.
    """
    agent = db.query(AIAgent).filter(AIAgent.id == payload.agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="AI agent not found.")

    result = permission_manager.submit_agent_action(
        db=db,
        agent=agent,
        resource=payload.resource,
        action=payload.action,
        justification=payload.justification,
        payload_summary=payload.payload_summary,
        requested_by_user_id=current_user.id,
    )

    if result["decision"] == "require_approval":
        await ws_manager.broadcast_event(
            "global",
            {
                "event": "permission_requested",
                "request_id": result["request_id"],
                "agent_name": agent.name,
                "resource": payload.resource,
                "action": payload.action,
            },
        )
    return result


@router.get("/requests")
def list_permission_requests(
    status_filter: str | None = Query(default=None),
    current_user: User = Depends(require_roles("admin", "examiner")),
    db: Session = Depends(get_db),
):
    q = db.query(PermissionRequest)
    if status_filter:
        q = q.filter(PermissionRequest.status == status_filter)
    reqs = q.order_by(PermissionRequest.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "agent_id": r.agent_id,
            "agent_name": r.agent.name if r.agent else "",
            "agent_identifier": r.agent.agent_identifier if r.agent else "",
            "resource": r.resource,
            "action": r.action,
            "justification": r.justification,
            "payload_summary": r.payload_summary,
            "status": r.status,
            "decision_reason": r.decision_reason,
            "expires_at": r.expires_at,
            "created_at": r.created_at,
            "reviewed_at": r.reviewed_at,
        }
        for r in reqs
    ]


@router.post("/requests/{request_id}/decision")
async def decide_permission_request(
    request_id: int,
    payload: PermissionDecisionRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    req = db.query(PermissionRequest).filter(PermissionRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Permission request not found.")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail=f"Request already resolved as '{req.status}'.")

    updated = permission_manager.review_permission_request(
        db=db,
        req=req,
        admin_user=current_user,
        decision=payload.decision,
        decision_reason=payload.decision_reason,
        grant_hours=payload.grant_hours or 24,
    )
    await ws_manager.broadcast_event(
        "global",
        {
            "event": "permission_decided",
            "request_id": updated.id,
            "decision": updated.status,
            "resource": updated.resource,
            "action": updated.action,
        },
    )
    return {
        "id": updated.id,
        "status": updated.status,
        "decision_reason": updated.decision_reason,
        "reviewed_at": updated.reviewed_at,
    }
