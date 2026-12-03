"""Codenixia - AI-Powered Business Automation Assistant (Streamlit app).

Modules: AI chatbot | Lead capture | SQLite storage | Automation workflow | Admin dashboard
Run locally: streamlit run app.py
"""
import hmac
import uuid

import pandas as pd
import streamlit as st

from src import database as db
from src.automation import process_new_lead, validate_lead
from src.config import COMPANY_NAME, COMPANY_SITE, get_setting, smtp_configured
from src.knowledge import detect_lead_intent
from src.llm import active_provider, chat_reply

st.set_page_config(page_title=f"{COMPANY_NAME} AI Assistant", page_icon="🤖", layout="wide")

# Lightweight styling; all functionality remains native Streamlit.
st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem; padding-bottom: 2.5rem;}
    [data-testid="stMetric"] {
        background: rgba(128, 128, 128, 0.08);
        border: 1px solid rgba(128, 128, 128, 0.18);
        padding: 16px 18px; border-radius: 12px;
    }
    div[data-testid="stTabs"] button {font-weight: 600;}
    </style>
    """,
    unsafe_allow_html=True,
)

INTERESTS = [
    "AI / LLM / Automation Internship",
    "Python & GenAI Training",
    "Business Automation Services",
    "Custom AI Chatbot",
    "Just exploring",
]
SUGGESTED_QUESTIONS = [
    "What is the internship program?",
    "Which technologies do you teach?",
    "What automation services do you offer?",
]
GREETING = (
    f"👋 Hi! I'm the {COMPANY_NAME} AI assistant. Ask me about our internship program, courses, "
    "automation services, fees or how to enroll."
)


@st.cache_resource
def _setup():
    db.init_db()
    return True


_setup()

if "session_id" not in st.session_state:
    st.session_state.session_id = uuid.uuid4().hex[:12]
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": GREETING}]


# ------------------------------ shared helpers ------------------------------
def render_lead_form(prefix: str, source: str, default_message: str = "") -> None:
    result_key = f"{prefix}_result"
    with st.form(f"{prefix}_lead_form"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Full name *")
        email = c2.text_input("Email *")
        phone = c1.text_input("Phone (optional)")
        interest = c2.selectbox("I'm interested in", INTERESTS)
        message = st.text_area(
            "Message", value=default_message,
            placeholder="Tell us what you are looking for..."
        )
        submitted = st.form_submit_button("Submit", type="primary")

    if submitted:
        errors = validate_lead(name, email, phone)
        if errors:
            for error in errors:
                st.error(error)
        else:
            lead = {
                "name": name.strip(),
                "email": email.strip(),
                "phone": phone.strip(),
                "interest": interest,
                "message": message.strip(),
                "source": source,
            }
            try:
                with st.spinner("Processing your request..."):
                    st.session_state[result_key] = process_new_lead(lead)
            except Exception as exc:
                st.session_state[result_key] = None
                st.error(f"Something went wrong while saving your details: {exc}")

    result = st.session_state.get(result_key)
    if result:
        st.success(
            f"✅ Thank you! Your details were saved (Lead #{result['lead_id']}). "
            "Our team will contact you soon."
        )
        with st.expander("🤖 Automation workflow that just ran", expanded=True):
            for step, status, detail in result["steps"]:
                icon = {"success": "✅", "failed": "❌", "skipped": "⏭️"}.get(status, "•")
                st.write(f"{icon} **{step}** — {detail}")
        with st.expander("📧 AI-generated auto-reply"):
            st.text(result["reply"])


def _safe_text(value) -> str:
    """Render missing database values cleanly."""
    if pd.isna(value):
        return "—"
    return str(value)


def _show_lead_details(df: pd.DataFrame) -> None:
    st.subheader("Lead details")
    if df.empty or "id" not in df.columns:
        st.info("No lead details are available.")
        return

    records = df.copy()
    records["id"] = pd.to_numeric(records["id"], errors="coerce")
    records = records.dropna(subset=["id"])
    if records.empty:
        st.info("No valid lead IDs were returned by the database.")
        return

    records["id"] = records["id"].astype(int)
    labels = {
        f"#{int(row['id'])} — {row.get('name', 'Unknown')}"
        : int(row["id"])
        for _, row in records.iterrows()
    }
    selected_label = st.selectbox("Select a lead to inspect", list(labels.keys()), key="lead_detail_select")
    selected = records.loc[records["id"] == labels[selected_label]].iloc[0]

    fields = [
        ("Name", "name"), ("Email", "email"), ("Phone", "phone"),
        ("Interest", "interest"), ("Category", "category"),
        ("Status", "status"), ("Score", "score"),
        ("Source", "source"), ("Created", "created_at"),
    ]
    cols = st.columns(3)
    for index, (label, column) in enumerate(fields):
        if column in records.columns:
            cols[index % 3].write(f"**{label}**")
            cols[index % 3].write(_safe_text(selected[column]))

    if "message" in records.columns:
        st.markdown("**Enquiry message**")
        st.write(_safe_text(selected["message"]))
    if "auto_reply" in records.columns and not pd.isna(selected["auto_reply"]):
        with st.expander("View generated auto-reply"):
            st.write(str(selected["auto_reply"]))


# ------------------------------ pages ------------------------------
def page_chat() -> None:
    st.title(f"🤖 {COMPANY_NAME} AI Assistant")
    st.caption("Ask anything about our programs and services.")

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    cols = st.columns(len(SUGGESTED_QUESTIONS))
    clicked = None
    for index, (col, question) in enumerate(zip(cols, SUGGESTED_QUESTIONS)):
        if col.button(question, key=f"suggest_{index}"):
            clicked = question

    typed = st.chat_input("Type your question...")
    prompt = typed or clicked

    if prompt:
        history = list(st.session_state.messages)
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                reply, provider = chat_reply(prompt, history)
                intent = detect_lead_intent(prompt)
                if intent:
                    reply += (
                        "\n\n👉 *Interested? Fill in the quick form below and our team "
                        "will contact you.*"
                    )
                    st.session_state.chat_intent = True
            st.markdown(reply)
            st.caption(f"Answered by: {provider}")
        st.session_state.messages.append({"role": "assistant", "content": reply})
        try:
            db.add_chat_log(st.session_state.session_id, prompt, reply, provider, intent)
        except Exception:
            pass

    with st.expander(
        "📝 Leave your details (the bot will pass them to our team)",
        expanded=bool(st.session_state.get("chat_intent")),
    ):
        last_user = next(
            (m["content"] for m in reversed(st.session_state.messages) if m["role"] == "user"),
            "",
        )
        render_lead_form("chat", source="chatbot", default_message=last_user)

    if st.button("🗑️ Clear conversation"):
        st.session_state.messages = [{"role": "assistant", "content": GREETING}]
        st.session_state.chat_intent = False
        st.rerun()


def page_lead_form() -> None:
    st.title("📝 Get in touch")
    st.write(
        "Share your details and we'll get back to you. Submitting triggers our automation "
        "workflow: **save → score → AI auto-reply → CSV log → email notifications**."
    )
    render_lead_form("main", source="form")


def page_admin() -> None:
    st.title("📊 Admin Dashboard")
    st.caption("Manage enquiries, monitor performance and review automation activity.")

    # Keep the existing authentication configuration to avoid breaking local secrets.
    admin_pw = get_setting("ADMIN_PASSWORD", "admin123")
    if not st.session_state.get("admin_ok"):
        with st.form("admin_login"):
            password = st.text_input("Admin password", type="password")
            login = st.form_submit_button("Login", type="primary")
        if login:
            if hmac.compare_digest(password.encode(), admin_pw.encode()):
                st.session_state.admin_ok = True
                st.rerun()
            else:
                st.error("Incorrect password.")
        if not get_setting("ADMIN_PASSWORD"):
            st.warning(
                "The app is using the default password `admin123`. Set a strong "
                "`ADMIN_PASSWORD` in your local secrets before deployment."
            )
        return

    top_left, top_right = st.columns([6, 1])
    with top_right:
        if st.button("Logout", use_container_width=True):
            st.session_state.admin_ok = False
            st.rerun()

    try:
        stats = db.get_stats()
        leads_df = db.get_leads()
        if not isinstance(leads_df, pd.DataFrame):
            leads_df = pd.DataFrame(leads_df)
    except Exception as exc:
        st.error(f"Could not load dashboard data: {exc}")
        st.info("Check that the database is initialized and accessible, then refresh the page.")
        return

    metric_columns = st.columns(5)
    metric_items = [
        ("Total leads", "total_leads"),
        ("Hot leads", "hot_leads"),
        ("Chat messages", "chat_messages"),
        ("Chat lead-intents", "chat_lead_intents"),
        ("Automation steps", "automation_runs"),
    ]
    for column, (label, key) in zip(metric_columns, metric_items):
        column.metric(label, stats.get(key, 0))

    st.divider()
    tab_leads, tab_analytics, tab_chat, tab_auto = st.tabs(
        ["👥 Leads", "📈 Analytics", "💬 Chat logs", "⚙️ Automation logs"]
    )

    with tab_leads:
        st.subheader("Lead management")
        if leads_df.empty:
            st.info("No leads yet. Submit one from the Lead Form page.")
        else:
            required = {"category", "status", "name", "email"}
            missing = required.difference(leads_df.columns)
            if missing:
                st.warning(f"Some expected lead columns are missing: {', '.join(sorted(missing))}")

            filter_cols = st.columns(3)
            if "category" in leads_df.columns:
                category_values = sorted(leads_df["category"].dropna().astype(str).unique().tolist())
                categories = filter_cols[0].multiselect(
                    "Lead category", category_values,
                    default=category_values, key="dashboard_categories",
                )
            else:
                categories = []

            if "status" in leads_df.columns:
                status_values = sorted(leads_df["status"].dropna().astype(str).unique().tolist())
                statuses = filter_cols[1].multiselect(
                    "Lead status", status_values,
                    default=status_values, key="dashboard_statuses",
                )
            else:
                statuses = []

            search = filter_cols[2].text_input("Search name / email", key="dashboard_search")
            view = leads_df.copy()
            if "category" in view.columns:
                view = view[view["category"].astype(str).isin(categories)]
            if "status" in view.columns:
                view = view[view["status"].astype(str).isin(statuses)]
            if search.strip():
                term = search.strip().casefold()
                searchable = pd.Series(False, index=view.index)
                for column in ("name", "email", "phone"):
                    if column in view.columns:
                        searchable |= view[column].fillna("").astype(str).str.casefold().str.contains(
                            term, regex=False
                        )
                view = view[searchable]

            st.caption(f"Showing {len(view)} of {len(leads_df)} leads")
            display_df = view.drop(columns=["auto_reply"], errors="ignore")
            st.dataframe(display_df, use_container_width=True, hide_index=True)
            st.download_button(
                "⬇️ Download filtered leads (CSV)",
                data=view.to_csv(index=False).encode("utf-8"),
                file_name="codenixia_leads.csv",
                mime="text/csv",
                use_container_width=False,
            )

            _show_lead_details(view)

            if "id" in leads_df.columns and hasattr(db, "update_lead_fields"):
                st.subheader("Update lead status")
                status_options = list(getattr(db, "LEAD_STATUSES", []))
                if status_options:
                    ids = pd.to_numeric(leads_df["id"], errors="coerce")
                    valid_leads = leads_df.loc[ids.notna()].copy()
                    valid_leads["id"] = pd.to_numeric(valid_leads["id"]).astype(int)
                    if not valid_leads.empty:
                        lead_options = {
                            f"#{int(row['id'])} — {row.get('name', 'Unknown')}": int(row["id"])
                            for _, row in valid_leads.iterrows()
                        }
                        update_cols = st.columns([3, 2, 1])
                        selected = update_cols[0].selectbox(
                            "Choose lead", list(lead_options.keys()), key="status_lead_select"
                        )
                        new_status = update_cols[1].selectbox(
                            "New status", status_options, key="status_value_select"
                        )
                        if update_cols[2].button(
                            "Update status", type="primary", use_container_width=True
                        ):
                            try:
                                db.update_lead_fields(lead_options[selected], status=new_status)
                                st.success("Lead status updated.")
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Could not update lead status: {exc}")

    with tab_analytics:
        st.subheader("Lead analytics")
        if leads_df.empty:
            st.info("Charts will appear once leads are captured.")
        else:
            chart_columns = [c for c in ("category", "interest", "source", "status") if c in leads_df.columns]
            if not chart_columns:
                st.info("No category, interest, source or status data is available for charts.")
            else:
                for start in range(0, len(chart_columns), 2):
                    chart_cols = st.columns(2)
                    for offset, column_name in enumerate(chart_columns[start:start + 2]):
                        chart_cols[offset].markdown(f"**Leads by {column_name.replace('_', ' ').title()}**")
                        counts = leads_df[column_name].fillna("Unknown").astype(str).value_counts()
                        chart_cols[offset].bar_chart(counts)

    with tab_chat:
        st.subheader("Recent chatbot conversations")
        try:
            chat_logs = db.get_chat_logs()
            if chat_logs is None or (hasattr(chat_logs, "empty") and chat_logs.empty):
                st.info("No chat interactions yet.")
            else:
                st.dataframe(chat_logs, use_container_width=True, hide_index=True)
                if isinstance(chat_logs, pd.DataFrame):
                    st.download_button(
                        "⬇️ Download chat logs",
                        chat_logs.to_csv(index=False).encode("utf-8"),
                        file_name="codenixia_chat_logs.csv",
                        mime="text/csv",
                    )
        except Exception as exc:
            st.error(f"Could not load chat logs: {exc}")

    with tab_auto:
        st.subheader("Automation activity")
        try:
            automation_logs = db.get_automation_logs()
            if automation_logs is None or (
                hasattr(automation_logs, "empty") and automation_logs.empty
            ):
                st.info("No automation runs yet.")
            else:
                st.dataframe(automation_logs, use_container_width=True, hide_index=True)
                if isinstance(automation_logs, pd.DataFrame):
                    st.download_button(
                        "⬇️ Download automation logs",
                        automation_logs.to_csv(index=False).encode("utf-8"),
                        file_name="codenixia_automation_logs.csv",
                        mime="text/csv",
                    )
        except Exception as exc:
            st.error(f"Could not load automation logs: {exc}")


def page_about() -> None:
    st.title("ℹ️ How it works")
    st.markdown(
        f"""
