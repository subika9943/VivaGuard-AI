
from datetime import datetime, timezone
import random
import re
from difflib import SequenceMatcher
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.ai.question_generator import evaluate_answer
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


# ---------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------

def _normalize_answer(text: str) -> str:
    """Normalize answer text before comparing answers."""
    text = (text or "").lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text


def _normalize_subject_topic(text: str) -> str:
    """
    Normalize subject and topic names for matching.
    Supports different capitalization and punctuation.
    """
    text = (text or "").lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text


def _split_session_topics(topic_text: str) -> set:
    """
    Split multiple topics entered in a viva session.

    Supported separators:
    comma, semicolon, new line and vertical bar.
    """
    if not topic_text:
        return set()

    topic_parts = re.split(r"[,;\n|]+", topic_text)

    return {
        _normalize_subject_topic(topic)
        for topic in topic_parts
        if _normalize_subject_topic(topic)
    }


def _is_duplicate_answer(new_answer: str, old_answer: str) -> bool:
    """
    Detect an exact or almost identical answer.
    Short answers are compared exactly to avoid false positives.
    """
    new_text = _normalize_answer(new_answer)
    old_text = _normalize_answer(old_answer)

    if not new_text or not old_text:
        return False

    if new_text == old_text:
        return True

    if len(new_text) < 40 or len(old_text) < 40:
        return False

    similarity = SequenceMatcher(
        None,
        new_text,
        old_text
    ).ratio()

    return similarity >= 0.96


def _get_available_questions(
    db: Session,
    session: VivaSession
) -> List[Question]:
    """
    Get approved questions matching the selected subject
    and the topics entered for that viva session.

    No subject or topic is hardcoded.

    Questions from another subject or an unrelated topic
    are never selected.
    """

    session_subject = _normalize_subject_topic(session.subject)
    session_topics = _split_session_topics(session.topic or "")

    # Subject and topic are both required.
    if not session_subject or not session_topics:
        return []

    # Retrieve approved questions only.
    approved_questions = (
        db.query(Question)
        .filter(
            Question.is_approved.is_(True)
        )
        .order_by(Question.id.desc())
        .all()
    )

    matching_questions = []

    for question in approved_questions:

        question_subject = _normalize_subject_topic(
            question.subject
        )

        question_topic = _normalize_subject_topic(
            question.topic
        )

        # Subject must match exactly.
        if question_subject != session_subject:
            continue

        # Topic must match one of the selected session topics.
        if question_topic not in session_topics:
            continue

        matching_questions.append(question)

    # Remove duplicate question text.
    # Keep the latest approved record.
    unique_questions = []
    seen_questions = set()

    for question in matching_questions:

        normalized_question = _normalize_answer(
            question.question_text
        )

        if (
            normalized_question
            and normalized_question not in seen_questions
        ):
            seen_questions.add(normalized_question)
            unique_questions.append(question)

    return unique_questions


def _assign_randomized_questions(
    db: Session,
    session: VivaSession,
    participant: SessionParticipant
) -> List[int]:

    approved = _get_available_questions(db, session)

    difficulty_mix = session.difficulty_mix or {}

    difficulty_aliases = {
        "basic": "easy",
        "intermediate": "medium",
        "advanced": "hard",
        "easy": "easy",
        "medium": "medium",
        "hard": "hard",
    }

    difficulty_map = {
        "easy": [],
        "medium": [],
        "hard": [],
    }

    for question in approved:
        difficulty = (question.difficulty or "").lower().strip()

        if difficulty in difficulty_map:
            difficulty_map[difficulty].append(question)

    selected = []
    requested_total = 0

    for requested_level, count in difficulty_mix.items():

        actual_level = difficulty_aliases.get(
            requested_level.lower().strip()
        )

        if not actual_level:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid difficulty level: {requested_level}"
            )

        count = int(count)

        if count < 0:
            raise HTTPException(
                status_code=400,
                detail="Difficulty count cannot be negative."
            )

        requested_total += count

        available = difficulty_map[actual_level].copy()

        if len(available) < count:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Not enough {actual_level} questions for the "
                    f"selected subject and topics. "
                    f"Required: {count}, available: {len(available)}."
                )
            )

        random.shuffle(available)
        selected.extend(available[:count])

    if requested_total != session.question_count:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Difficulty mix total must equal question count "
                f"({session.question_count}). "
                f"Current total: {requested_total}."
            )
        )

    if len(selected) != session.question_count:
        raise HTTPException(
            status_code=400,
            detail="Could not assign the required number of questions."
        )

    random.shuffle(selected)

    participant.randomized_question_ids = [
        question.id for question in selected
    ]

    return participant.randomized_question_ids


