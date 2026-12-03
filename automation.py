"""Automation workflow: lead capture -> validate -> score -> AI auto-reply -> CSV log -> email notifications."""
import csv
import re
import smtplib
from email.message import EmailMessage
from typing import Dict, List, Tuple

from src import database as db
from src.config import COMPANY_NAME, COMPANY_SITE, CSV_LOG_PATH, DATA_DIR, get_setting, smtp_configured
from src.llm import generate_text

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9\s\-]{7,14}$")

HIGH_INTENT = ["enroll", "join", "apply", "register", "admission", "demo", "call", "urgent", "asap", "start", "fees", "price"]


# ----------------------------- validation -----------------------------
def validate_lead(name: str, email: str, phone: str) -> List[str]:
    errors = []
    if len(name.strip()) < 2:
        errors.append("Please enter your full name.")
    if not EMAIL_RE.match(email.strip()):
        errors.append("Please enter a valid email address.")
    if phone.strip() and not PHONE_RE.match(phone.strip()):
        errors.append("Phone number looks invalid (use 8-15 digits, optional +).")
    return errors


# ----------------------------- scoring -----------------------------
def score_lead(lead: Dict) -> Tuple[int, str]:
    """Rule-based lead score (0-100) and category Hot / Warm / Cold."""
    score = 20
    if lead.get("phone", "").strip():
        score += 20
    if lead.get("interest", "") and lead["interest"] != "Just exploring":
        score += 20
    msg = lead.get("message", "").lower()
    if len(msg) > 30:
        score += 10
    score += min(30, 10 * sum(1 for w in HIGH_INTENT if w in msg))
    if lead.get("source") == "chatbot":
        score += 10
    score = max(0, min(100, score))
    category = "Hot" if score >= 70 else "Warm" if score >= 45 else "Cold"
    return score, category


# ----------------------------- auto reply -----------------------------
def template_reply(lead: Dict) -> str:
    return (
        f"Hi {lead['name']},\n\n"
        f"Thank you for your interest in {COMPANY_NAME}! We received your enquiry about "
        f"\"{lead.get('interest') or 'our programs'}\" and a member of our team will contact you shortly.\n\n"
        f"Meanwhile, you can learn more at {COMPANY_SITE}.\n\n"
        f"Warm regards,\nTeam {COMPANY_NAME}, Pune"
    )


def generate_auto_reply(lead: Dict) -> Tuple[str, str]:
    """AI-written personalised reply (falls back to a template). Returns (text, provider)."""
    system = (
        f"You write short, warm, professional email replies for {COMPANY_NAME}, an AI/LLM/automation company in Pune. "
        "Write ONLY the email body (no subject line), under 110 words. Thank the person, acknowledge their interest and "
        "message, say the team will contact them soon, and sign off as 'Team Codenixia'. Do not invent prices or dates."
    )
    prompt = (
        f"Lead name: {lead['name']}\nInterest: {lead.get('interest', '')}\n"
        f"Message: {lead.get('message', '') or '(none)'}"
    )
    text, provider = generate_text(system, prompt)
    if text:
        return text, provider
    return template_reply(lead), "template"


# ----------------------------- CSV log -----------------------------
def append_csv_log(lead_id: int, lead: Dict, score: int, category: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    new_file = not CSV_LOG_PATH.exists()
    with open(CSV_LOG_PATH, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["id", "name", "email", "phone", "interest", "message", "source", "score", "category"])
        w.writerow([lead_id, lead["name"], lead["email"], lead.get("phone", ""), lead.get("interest", ""),
                    lead.get("message", ""), lead.get("source", "form"), score, category])


# ----------------------------- email -----------------------------
def send_email(to_addr: str, subject: str, body: str) -> None:
    host = get_setting("SMTP_HOST")
    port = int(get_setting("SMTP_PORT", "587") or 587)
    user = get_setting("SMTP_USER")
    password = get_setting("SMTP_PASSWORD")
    sender_name = get_setting("SENDER_NAME", f"{COMPANY_NAME} AI Assistant")

    msg = EmailMessage()
    msg["From"] = f"{sender_name} <{user}>"
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body)

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=30) as s:
            s.login(user, password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.ehlo()
            s.starttls()
            s.ehlo()
            s.login(user, password)
            s.send_message(msg)


# ----------------------------- main workflow -----------------------------
def process_new_lead(lead: Dict) -> Dict:
    """Run the full workflow. Returns {'lead_id': int, 'score': int, 'category': str, 'steps': [(step,status,detail)]}."""
    steps: List[Tuple[str, str, str]] = []

    def log(lead_id, step, status, detail=""):
        steps.append((step, status, detail))
        try:
            db.add_automation_log(lead_id, step, status, detail)
        except Exception:
            pass

    # 1. Score
    score, category = score_lead(lead)

    # 2. AI auto-reply
    reply, provider = generate_auto_reply(lead)

    # 3. Store in database
    lead_id = db.add_lead({**lead, "score": score, "category": category, "auto_reply": reply})
    log(lead_id, "Save lead to SQLite", "success", f"Lead #{lead_id} stored")
    log(lead_id, "Lead scoring", "success", f"Score {score}/100 -> {category}")
    log(lead_id, "AI auto-reply generation", "success", f"Generated via {provider}")

    # 4. CSV log
    try:
        append_csv_log(lead_id, lead, score, category)
        log(lead_id, "Append to CSV log", "success", CSV_LOG_PATH.name)
    except Exception as e:
        log(lead_id, "Append to CSV log", "failed", str(e)[:200])

    # 5. Emails
    if smtp_configured():
        try:
            send_email(lead["email"], f"Thanks for contacting {COMPANY_NAME}", reply)
            log(lead_id, "Email auto-reply to lead", "success", lead["email"])
        except Exception as e:
            log(lead_id, "Email auto-reply to lead", "failed", str(e)[:200])
        try:
            admin_body = (
                f"New {category} lead (score {score}) received.\n\n"
                f"Name: {lead['name']}\nEmail: {lead['email']}\nPhone: {lead.get('phone', '')}\n"
                f"Interest: {lead.get('interest', '')}\nSource: {lead.get('source', 'form')}\n"
                f"Message: {lead.get('message', '')}\n"
            )
            send_email(get_setting("ADMIN_EMAIL"), f"[{category}] New lead: {lead['name']}", admin_body)
            log(lead_id, "Email notification to admin", "success", get_setting("ADMIN_EMAIL"))
        except Exception as e:
            log(lead_id, "Email notification to admin", "failed", str(e)[:200])
    else:
        log(lead_id, "Email notifications", "skipped", "SMTP not configured (add SMTP_* secrets to enable)")

    return {"lead_id": lead_id, "score": score, "category": category, "reply": reply, "steps": steps}
