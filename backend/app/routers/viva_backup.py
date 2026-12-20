from datetime import datetime, timezone
import random
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.ai.question_generator import evaluate_answer, generate_followup_question
from app.core.deps import get_current_user, require_roles
from app.core.security import generate_pairing_token
from app.db.database import get_db
from app.models import (
    AccessibilitySetting,
    Answer,
    CameraSession,
    Question,
    SessionParticipant,
    User,
    VivaSession,
)
from app.schemas.schemas import (
    EnrollStudentsRequest,
    GradeAnswerRequest,
    SubmitAnswerRequest,
    VivaSessionCreate,
    VivaSessionUpdate,
)
from app.services.audit_service import record_audit_log
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/api/viva", tags=["Viva Sessions"])

def _assign_randomized_questions(
    db: Session,
    session: VivaSession,
    participant: SessionParticipant
) -> List[int]:

    # Use only the five newly approved OSI questions for Section 5
    if session.id == 5:
        approved = (
            db.query(Question)
            .filter(
                Question.id.in_([30, 31, 32, 33, 34]),
                Question.is_approved == True,
            )
            .all()
        )
    else:
        approved = (
            db.query(Question)
            .filter(
                Question.is_approved == True,
                Question.session_id == session.id,
            )
            .all()
        )

    random.shuffle(approved)

    selected = [
        q.id for q in approved[:session.question_count]
    ]

    participant.randomized_question_ids = selected

    return selected