def _get_participant(
    db: Session,
    session_id: int,
    student_id: int
):
    return (
        db.query(SessionParticipant)
        .filter(
            SessionParticipant.session_id == session_id,
            SessionParticipant.student_id == student_id,
        )
        .first()
    )


def _get_original_answers(
    db: Session,
    session_id: int,
    student_id: int
):
    return (
        db.query(Answer)
        .filter(
            Answer.session_id == session_id,
            Answer.student_id == student_id,
            Answer.is_followup == False,  # noqa: E712
        )
        .all()
    )


# ---------------------------------------------------------
# LIST VIVA SESSIONS
# ---------------------------------------------------------

@router.get("/")
def list_viva_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "admin":
        sessions = (
            db.query(VivaSession)
            .order_by(VivaSession.created_at.desc())
            .all()
        )

    elif current_user.role == "examiner":
        sessions = (
            db.query(VivaSession)
            .filter(VivaSession.examiner_id == current_user.id)
            .order_by(VivaSession.created_at.desc())
            .all()
        )

    else:
        participant_session_ids = [
            p.session_id
            for p in db.query(SessionParticipant)
            .filter(SessionParticipant.student_id == current_user.id)
            .all()
        ]

        sessions = (
            db.query(VivaSession)
            .filter(VivaSession.id.in_(participant_session_ids))
            .order_by(VivaSession.created_at.desc())
            .all()
            if participant_session_ids
            else []
        )

    output = []

    for session in sessions:
        output.append(
            {
                "id": session.id,
                "title": session.title,
                "subject": session.subject,
                "topic": session.topic,
                "description": session.description,
                "examiner_id": session.examiner_id,
                "examiner_name": (
                    session.examiner.full_name
                    if session.examiner else ""
                ),
                "duration_minutes": session.duration_minutes,
                "question_count": session.question_count,
                "status": session.status,
                "difficulty_mix": session.difficulty_mix,
                "allow_ai_followup": session.allow_ai_followup,
                "require_dual_camera": session.require_dual_camera,
                "participant_count": len(session.participants),
                "approved_questions_count": sum(
                    1 for q in session.questions if q.is_approved
                ),
                "start_time": session.start_time,
                "end_time": session.end_time,
                "created_at": session.created_at,
            }
        )

    return output


# ---------------------------------------------------------
# CREATE VIVA SESSION
# ---------------------------------------------------------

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

    for student_id in set(payload.student_ids):
        student = (
            db.query(User)
            .filter(
                User.id == student_id,
                User.role == "student",
            )
            .first()
        )

        if not student:
            continue

        accessibility = (
            db.query(AccessibilitySetting)
            .filter(
                AccessibilitySetting.student_id == student_id
            )
            .first()
        )

        extra_time = (
            accessibility.extra_time_minutes
            if accessibility
            and accessibility.approval_status == "approved"
            else 0
        )

        participant = SessionParticipant(
            session_id=session.id,
            student_id=student_id,
            extra_time_minutes=extra_time,
        )

        db.add(participant)
        db.flush()

        _assign_randomized_questions(
            db,
            session,
            participant
        )

        db.add(
            CameraSession(
                session_id=session.id,
                student_id=student_id,
                pairing_token=generate_pairing_token(),
            )
        )

    db.commit()
    db.refresh(session)

    record_audit_log(
        db,
        "viva.create",
        "viva_session",
        str(session.id),
        actor_user_id=current_user.id,
    )

    return {
        "id": session.id,
        "title": session.title,
        "status": session.status,
    }


