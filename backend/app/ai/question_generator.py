import json
import random
import re
from typing import Any, Dict, List, Tuple
import httpx

from app.core.config import get_settings

settings = get_settings()

RULE_BASED_BANK: Dict[str, List[Dict[str, str]]] = {
    "operating systems": [
        {
            "category": "basic",
            "difficulty": "easy",
            "question_text": "Differentiate between a process and a thread in terms of memory space and context-switching overhead.",
            "expected_answer_points": "Processes have isolated address spaces; threads share heap/code and switch faster with shared page tables.",
        },
        {
            "category": "intermediate",
            "difficulty": "medium",
            "question_text": "Explain how priority inversion occurs in real-time scheduling and how priority inheritance resolves it.",
            "expected_answer_points": "Low-priority task holds lock needed by high-priority task while medium-priority preempts; inheritance boosts lock holder priority.",
        },
        {
            "category": "conceptual",
            "difficulty": "medium",
            "question_text": "Why do modern operating systems use multi-level page tables instead of a single flat page table?",
            "expected_answer_points": "Reduces contiguous memory footprint by allocating page-table pages only for active virtual address regions.",
        },
        {
            "category": "application",
            "difficulty": "hard",
            "question_text": "Given a workload experiencing high page fault rates, what metrics would you inspect to diagnose thrashing vs cold-start misses?",
            "expected_answer_points": "CPU utilization drop alongside disk swap queue spike, working-set size vs available frames.",
        },
        {
            "category": "advanced",
            "difficulty": "hard",
            "question_text": "Compare copy-on-write fork semantics with vfork and posix_spawn for high-throughput server process creation.",
            "expected_answer_points": "COW shares pages until write; vfork suspends parent; posix_spawn avoids copying large page tables.",
        },
    ],
    "artificial intelligence": [
        {
            "category": "basic",
            "difficulty": "easy",
            "question_text": "What distinguishes an autonomous AI agent from a stateless single-turn LLM completion call?",
            "expected_answer_points": "Agents maintain state/goals, invoke external tools/actions in a loop, and observe environment feedback.",
        },
        {
            "category": "intermediate",
            "difficulty": "medium",
            "question_text": "Explain the principle of least privilege as applied to autonomous AI agents calling backend APIs.",
            "expected_answer_points": "Grant only minimal scoped permissions, enforce policy gates server-side, require human approval for sensitive writes.",
        },
        {
            "category": "conceptual",
            "difficulty": "medium",
            "question_text": "Why is an out-of-band permission engine safer than relying solely on system prompt instructions to restrict agent behavior?",
            "expected_answer_points": "Prompt injection or reasoning errors can override prompt text; code-level policy validation cannot be talked past.",
        },
        {
            "category": "application",
            "difficulty": "hard",
            "question_text": "Design an audit logging and human-in-the-loop escalation workflow for an AI agent requesting student exam records.",
            "expected_answer_points": "Intercept call -> check policy -> queue approval request -> admin reviews -> log immutable decision -> issue time-limited grant.",
        },
        {
            "category": "advanced",
            "difficulty": "hard",
            "question_text": "How do you prevent false-positive proctoring penalties while maintaining exam integrity for neurodivergent students?",
            "expected_answer_points": "Explicit accommodation profiles, exempt gaze/head posture alerts, keep multi-person/obstruction checks, require human review.",
        },
    ],
    "computer networks": [
        {
            "category": "basic",
            "difficulty": "easy",
            "question_text": "Explain why WebRTC uses UDP (via ICE/STUN/TURN) rather than TCP for live proctoring video streams.",
            "expected_answer_points": "Avoids head-of-line blocking and retransmission latency spikes; tolerates minor packet loss for real-time media.",
        },
        {
            "category": "intermediate",
            "difficulty": "medium",
            "question_text": "Describe the role of WebSocket signaling during a WebRTC peer-to-peer connection handshake.",
            "expected_answer_points": "Exchanges SDP offer/answer and ICE candidates before direct media channel establishes.",
        },
        {
            "category": "conceptual",
            "difficulty": "medium",
            "question_text": "How does TLS protect JWT bearer tokens in transit, and why is short token expiration still necessary?",
            "expected_answer_points": "TLS encrypts channel; short expiry limits blast radius if token leaks on client storage or logs.",
        },
        {
            "category": "application",
            "difficulty": "hard",
            "question_text": "If a student's mobile camera behind symmetric NAT fails to connect via STUN, how does TURN resolve the media path?",
            "expected_answer_points": "Relays encrypted media packets through a public TURN relay server when direct P2P hole-punching fails.",
        },
    ],
}

