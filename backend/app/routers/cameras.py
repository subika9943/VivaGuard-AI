
import base64
from datetime import datetime, timezone
import io
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
import qrcode

from app.core.config import get_settings
from app.core.deps import get_current_user, require_roles
from app.core.security import generate_pairing_token
from app.db.database import get_db
from app.models import CameraSession, ProctoringEvent, User, VivaSession
from app.routers.proctoring import run_proctoring_analysis
from app.schemas.schemas import (
    CameraConsentRequest,
    CameraHeartbeatRequest,
    MobileAnalyzeFrameRequest,
)
from app.websocket.manager import ws_manager

router = APIRouter(
    prefix="/api/cameras",
    tags=["Dual Cameras & QR Pairing"],
)

settings = get_settings()


def _is_localhost_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()

        return hostname in {
            "localhost",
            "127.0.0.1",
            "::1",
            "0.0.0.0",
        }
    except Exception:
        return True


def _get_public_frontend_url(origin_url: str | None = None) -> str | None:
    """
    Return a public HTTPS frontend URL for mobile pairing.

    Localhost is never placed in a mobile QR code.
    If no public HTTPS URL is configured, return None.
    Camera pairing itself can still work for the laptop webcam.
    """

    candidate = (origin_url or "").strip().rstrip("/")

    if candidate:
        parsed = urlparse(candidate)

        if (
            parsed.scheme == "https"
            and parsed.netloc
            and not _is_localhost_url(candidate)
        ):
            return candidate

    configured_url = (
        getattr(settings, "FRONTEND_PUBLIC_URL", "") or ""
    ).strip().rstrip("/")

    if not configured_url:
        return None

    parsed = urlparse(configured_url)

    if (
        parsed.scheme == "https"
        and parsed.netloc
        and not _is_localhost_url(configured_url)
    ):
        return configured_url

    return None