# ---------------------------------------------------------
# GET VIVA SESSION DETAILS
# ---------------------------------------------------------

@router.get("/{session_id}")
def get_viva_session_detail(
    session_id: int,
    current_user: User = Depends(get_current_user),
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
            detail="Viva session not found."
        )

    if current_user.role == "examiner":
        if session.examiner_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You are not authorized to view this session."
            )

    if current_user.role == "student":
        participant = _get_participant(
            db,
            session_id,
            current_user.id
        )

        if not participant:
            raise HTTPException(
                status_code=403,
                detail="You are not enrolled in this viva session."
            )

    participants_data = []
    assigned_question_ids = set()

    for participant in session.participants:

        if current_user.role == "student":
            if participant.student_id != current_user.id:
                continue

        assigned_question_ids.update(
            participant.randomized_question_ids or []
        )

        camera = (
            db.query(CameraSession)
            .filter(
                CameraSession.session_id == session.id,
                CameraSession.student_id == participant.student_id,
            )
            .first()
        )

        accessibility = (
            db.query(AccessibilitySetting)
            .filter(
                AccessibilitySetting.student_id == participant.student_id
            )
            .first()
        )

        participants_data.append(
            {
                "id": participant.id,
                "student_id": participant.student_id,
                "student_name": (
                    participant.student.full_name
                    if participant.student else ""
                ),
                "student_email": (
                    participant.student.email
                    if participant.student else ""
                ),
                "student_code": (
                    participant.student.student_profile.student_code
                    if (
                        participant.student
                        and participant.student.student_profile
                    )
                    else ""
                ),
                "status": participant.status,
                "extra_time_minutes": participant.extra_time_minutes,
                "score": participant.score,
                "randomized_question_ids": (
                    participant.randomized_question_ids
                ),
                "joined_at": participant.joined_at,
                "completed_at": participant.completed_at,
                "camera": {
                    "pairing_token": (
                        camera.pairing_token if camera else None
                    ),
                    "primary_status": (
                        camera.primary_status if camera
                        else "disconnected"
                    ),
                    "secondary_status": (
                        camera.secondary_status if camera
                        else "disconnected"
                    ),
                    "primary_consent": (
                        camera.primary_consent if camera else False
                    ),
                    "secondary_consent": (
                        camera.secondary_consent if camera else False
                    ),
                    "disconnection_count": (
                        camera.disconnection_count if camera else 0
                    ),
                },
                "accessibility": {
                    "eye_contact_exemption": (
                        accessibility.eye_contact_exemption
                        if accessibility else False
                    ),
                    "head_movement_exemption": (
                        accessibility.head_movement_exemption
                        if accessibility else False
                    ),
                    "extra_time_minutes": (
                        accessibility.extra_time_minutes
                        if accessibility else 0
                    ),
                    "approval_status": (
                        accessibility.approval_status
                        if accessibility else "approved"
                    ),
                },
            }
        )

    questions_data = []

    if current_user.role in ("admin", "examiner"):
        questions = (
            db.query(Question)
            .filter(
                Question.id.in_(assigned_question_ids)
            )
            .all()
            if assigned_question_ids
            else []
        )

        questions_data = [
            {
                "id": question.id,
                "session_id": question.session_id,
                "subject": question.subject,
                "topic": question.topic,
                "category": question.category,
                "difficulty": question.difficulty,
                "question_text": question.question_text,
                "expected_answer_points": (
                    question.expected_answer_points
                ),
                "is_approved": question.is_approved,
                "is_ai_generated": question.is_ai_generated,
                "ai_provider": question.ai_provider,
                "created_at": question.created_at,
            }
            for question in questions
        ]

    return {
        "id": session.id,
        "title": session.title,
        "subject": session.subject,
        "topic": session.topic,
        "description": session.description,
        "examiner_id": session.examiner_id,
        "examiner_name": (
            session.examiner.full_name if session.examiner else ""
        ),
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


# ---------------------------------------------------------
# UPDATE VIVA SESSION
# ---------------------------------------------------------

@router.patch("/{session_id}")
def update_viva_session(
    session_id: int,
    payload: VivaSessionUpdate,
    current_user: User = Depends(require_roles("examiner", "admin")),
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
            detail="Viva session not found."
        )

    if (
        current_user.role == "examiner"
        and session.examiner_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to update this session."
        )

    fields = (
        "title",
        "topic",
        "description",
        "duration_minutes",
        "question_count",
        "status",
        "allow_ai_followup",
        "require_dual_camera",
    )

    for field in fields:
        value = getattr(payload, field)

        if value is not None:
            setattr(session, field, value)

    db.commit()
    db.refresh(session)

    return {
        "id": session.id,
        "status": session.status,
        "title": session.title,
    }


# ---------------------------------------------------------
# START VIVA SESSION
# ---------------------------------------------------------

@router.post("/{session_id}/start")
async def start_viva_session(
    session_id: int,
    current_user: User = Depends(require_roles("examiner", "admin")),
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
            detail="Session not found."
        )

    if (
        current_user.role == "examiner"
        and session.examiner_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to start this session."
        )

    if session.status == "completed":
        raise HTTPException(
            status_code=400,
            detail="This session has already been completed."
        )

    for participant in session.participants:
        if not participant.randomized_question_ids:
            _assign_randomized_questions(
                db,
                session,
                participant
            )

        if len(participant.randomized_question_ids or []) < session.question_count:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Not enough approved questions for student "
                    f"{participant.student_id}. "
                    f"Required: {session.question_count}, "
                    f"available: "
                    f"{len(participant.randomized_question_ids or [])}."
                )
            )

    session.status = "active"

    if not session.start_time:
        session.start_time = datetime.now(timezone.utc)

    db.commit()

    record_audit_log(
        db,
        "viva.start",
        "viva_session",
        str(session.id),
        actor_user_id=current_user.id,
    )

    await ws_manager.broadcast_event(
        str(session.id),
        {
            "event": "session_started",
            "session_id": session.id,
            "title": session.title,
        },
    )

    return {
        "id": session.id,
        "status": session.status,
        "start_time": session.start_time,
    }


