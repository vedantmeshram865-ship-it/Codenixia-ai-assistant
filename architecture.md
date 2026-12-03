# Architecture

![Architecture](architecture.png)

```mermaid
flowchart LR
    V[Visitor] --> C[Chat page]
    V --> F[Lead form page]
    C --> R[Retrieval - knowledge_base.json]
    R --> L[LLM - Gemini / OpenAI]
    L --> C
    C -->|chat log| DB[(SQLite)]
    C -->|lead intent| F
    F --> VAL[Validation]
    VAL --> AUTO[Automation engine]
    AUTO --> S[Lead scoring]
    AUTO --> AR[AI auto-reply]
    AR --> L
    AUTO --> DB
    AUTO --> CSV[(CSV log)]
    AUTO --> MAIL[SMTP emails]
    A[Admin] --> D[Dashboard]
    D --> DB
```

## Data flow
1. **Chat**: user question → keyword retrieval from `data/knowledge_base.json` → context injected into the LLM system prompt → answer shown and logged to `chat_logs`. If lead-intent words (enroll, fees, demo...) are detected, the bot nudges the user to the lead form.
2. **Lead capture**: form → validation → `process_new_lead()`:
   score → AI auto-reply → INSERT into `leads` → append to CSV → email lead + admin (if SMTP configured) → every step written to `automation_logs`.
3. **Dashboard**: password-protected; reads SQLite for KPIs, filters, status updates, charts, CSV export, chat and automation logs.
4. **Resilience**: no API key / LLM error / SMTP error never crash the app - each degrades gracefully and is logged.