def _rule_based_questions(
    subject: str,
    topic: str,
    count: int,
    categories: List[str],
    difficulty: str
) -> List[Dict[str, str]]:

    subj_key = subject.strip().lower()
    topic_key = topic.strip().lower()

    # OSI Model - use only valid OSI-specific questions
    if subj_key == "computer networks" and "osi" in topic_key:
        pool = [
            {
                "category": "basic",
                "difficulty": "easy",
                "question_text": "Explain the seven layers of the OSI model and their functions.",
                "expected_answer_points": "Physical, Data Link, Network, Transport, Session, Presentation, Application layers and their functions."
            },
            {
                "category": "intermediate",
                "difficulty": "medium",
                "question_text": "How does the Network Layer perform logical addressing and routing?",
                "expected_answer_points": "IP addressing, packet forwarding, routing tables and path selection."
            },
            {
                "category": "conceptual",
                "difficulty": "medium",
                "question_text": "Differentiate between the OSI Data Link Layer and Physical Layer.",
                "expected_answer_points": "Data Link handles framing and MAC addressing; Physical handles transmission of raw bits."
            },
            {
                "category": "application",
                "difficulty": "hard",
                "question_text": "Explain how the Transport Layer provides reliable data transmission.",
                "expected_answer_points": "TCP, segmentation, sequencing, acknowledgements, error recovery and flow control."
            },
            {
                "category": "advanced",
                "difficulty": "hard",
                "question_text": "Explain encapsulation and decapsulation in the OSI model.",
                "expected_answer_points": "Each layer adds headers during encapsulation and removes them during decapsulation."
            }
        ]

        random.shuffle(pool)

        return [
            {
                "category": item["category"],
                "difficulty": item["difficulty"],
                "question_text": item["question_text"],
                "expected_answer_points": item["expected_answer_points"],
                "ai_provider": "rule_based_fallback"
            }
            for item in pool[:min(count, len(pool))]
        ]

    # Other subjects and topics
    pool = list(RULE_BASED_BANK.get(subj_key, []))

    templates = [
        (
            "basic",
            "easy",
            f"Define the core principles of {topic} in {subject} and explain why they matter in practice.",
            f"Accurate definition of {topic}, key components, and real-world motivation."
        ),
        (
            "intermediate",
            "medium",
            f"Compare two common approaches or trade-offs used when implementing {topic} in {subject}.",
            f"Clear comparison of complexity, latency/accuracy trade-offs, and failure modes in {topic}."
        ),
        (
            "conceptual",
            "medium",
            f"What underlying assumptions or constraints govern {topic} within {subject}, and what breaks if they are violated?",
            f"Identifies core invariants, edge cases, and failure behavior for {topic}."
        ),
        (
            "application",
            "hard",
            f"Walk through how you would design, debug, or scale a real system using {topic} in {subject}.",
            f"Step-by-step architecture, bottleneck analysis, and verification strategy for {topic}."
        ),
        (
            "advanced",
            "hard",
            f"Critique an edge-case failure scenario in {topic} ({subject}) and propose an engineering mitigation.",
            f"Root-cause analysis, concrete mitigation, and trade-offs."
        )
    ]

    existing_texts = {q["question_text"].strip().lower() for q in pool}

    for cat, diff, q_txt, ans in templates:
        if q_txt.strip().lower() not in existing_texts:
            pool.append({
                "category": cat,
                "difficulty": diff,
                "question_text": q_txt,
                "expected_answer_points": ans
            })
            existing_texts.add(q_txt.strip().lower())

    filtered = [
        q for q in pool
        if (not categories or q["category"] in categories)
        and (difficulty == "mixed" or q["difficulty"] == difficulty)
    ]

    if not filtered:
        filtered = pool

    # Remove duplicate questions
    unique_questions = []
    seen_texts = set()

    for item in filtered:
        question_text = item["question_text"].strip().lower()

        if question_text not in seen_texts:
            seen_texts.add(question_text)
            unique_questions.append(item)

    random.shuffle(unique_questions)

    results = []

    for item in unique_questions[:count]:
        results.append({
            "category": item["category"],
            "difficulty": item["difficulty"],
            "question_text": item["question_text"],
            "expected_answer_points": item["expected_answer_points"],
            "ai_provider": "rule_based_fallback"
        })

    return results