# ---------------------------------------------------------
# END VIVA SESSION
# ---------------------------------------------------------

@router.post("/{session_id}/end")
async def end_viva_session(
    session_id: int,
    current_user: User = Depends(require_roles("examiner", "admin")),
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
            detail="Session not found."
        )

    if (
        current_user.role == "examiner"
        and session.examiner_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to end this session."
        )

    session.status = "completed"
    session.end_time = datetime.now(timezone.utc)

    db.commit()

    record_audit_log(
        db,
        "viva.end",
        "viva_session",
        str(session.id),
        actor_user_id=current_user.id,
    )

    await ws_manager.broadcast_event(
        str(session.id),
        {
            "event": "session_ended",
            "session_id": session.id,
            "title": session.title,
        },
    )

    return {
        "id": session.id,
        "status": session.status,
        "end_time": session.end_time,
    }


# ---------------------------------------------------------
# ENROLL STUDENTS
# ---------------------------------------------------------

@router.post("/{session_id}/enroll")
def enroll_students(
    session_id: int,
    payload: EnrollStudentsRequest,
    current_user: User = Depends(require_roles("examiner", "admin")),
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
            detail="Session not found."
        )

    if (
        current_user.role == "examiner"
        and session.examiner_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to enroll students."
        )

    added = []

    for student_id in set(payload.student_ids):

        exists = _get_participant(
            db,
            session_id,
            student_id
        )

        if exists:
            continue

        student = (
            db.query(User)
            .filter(
                User.id == student_id,
                User.role == "student",
            )
            .first()
        )

        if not student:
            continue

        accessibility = (
            db.query(AccessibilitySetting)
            .filter(
                AccessibilitySetting.student_id == student_id
            )
            .first()
        )

        extra_time = (
            accessibility.extra_time_minutes
            if accessibility
            and accessibility.approval_status == "approved"
            else 0
        )

        participant = SessionParticipant(
            session_id=session_id,
            student_id=student_id,
            extra_time_minutes=extra_time,
        )

        db.add(participant)
        db.flush()

        _assign_randomized_questions(
            db,
            session,
            participant
        )

        camera = (
            db.query(CameraSession)
            .filter(
                CameraSession.session_id == session_id,
                CameraSession.student_id == student_id,
            )
            .first()
        )

        if not camera:
            db.add(
                CameraSession(
                    session_id=session_id,
                    student_id=student_id,
                    pairing_token=generate_pairing_token(),
                )
            )

        added.append(student_id)

    db.commit()

    return {"enrolled_student_ids": added}


