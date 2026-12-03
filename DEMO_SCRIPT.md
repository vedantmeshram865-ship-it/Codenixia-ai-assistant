# 5–7 minute demo video script

**0:00–0:40 Intro** – Show the live link, name, and the problem: an AI assistant that answers queries, captures leads and automates follow-up. Show `docs/architecture.png`, walk through the flow in one pass.

**0:40–2:30 Chatbot** – Ask "What is the internship program?" then "Which technologies do you teach?". Point out the "Answered by: gemini" caption. Ask "How do I enroll?" → the bot nudges the lead form (intent detection). Mention retrieval from `knowledge_base.json` + LLM, and the fallback if the API is down.

**2:30–4:30 Lead capture + automation** – Submit the form. Show the live automation steps: save → score → AI auto-reply → CSV log → emails. Open the generated auto-reply. If SMTP is configured, show the email arriving in the inbox.

**4:30–6:00 Admin dashboard** – Login, show KPIs, filters, change a lead's status, analytics tab, chat logs, automation logs, CSV download.

**6:00–6:45 Code + deployment** – Show repo structure (src/ modules), mention Streamlit Cloud deployment, secrets handling, tests. Close with limitations (ephemeral SQLite) and next steps (vector DB, WhatsApp/CRM integration).