async def generate_viva_questions(
    subject: str,
    topic: str,
    count: int = 5,
    categories: List[str] | None = None,
    difficulty: str = "mixed",
) -> Tuple[List[Dict[str, str]], str, str]:
    """
    Returns (questions_list, provider_used, status_message).
    Uses configured external LLM provider when AI_API_KEY is present; otherwise uses rule-based bank.
    """
    cats = categories or ["basic", "intermediate", "advanced", "conceptual", "application"]
    provider = settings.AI_PROVIDER.lower().strip()
    api_key = settings.AI_API_KEY.strip()

    if not api_key or provider == "rule_based":
        qs = _rule_based_questions(subject, topic, count, cats, difficulty)
        return qs, "rule_based", "Generated using built-in deterministic question bank (external AI key not configured)."

    prompt = (
        f"Generate {count} oral viva examination questions for subject '{subject}' on topic '{topic}'. "
        f"Allowed categories: {cats}. Difficulty preference: {difficulty}. "
        "Return ONLY valid JSON array of objects with keys: category, difficulty (easy|medium|hard), "
        "question_text, expected_answer_points."
    )

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if provider == "openai":
                base_url = settings.AI_BASE_URL.strip() or "https://api.openai.com/v1"
                resp = await client.post(
                    f"{base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": settings.AI_MODEL or "gpt-4o-mini",
                        "messages": [
                            {"role": "system", "content": "You are an academic viva examiner returning strict JSON."},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.7,
                    },
                )
                resp.raise_for_status()
                raw_text = resp.json()["choices"][0]["message"]["content"]
            elif provider == "gemini":
                model = settings.AI_MODEL or "gemini-2.0-flash"
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                resp.raise_for_status()
                raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            else:
                raise ValueError(f"Unsupported AI_PROVIDER '{provider}', falling back.")

        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        parsed = json.loads(cleaned)
        if not isinstance(parsed, list):
            raise ValueError("AI response was not a JSON array")

        normalized = []
        for item in parsed[:count]:
            normalized.append(
                {
                    "category": str(item.get("category", "conceptual")).lower(),
                    "difficulty": str(item.get("difficulty", "medium")).lower(),
                    "question_text": str(item.get("question_text", "")).strip(),
                    "expected_answer_points": str(item.get("expected_answer_points", "")).strip(),
                    "ai_provider": provider,
                }
            )
        return normalized, provider, f"Generated via external provider ({provider})."
    except Exception as exc:
        qs = _rule_based_questions(subject, topic, count, cats, difficulty)
        return qs, "rule_based_fallback", f"External AI provider unavailable ({type(exc).__name__}); used rule-based fallback."


async def generate_followup_question(subject: str, topic: str, original_question: str, student_answer: str) -> Dict[str, str]:
    provider = settings.AI_PROVIDER.lower().strip()
    api_key = settings.AI_API_KEY.strip()

    if api_key and provider == "openai":
        try:
            base_url = settings.AI_BASE_URL.strip() or "https://api.openai.com/v1"
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": settings.AI_MODEL or "gpt-4o-mini",
                        "messages": [
                            {"role": "system", "content": "Generate one concise probing follow-up viva question as JSON {question_text, expected_answer_points}."},
                            {"role": "user", "content": f"Subject: {subject}\nTopic: {topic}\nQuestion: {original_question}\nStudent Answer: {student_answer}"},
                        ],
                    },
                )
                resp.raise_for_status()
                raw = resp.json()["choices"][0]["message"]["content"].strip()
                if raw.startswith("```"):
                    raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
                data = json.loads(raw)
                return {
                    "question_text": data.get("question_text", ""),
                    "expected_answer_points": data.get("expected_answer_points", ""),
                    "ai_provider": provider,
                }
        except Exception:
            pass

    snippet = student_answer.strip()[:100]
    return {
        "question_text": f"Follow-up on {topic}: Based on your point ('{snippet}...'), what edge case or failure mode could invalidate that approach?",
        "expected_answer_points": f"Identifies boundary conditions, failure cases, and mitigation strategies related to {topic}.",
        "ai_provider": "rule_based_fallback",
    }
    