@router.get("/")
def list_viva_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "admin":
        sessions = db.query(VivaSession).order_by(VivaSession.created_at.desc()).all()
    elif current_user.role == "examiner":
        sessions = (
            db.query(VivaSession)
            .filter(VivaSession.examiner_id == current_user.id)
            .order_by(VivaSession.created_at.desc())
            .all()
        )
    else:
        part_session_ids = [
            p.session_id
            for p in db.query(SessionParticipant).filter(SessionParticipant.student_id == current_user.id).all()
        ]
        sessions = (
            db.query(VivaSession)
            .filter(VivaSession.id.in_(part_session_ids))
            .order_by(VivaSession.created_at.desc())
            .all()
            if part_session_ids
            else []
        )

    output = []
    for s in sessions:
        output.append(
            {
                "id": s.id,
                "title": s.title,
                "subject": s.subject,
                "topic": s.topic,
                "description": s.description,
                "examiner_id": s.examiner_id,
                "examiner_name": s.examiner.full_name if s.examiner else "",
                "duration_minutes": s.duration_minutes,
                "question_count": s.question_count,
                "status": s.status,
                "difficulty_mix": s.difficulty_mix,
                "allow_ai_followup": s.allow_ai_followup,
                "require_dual_camera": s.require_dual_camera,
                "participant_count": len(s.participants),
                "approved_questions_count": sum(1 for q in s.questions if q.is_approved),
                "start_time": s.start_time,
                "end_time": s.end_time,
                "created_at": s.created_at,
            }
        )
    return output


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_viva_session(
    payload: VivaSessionCreate,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    session = VivaSession(
        title=payload.title,
        subject=payload.subject,
        topic=payload.topic,
        description=payload.description,
        examiner_id=current_user.id,
        duration_minutes=payload.duration_minutes,
        question_count=payload.question_count,
        difficulty_mix=payload.difficulty_mix,
        allow_ai_followup=payload.allow_ai_followup,
        require_dual_camera=payload.require_dual_camera,
        status="scheduled",
    )
    db.add(session)
    db.flush()

    for sid in set(payload.student_ids):
        student = db.query(User).filter(User.id == sid, User.role == "student").first()
        if not student:
            continue
        acc = db.query(AccessibilitySetting).filter(AccessibilitySetting.student_id == sid).first()
        extra_time = acc.extra_time_minutes if (acc and acc.approval_status == "approved") else 0
        part = SessionParticipant(
            session_id=session.id,
            student_id=sid,
            extra_time_minutes=extra_time,
        )
        _assign_randomized_questions(db, session, part)
        db.add(part)
        db.add(
            CameraSession(
                session_id=session.id,
                student_id=sid,
                pairing_token=generate_pairing_token(),
            )
        )

    db.commit()
    db.refresh(session)
    record_audit_log(db, "viva.create", "viva_session", str(session.id), actor_user_id=current_user.id)
    return {"id": session.id, "title": session.title, "status": session.status}


@router.get("/{session_id}")
def get_viva_session_detail(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = db.query(VivaSession).filter(VivaSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Viva session not found.")

    if current_user.role == "student":
        part = (
            db.query(SessionParticipant)
            .filter(SessionParticipant.session_id == session_id, SessionParticipant.student_id == current_user.id)
            .first()
        )
        if not part:
            raise HTTPException(status_code=403, detail="You are not enrolled in this viva session.")

    participants_data = []
    for p in session.participants:
        if current_user.role == "student" and p.student_id != current_user.id:
            continue
        cam = (
            db.query(CameraSession)
            .filter(CameraSession.session_id == session.id, CameraSession.student_id == p.student_id)
            .first()
        )
        acc = db.query(AccessibilitySetting).filter(AccessibilitySetting.student_id == p.student_id).first()
        participants_data.append(
            {
                "id": p.id,
                "student_id": p.student_id,
                "student_name": p.student.full_name if p.student else "",
                "student_email": p.student.email if p.student else "",
                "student_code": p.student.student_profile.student_code if (p.student and p.student.student_profile) else "",
                "status": p.status,
                "extra_time_minutes": p.extra_time_minutes,
                "score": p.score,
                "randomized_question_ids": p.randomized_question_ids,
                "joined_at": p.joined_at,
                "completed_at": p.completed_at,
                "camera": {
                    "pairing_token": cam.pairing_token if cam else None,
                    "primary_status": cam.primary_status if cam else "disconnected",
                    "secondary_status": cam.secondary_status if cam else "disconnected",
                    "primary_consent": cam.primary_consent if cam else False,
                    "secondary_consent": cam.secondary_consent if cam else False,
                    "disconnection_count": cam.disconnection_count if cam else 0,
                },
                "accessibility": {
                    "eye_contact_exemption": acc.eye_contact_exemption if acc else False,
                    "head_movement_exemption": acc.head_movement_exemption if acc else False,
                    "extra_time_minutes": acc.extra_time_minutes if acc else 0,
                    "approval_status": acc.approval_status if acc else "approved",
                },
            }
        )

    questions_data = []
    if current_user.role in ("admin", "examiner"):
        qs = (
            db.query(Question)
            .filter(Question.session_id == session.id)
            .order_by(Question.created_at.desc())
            .all()
        )
        questions_data = [
            {
                "id": q.id,
                "session_id": q.session_id,
                "subject": q.subject,
                "topic": q.topic,
                "category": q.category,
                "difficulty": q.difficulty,
                "question_text": q.question_text,
                "expected_answer_points": q.expected_answer_points,
                "is_approved": q.is_approved,
                "is_ai_generated": q.is_ai_generated,
                "ai_provider": q.ai_provider,
                "created_at": q.created_at,
            }
            for q in qs
        ]

    return {
        "id": session.id,
        "title": session.title,
        "subject": session.subject,
        "topic": session.topic,
        "description": session.description,
        "examiner_id": session.examiner_id,
        "examiner_name": session.examiner.full_name if session.examiner else "",
        "duration_minutes": session.duration_minutes,
        "question_count": session.question_count,
        "status": session.status,
        "difficulty_mix": session.difficulty_mix,
        "allow_ai_followup": session.allow_ai_followup,
        "require_dual_camera": session.require_dual_camera,
        "start_time": session.start_time,
        "end_time": session.end_time,
        "participants": participants_data,
        "questions": questions_data,
    }


@router.patch("/{session_id}")
def update_viva_session(
    session_id: int,
    payload: VivaSessionUpdate,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    session = db.query(VivaSession).filter(VivaSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Viva session not found.")
    for field in ("title", "topic", "description", "duration_minutes", "question_count", "status", "allow_ai_followup", "require_dual_camera"):
        val = getattr(payload, field)
        if val is not None:
            setattr(session, field, val)
    db.commit()
    db.refresh(session)
    return {"id": session.id, "status": session.status, "title": session.title}


@router.post("/{session_id}/start")
async def start_viva_session(
    session_id: int,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    session = db.query(VivaSession).filter(VivaSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    session.status = "active"
    session.start_time = datetime.now(timezone.utc)
    for part in session.participants:
        if not part.randomized_question_ids:
            _assign_randomized_questions(db, session, part)
    db.commit()
    record_audit_log(db, "viva.start", "viva_session", str(session.id), actor_user_id=current_user.id)
    await ws_manager.broadcast_event(
        str(session.id),
        {"event": "session_started", "session_id": session.id, "title": session.title},
    )
    return {"id": session.id, "status": session.status, "start_time": session.start_time}


@router.post("/{session_id}/end")
async def end_viva_session(
    session_id: int,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    session = db.query(VivaSession).filter(VivaSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    session.status = "completed"
    session.end_time = datetime.now(timezone.utc)
    db.commit()
    record_audit_log(db, "viva.end", "viva_session", str(session.id), actor_user_id=current_user.id)
    await ws_manager.broadcast_event(
        str(session.id),
        {"event": "session_ended", "session_id": session.id, "title": session.title},
    )
    return {"id": session.id, "status": session.status, "end_time": session.end_time}


@router.post("/{session_id}/enroll")
def enroll_students(
    session_id: int,
    payload: EnrollStudentsRequest,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    session = db.query(VivaSession).filter(VivaSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    added = []
    for sid in set(payload.student_ids):
        exists = (
            db.query(SessionParticipant)
            .filter(SessionParticipant.session_id == session_id, SessionParticipant.student_id == sid)
            .first()
        )
        if exists:
            continue
        student = db.query(User).filter(User.id == sid, User.role == "student").first()
        if not student:
            continue
        acc = db.query(AccessibilitySetting).filter(AccessibilitySetting.student_id == sid).first()
        extra_time = acc.extra_time_minutes if (acc and acc.approval_status == "approved") else 0
        part = SessionParticipant(session_id=session_id, student_id=sid, extra_time_minutes=extra_time)
        _assign_randomized_questions(db, session, part)
        db.add(part)

        cam = db.query(CameraSession).filter(CameraSession.session_id == session_id, CameraSession.student_id == sid).first()
        if not cam:
            db.add(CameraSession(session_id=session_id, student_id=sid, pairing_token=generate_pairing_token()))
        added.append(sid)

    db.commit()
    return {"enrolled_student_ids": added}


@router.post("/{session_id}/randomize")
def rerandomize_questions(
    session_id: int,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    session = db.query(VivaSession).filter(VivaSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    mapping = {}
    for p in session.participants:
        q_ids = _assign_randomized_questions(db, session, p)
        mapping[p.student_id] = q_ids
    db.commit()
    return {"session_id": session_id, "assignments": mapping}


@router.post("/{session_id}/join")
async def student_join_viva(
    session_id: int,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    session = db.query(VivaSession).filter(VivaSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    part = (
        db.query(SessionParticipant)
        .filter(SessionParticipant.session_id == session_id, SessionParticipant.student_id == current_user.id)
        .first()
    )
    if not part:
        raise HTTPException(status_code=403, detail="Not enrolled in this session.")
    if session.status not in ("active", "scheduled"):
        raise HTTPException(status_code=400, detail=f"Session is '{session.status}' and cannot be joined.")

    if not part.randomized_question_ids:
        _assign_randomized_questions(db, session, part)
    if part.status == "enrolled":
        part.status = "in_progress"
        part.joined_at = datetime.now(timezone.utc)
    db.commit()

    await ws_manager.broadcast_event(
        str(session_id),
        {
            "event": "student_joined",
            "session_id": session_id,
            "student_id": current_user.id,
            "student_name": current_user.full_name,
        },
    )

    q_ids = part.randomized_question_ids or []
    questions = db.query(Question).filter(Question.id.in_(q_ids)).all() if q_ids else []
    q_map = {q.id: q for q in questions}
    ordered_questions = [
        {
            "id": q_map[qid].id,
            "category": q_map[qid].category,
            "difficulty": q_map[qid].difficulty,
            "question_text": q_map[qid].question_text,
            "topic": q_map[qid].topic,
        }
        for qid in q_ids
        if qid in q_map
    ]

    answers = (
        db.query(Answer)
        .filter(Answer.session_id == session_id, Answer.student_id == current_user.id)
        .all()
    )

    return {
        "session_id": session_id,
        "participant_status": part.status,
        "joined_at": part.joined_at,
        "duration_minutes": session.duration_minutes,
        "extra_time_minutes": part.extra_time_minutes,
        "questions": ordered_questions,
        "answers": [
            {
                "id": a.id,
                "question_id": a.question_id,
                "answer_text": a.answer_text,
                "is_followup": a.is_followup,
                "submitted_at": a.submitted_at,
            }
            for a in answers
        ],
    }


@router.post("/{session_id}/answers")
async def submit_answer(
    session_id: int,
    payload: SubmitAnswerRequest,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    session = db.query(VivaSession).filter(VivaSession.id == session_id).first()
    part = (
        db.query(SessionParticipant)
        .filter(
            SessionParticipant.session_id == session_id, 
            SessionParticipant.student_id == current_user.id,
        )
        .first()
    )
    if not session or not part:
        raise HTTPException(status_code=404, detail="Enrollment not found.")

    question = db.query(Question).filter(Question.id == payload.question_id).first()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")

    # Automatically evaluate the student's answer
    evaluation = await evaluate_answer(
        question=question.question_text,
        expected_answer_points=question.expected_answer_points or "",
        student_answer=payload.answer_text,
    )

    ans = Answer(
        session_id=session_id,
        question_id=payload.question_id,
        student_id=current_user.id,
        answer_text=payload.answer_text,
        score=evaluation["score"],
        examiner_feedback=evaluation["feedback"],
        is_followup=False,
    )
    db.add(ans)
    db.commit()
    db.refresh(ans)

    followup_q = None
    if False and payload.request_followup and session.allow_ai_followup:
        fu_data = await generate_followup_question(
            subject=session.subject,
            topic=question.topic,
            original_question=question.question_text,
            student_answer=payload.answer_text,
        )
        fq = Question(
            session_id=session.id,
            created_by=session.examiner_id,
            subject=session.subject,
            topic=question.topic,
            category="application",
            difficulty=question.difficulty,
            question_text=fu_data["question_text"],
            expected_answer_points=fu_data["expected_answer_points"],
            is_approved=True,
            is_ai_generated=True,
            ai_provider=fu_data["ai_provider"],
        )
        db.add(fq)
        db.flush()
        current_ids = list(part.randomized_question_ids or [])
        if fq.id not in current_ids:
            current_ids.append(fq.id)
            part.randomized_question_ids = current_ids
        db.commit()
        followup_q = {
            "id": fq.id,
            "category": fq.category,
            "difficulty": fq.difficulty,
            "question_text": fq.question_text,
            "topic": fq.topic,
            "is_followup": True,
        }

    return {
        "answer_id": ans.id,
        "submitted_at": ans.submitted_at,
        "score": ans.score,
        "examiner_feedback": ans.examiner_feedback,
        "evaluation_provider": evaluation["provider"],
        "followup_question": followup_q,
    }


@router.post("/{session_id}/complete")
async def complete_viva(
    session_id: int,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    part = (
        db.query(SessionParticipant)
        .filter(
            SessionParticipant.session_id == session_id, 
            SessionParticipant.student_id == current_user.id,
            )
        .first()
    )
    if not part:
        raise HTTPException(status_code=404, detail="Enrollment not found.")

    # Get all evaluated original answers (exclude follow-up answers)
    student_answers = (
        db.query(Answer)
        .filter(
            Answer.session_id == session_id,
            Answer.student_id == current_user.id,
            Answer.is_followup == False,  # noqa: E712
            Answer.score.isnot(None),
        )
        .all()
    )

    # Calculate average score
    if student_answers:
        total_score = sum(a.score for a in student_answers)
        part.score = round(total_score / len(student_answers), 2)
    else:
        part.score = None

    part.status = "completed"
    part.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(part)
    await ws_manager.broadcast_event(
        str(session_id),
        {
            "event": "viva_completed",
            "session_id": session_id,
            "student_id": current_user.id,
            "student_name": current_user.full_name,
        },
    )
    return {
        "status": "completed", 
        "completed_at": part.completed_at,
        "score": part.score,
        }


@router.get("/{session_id}/answers")
def get_session_answers(
    session_id: int,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    answers = db.query(Answer).filter(Answer.session_id == session_id).order_by(Answer.submitted_at.desc()).all()
    return [
        {
            "id": a.id,
            "session_id": a.session_id,
            "question_id": a.question_id,
            "question_text": a.question.question_text if a.question else "",
            "expected_answer_points": a.question.expected_answer_points if a.question else "",
            "student_id": a.student_id,
            "student_name": a.student.full_name if a.student else "",
            "answer_text": a.answer_text,
            "score": a.score,
            "examiner_feedback": a.examiner_feedback,
            "submitted_at": a.submitted_at,
        }
        for a in answers
    ]


@router.patch("/answers/{answer_id}/grade")
def grade_answer(
    answer_id: int,
    payload: GradeAnswerRequest,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    ans = db.query(Answer).filter(Answer.id == answer_id).first()
    if not ans:
        raise HTTPException(status_code=404, detail="Answer not found.")
    ans.score = payload.score
    ans.examiner_feedback = payload.examiner_feedback
    db.flush()

    # Recompute student's average score for the session
    student_answers = (
        db.query(Answer)
        .filter(Answer.session_id == ans.session_id, Answer.student_id == ans.student_id, Answer.score.isnot(None))
        .all()
    )
    if student_answers:
        avg = sum(a.score for a in student_answers if a.score is not None) / len(student_answers)
        part = (
            db.query(SessionParticipant)
            .filter(SessionParticipant.session_id == ans.session_id, SessionParticipant.student_id == ans.student_id)
            .first()
        )
        if part:
            part.score = round(avg, 2)

    db.commit()
    return {"id": ans.id, "score": ans.score, "examiner_feedback": ans.examiner_feedback}
