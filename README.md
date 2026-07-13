# Multi-Agent Scheduling Assistant

A LangGraph-powered scheduling assistant with a **Triage Agent** and a
**Booking Specialist**, mocked-but-functional calendar tools, and
conversation state that survives page refreshes.

## Architecture

```
                ┌─────────┐
   user msg ──▶ │ Triage  │──general question──▶ answer directly ──▶ END
                │  Agent  │
                └────┬────┘
                     │ booking intent detected
                     ▼
              ┌──────────────┐        tool call        ┌───────┐
              │   Booking    │ ───────────────────────▶ │ Tools │
              │  Specialist  │ ◀─────────────────────── │  Node │
              └──────┬───────┘        tool result        └───────┘
                     │ no more tool calls
                     ▼
                    END (reply shown to user)
```

- **Triage Agent** (`graph.py::triage_node`) — a Claude call that either
  answers a general question directly, or emits a routing signal that sends
  control to the Booking Specialist. Implemented as a `StateGraph` node with a
  conditional edge (`route_after_triage`).
- **Booking Specialist** (`graph.py::booking_node`) — a Claude call bound to
  three tools via LangChain tool-calling. Its system prompt is given
  **today's real date** and is instructed to resolve relative phrases
  ("tomorrow", "next Monday") into `YYYY-MM-DD` itself before calling any
  tool — this is the input-normalization requirement.
- **Tools node** (`langgraph.prebuilt.ToolNode`) — executes whichever tool(s)
  the Booking Specialist requested, then loops back to the Booking Specialist
  so it can react to the result (e.g. negotiate an alternate slot on
  conflict, or confirm + notify on success).
- **Tools** (`tools.py`):
  - `check_availability(date)` — reads a mock daily slot grid against a
    SQLite `appointments` table.
  - `reserve_slot(date, time, email)` — inserts into SQLite; returns
    `success: false` with the current `available_slots` if the slot is
    taken (used by the agent to negotiate, never a silent failure).
  - `send_booking_notification(email, details)` — POSTs to a webhook URL
    (e.g. [webhook.site](https://webhook.site) or
    [Pipedream](https://pipedream.com)) to simulate an email/WhatsApp
    confirmation. If no webhook is configured, it simulates the call locally
    so the app still runs out of the box.
- **State persistence** — `SqliteSaver` (from `langgraph-checkpoint-sqlite`)
  checkpoints the full conversation per `thread_id` into `checkpoints.db`.
  The Streamlit app stores `thread_id` in the page's URL query string, so
  reloading the same URL restores the full conversation and any bookings
  already made in it.
- **Frontend** (`app.py`) — a Streamlit chat UI. Each user message is sent
  into `graph.invoke(...)` with the persistent `thread_id`; the graph handles
  routing, tool execution, and looping internally.

## Project structure

```
.
├── app.py           # Streamlit chat UI
├── graph.py          # LangGraph state machine (Triage + Booking Specialist)
├── tools.py           # Mocked calendar/notification tools (SQLite-backed)
├── requirements.txt
├── .env.example
└── .gitignore
```

## Local setup

1. **Clone and install dependencies**
   ```bash
   git clone <your-repo-url>
   cd scheduling-assistant
   python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables**
   ```bash
   cp .env.example .env
   # edit .env and set ANTHROPIC_API_KEY (and optionally NOTIFICATION_WEBHOOK_URL)
   ```
   Export them into your shell, e.g. with [python-dotenv], or simply:
   ```bash
   export $(cat .env | xargs)
   ```

3. **Run the app**
   ```bash
   streamlit run app.py
   ```
   Open the URL Streamlit prints (usually `http://localhost:8501`).

## Testing it

Try a conversation like:
```
User: Hi, are you open on weekends?
Bot:  (Triage answers directly — no tools involved)

User: I'd like to book an appointment tomorrow
Bot:  (Booking Specialist takes over) What time works for you?

User: 2pm, email is jane@example.com
Bot:  Checks availability, reserves the slot, sends a mock notification,
      and confirms the booking with the resolved date.

User: Actually can I get 2pm again for the same day?
Bot:  Availability check shows it's taken → proposes alternate free slots
      instead of failing silently.
```

Refresh the browser tab (same URL) at any point — the conversation and any
bookings you made are still there, because state is keyed by the `thread_id`
in the URL and checkpointed in `checkpoints.db`.

## Deploying (free tier)

**Streamlit Community Cloud** (recommended, simplest):
1. Push this repo to GitHub (make sure `.env` is *not* committed).
2. Go to [share.streamlit.io](https://share.streamlit.io), connect the repo,
   set `app.py` as the entry point.
3. In the app's **Settings → Secrets**, add:
   ```toml
   ANTHROPIC_API_KEY = "sk-ant-..."
   NOTIFICATION_WEBHOOK_URL = "https://webhook.site/your-id"
   ```
4. Deploy. `app.py` automatically reads `st.secrets` into environment
   variables at startup.

Note: Streamlit Cloud's filesystem is ephemeral across redeploys/restarts,
so `checkpoints.db` / `appointments.db` persist across page refreshes and
normal usage but reset if the app is redeployed or goes to sleep for a long
time — for a permanent store, swap `SqliteSaver`/the local DB for a hosted
Postgres instance (LangGraph also ships a `PostgresSaver`).

## Notes / assumptions

- LLM: Anthropic Claude via `langchain-anthropic` (swap the model string in
  `graph.py::get_llm` for a different provider/model if needed).
- The calendar is a fixed daily slot grid (`09:00`–`16:00`, 7 slots/day) for
  simplicity — easy to extend to a real calendar API.
- No authentication is included since this is a take-home demo; every
  visitor gets their own `thread_id` and can only see their own booking
  flow, but the underlying `appointments.db` is shared, which is intentional
  (it's modeling one shared business calendar).