**{COMPANY_NAME} AI Assistant** is an end-to-end business automation system.

| Module | Implementation |
|---|---|
| AI chatbot | Gemini / OpenAI with knowledge-base retrieval and fallback |
| Lead capture | Validated Streamlit form + chatbot-triggered lead form |
| Data storage | SQLite (`data/app.db`) + CSV log |
| Automation | Lead → score → AI auto-reply → CSV log → email notifications → audit log |
| Dashboard | Password-protected admin view with filters, analytics and CSV export |
| Deployment | Streamlit Community Cloud |

Website: {COMPANY_SITE}
"""
    )
    st.code(
        "User ─► Streamlit UI ─┬─► Chatbot ─► Retrieval (KB) ─► LLM (Gemini/OpenAI) ─► Reply + chat log\n"
        "                      └─► Lead form ─► Validation ─► Automation engine ─┬─► Scoring\n"
        "                                                                       ├─► AI auto-reply\n"
        "                                                                       ├─► SQLite + CSV\n"
        "                                                                       └─► SMTP emails\n"
        "Admin ─► Dashboard ─► SQLite (leads, chat logs, automation logs)",
        language="text",
    )


# ------------------------------ navigation ------------------------------
PAGES = {
    "💬 Chat Assistant": page_chat,
    "📝 Lead Form": page_lead_form,
    "📊 Admin Dashboard": page_admin,
    "ℹ️ How it works": page_about,
}

with st.sidebar:
    st.header(COMPANY_NAME)
    choice = st.radio("Navigate", list(PAGES.keys()), label_visibility="collapsed")
    st.divider()
    provider = active_provider()
    st.caption(
        f"🧠 LLM: {provider if provider != 'none' else 'knowledge-base fallback (no API key)'}"
    )
    st.caption(f"✉️ Email: {'enabled' if smtp_configured() else 'not configured (logged only)'}")

PAGES[choice]()
