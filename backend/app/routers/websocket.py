from datetime import datetime, timezone
import json
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from app.db.database import SessionLocal
from app.models import CameraSession, ProctoringEvent
from app.websocket.manager import ws_manager

router = APIRouter(tags=["WebSockets & WebRTC Signaling"])


def _parse_channel_key(channel_key: str) -> tuple[str, str] | None:
    if channel_key.endswith("_primary"):
        return channel_key[: -len("_primary")], "primary"
    if channel_key.endswith("_secondary"):
        return channel_key[: -len("_secondary")], "secondary"
    return None


async def _handle_student_signaling_disconnect(channel_key: str) -> None:
    parsed = _parse_channel_key(channel_key)
    if not parsed:
        return
    raw_token, camera_source = parsed
    db = SessionLocal()
    event_payload = None
    status_payload = None
    session_room = None
    try:
        cam = db.query(CameraSession).filter(CameraSession.pairing_token == raw_token).first()
        if not cam:
            return
        prev = cam.primary_status if camera_source == "primary" else cam.secondary_status
        if prev == "disconnected":
            return

        now = datetime.now(timezone.utc)
        if camera_source == "primary":
            cam.primary_status = "disconnected"
            cam.last_primary_heartbeat = now
        else:
            cam.secondary_status = "disconnected"
            cam.last_secondary_heartbeat = now

        if prev == "connected":
            cam.disconnection_count += 1
            ev = ProctoringEvent(
                session_id=cam.session_id,
                student_id=cam.student_id,
                camera_source=camera_source,
                event_type="camera_disconnected",
                severity="high",
                confidence=1.0,
                description=f"{camera_source.title()} camera signaling connection closed during examination.",
                metadata_json={"disconnection_count": cam.disconnection_count, "source": "signaling_disconnect"},
            )
            db.add(ev)
            db.flush()
            event_payload = {
                "event": "proctoring_alert",
                "id": ev.id,
                "session_id": ev.session_id,
                "student_id": ev.student_id,
                "student_name": cam.student.full_name if cam.student else "",
                "camera_source": ev.camera_source,
                "event_type": ev.event_type,
                "severity": ev.severity,
                "confidence": ev.confidence,
                "description": ev.description,
                "review_status": ev.review_status,
                "created_at": ev.created_at.isoformat(),
            }

        db.commit()
        session_room = str(cam.session_id)
        status_payload = {
            "event": "camera_status_changed",
            "session_id": cam.session_id,
            "student_id": cam.student_id,
            "student_name": cam.student.full_name if cam.student else "",
            "camera_source": camera_source,
            "status": "disconnected",
        }
    except Exception:
        db.rollback()
    finally:
        db.close()

    if session_room and status_payload:
        await ws_manager.broadcast_event(session_room, status_payload)
    if session_room and event_payload:
        await ws_manager.broadcast_event(session_room, event_payload)


@router.websocket("/ws/events/{room}")
async def events_websocket(websocket: WebSocket, room: str):
    await ws_manager.connect_events(room, websocket)
    try:
        await websocket.send_json({"event": "connected", "room": room})
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect_events(room, websocket)
    except Exception:
        ws_manager.disconnect_events(room, websocket)


@router.websocket("/ws/signaling/{pairing_token}")
async def webrtc_signaling_websocket(
    websocket: WebSocket,
    pairing_token: str,
    peer_role: str = Query(default="student"),
):
    peer_id = await ws_manager.connect_signaling(pairing_token, websocket, peer_role=peer_role)
    try:
        while True:
            raw = await websocket.receive_text()
            if raw == "ping":
                await websocket.send_text("pong")
                continue
            try:
                data = json.loads(raw)
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            data["sender_role"] = peer_role
            data["sender_id"] = peer_id
            await ws_manager.relay_signal(pairing_token, sender=websocket, data=data)
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        left_role, left_peer_id, remaining_roles = ws_manager.disconnect_signaling(pairing_token, websocket)
        await ws_manager.relay_signal(
            pairing_token,
            sender=websocket,
            data={"type": "peer_left", "peer_role": left_role, "peer_id": left_peer_id},
        )
        if left_role == "student" and "student" not in remaining_roles:
            await _handle_student_signaling_disconnect(pairing_token)
