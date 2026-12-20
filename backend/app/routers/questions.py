
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.ai.question_generator import generate_viva_questions
from app.core.deps import require_roles
from app.db.database import get_db
from app.models import AIAgent, Question, User
from app.permissions.engine import permission_manager
from app.schemas.schemas import (
    GenerateQuestionsRequest,
    QuestionCreate,
    QuestionReviewRequest,
)
from app.services.audit_service import record_audit_log


router = APIRouter(
    prefix="/api/questions",
    tags=["Questions & AI Generator"],
)


VALID_DIFFICULTIES = {"easy", "medium", "hard"}

VALID_CATEGORIES = {
    "basic",
    "intermediate",
    "advanced",
    "conceptual",
    "application",
}


def normalize_difficulty(value: str | None) -> str:
    """Normalize the selected difficulty to easy, medium, or hard."""
    normalized = str(value or "").strip().lower()

    aliases = {
        "beginner": "easy",
        "basic": "easy",
        "easy": "easy",
        "intermediate": "medium",
        "moderate": "medium",
        "medium": "medium",
        "advanced": "hard",
        "difficult": "hard",
        "hard": "hard",
    }

    result = aliases.get(normalized)

    if result not in VALID_DIFFICULTIES:
        raise HTTPException(
            status_code=422,
            detail="Difficulty must be Easy, Medium, or Hard.",
        )

    return result


@router.get("/")
def list_questions(
    session_id: int | None = Query(default=None),
    subject: str | None = Query(default=None),
    approved_only: bool = Query(default=False),
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    query = db.query(Question)

    if session_id is not None:
        query = query.filter(Question.session_id == session_id)

    if subject and subject.strip():
        query = query.filter(
            Question.subject.ilike(subject.strip())
        )

    if approved_only:
        query = query.filter(Question.is_approved.is_(True))

    items = query.order_by(Question.created_at.desc()).all()

    return [
        {
            "id": item.id,
            "session_id": item.session_id,
            "subject": item.subject,
            "topic": item.topic,
            "category": item.category,
            "difficulty": item.difficulty,
            "question_text": item.question_text,
            "expected_answer_points": item.expected_answer_points,
            "is_approved": item.is_approved,
            "is_ai_generated": item.is_ai_generated,
            "ai_provider": item.ai_provider,
            "created_at": item.created_at,
        }
        for item in items
    ]


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_question(
    payload: QuestionCreate,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    difficulty = normalize_difficulty(payload.difficulty)

    q = Question(
        session_id=payload.session_id,
        created_by=current_user.id,
        subject=payload.subject.strip(),
        topic=payload.topic.strip(),
        category=payload.category,
        difficulty=difficulty,
        question_text=payload.question_text.strip(),
        expected_answer_points=payload.expected_answer_points,
        is_approved=payload.is_approved,
        is_ai_generated=False,
        ai_provider="manual",
    )

    db.add(q)
    db.commit()
    db.refresh(q)

    return {
        "id": q.id,
        "question_text": q.question_text,
        "difficulty": q.difficulty,
        "is_approved": q.is_approved,
    }


@router.post("/generate")
async def ai_generate_questions(
    payload: GenerateQuestionsRequest,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    selected_difficulty = normalize_difficulty(payload.difficulty)

    if not payload.subject or not payload.subject.strip():
        raise HTTPException(
            status_code=422,
            detail="Subject is required.",
        )

    if not payload.topic or not payload.topic.strip():
        raise HTTPException(
            status_code=422,
            detail="Topic is required.",
        )

    if payload.count < 1:
        raise HTTPException(
            status_code=422,
            detail="Question count must be at least 1.",
        )

    # PS3 Agent Permission Manager
    q_agent = (
        db.query(AIAgent)
        .filter(AIAgent.agent_type == "question_generator")
        .first()
    )

    if q_agent:
        perm_result = permission_manager.submit_agent_action(
            db=db,
            agent=q_agent,
            resource="questions",
            action="generate",
            justification=(
                f"Generate {payload.count} {selected_difficulty} "
                f"questions for {payload.subject} - {payload.topic}"
            ),
            payload_summary={
                "session_id": payload.session_id,
                "subject": payload.subject,
                "topic": payload.topic,
                "difficulty": selected_difficulty,
                "count": payload.count,
            },
            requested_by_user_id=current_user.id,
        )

        if not perm_result["executed"]:
            raise HTTPException(
                status_code=403,
                detail=(
                    "AI Question Generator blocked by PS3 permission "
                    f"policy: {perm_result['reason']}"
                ),
            )

    generated, provider_used, status_message = await generate_viva_questions(
        subject=payload.subject.strip(),
        topic=payload.topic.strip(),
        count=payload.count,
        categories=payload.categories,
        difficulty=selected_difficulty,
    )

    if not generated:
        raise HTTPException(
            status_code=400,
            detail="No questions were generated. Please try again.",
        )

    saved = []

    try:
        for item in generated:
            category = str(
                item.get("category", "conceptual")
            ).strip().lower()

            if category not in VALID_CATEGORIES:
                category = "conceptual"

            question_text = str(
                item.get("question_text", "")
            ).strip()

            if not question_text:
                continue

            expected_points = item.get(
                "expected_answer_points", []
            )

            if expected_points is None:
                expected_points = []

            # IMPORTANT:
            # Always save the difficulty selected by the Examiner.
            # Do not trust a different difficulty returned by the AI.
            q = Question(
                session_id=payload.session_id,
                created_by=current_user.id,
                subject=payload.subject.strip(),
                topic=payload.topic.strip(),
                category=category,
                difficulty=selected_difficulty,
                question_text=question_text,
                expected_answer_points=expected_points,
                is_approved=False,
                is_ai_generated=True,
                ai_provider=provider_used,
            )

            db.add(q)
            db.flush()

            saved.append(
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
                }
            )

        if not saved:
            raise HTTPException(
                status_code=400,
                detail="Generated questions did not contain valid question text.",
            )

        db.commit()

        record_audit_log(
            db=db,
            action="questions.ai_generate",
            resource_type="questions",
            resource_id=str(payload.session_id or "bank"),
            actor_user_id=current_user.id,
            details={
                "provider": provider_used,
                "count": len(saved),
                "subject": payload.subject,
                "topic": payload.topic,
                "difficulty": selected_difficulty,
            },
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "provider": provider_used,
        "status_message": status_message,
        "selected_difficulty": selected_difficulty,
        "questions": saved,
    }


@router.patch("/{question_id}/review")
def review_question(
    question_id: int,
    payload: QuestionReviewRequest,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Question)
        .filter(Question.id == question_id)
        .first()
    )

    if not q:
        raise HTTPException(
            status_code=404,
            detail="Question not found.",
        )

    if payload.question_text is not None:
        q.question_text = payload.question_text.strip()

    if payload.category is not None:
        q.category = payload.category

    if payload.difficulty is not None:
        q.difficulty = normalize_difficulty(payload.difficulty)

    q.is_approved = payload.is_approved

    db.commit()
    db.refresh(q)

    return {
        "id": q.id,
        "is_approved": q.is_approved,
        "question_text": q.question_text,
        "difficulty": q.difficulty,
    }


@router.delete("/{question_id}")
def delete_question(
    question_id: int,
    current_user: User = Depends(require_roles("examiner", "admin")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Question)
        .filter(Question.id == question_id)
        .first()
    )

    if not q:
        raise HTTPException(
            status_code=404,
            detail="Question not found.",
        )

    db.delete(q)
    db.commit()

    return {"message": "Question deleted."}
