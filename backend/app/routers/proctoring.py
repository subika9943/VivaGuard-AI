
from datetime import datetime, timezone, timedelta
import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.db.database import get_db
from app.models import (
    AIAgent,
    AccessibilitySetting,
    CameraSession,
    ProctoringEvent,
    User,
)
from app.permissions.engine import permission_manager
from app.schemas.schemas import (
    AnalyzeFrameRequest,
    ReviewProctoringEventRequest,
)
from app.services.audit_service import record_audit_log
from app.vision.detector import vision_engine
from app.websocket.manager import ws_manager

router = APIRouter(
    prefix="/api/proctoring",
    tags=["AI Computer Vision & Proctoring"],
)

logger = logging.getLogger(__name__)

# Prevent repeated alerts for the same secondary-camera incident.
DUPLICATE_ALERT_WINDOW_SECONDS = 30


def get_finding_confidence(finding):
    metadata = finding.metadata or {}

    value = metadata.get(
        "confidence",
        metadata.get("score", 0.0),
    )

    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


def is_duplicate_secondary_face_alert(
    db: Session,
    session_id: int,
    student_id: int,
    camera_source: str,
    event_type: str,
) -> bool:
    """
    Suppress repeated multiple_faces alerts from the secondary camera
    within a short time window.
    """

    if camera_source != "secondary" or event_type != "multiple_faces":
        return False

    cutoff_time = (
        datetime.now(timezone.utc)
        - timedelta(seconds=DUPLICATE_ALERT_WINDOW_SECONDS)
    )

    existing_event = (
        db.query(ProctoringEvent.id)
        .filter(
            ProctoringEvent.session_id == session_id,
            ProctoringEvent.student_id == student_id,
            ProctoringEvent.camera_source == "secondary",
            ProctoringEvent.event_type == "multiple_faces",
            ProctoringEvent.created_at >= cutoff_time,
            ProctoringEvent.is_exempted_by_accessibility == False,
        )
        .first()
    )

    return existing_event is not None


@router.get("/capabilities")
def get_vision_capabilities(
    current_user: User = Depends(get_current_user),
):
    return vision_engine.capabilities()


async def run_proctoring_analysis(
    db: Session,
    session_id: int,
    student_id: int,
    student_name: str,
    camera_source: str,
    frame_base64: str | None = None,
    demo_scenario: str | None = None,
    requested_by_user_id: int | None = None,
):
    """Run vision analysis, enforce accessibility exemptions and PS3 gates."""

    acc = (
        db.query(AccessibilitySetting)
        .filter(AccessibilitySetting.student_id == student_id)
        .first()
    )

    eye_exempt = bool(
        acc
        and acc.approval_status == "approved"
        and acc.eye_contact_exemption
    )

    head_exempt = bool(
        acc
        and acc.approval_status == "approved"
        and acc.head_movement_exemption
    )

    result = vision_engine.analyze_frame(
        frame_base64=frame_base64,
        camera_source=camera_source,
        demo_scenario=demo_scenario,
        session_id=session_id,
        student_id=student_id,
    )

    if result.diagnostics.get("error"):
        logger.error(
            "Proctoring vision analysis error "
            "(session=%s, student=%s, camera=%s): %s",
            session_id,
            student_id,
            camera_source,
            result.diagnostics["error"],
        )

    recorded_events = []
    exempted_events = []
    cv_agent = None
    duplicate_events_suppressed = []

    if result.findings:
        cv_agent = (
            db.query(AIAgent)
            .filter(AIAgent.agent_type == "proctoring_cv")
            .first()
        )

    for finding in result.findings:
        confidence = get_finding_confidence(finding)

        is_exempted = False

        if finding.event_type == "eye_gaze_deviation" and eye_exempt:
            is_exempted = True

        if finding.event_type in (
            "unusual_head_movement",
            "head_movement",
        ) and head_exempt:
            is_exempted = True

        if is_exempted:
            exempted_events.append(finding.event_type)

            ev = ProctoringEvent(
                session_id=session_id,
                student_id=student_id,
                camera_source=camera_source,
                event_type=finding.event_type,
                severity="low",
                confidence=confidence,
                description=(
                    "[EXEMPTED BY ACCESSIBILITY] "
                    + finding.description
                ),
                metadata_json={
                    **(finding.metadata or {}),
                    "engine": result.engine_used,
                    "is_demo": result.is_demo,
                },
                is_exempted_by_accessibility=True,
                review_status="dismissed",
                examiner_decision=(
                    "Exempted automatically via approved "
                    "Accessibility Accommodation."
                ),
            )

            db.add(ev)
            continue

        # Suppress repeated secondary-camera multiple-face alerts.
        if is_duplicate_secondary_face_alert(
            db=db,
            session_id=session_id,
            student_id=student_id,
            camera_source=camera_source,
            event_type=finding.event_type,
        ):
            duplicate_events_suppressed.append(finding.event_type)

            logger.info(
                "Duplicate proctoring alert suppressed "
                "(session=%s, student=%s, camera=%s, event=%s)",
                session_id,
                student_id,
                camera_source,
                finding.event_type,
            )
            continue

        if cv_agent:
            perm = permission_manager.submit_agent_action(
                db=db,
                agent=cv_agent,
                resource="proctoring_events",
                action="flag",
                justification=(
                    f"Flag {finding.event_type} "
                    "for human examiner review."
                ),
                payload_summary={
                    "session_id": session_id,
                    "event_type": finding.event_type,
                },
                requested_by_user_id=requested_by_user_id,
            )

            if not perm["executed"]:
                logger.warning(
                    "Proctoring event blocked by permission manager: %s",
                    finding.event_type,
                )
                continue

        ev = ProctoringEvent(
            session_id=session_id,
            student_id=student_id,
            camera_source=camera_source,
            event_type=finding.event_type,
            severity=finding.severity,
            confidence=confidence,
            description=finding.description,
            metadata_json={
                **(finding.metadata or {}),
                "engine": result.engine_used,
                "is_demo": result.is_demo,
            },
            is_exempted_by_accessibility=False,
            review_status="pending",
        )

        db.add(ev)
        db.flush()

        recorded_events.append(
            {
                "id": ev.id,
                "session_id": ev.session_id,
                "student_id": ev.student_id,
                "student_name": student_name,
                "camera_source": ev.camera_source,
                "event_type": ev.event_type,
                "severity": ev.severity,
                "confidence": ev.confidence,
                "description": ev.description,
                "review_status": ev.review_status,
                "created_at": (
                    ev.created_at.isoformat()
                    if ev.created_at
                    else None
                ),
            }
        )

    db.commit()

    for event_dict in recorded_events:
        await ws_manager.broadcast_event(
            str(session_id),
            {
                "event": "proctoring_alert",
                **event_dict,
            },
        )

    return {
        "engine_used": result.engine_used,
        "is_demo": result.is_demo,
        "faces_detected": result.faces_detected,
        "brightness": result.brightness,
        "sharpness": result.sharpness,
        "head_offset_x": result.head_offset_x,
        "head_offset_y": result.head_offset_y,
        "recorded_events": recorded_events,
        "exempted_by_accessibility": exempted_events,
        "duplicate_events_suppressed": duplicate_events_suppressed,
        "diagnostics": result.diagnostics,
    }