def _make_qr_data_url(url: str) -> str:
    qr = qrcode.QRCode(
        version=1,
        box_size=8,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)

    img = qr.make_image(
        fill_color="black",
        back_color="white",
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG")

    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    return f"data:image/png;base64,{b64}"


@router.get("/session/{session_id}/pairing")
def get_or_create_camera_pairing(
    session_id: int,
    origin_url: str | None = Query(default=None),
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    session = (
        db.query(VivaSession)
        .filter(VivaSession.id == session_id)
        .first()
    )

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Viva session not found.",
        )

    cam = (
        db.query(CameraSession)
        .filter(
            CameraSession.session_id == session_id,
            CameraSession.student_id == current_user.id,
        )
        .first()
    )

    if not cam:
        cam = CameraSession(
            session_id=session_id,
            student_id=current_user.id,
            pairing_token=generate_pairing_token(),
        )
        db.add(cam)
        db.commit()
        db.refresh(cam)

    # A missing public URL must not prevent primary webcam pairing.
    base_frontend = _get_public_frontend_url(origin_url)

    pair_url = None
    qr_data_url = None

    if base_frontend:
        pair_url = (
            f"{base_frontend}/mobile-camera/{cam.pairing_token}"
        )
        qr_data_url = _make_qr_data_url(pair_url)

    return {
        "camera_session_id": cam.id,
        "session_id": cam.session_id,
        "student_id": cam.student_id,
        "pairing_token": cam.pairing_token,
        "pair_url": pair_url,
        "qr_code_data_url": qr_data_url,
        "qr_available": bool(qr_data_url),
        "primary_status": cam.primary_status,
        "secondary_status": cam.secondary_status,
        "primary_consent": cam.primary_consent,
        "secondary_consent": cam.secondary_consent,
        "disconnection_count": cam.disconnection_count,
    }


@router.get("/pair/{pairing_token}")
def verify_pairing_token(
    pairing_token: str,
    db: Session = Depends(get_db),
):
    cam = (
        db.query(CameraSession)
        .filter(CameraSession.pairing_token == pairing_token)
        .first()
    )

    if not cam:
        raise HTTPException(
            status_code=404,
            detail="Invalid or expired mobile pairing token.",
        )

    return {
        "session_id": cam.session_id,
        "session_title": cam.session.title if cam.session else "",
        "student_id": cam.student_id,
        "student_name": cam.student.full_name if cam.student else "",
        "pairing_token": cam.pairing_token,
        "secondary_status": cam.secondary_status,
        "secondary_consent": cam.secondary_consent,
    }


@router.post("/pair/{pairing_token}/consent")
def mobile_secondary_consent(
    pairing_token: str,
    payload: CameraConsentRequest,
    db: Session = Depends(get_db),
):
    cam = (
        db.query(CameraSession)
        .filter(CameraSession.pairing_token == pairing_token)
        .first()
    )

    if not cam:
        raise HTTPException(
            status_code=404,
            detail="Invalid pairing token.",
        )

    cam.secondary_consent = payload.consent_given
    db.commit()

    return {
        "secondary_consent": cam.secondary_consent,
    }


@router.post("/pair/{pairing_token}/heartbeat")
async def mobile_secondary_heartbeat(
    pairing_token: str,
    payload: CameraHeartbeatRequest,
    db: Session = Depends(get_db),
):
    cam = (
        db.query(CameraSession)
        .filter(CameraSession.pairing_token == pairing_token)
        .first()
    )

    if not cam:
        raise HTTPException(
            status_code=404,
            detail="Invalid pairing token.",
        )

    prev = cam.secondary_status
    cam.secondary_status = payload.status
    cam.last_secondary_heartbeat = datetime.now(timezone.utc)

    if payload.status == "disconnected" and prev == "connected":
        cam.disconnection_count += 1

        ev = ProctoringEvent(
            session_id=cam.session_id,
            student_id=cam.student_id,
            camera_source="secondary",
            event_type="camera_disconnected",
            severity="high",
            confidence=1.0,
            description=(
                "Secondary mobile side-angle camera "
                "disconnected during examination."
            ),
            metadata_json={
                "disconnection_count": cam.disconnection_count,
            },
        )

        db.add(ev)

    db.commit()

    await ws_manager.broadcast_event(
        str(cam.session_id),
        {
            "event": "camera_status_changed",
            "session_id": cam.session_id,
            "student_id": cam.student_id,
            "camera_source": "secondary",
            "status": payload.status,
        },
    )

    return {
        "secondary_status": cam.secondary_status,
        "disconnection_count": cam.disconnection_count,
    }


@router.post("/pair/{pairing_token}/analyze-frame")
async def mobile_secondary_analyze_frame(
    pairing_token: str,
    payload: MobileAnalyzeFrameRequest,
    db: Session = Depends(get_db),
):
    cam = (
        db.query(CameraSession)
        .filter(CameraSession.pairing_token == pairing_token)
        .first()
    )

    if not cam:
        raise HTTPException(
            status_code=404,
            detail="Invalid pairing token.",
        )

    if not cam.secondary_consent and not payload.demo_scenario:
        raise HTTPException(
            status_code=403,
            detail=(
                "Secondary camera consent is required "
                "before AI frame analysis can run."
            ),
        )

    return await run_proctoring_analysis(
        db=db,
        session_id=cam.session_id,
        student_id=cam.student_id,
        student_name=(
            cam.student.full_name if cam.student else ""
        ),
        camera_source="secondary",
        frame_base64=payload.frame_base64,
        demo_scenario=payload.demo_scenario,
        requested_by_user_id=cam.student_id,
    )


@router.post("/session/{session_id}/consent")
def record_camera_consent(
    session_id: int,
    payload: CameraConsentRequest,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    cam = (
        db.query(CameraSession)
        .filter(
            CameraSession.session_id == session_id,
            CameraSession.student_id == current_user.id,
        )
        .first()
    )

    if not cam:
        cam = CameraSession(
            session_id=session_id,
            student_id=current_user.id,
            pairing_token=generate_pairing_token(),
        )
        db.add(cam)

    if payload.camera_source == "primary":
        cam.primary_consent = payload.consent_given
    else:
        cam.secondary_consent = payload.consent_given

    db.commit()

    return {
        "primary_consent": cam.primary_consent,
        "secondary_consent": cam.secondary_consent,
    }


@router.post("/session/{session_id}/heartbeat")
async def camera_heartbeat(
    session_id: int,
    payload: CameraHeartbeatRequest,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    cam = (
        db.query(CameraSession)
        .filter(
            CameraSession.session_id == session_id,
            CameraSession.student_id == current_user.id,
        )
        .first()
    )

    if not cam:
        raise HTTPException(
            status_code=404,
            detail="Camera session not found.",
        )

    now = datetime.now(timezone.utc)

    if payload.camera_source == "primary":
        prev = cam.primary_status
        cam.primary_status = payload.status
        cam.last_primary_heartbeat = now
    else:
        prev = cam.secondary_status
        cam.secondary_status = payload.status
        cam.last_secondary_heartbeat = now

    if payload.status == "disconnected" and prev == "connected":
        cam.disconnection_count += 1

        ev = ProctoringEvent(
            session_id=session_id,
            student_id=current_user.id,
            camera_source=payload.camera_source,
            event_type="camera_disconnected",
            severity="high",
            confidence=1.0,
            description=(
                f"{payload.camera_source.title()} camera "
                "disconnected during examination."
            ),
            metadata_json={
                "disconnection_count": cam.disconnection_count,
            },
        )

        db.add(ev)

    db.commit()

    await ws_manager.broadcast_event(
        str(session_id),
        {
            "event": "camera_status_changed",
            "session_id": session_id,
            "student_id": current_user.id,
            "student_name": current_user.full_name,
            "camera_source": payload.camera_source,
            "status": payload.status,
        },
    )

    return {
        "primary_status": cam.primary_status,
        "secondary_status": cam.secondary_status,
        "disconnection_count": cam.disconnection_count,
    }


@router.get("/session/{session_id}/all")
def list_session_camera_statuses(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(CameraSession)
        .filter(CameraSession.session_id == session_id)
    )

    if current_user.role == "student":
        q = q.filter(
            CameraSession.student_id == current_user.id
        )

    cams = q.all()

    return [
        {
            "id": c.id,
            "session_id": c.session_id,
            "student_id": c.student_id,
            "student_name": (
                c.student.full_name if c.student else ""
            ),
            "pairing_token": c.pairing_token,
            "primary_status": c.primary_status,
            "secondary_status": c.secondary_status,
            "primary_consent": c.primary_consent,
            "secondary_consent": c.secondary_consent,
            "disconnection_count": c.disconnection_count,
            "last_primary_heartbeat": c.last_primary_heartbeat,
            "last_secondary_heartbeat": c.last_secondary_heartbeat,
        }
        for c in cams
    ]