async def evaluate_answer(
    question: str,
    expected_answer_points: str,
    student_answer: str,
) -> Dict[str, Any]:
    """
    Evaluate a student's viva answer.
    Returns score (0-100), feedback, and provider.
    """

    answer = student_answer.strip()

    if not answer:
        return {
            "score": 0,
            "feedback": "No answer was provided.",
            "provider": "rule_based",
        }

    provider = settings.AI_PROVIDER.lower().strip()
    api_key = settings.AI_API_KEY.strip()

    prompt = f"""
You are a fair academic viva examiner.

Evaluate the student's answer based on the question and expected answer points.

Question: {question}

Expected answer points: {expected_answer_points}

Student answer: {answer}

Consider:
- Technical correctness
- Relevant concepts
- Alternative technical wording
- Completeness
- Practical explanation

Do not require exact word matching.
Award partial marks for partially correct answers.

Return ONLY valid JSON:
{{"score": 75, "feedback": "Your feedback here"}}
"""

    # External AI evaluation when API key is configured
    if api_key and provider in ("openai", "gemini"):
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:

                if provider == "openai":
                    base_url = (
                        settings.AI_BASE_URL.strip()
                        or "https://api.openai.com/v1"
                    )

                    response = await client.post(
                        f"{base_url.rstrip('/')}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": settings.AI_MODEL or "gpt-4o-mini",
                            "messages": [
                                {
                                    "role": "system",
                                    "content": (
                                        "You are a fair academic examiner. "
                                        "Return only valid JSON."
                                    ),
                                },
                                {"role": "user", "content": prompt},
                            ],
                            "temperature": 0.2,
                        },
                    )

                    response.raise_for_status()
                    raw = response.json()["choices"][0]["message"]["content"]

                else:
                    model = settings.AI_MODEL or "gemini-2.0-flash"

                    response = await client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
                        json={
                            "contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"temperature": 0.2},
                        },
                    )

                    response.raise_for_status()
                    raw = response.json()["candidates"][0]["content"]["parts"][0]["text"]

            cleaned = raw.strip()

            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()

            result = json.loads(cleaned)

            score = max(0, min(100, round(float(result["score"]))))
            feedback = str(result["feedback"]).strip()

            return {
                "score": score,
                "feedback": feedback,
                "provider": provider,
            }

        except Exception:
            pass

    # Improved rule-based evaluation
    stop_words = {
        "the", "and", "for", "with", "from", "that", "this",
        "what", "when", "where", "which", "how", "why",
        "are", "was", "were", "have", "has", "had",
        "can", "could", "would", "should", "will",
        "may", "might", "does", "did", "not", "into",
        "their", "they", "them", "your", "you", "its",
        "about", "based", "using", "used", "related",
        "explain", "describe", "identify", "identifies",
        "approach", "answer", "question", "student",
    }

    def normalize_words(text: str) -> set:
        words = re.findall(r"[a-zA-Z0-9]+", text.lower())
        normalized = set()

        for word in words:
            if len(word) <= 2 or word in stop_words:
                continue

            if word.endswith("ies") and len(word) > 4:
                word = word[:-3] + "y"
            elif word.endswith("ing") and len(word) > 5:
                word = word[:-3]
            elif word.endswith("ed") and len(word) > 4:
                word = word[:-2]
            elif word.endswith("s") and not word.endswith("ss") and len(word) > 3:
                word = word[:-1]

            normalized.add(word)

        return normalized

    expected_words = normalize_words(expected_answer_points)
    question_words = normalize_words(question)
    answer_words = normalize_words(answer)

    # Expected concepts have higher importance.
    important_words = expected_words | question_words

    if not important_words:
        score = 0
    else:
        matched_words = important_words.intersection(answer_words)

        score = round(
            (len(matched_words) / len(important_words)) * 100
        )

        score = max(0, min(100, score))

    if score >= 80:
        feedback = (
            "Excellent answer. Most important concepts are covered "
            "with relevant technical explanation."
        )
    elif score >= 60:
        feedback = (
            "Good answer. Most concepts are relevant, but "
            "some important technical details can be improved."
        )
    elif score >= 40:
        feedback = (
            "Partially correct answer. Explain more relevant "
            "technical concepts and supporting details."
        )
    else:
        feedback = (
            "The answer needs improvement. Include the main "
            "technical concepts and explain how they work."
        )

    return {
        "score": score,
        "feedback": feedback,
        "provider": "rule_based",
    }