# ---------------------------------------------------------
# RANDOMIZE QUESTIONS
# ---------------------------------------------------------

@router.post("/{session_id}/randomize")
def rerandomize_questions(
    session_id: int,
    current_user: User = Depends(require_roles("examiner", "admin")),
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
            detail="Session not found."
        )

    if (
        current_user.role == "examiner"
        and session.examiner_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to randomize this session."
        )

    if session.status == "active":
        raise HTTPException(
            status_code=400,
            detail="Cannot randomize questions after the session has started."
        )

    mapping = {}

    for participant in session.participants:
        question_ids = _assign_randomized_questions(
            db,
            session,
            participant
        )

        mapping[participant.student_id] = question_ids

    db.commit()

    return {
        "session_id": session_id,
        "assignments": mapping,
    }


# ---------------------------------------------------------
# STUDENT JOIN VIVA
# ---------------------------------------------------------

@router.post("/{session_id}/join")
async def student_join_viva(
    session_id: int,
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
            detail="Session not found."
        )

    participant = _get_participant(
        db,
        session_id,
        current_user.id
    )

    if not participant:
        raise HTTPException(
            status_code=403,
            detail="Not enrolled in this session."
        )

    if session.status != "active":
        raise HTTPException(
            status_code=400,
            detail="The viva session is not active yet."
        )

    if participant.status == "completed":
        raise HTTPException(
            status_code=400,
            detail="You have already completed this viva."
        )

    if not participant.randomized_question_ids:
        _assign_randomized_questions(
            db,
            session,
            participant
        )

    if participant.status == "enrolled":
        participant.status = "in_progress"
        participant.joined_at = datetime.now(timezone.utc)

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

    question_ids = participant.randomized_question_ids or []

    questions = (
        db.query(Question)
        .filter(Question.id.in_(question_ids))
        .all()
        if question_ids
        else []
    )

    question_map = {
        question.id: question
        for question in questions
    }

    ordered_questions = [
        {
            "id": question_map[question_id].id,
            "category": question_map[question_id].category,
            "difficulty": question_map[question_id].difficulty,
            "question_text": question_map[question_id].question_text,
            "topic": question_map[question_id].topic,
        }
        for question_id in question_ids
        if question_id in question_map
    ]

    answers = (
        db.query(Answer)
        .filter(
            Answer.session_id == session_id,
            Answer.student_id == current_user.id,
        )
        .all()
    )

    return {
        "session_id": session_id,
        "participant_status": participant.status,
        "joined_at": participant.joined_at,
        "duration_minutes": session.duration_minutes,
        "extra_time_minutes": participant.extra_time_minutes,
        "questions": ordered_questions,
        "answers": [
            {
                "id": answer.id,
                "question_id": answer.question_id,
                "answer_text": answer.answer_text,
                "is_followup": answer.is_followup,
                "submitted_at": answer.submitted_at,
            }
            for answer in answers
        ],
    }


