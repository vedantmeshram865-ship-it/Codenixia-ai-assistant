"""LLM integration (Google Gemini or OpenAI over REST) with a safe knowledge-base fallback.

The public function `chat_reply` never raises: on any failure it falls back to the
knowledge-base answer so the app keeps working even without an API key.
"""
from typing import Dict, List, Optional, Tuple

import requests

from src.config import COMPANY_NAME, COMPANY_SITE, get_setting
from src.knowledge import fallback_answer, retrieve

TIMEOUT = 40
GEMINI_FALLBACK_MODELS = ["gemini-3.5-flash-lite"]


def active_provider() -> str:
    """Return 'gemini', 'openai' or 'none' depending on configured keys."""
    pref = get_setting("LLM_PROVIDER").lower()
    has_g, has_o = bool(get_setting("GEMINI_API_KEY")), bool(get_setting("OPENAI_API_KEY"))
    if pref == "openai" and has_o:
        return "openai"
    if pref == "gemini" and has_g:
        return "gemini"
    if has_g:
        return "gemini"
    if has_o:
        return "openai"
    return "none"


def build_system_prompt(user_message: str) -> str:
    docs = retrieve(user_message, k=3)
    context = "\n".join(f"- {d['title']}: {d['content']}" for d in docs) or "- (no matching knowledge found)"
    return (
        f"You are the friendly AI business assistant of {COMPANY_NAME} ({COMPANY_SITE}), a Pune-based AI / LLM / "
        "automation company that runs internships, training and business-automation services.\n"
        "Rules:\n"
        "1. Answer using the KNOWLEDGE below when relevant. Never invent prices, dates or guarantees; if unsure, say so "
        "and invite the user to submit the lead form.\n"
        "2. Be concise (max ~120 words), clear and professional.\n"
        "3. If the user shows interest in joining, pricing, a demo or contact, encourage them to fill the lead form.\n"
        "4. Politely decline requests unrelated to the business.\n\n"
        f"KNOWLEDGE:\n{context}"
    )


def _clean_history(history: List[Dict]) -> List[Dict]:
    """Keep the last 8 turns and drop leading assistant turns (APIs expect a user turn first)."""
    h = [m for m in history if m.get("role") in ("user", "assistant") and m.get("content")][-8:]
    while h and h[0]["role"] != "user":
        h.pop(0)
    return h


def _call_gemini(system: str, history: List[Dict], user_message: str) -> str:
    key = get_setting("GEMINI_API_KEY")
    preferred = get_setting("GEMINI_MODEL")
    models = ([preferred] if preferred else []) + [m for m in GEMINI_FALLBACK_MODELS if m != preferred]
    contents = [
        {"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
        for m in _clean_history(history)
    ]
    contents.append({"role": "user", "parts": [{"text": user_message}]})
    payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 2048},
    }
    last_err = "unknown error"
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        r = requests.post(url, json=payload, headers={"x-goog-api-key": key}, timeout=TIMEOUT)
        if r.status_code == 404:  # model name not available -> try next
            last_err = f"model {model} not found"
            continue
        r.raise_for_status()
        data = r.json()
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
        if text:
            return text
        last_err = "empty response"
    raise RuntimeError(last_err)


def _call_openai(system: str, history: List[Dict], user_message: str) -> str:
    key = get_setting("OPENAI_API_KEY")
    model = get_setting("OPENAI_MODEL", "gpt-4o-mini")
    messages = [{"role": "system", "content": system}]
    messages += [{"role": m["role"], "content": m["content"]} for m in _clean_history(history)]
    messages.append({"role": "user", "content": user_message})
    r = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": model, "messages": messages, "temperature": 0.4, "max_tokens": 400},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


def generate_text(system: str, user_message: str, history: Optional[List[Dict]] = None) -> Tuple[Optional[str], str]:
    """Generic LLM call. Returns (text or None, provider_used)."""
    provider = active_provider()
    history = history or []
    try:
        if provider == "gemini":
            return _call_gemini(system, history, user_message), "gemini"
        if provider == "openai":
            return _call_openai(system, history, user_message), "openai"
    except Exception:
        return None, f"{provider}-error"
    return None, "none"


def chat_reply(user_message: str, history: Optional[List[Dict]] = None) -> Tuple[str, str]:
    """Return (answer, provider). Falls back to the knowledge base if the LLM is unavailable."""
    text, provider = generate_text(build_system_prompt(user_message), user_message, history)
    if text:
        return text, provider
    answer = fallback_answer(user_message)
    label = "knowledge-base (LLM error)" if provider.endswith("-error") else "knowledge-base"
    return answer, label
