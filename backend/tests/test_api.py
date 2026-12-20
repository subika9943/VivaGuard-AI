import base64
import os
import tempfile
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

_test_db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_test_db_file.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_test_db_file.name}"

from app.core.config import get_settings

get_settings.cache_clear()

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def auth_header(client: TestClient, identifier: str, password: str):
    res = client.post("/api/auth/login", json={"identifier": identifier, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_seeded_logins(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"
    assert res.json()["save_video_recordings"] is False

    for ident, pwd, role in [
        ("admin@vivaguard.ai", "Admin@123", "admin"),
        ("examiner@vivaguard.ai", "Examiner@123", "examiner"),
        ("student@vivaguard.ai", "Student@123", "student"),
    ]:
        r = client.post("/api/auth/login", json={"identifier": ident, "password": pwd})
        assert r.status_code == 200
        assert r.json()["user"]["role"] == role


def test_rbac_enforcement(client):
    stu_hdr = auth_header(client, "student", "Student@123")
    # Student cannot access admin overview or examiner endpoints
    assert client.get("/api/users/admin/overview", headers=stu_hdr).status_code == 403
    assert client.get("/api/examiners/overview", headers=stu_hdr).status_code == 403
    assert client.post(
        "/api/questions/generate",
        headers=stu_hdr,
        json={"subject": "OS", "topic": "Threads", "count": 2},
    ).status_code == 403


def test_ai_question_generation_and_viva_flow(client):
    exm_hdr = auth_header(client, "examiner", "Examiner@123")
    stu_hdr = auth_header(client, "student", "Student@123")

    # Generate questions (rule-based fallback when no API key)
    gen = client.post(
        "/api/questions/generate",
        headers=exm_hdr,
        json={"session_id": 1, "subject": "Operating Systems", "topic": "Mutexes", "count": 2},
    )
    assert gen.status_code == 200, gen.text
    qs = gen.json()["questions"]
    assert len(qs) == 2
    assert qs[0]["is_approved"] is False

    # Approve first generated question
    rev = client.patch(f"/api/questions/{qs[0]['id']}/review", headers=exm_hdr, json={"is_approved": True})
    assert rev.status_code == 200
    assert rev.json()["is_approved"] is True

    # Student joins session 1 & submits answer with AI follow-up
    join = client.post("/api/viva/1/join", headers=stu_hdr)
    assert join.status_code == 200, join.text
    questions = join.json()["questions"]
    assert len(questions) >= 1

    ans = client.post(
        "/api/viva/1/answers",
        headers=stu_hdr,
        json={
            "question_id": questions[0]["id"],
            "answer_text": "Mutual exclusion, hold and wait, no preemption, and circular wait.",
            "request_followup": True,
        },
    )
    assert ans.status_code == 200
    assert ans.json()["followup_question"] is not None


def test_camera_qr_pairing_and_opencv_vision_and_accessibility(client):
    stu_hdr = auth_header(client, "student", "Student@123")
    exm_hdr = auth_header(client, "examiner", "Examiner@123")

    # QR Pairing
    pair = client.get("/api/cameras/session/1/pairing", headers=stu_hdr)
    assert pair.status_code == 200
    token = pair.json()["pairing_token"]
    assert pair.json()["qr_code_data_url"].startswith("data:image/png;base64,")

    # Mobile verifies token without login
    m_verify = client.get(f"/api/cameras/pair/{token}")
    assert m_verify.status_code == 200
    assert m_verify.json()["session_id"] == 1

    # Consent required before non-demo CV
    no_consent = client.post(
        "/api/proctoring/analyze-frame",
        headers=stu_hdr,
        json={"session_id": 1, "camera_source": "primary", "frame_base64": "invalid"},
    )
    assert no_consent.status_code == 403

    # Record primary consent and send real OpenCV frame (dark frame -> camera_obstructed)
    client.post("/api/cameras/session/1/consent", headers=stu_hdr, json={"camera_source": "primary", "consent_given": True})
    dark_img = np.zeros((120, 160, 3), dtype=np.uint8)
    _, buf = cv2.imencode(".jpg", dark_img)
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")

    cv_res = client.post(
        "/api/proctoring/analyze-frame",
        headers=stu_hdr,
        json={"session_id": 1, "camera_source": "primary", "frame_base64": f"data:image/jpeg;base64,{b64}"},
    )
    assert cv_res.status_code == 200
    assert cv_res.json()["engine_used"] in ("opencv_yunet", "opencv_haar_hog")
    assert any(e["event_type"] == "camera_obstructed" for e in cv_res.json()["recorded_events"])

    # Maya has approved eye_contact_exemption & head_movement_exemption -> exempted events do NOT create alerts
    maya_hdr = auth_header(client, "maya", "Student@123")
    exempt_res = client.post(
        "/api/proctoring/analyze-frame",
        headers=maya_hdr,
        json={"session_id": 1, "camera_source": "primary", "demo_scenario": "eye_gaze_deviation"},
    )
    assert exempt_res.status_code == 200
    assert "eye_gaze_deviation" in exempt_res.json()["exempted_by_accessibility"]
    assert len(exempt_res.json()["recorded_events"]) == 0

    # Examiner reviews an event
    events = client.get("/api/proctoring/events?session_id=1", headers=exm_hdr).json()
    assert len(events) >= 1
    ev_id = events[0]["id"]
    rev = client.patch(
        f"/api/proctoring/events/{ev_id}/review",
        headers=exm_hdr,
        json={"review_status": "acknowledged", "examiner_decision": "Verified lighting issue."},
    )
    assert rev.status_code == 200


def test_ps3_agent_permission_engine_and_reports(client):
    adm_hdr = auth_header(client, "admin", "Admin@123")
    exm_hdr = auth_header(client, "examiner", "Examiner@123")

    agents = client.get("/api/ai-agents/", headers=adm_hdr).json()
    analytics_agent = next(a for a in agents if a["agent_type"] == "analytics_assistant")
    cv_agent = next(a for a in agents if a["agent_type"] == "proctoring_cv")

    # 1. Denied action (cv_agent camera_feeds:write is deny)
    denied = client.post(
        "/api/permissions/execute",
        headers=exm_hdr,
        json={
            "agent_id": cv_agent["id"],
            "resource": "camera_feeds",
            "action": "write",
            "justification": "Save video",
        },
    )
    assert denied.status_code == 200
    assert denied.json()["decision"] == "denied"
    assert denied.json()["executed"] is False

    # 2. Require approval action -> creates request -> Admin approves -> next execution succeeds
    req_res = client.post(
        "/api/permissions/execute",
        headers=exm_hdr,
        json={
            "agent_id": analytics_agent["id"],
            "resource": "reports",
            "action": "export",
            "justification": "Need PDF export for review board.",
        },
    )
    assert req_res.status_code == 200
    assert req_res.json()["decision"] == "require_approval"
    req_id = req_res.json()["request_id"]

    # Student cannot approve
    stu_hdr = auth_header(client, "student", "Student@123")
    assert client.post(
        f"/api/permissions/requests/{req_id}/decision",
        headers=stu_hdr,
        json={"decision": "approved"},
    ).status_code == 403

    # Admin approves
    dec = client.post(
        f"/api/permissions/requests/{req_id}/decision",
        headers=adm_hdr,
        json={"decision": "approved", "decision_reason": "Approved for board review.", "grant_hours": 12},
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "approved"

    # Now analytics_agent can execute reports:export
    allowed = client.post(
        "/api/permissions/execute",
        headers=exm_hdr,
        json={
            "agent_id": analytics_agent["id"],
            "resource": "reports",
            "action": "export",
            "justification": "Generate PDF report",
        },
    )
    assert allowed.status_code == 200
    assert allowed.json()["decision"] == "allowed"
    assert allowed.json()["executed"] is True

    # Reports JSON, CSV, PDF
    assert client.get("/api/reports/summary", headers=adm_hdr).status_code == 200
    csv_res = client.get("/api/reports/export/csv", headers=adm_hdr)
    assert csv_res.status_code == 200
    assert "Session ID" in csv_res.text
    pdf_res = client.get("/api/reports/export/pdf", headers=adm_hdr)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")


def test_admin_viva_session_details_and_actions(client):
    adm_hdr = auth_header(client, "admin", "Admin@123")

    det = client.get("/api/viva/2", headers=adm_hdr)
    assert det.status_code == 200
    data = det.json()
    assert data["title"] == "AI Safety & Autonomous Agent Governance"
    assert data["status"] == "scheduled"
    assert "examiner_name" in data and len(data["examiner_name"]) > 0
    assert "participants" in data and len(data["participants"]) >= 1
    assert "questions" in data and len(data["questions"]) >= 1

    # Admin starts scheduled session 2
    started = client.post("/api/viva/2/start", headers=adm_hdr)
    assert started.status_code == 200
    assert started.json()["status"] == "active"

    # Verify detail reflects updated active status
    det_after = client.get("/api/viva/2", headers=adm_hdr)
    assert det_after.status_code == 200
    assert det_after.json()["status"] == "active"


def test_websocket_signaling_events_and_mobile_frame_analysis(client):
    stu_hdr = auth_header(client, "student", "Student@123")
    adm_hdr = auth_header(client, "admin", "Admin@123")

    pair = client.get("/api/cameras/session/2/pairing", headers=stu_hdr)
    assert pair.status_code == 200
    token = pair.json()["pairing_token"]

    # 1. Secondary mobile frame analysis requires secondary consent
    dark_img = np.zeros((120, 160, 3), dtype=np.uint8)
    _, buf = cv2.imencode(".jpg", dark_img)
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    frame_data_url = f"data:image/jpeg;base64,{b64}"

    no_sec_consent = client.post(
        f"/api/cameras/pair/{token}/analyze-frame",
        json={"frame_base64": frame_data_url},
    )
    assert no_sec_consent.status_code == 403

    sec_consent = client.post(
        f"/api/cameras/pair/{token}/consent",
        headers=stu_hdr,
        json={"camera_source": "secondary", "consent_given": True},
    )
    assert sec_consent.status_code == 200

    # Listen on /ws/events/2 while secondary frame triggers proctoring_alert
    with client.websocket_connect("/ws/events/2") as event_ws:
        conn_msg = event_ws.receive_json()
        assert conn_msg["event"] == "connected"

        event_ws.send_text("ping")
        assert event_ws.receive_text() == "pong"

        sec_res = client.post(
            f"/api/cameras/pair/{token}/analyze-frame",
            json={"frame_base64": frame_data_url},
        )
        assert sec_res.status_code == 200
        assert sec_res.json()["engine_used"] in ("opencv_yunet", "opencv_haar_hog")
        assert any(e["event_type"] == "camera_obstructed" for e in sec_res.json()["recorded_events"])

        alert_msg = event_ws.receive_json()
        assert alert_msg["event"] == "proctoring_alert"
        assert alert_msg["camera_source"] == "secondary"

        # Immediately verify DB already committed the event when alert arrived
        evs = client.get("/api/proctoring/events?session_id=2", headers=adm_hdr).json()
        assert any(e["id"] == alert_msg["id"] for e in evs)

    # 2. WebRTC signaling: examiner joins BEFORE student -> student sees room_peers -> targeted offer/answer/ice
    channel = f"{token}_primary"
    hb = client.post(
        "/api/cameras/session/2/heartbeat",
        headers=stu_hdr,
        json={"camera_source": "primary", "status": "connected"},
    )
    assert hb.status_code == 200

    with client.websocket_connect(f"/ws/signaling/{channel}?peer_role=examiner") as exm_ws:
        exm_intro = exm_ws.receive_json()
        assert exm_intro["type"] == "room_peers"
        exm_id = exm_intro["self_peer_id"]
        assert exm_intro["peers"] == []

        with client.websocket_connect(f"/ws/signaling/{channel}?peer_role=student") as stu_ws:
            stu_intro = stu_ws.receive_json()
            assert stu_intro["type"] == "room_peers"
            stu_id = stu_intro["self_peer_id"]
            assert any(p["peer_id"] == exm_id and p["peer_role"] == "examiner" for p in stu_intro["peers"])

            joined_msg = exm_ws.receive_json()
            assert joined_msg["type"] == "peer_joined"
            assert joined_msg["peer_role"] == "student"

            # Signaling ping/pong must not drop connection
            stu_ws.send_text("ping")
            assert stu_ws.receive_text() == "pong"

            # Targeted offer -> answer -> ice
            stu_ws.send_json({"type": "offer", "sdp": {"type": "offer", "sdp": "v=0"}, "target_peer_id": exm_id})
            offer_msg = exm_ws.receive_json()
            assert offer_msg["type"] == "offer"
            assert offer_msg["sender_id"] == stu_id

            exm_ws.send_json({"type": "answer", "sdp": {"type": "answer", "sdp": "v=0"}, "target_peer_id": stu_id})
            answer_msg = stu_ws.receive_json()
            assert answer_msg["type"] == "answer"
            assert answer_msg["sender_id"] == exm_id

            stu_ws.send_json({"type": "ice", "candidate": {"candidate": "cand1"}, "target_peer_id": exm_id})
            ice_msg = exm_ws.receive_json()
            assert ice_msg["type"] == "ice"

        # Student signaling WS closed abruptly -> examiner receives peer_left and DB updates to disconnected
        left_msg = exm_ws.receive_json()
        assert left_msg["type"] == "peer_left"
        assert left_msg["peer_role"] == "student"

    det_after_drop = client.get("/api/viva/2", headers=adm_hdr).json()
    stu_part = next(p for p in det_after_drop["participants"] if p["student_id"] == 3)
    assert stu_part["camera"]["primary_status"] == "disconnected"
    assert stu_part["camera"]["disconnection_count"] >= 1
    evs_after_drop = client.get("/api/proctoring/events?session_id=2", headers=adm_hdr).json()
    assert any(e["event_type"] == "camera_disconnected" and e["camera_source"] == "primary" for e in evs_after_drop)


def test_opencv_real_face_detection_zero_single_multiple(client):
    stu_hdr = auth_header(client, "student", "Student@123")
    exm_hdr = auth_header(client, "examiner", "Examiner@123")

    # 1. Capabilities report real initialized face detector
    caps = client.get("/api/proctoring/capabilities", headers=stu_hdr)
    assert caps.status_code == 200
    caps_json = caps.json()
    assert caps_json["opencv_available"] is True
    assert caps_json["face_detector_ready"] is True
    assert caps_json["init_error"] is None

    # Ensure primary consent is active for session 1
    consent = client.post(
        "/api/cameras/session/1/consent",
        headers=stu_hdr,
        json={"camera_source": "primary", "consent_given": True},
    )
    assert consent.status_code == 200

    fixture_path = os.path.join(os.path.dirname(__file__), "fixtures", "sample_face.jpg")
    face_img = cv2.imread(fixture_path)
    assert face_img is not None

    def encode_data_url(img):
        ok, buf = cv2.imencode(".jpg", img)
        assert ok
        return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")

    # 2. Single real face -> faces_detected == 1, no face_missing or multiple_faces
    single_res = client.post(
        "/api/proctoring/analyze-frame",
        headers=stu_hdr,
        json={"session_id": 1, "camera_source": "primary", "frame_base64": encode_data_url(face_img)},
    )
    assert single_res.status_code == 200
    single_data = single_res.json()
    assert single_data["engine_used"] == "opencv_yunet"
    assert single_data["faces_detected"] == 1
    assert len(single_data["diagnostics"]["face_boxes"]) == 1
    assert single_data["diagnostics"]["error"] is None
    assert not any(e["event_type"] in ("face_missing", "multiple_faces") for e in single_data["recorded_events"])

    # 3. Multiple real faces -> faces_detected == 2, multiple_faces alert recorded
    multi_img = np.hstack([face_img, face_img])
    multi_res = client.post(
        "/api/proctoring/analyze-frame",
        headers=stu_hdr,
        json={"session_id": 1, "camera_source": "primary", "frame_base64": encode_data_url(multi_img)},
    )
    assert multi_res.status_code == 200
    multi_data = multi_res.json()
    assert multi_data["faces_detected"] == 2
    assert len(multi_data["diagnostics"]["face_boxes"]) == 2
    assert any(e["event_type"] == "multiple_faces" for e in multi_data["recorded_events"])

    # 4. Zero faces (bright textured non-face scene) -> faces_detected == 0, face_missing recorded
    no_face_img = np.full((240, 320, 3), 130, dtype=np.uint8)
    cv2.rectangle(no_face_img, (20, 20), (140, 120), (200, 180, 160), -1)
    cv2.line(no_face_img, (0, 200), (320, 40), (60, 80, 90), 4)
    zero_res = client.post(
        "/api/proctoring/analyze-frame",
        headers=stu_hdr,
        json={"session_id": 1, "camera_source": "primary", "frame_base64": encode_data_url(no_face_img)},
    )
    assert zero_res.status_code == 200
    zero_data = zero_res.json()
    assert zero_data["faces_detected"] == 0
    assert any(e["event_type"] == "face_missing" for e in zero_data["recorded_events"])

    # 5. Examiner can read students and proctoring events; student gets 403 on examiner-only routes
    assert client.get("/api/students/", headers=exm_hdr).status_code == 200
    assert client.get("/api/proctoring/events?session_id=1", headers=exm_hdr).status_code == 200
    assert client.get("/api/students/", headers=stu_hdr).status_code == 403
    assert client.get("/api/proctoring/events?session_id=1", headers=stu_hdr).status_code == 403


def test_vision_engine_logs_error_when_uninitialized(caplog):
    from app.vision.detector import ProctoringVisionEngine

    engine = ProctoringVisionEngine()
    engine.yunet_detector = None
    engine.face_cascade = None
    engine.init_error = "Simulated missing detector model"

    no_face_img = np.full((240, 320, 3), 130, dtype=np.uint8)
    cv2.rectangle(no_face_img, (20, 20), (140, 120), (200, 180, 160), -1)
    ok, buf = cv2.imencode(".jpg", no_face_img)
    assert ok
    b64 = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")

    with caplog.at_level("ERROR"):
        res = engine.analyze_frame(frame_base64=b64, camera_source="primary")

    assert res.engine_used == "opencv_uninitialized"
    assert res.diagnostics["detector_ready"] is False
    assert res.diagnostics["error"] == "Simulated missing detector model"
    assert "Simulated missing detector model" in caplog.text
