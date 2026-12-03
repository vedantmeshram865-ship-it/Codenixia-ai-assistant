"""Lightweight retrieval over the business knowledge base (no external services needed)."""
import json
import re
from typing import Dict, List

from src.config import KB_PATH

_STOP = {
    "the", "a", "an", "is", "are", "of", "to", "in", "for", "and", "or", "do", "does", "i", "you", "me", "my",
    "what", "how", "can", "about", "with", "on", "at", "it", "this", "that", "be", "your", "we", "tell", "please",
}

LEAD_INTENT_WORDS = {
    "enroll", "enrol", "register", "join", "apply", "admission", "interested", "price", "pricing", "fee", "fees",
    "cost", "demo", "contact", "call", "callback", "counsellor", "counselor", "quote", "sign", "signup", "book",
}


def _tokens(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP and len(t) > 1]


def load_kb() -> List[Dict]:
    try:
        with open(KB_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def retrieve(query: str, k: int = 3) -> List[Dict]:
    """Rank knowledge-base entries by keyword / token overlap with the query."""
    q = set(_tokens(query))
    if not q:
        return []
    scored = []
    for doc in load_kb():
        kw = set()
        for w in doc.get("keywords", []):
            kw.update(_tokens(w))
        body = set(_tokens(doc.get("title", "") + " " + doc.get("content", "")))
        score = 3 * len(q & kw) + len(q & body)
        if score > 0:
            scored.append((score, doc))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [d for _, d in scored[:k]]


def detect_lead_intent(message: str) -> bool:
    return bool(set(re.findall(r"[a-z]+", message.lower())) & LEAD_INTENT_WORDS)


def fallback_answer(query: str) -> str:
    """Answer without any LLM, straight from the knowledge base."""
    docs = retrieve(query, k=2)
    if not docs:
        return (
            "I'm not sure about that one, but I can help with Codenixia's internship program, courses, "
            "automation services, fees, schedule and enrollment. You can also leave your details in the "
            "lead form and our team will get back to you."
        )
    return "\n\n".join(f"**{d['title']}**: {d['content']}" for d in docs)