@router.post("/analyze-frame")
async def analyze_camera_frame(
    payload: AnalyzeFrameRequest,
    current_user: User = Depends(
        require_roles("student", "examiner", "admin")
    ),
    db: Session = Depends(get_db),
):
    target_student_id = current_user.id

    if current_user.role == "student":
        cam = (
            db.query(CameraSession)
            .filter(
                CameraSession.session_id == payload.session_id,
                CameraSession.student_id == current_user.id,
            )
            .first()
        )

        consent_ok = bool(
            cam
            and (
                (
                    payload.camera_source == "primary"
                    and cam.primary_consent
                )
                or (
                    payload.camera_source == "secondary"
                    and cam.secondary_consent
                )
            )
        )

        if not consent_ok and not payload.demo_scenario:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Camera consent is required before "
                    "AI frame analysis can run."
                ),
            )

    return await run_proctoring_analysis(
        db=db,
        session_id=payload.session_id,
        student_id=target_student_id,
        student_name=current_user.full_name,
        camera_source=payload.camera_source,
        frame_base64=payload.frame_base64,
        demo_scenario=payload.demo_scenario,
        requested_by_user_id=current_user.id,
    )


@router.get("/events")
def list_proctoring_events(
    session_id: int | None = Query(default=None),
    include_exempted: bool = Query(default=False),
    current_user: User = Depends(
        require_roles("examiner", "admin")
    ),
    db: Session = Depends(get_db),
):
    q = db.query(ProctoringEvent)

    if session_id is not None:
        q = q.filter(
            ProctoringEvent.session_id == session_id
        )

    if not include_exempted:
        q = q.filter(
            ProctoringEvent.is_exempted_by_accessibility == False
        )  # noqa: E712

    events = (
        q.order_by(ProctoringEvent.created_at.desc())
        .limit(200)
        .all()
    )

    return [
        {
            "id": e.id,
            "session_id": e.session_id,
            "student_id": e.student_id,
            "student_name": (
                e.student.full_name if e.student else ""
            ),
            "camera_source": e.camera_source,
            "event_type": e.event_type,
            "severity": e.severity,
            "confidence": e.confidence,
            "description": e.description,
            "metadata_json": e.metadata_json,
            "is_exempted_by_accessibility": (
                e.is_exempted_by_accessibility
            ),
            "review_status": e.review_status,
            "examiner_decision": e.examiner_decision,
            "reviewed_at": e.reviewed_at,
            "created_at": e.created_at,
        }
        for e in events
    ]


@router.patch("/events/{event_id}/review")
async def review_proctoring_event(
    event_id: int,
    payload: ReviewProctoringEventRequest,
    current_user: User = Depends(
        require_roles("examiner", "admin")
    ),
    db: Session = Depends(get_db),
):
    ev = (
        db.query(ProctoringEvent)
        .filter(ProctoringEvent.id == event_id)
        .first()
    )

    if not ev:
        raise HTTPException(
            status_code=404,
            detail="Proctoring event not found.",
        )

    ev.review_status = payload.review_status
    ev.examiner_decision = payload.examiner_decision
    ev.reviewed_by = current_user.id
    ev.reviewed_at = datetime.now(timezone.utc)

    db.commit()

    record_audit_log(
        db=db,
        action="proctoring.human_review",
        resource_type="proctoring_event",
        resource_id=str(ev.id),
        actor_user_id=current_user.id,
        details={
            "review_status": ev.review_status,
            "decision": ev.examiner_decision,
        },
    )

    await ws_manager.broadcast_event(
        str(ev.session_id),
        {
            "event": "examiner_intervention",
            "event_id": ev.id,
            "session_id": ev.session_id,
            "review_status": ev.review_status,
            "examiner_decision": ev.examiner_decision,
        },
    )

    return {
        "id": ev.id,
        "review_status": ev.review_status,
        "examiner_decision": ev.examiner_decision,
    }
