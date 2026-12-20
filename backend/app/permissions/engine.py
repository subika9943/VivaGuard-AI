from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple
from sqlalchemy.orm import Session

from app.models import AIAgent, AgentPermission, PermissionRequest, User
from app.services.audit_service import create_notification, record_audit_log


class AgentPermissionManager:
    """
    PS3 Autonomous AI Agent Safety & Permission Control Layer.
    Every agent action must pass through validate_and_execute / check_permission.
    Policies: allow | deny | require_approval.
    """

    def check_permission(
        self,
        db: Session,
        agent: AIAgent,
        resource: str,
        action: str,
    ) -> Tuple[str, Optional[AgentPermission], str]:
        if agent.status != "active":
            return "deny", None, f"Agent '{agent.name}' is currently '{agent.status}'."

        now = datetime.now(timezone.utc)
        perm = (
            db.query(AgentPermission)
            .filter(
                AgentPermission.agent_id == agent.id,
                AgentPermission.resource == resource,
                AgentPermission.action == action,
                AgentPermission.is_active == True,  # noqa: E712
            )
            .first()
        )

        if not perm:
            return "require_approval", None, "No explicit permission rule found; human approval required by default-safe policy."

        if perm.expires_at:
            exp = perm.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp < now:
                perm.is_active = False
                db.commit()
                return "require_approval", perm, "Existing permission has expired; re-approval required."

        return perm.policy, perm, f"Matched active policy '{perm.policy}' for {resource}:{action}."

    def submit_agent_action(
        self,
        db: Session,
        agent: AIAgent,
        resource: str,
        action: str,
        justification: str,
        payload_summary: Dict[str, Any],
        requested_by_user_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        policy, perm, reason = self.check_permission(db, agent, resource, action)

        agent.last_active_at = now
        db.commit()

        if policy == "allow":
            record_audit_log(
                db=db,
                action=f"agent.execute.{resource}.{action}",
                resource_type=resource,
                resource_id=str(payload_summary.get("session_id", "")),
                status="success",
                actor_agent_id=agent.id,
                actor_user_id=requested_by_user_id,
                actor_type="agent",
                details={
                    "agent_identifier": agent.agent_identifier,
                    "justification": justification,
                    "scope_constraints": perm.scope_constraints if perm else {},
                    "payload_summary": payload_summary,
                },
            )
            return {
                "decision": "allowed",
                "policy": "allow",
                "reason": reason,
                "executed": True,
                "request_id": None,
            }

        if policy == "deny":
            record_audit_log(
                db=db,
                action=f"agent.blocked.{resource}.{action}",
                resource_type=resource,
                resource_id=str(payload_summary.get("session_id", "")),
                status="denied",
                actor_agent_id=agent.id,
                actor_user_id=requested_by_user_id,
                actor_type="agent",
                details={
                    "agent_identifier": agent.agent_identifier,
                    "justification": justification,
                    "reason": reason,
                },
            )
            return {
                "decision": "denied",
                "policy": "deny",
                "reason": reason,
                "executed": False,
                "request_id": None,
            }

        # Policy is require_approval -> create human approval request and notify admins
        req = PermissionRequest(
            agent_id=agent.id,
            resource=resource,
            action=action,
            justification=justification,
            payload_summary=payload_summary,
            status="pending",
            requested_by_user_id=requested_by_user_id,
            expires_at=now + timedelta(hours=24),
        )
        db.add(req)
        db.commit()
        db.refresh(req)

        record_audit_log(
            db=db,
            action=f"agent.request_approval.{resource}.{action}",
            resource_type=resource,
            resource_id=str(req.id),
            status="pending",
            actor_agent_id=agent.id,
            actor_user_id=requested_by_user_id,
            actor_type="agent",
            details={"justification": justification, "reason": reason},
        )

        admins = db.query(User).filter(User.role == "admin", User.is_active == True).all()  # noqa: E712
        for adm in admins:
            create_notification(
                db=db,
                user_id=adm.id,
                title=f"AI Agent Approval Required: {agent.name}",
                message=f"Requested {action} on {resource}: {justification}",
                notification_type="permission",
                link="/admin/permissions",
            )

        return {
            "decision": "require_approval",
            "policy": "require_approval",
            "reason": reason,
            "executed": False,
            "request_id": req.id,
        }

    def review_permission_request(
        self,
        db: Session,
        req: PermissionRequest,
        admin_user: User,
        decision: str,
        decision_reason: str = "",
        grant_hours: int = 24,
    ) -> PermissionRequest:
        now = datetime.now(timezone.utc)
        req.status = decision
        req.reviewed_by = admin_user.id
        req.decision_reason = decision_reason
        req.reviewed_at = now

        if decision == "approved":
            existing_perm = (
                db.query(AgentPermission)
                .filter(
                    AgentPermission.agent_id == req.agent_id,
                    AgentPermission.resource == req.resource,
                    AgentPermission.action == req.action,
                )
                .first()
            )
            expires_at = now + timedelta(hours=grant_hours or 24)
            if existing_perm:
                existing_perm.policy = "allow"
                existing_perm.is_active = True
                existing_perm.expires_at = expires_at
                existing_perm.granted_by = admin_user.id
            else:
                db.add(
                    AgentPermission(
                        agent_id=req.agent_id,
                        resource=req.resource,
                        action=req.action,
                        policy="allow",
                        scope_constraints={"approved_via_request_id": req.id},
                        expires_at=expires_at,
                        granted_by=admin_user.id,
                        is_active=True,
                    )
                )

        db.commit()
        db.refresh(req)

        record_audit_log(
            db=db,
            action=f"permission_request.{decision}",
            resource_type=req.resource,
            resource_id=str(req.id),
            status="success" if decision == "approved" else "denied",
            actor_user_id=admin_user.id,
            actor_agent_id=req.agent_id,
            actor_type="user",
            details={"decision_reason": decision_reason, "action": req.action},
        )
        return req


permission_manager = AgentPermissionManager()