# ---------------------------------------------------------
# SUBMIT ANSWER
# ---------------------------------------------------------

@router.post("/{session_id}/answers")
async def submit_answer(
    session_id: int,
    payload: SubmitAnswerRequest,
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
            detail="Viva session not found."
        )

    participant = _get_participant(
        db,
        session_id,
        current_user.id
    )

    if not participant:
        raise HTTPException(
            status_code=404,
            detail="Enrollment not found."
        )

    if session.status != "active":
        raise HTTPException(
            status_code=400,
            detail="The viva session is not active."
        )

    if participant.status != "in_progress":
        raise HTTPException(
            status_code=400,
            detail="Your viva is not in progress or is already completed."
        )

    answer_text = (payload.answer_text or "").strip()

    if not answer_text:
        raise HTTPException(
            status_code=400,
            detail="Answer cannot be empty."
        )

    assigned_ids = participant.randomized_question_ids or []

    if payload.question_id not in assigned_ids:
        raise HTTPException(
            status_code=403,
            detail="This question is not assigned to you."
        )

    question = (
        db.query(Question)
        .filter(Question.id == payload.question_id)
        .first()
    )

    if not question:
        raise HTTPException(
            status_code=404,
            detail="Question not found."
        )

    # One submission per question.
    existing_question_answer = (
        db.query(Answer)
        .filter(
            Answer.session_id == session_id,
            Answer.student_id == current_user.id,
            Answer.question_id == payload.question_id,
            Answer.is_followup == False,  # noqa: E712
        )
        .first()
    )

    if existing_question_answer:
        raise HTTPException(
            status_code=409,
            detail=(
                "You have already submitted an answer for this question. "
                "Second submission is not allowed."
            )
        )

    # Prevent the same or very similar answer for another question.
    previous_answers = _get_original_answers(
        db,
        session_id,
        current_user.id
    )

    for previous_answer in previous_answers:
        if _is_duplicate_answer(
            answer_text,
            previous_answer.answer_text
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "You have already used the same or a very similar "
                    "answer for another question. Please write a "
                    "different answer for this question."
                )
            )

    evaluation = await evaluate_answer(
        question=question.question_text,
        expected_answer_points=(
            question.expected_answer_points or ""
        ),
        student_answer=answer_text,
    )

    answer = Answer(
        session_id=session_id,
        question_id=payload.question_id,
        student_id=current_user.id,
        answer_text=answer_text,
        score=evaluation["score"],
        examiner_feedback=evaluation["feedback"],
        is_followup=False,
    )

    db.add(answer)
    db.commit()
    db.refresh(answer)

    return {
        "answer_id": answer.id,
        "submitted_at": answer.submitted_at,
        "score": answer.score,
        "examiner_feedback": answer.examiner_feedback,
        "evaluation_provider": evaluation["provider"],
        "followup_question": None,
    }


# ---------------------------------------------------------
# COMPLETE VIVA
# ---------------------------------------------------------

