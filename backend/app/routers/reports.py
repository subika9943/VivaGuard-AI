import csv
import io
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.database import get_db
from app.models import (
    Answer,
    CameraSession,
    PermissionRequest,
    ProctoringEvent,
    SessionParticipant,
    User,
    VivaSession,
)

router = APIRouter(prefix="/api/reports", tags=["Reports & Analytics"])


@router.get("/summary")
def get_reports_summary(
    session_id: int | None = Query(default=None),
    current_user: User = Depends(require_roles("admin", "examiner")),
    db: Session = Depends(get_db),
):
    viva_q = db.query(VivaSession)
    if current_user.role == "examiner":
        viva_q = viva_q.filter(VivaSession.examiner_id == current_user.id)
    if session_id is not None:
        viva_q = viva_q.filter(VivaSession.id == session_id)
    sessions = viva_q.all()
    s_ids = [s.id for s in sessions]

    participants = db.query(SessionParticipant).filter(SessionParticipant.session_id.in_(s_ids)).all() if s_ids else []
    events = db.query(ProctoringEvent).filter(ProctoringEvent.session_id.in_(s_ids)).all() if s_ids else []
    cameras = db.query(CameraSession).filter(CameraSession.session_id.in_(s_ids)).all() if s_ids else []
    answers = db.query(Answer).filter(Answer.session_id.in_(s_ids)).all() if s_ids else []
    perm_reqs = db.query(PermissionRequest).all()

    event_breakdown = {}
    for e in events:
        if e.is_exempted_by_accessibility:
            continue
        event_breakdown[e.event_type] = event_breakdown.get(e.event_type, 0) + 1

    student_reports = []
    for p in participants:
        stu_events = [e for e in events if e.session_id == p.session_id and e.student_id == p.student_id and not e.is_exempted_by_accessibility]
        stu_answers = [a for a in answers if a.session_id == p.session_id and a.student_id == p.student_id]
        stu_cam = next((c for c in cameras if c.session_id == p.session_id and c.student_id == p.student_id), None)
        student_reports.append(
            {
                "session_id": p.session_id,
                "session_title": p.session.title if p.session else "",
                "student_id": p.student_id,
                "student_name": p.student.full_name if p.student else "",
                "status": p.status,
                "score": p.score,
                "answers_submitted": len(stu_answers),
                "proctoring_alerts": len(stu_events),
                "camera_disconnections": stu_cam.disconnection_count if stu_cam else 0,
                "extra_time_minutes": p.extra_time_minutes,
            }
        )

    permission_summary = {
        "total": len(perm_reqs),
        "approved": sum(1 for r in perm_reqs if r.status == "approved"),
        "rejected": sum(1 for r in perm_reqs if r.status == "rejected"),
        "pending": sum(1 for r in perm_reqs if r.status == "pending"),
    }

    return {
        "session_count": len(sessions),
        "participant_count": len(participants),
        "total_answers": len(answers),
        "total_non_exempt_alerts": sum(event_breakdown.values()),
        "event_breakdown": [{"event_type": k, "count": v} for k, v in event_breakdown.items()],
        "student_reports": student_reports,
        "permission_summary": permission_summary,
    }


@router.get("/export/csv")
def export_report_csv(
    session_id: int | None = Query(default=None),
    current_user: User = Depends(require_roles("admin", "examiner")),
    db: Session = Depends(get_db),
):
    summary = get_reports_summary(session_id=session_id, current_user=current_user, db=db)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Session ID",
            "Session Title",
            "Student ID",
            "Student Name",
            "Status",
            "Score",
            "Answers Submitted",
            "Proctoring Alerts",
            "Camera Disconnections",
            "Extra Time (min)",
        ]
    )
    for row in summary["student_reports"]:
        writer.writerow(
            [
                row["session_id"],
                row["session_title"],
                row["student_id"],
                row["student_name"],
                row["status"],
                row["score"] if row["score"] is not None else "Ungraded",
                row["answers_submitted"],
                row["proctoring_alerts"],
                row["camera_disconnections"],
                row["extra_time_minutes"],
            ]
        )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=vivaguard_report.csv"},
    )


@router.get("/export/pdf")
def export_report_pdf(
    session_id: int | None = Query(default=None),
    current_user: User = Depends(require_roles("admin", "examiner")),
    db: Session = Depends(get_db),
):
    summary = get_reports_summary(session_id=session_id, current_user=current_user, db=db)
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=letter)
    width, height = letter

    y = height - 50
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(50, y, "VivaGuard AI + PS3 Safety Examination Report")
    y -= 24
    pdf.setFont("Helvetica", 10)
    pdf.drawString(
        50,
        y,
        f"Sessions: {summary['session_count']} | Participants: {summary['participant_count']} | "
        f"Answers: {summary['total_answers']} | Alerts: {summary['total_non_exempt_alerts']}",
    )
    y -= 18
    ps = summary["permission_summary"]
    pdf.drawString(
        50,
        y,
        f"AI Agent Permission Requests -> Total: {ps['total']}, Approved: {ps['approved']}, Pending: {ps['pending']}, Rejected: {ps['rejected']}",
    )
    y -= 30

    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(50, y, "Student Examination Breakdown")
    y -= 18
    pdf.setFont("Helvetica", 9)

    for row in summary["student_reports"]:
        if y < 60:
            pdf.showPage()
            y = height - 50
            pdf.setFont("Helvetica", 9)
        line = (
            f"#{row['session_id']} {row['session_title'][:28]} | {row['student_name']} | "
            f"Status: {row['status']} | Score: {row['score'] if row['score'] is not None else 'N/A'} | "
            f"Answers: {row['answers_submitted']} | Alerts: {row['proctoring_alerts']} | Cam Drops: {row['camera_disconnections']}"
        )
        pdf.drawString(50, y, line)
        y -= 15

    pdf.save()
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=vivaguard_report.pdf"},
    )
