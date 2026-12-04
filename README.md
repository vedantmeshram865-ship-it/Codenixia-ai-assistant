# 🤖 Codenixia AI-Powered Business Automation Assistant

An end-to-end AI business assistant built for the **Codenixia Round-1 AI / LLM / Automation assessment**.
It combines an LLM chatbot, lead capture, storage, an automation workflow, an admin dashboard and cloud deployment.

**Live app:** `https://codenixia-ai-assistant-jqemgfnzswerzoryuesngb.streamlit.app/`  
**Demo video:** `https://drive.google.com/file/d/18Le0G4ZGY4dJeXviX-euSfTISNOjx5a-/view?usp=drivesdk`

![Architecture](docs/architecture.png)

## ✅ Assessment requirements → implementation

| Required module | How it is implemented | Where |
|---|---|---|
| AI Assistant / Chatbot | Gemini (or OpenAI) answers using retrieved knowledge-base context; falls back to the knowledge base if no key / API error | `src/llm.py`, `src/knowledge.py` |
| Lead Capture | Validated Streamlit form, plus a lead form triggered from the chatbot when it detects buying intent | `app.py` |
| Data Storage | SQLite (`leads`, `chat_logs`, `automation_logs`) + CSV log | `src/database.py` |
| Automation Workflow | Form submit → validate → **score (Hot/Warm/Cold)** → **AI-written auto-reply** → save to SQLite → append CSV → **email lead + admin** (SMTP) → audit log. Also: chatbot interaction → automatic response + lead-intent detection | `src/automation.py` |
| Dashboard / Admin | Password-protected: KPIs, filter/search, status updates, analytics charts, CSV export, chat logs, automation logs | `app.py` |
| Deployment | Streamlit Community Cloud (Dockerfile also included) | – |

## 🧱 Tech stack
Python 3.10+ · Streamlit · SQLite · pandas · requests · Google Gemini API / OpenAI API (REST) · SMTP (smtplib)

## 📁 Project structure
```
├── app.py                    # Streamlit UI (chat, lead form, admin dashboard, about)
├── src/
│   ├── config.py             # settings from st.secrets / env vars
│   ├── database.py           # SQLite storage layer
│   ├── knowledge.py          # retrieval + lead-intent detection + fallback answers
│   ├── llm.py                # Gemini / OpenAI integration (never raises)
│   └── automation.py         # validation, scoring, auto-reply, CSV log, email workflow
├── data/knowledge_base.json  # EDIT THIS with your real business info
├── docs/                     # architecture diagram + demo script
├── tests/test_core.py        # unit tests
├── .streamlit/               # theme + secrets template
├── requirements.txt
└── Dockerfile
```

## 🚀 Run locally
```bash
git clone <your-repo-url> && cd <repo>
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # then fill in your keys
streamlit run app.py
```
The app works **without any keys** (knowledge-base answers, emails logged as "skipped"), so you can test immediately.

## ⚙️ Configuration (secrets / environment variables)

| Key | Purpose | Required |
|---|---|---|
| `GEMINI_API_KEY` | Gemini LLM (free key at https://aistudio.google.com/apikey) | Recommended |
| `GEMINI_MODEL` | Override model (default `gemini-2.5-flash`, auto-falls back to other Flash models) | No |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | Alternative LLM | No |
| `LLM_PROVIDER` | `gemini` or `openai` if both keys exist | No |
| `ADMIN_PASSWORD` | Dashboard password (default `admin123` – change it!) | Recommended |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ADMIN_EMAIL`, `SENDER_NAME` | Email automation (Gmail: use an App Password, port 587) | Optional |

## ☁️ Deploy on Streamlit Community Cloud
1. Push this folder to a **public GitHub repo** (the `.gitignore` already keeps secrets and the DB out).
2. Go to https://share.streamlit.io → **Create app** → pick the repo, branch `main`, main file `app.py`.
3. **Advanced settings → Secrets**: paste the contents of `.streamlit/secrets.toml.example` with your real values.
4. Click **Deploy**. Copy the public URL into this README.

> ⚠️ Streamlit Cloud's disk is ephemeral: SQLite data resets when the app restarts/redeploys. This is fine for a demo.
> For production, swap `src/database.py` for a hosted DB (MongoDB Atlas, Supabase/Postgres) or Google Sheets.

## 🧪 Usage guide
1. **Chat Assistant** – ask "What is the internship program?" or "How do I enroll?". Enrollment/fees/demo questions make the bot suggest the lead form.
2. **Lead Form** – submit details → see the automation steps run live and the AI auto-reply.
3. **Admin Dashboard** – login, view leads, filter, update status, download CSV, check chat and automation logs.

Run tests: `python -m unittest discover -s tests -v`

## 🔒 Notes
- Secrets are never committed. The admin page is password-protected.
- LLM, SMTP and storage failures are caught and logged; the UI never crashes.
- Customise `data/knowledge_base.json` – the fees/schedule entries are sample text.