@router.post("/{session_id}/complete")
async def complete_viva(
    session_id: int,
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
            detail="Viva session not found."
        )

    participant = _get_participant(
        db,
        session_id,
        current_user.id
    )

    if not participant:
        raise HTTPException(
            status_code=404,
            detail="Enrollment not found."
        )

    if participant.status == "completed":
        raise HTTPException(
            status_code=400,
            detail="You have already completed this viva."
        )

    if participant.status != "in_progress":
        raise HTTPException(
            status_code=400,
            detail="You must join the viva before completing it."
        )

    assigned_ids = participant.randomized_question_ids or []

    if not assigned_ids:
        raise HTTPException(
            status_code=400,
            detail="No questions have been assigned to you."
        )

    student_answers = _get_original_answers(
        db,
        session_id,
        current_user.id
    )

    answered_question_ids = {
        answer.question_id
        for answer in student_answers
    }

    missing_question_ids = [
        question_id
        for question_id in assigned_ids
        if question_id not in answered_question_ids
    ]

    if missing_question_ids:
        raise HTTPException(
            status_code=400,
            detail=(
                f"You must answer all {len(assigned_ids)} questions "
                f"before completing the viva. "
                f"Remaining questions: {len(missing_question_ids)}."
            )
        )

    if len(answered_question_ids) != len(assigned_ids):
        raise HTTPException(
            status_code=400,
            detail="Answer all assigned questions before completing."
        )

    scored_answers = [
        answer for answer in student_answers
        if answer.score is not None
    ]

    if scored_answers:
        total_score = sum(
            answer.score for answer in scored_answers
        )

        participant.score = round(
            total_score / len(scored_answers),
            2
        )
    else:
        participant.score = None

    participant.status = "completed"
    participant.completed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(participant)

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
        "completed_at": participant.completed_at,
        "score": participant.score,
    }


# ---------------------------------------------------------
# EXAMINER: VIEW SESSION ANSWERS
# ---------------------------------------------------------

@router.get("/{session_id}/answers")
def get_session_answers(
    session_id: int,
    current_user: User = Depends(require_roles("examiner", "admin")),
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
            detail="Viva session not found."
        )

    if (
        current_user.role == "examiner"
        and session.examiner_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to view these answers."
        )

    answers = (
        db.query(Answer)
        .filter(Answer.session_id == session_id)
        .order_by(Answer.submitted_at.desc())
        .all()
    )

    return [
        {
            "id": answer.id,
            "session_id": answer.session_id,
            "question_id": answer.question_id,
            "question_text": (
                answer.question.question_text
                if answer.question else ""
            ),
            "expected_answer_points": (
                answer.question.expected_answer_points
                if answer.question else ""
            ),
            "student_id": answer.student_id,
            "student_name": (
                answer.student.full_name
                if answer.student else ""
            ),
            "answer_text": answer.answer_text,
            "score": answer.score,
            "examiner_feedback": answer.examiner_feedback,
            "submitted_at": answer.submitted_at,
        }
        for answer in answers
    ]


# ---------------------------------------------------------
# EXAMINER: GRADE ANSWER
# ---------------------------------------------------------

@router.patch("/answers/{answer_id}/grade")
def grade_answer(
    answer_id: int,
    payload: GradeAnswerRequest,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    answer = (
        db.query(Answer)
        .filter(Answer.id == answer_id)
        .first()
    )

    if not answer:
        raise HTTPException(
            status_code=404,
            detail="Answer not found."
        )

    session = (
        db.query(VivaSession)
        .filter(VivaSession.id == answer.session_id)
        .first()
    )

    if (
        current_user.role == "examiner"
        and session
        and session.examiner_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to grade this answer."
        )

    answer.score = payload.score
    answer.examiner_feedback = payload.examiner_feedback

    db.flush()

    student_answers = (
        db.query(Answer)
        .filter(
            Answer.session_id == answer.session_id,
            Answer.student_id == answer.student_id,
            Answer.is_followup == False,  # noqa: E712
            Answer.score.isnot(None),
        )
        .all()
    )

    if student_answers:
        average_score = (
            sum(a.score for a in student_answers)
            / len(student_answers)
        )

        participant = _get_participant(
            db,
            answer.session_id,
            answer.student_id
        )

        if participant:
            participant.score = round(average_score, 2)

    db.commit()

    return {
        "id": answer.id,
        "score": answer.score,
        "examiner_feedback": answer.examiner_feedback,
    }
