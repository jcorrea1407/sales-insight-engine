# Automated Sales Insight Engine (ASIE)

A full-stack AI platform that gives B2B Sales VPs proactive, synthesized churn intelligence by bridging structured SQL metrics with unstructured customer sentiment data.

---

## Overview

ASIE combines a **Next.js** frontend with a **Python/LangGraph** AI backend to automatically surface at-risk customers before they churn. The system queries hard CRM metrics (ACV, contract status, renewal dates) alongside soft sentiment data (support tickets, QBR transcripts) and synthesizes both into executive-ready briefs — streamed live to the UI.

### Key Features

| Feature | Description |
|---|---|
| **AI Assistant Chat** | Natural language interface that streams LangGraph agent responses token-by-token with live tool-status chips |
| **Churn Risk Feed** | Auto-ranked list of at-risk accounts with 30-day sentiment sparklines and AI-synthesized risk briefs |
| **Proactive Insights** | Background agent runs against high-ACV / low-sentiment customers and populates the feed without user input |
| **Outreach Modal** | Draft and send account manager alerts via Email or Slack directly from a churn card |
| **Reflection / Fact-check Node** | A dedicated LangGraph node verifies the synthesized brief against source data to prevent hallucinations |

---

## Architecture

```
┌─────────────────────────────────────┐
│           Next.js Frontend          │
│  (App Router · TypeScript · shadcn) │
│                                     │
│  QueryInterface  ChurnRiskFeed      │
│  CustomerCard    OutreachModal      │
│  HybridChart (Recharts)             │
└──────────────┬──────────────────────┘
               │  SSE stream / REST
┌──────────────▼──────────────────────┐
│         FastAPI Server              │
│         (server.py)                 │
│                                     │
│  /api/agent/query  → SSE stream     │
│  /api/churn-risk/proactive          │
│  /api/outreach/send                 │
└──────────────┬──────────────────────┘
               │
┌──────────────▼──────────────────────┐
│       LangGraph Orchestration       │
│       (orchestration.py)            │
│                                     │
│  Planner → Synthesizer → Reflection │
└──────┬───────────────────┬──────────┘
       │                   │
┌──────▼──────┐   ┌────────▼────────┐
│  Supabase   │   │   OpenAI API    │
│  PostgreSQL │   │  gpt-4o         │
│  + pgvector │   │  gpt-4o-mini    │
│             │   │  text-embedding │
│  customers  │   │  -ada-002       │
│  tickets    │   └─────────────────┘
│  transcripts│
└─────────────┘
```

### LangGraph Agent Nodes

```
Planner ──► Synthesizer ──► Reflection ──► END
   │              │               │
   └──────────────┴───► Error ───►┘
```

| Node | Model | Responsibility |
|---|---|---|
| **Planner** | gpt-4o-mini | Intent detection, customer identity resolution, parallel tool dispatch |
| **Synthesizer** | gpt-4o | Hard vs. soft data comparison, executive brief generation |
| **Reflection** | gpt-4o-mini | Fact-checks the brief against source data, corrects hallucinations |

---

## Tech Stack

**Frontend**
- [Next.js 14](https://nextjs.org/) — App Router, Server Components, Route Handlers
- [TypeScript](https://www.typescriptlang.org/)
- [Tailwind CSS](https://tailwindcss.com/) + [shadcn/ui](https://ui.shadcn.com/)
- [Framer Motion](https://www.framer.com/motion/) — animations
- [Recharts](https://recharts.org/) — sentiment sparklines and area charts
- [React Markdown](https://github.com/remarkjs/react-markdown) — AI brief rendering

**Backend**
- [FastAPI](https://fastapi.tiangolo.com/) — async REST + SSE streaming
- [LangGraph](https://github.com/langchain-ai/langgraph) — stateful agent orchestration
- [LangChain](https://python.langchain.com/) — LLM tooling and tool decorators
- [OpenAI](https://platform.openai.com/) — gpt-4o, gpt-4o-mini, text-embedding-ada-002
- [Tenacity](https://tenacity.readthedocs.io/) — retry logic for API calls

**Database**
- [Supabase](https://supabase.com/) — PostgreSQL + pgvector for vector similarity search

---

## Database Schema

```sql
-- Core customer records
customers (
  id                    UUID PRIMARY KEY,
  name                  TEXT,
  sector                TEXT,
  annual_contract_value INTEGER,
  status                TEXT  -- 'active' | 'at_risk' | 'churned'
)

-- Support ticket history with embeddings
support_tickets (
  id              UUID PRIMARY KEY,
  customer_id     UUID REFERENCES customers(id),
  content         TEXT,
  sentiment_score FLOAT,  -- 1–5 scale
  embedding       VECTOR(1536)
)

-- QBR / meeting transcript history with embeddings
meeting_transcripts (
  id              UUID PRIMARY KEY,
  customer_id     UUID REFERENCES customers(id),
  transcript_text TEXT,
  embedding       VECTOR(1536)
)
```

A `search_customer_context` RPC function handles combined vector similarity search across both tables using pgvector cosine distance.

---

## Project Structure

```
Sales Insight Engine/
├── app/
│   ├── api/
│   │   ├── agent/query/route.ts       # Proxies to Python SSE stream
│   │   ├── churn-risk/route.ts        # Fetches proactive insights
│   │   └── outreach/
│   │       ├── email/route.ts         # Email outreach handler
│   │       └── slack/route.ts         # Slack outreach handler
│   └── page.tsx                       # Main dashboard
├── components/
│   └── command-center/
│       ├── query-interface.tsx        # AI chat interface
│       ├── churn-risk-feed.tsx        # At-risk account feed
│       ├── customer-card.tsx          # Expandable churn brief card
│       ├── hybrid-chart.tsx           # Sentiment sparkline + ACV chart
│       ├── outreach-modal.tsx         # Email / Slack send modal
│       └── tool-status-chip.tsx       # Animated agent tool indicators
├── lib/
│   ├── types.ts                       # Shared TypeScript interfaces
│   └── mock-data.ts                   # Fallback data for dev/demo
│
├── orchestration.py                   # LangGraph agent graph
├── tools.py                           # LangChain @tool definitions
├── server.py                          # FastAPI server
├── seed_data.py                       # Supabase data seeder
└── requirements.txt
```

---

## Getting Started

### Prerequisites

- Node.js 18+
- Python 3.10+
- A [Supabase](https://supabase.com/) project with pgvector enabled
- An [OpenAI](https://platform.openai.com/) API key

### 1. Clone and install

```bash
git clone https://github.com/your-username/sales-insight-engine.git
cd sales-insight-engine

# Frontend
npm install

# Backend
pip install -r requirements.txt
```

### 2. Configure environment

Create a `.env` file in the project root:

```env
# Supabase
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-anon-or-service-role-key

# OpenAI
OPENAI_API_KEY=sk-...

# Optional — defaults to http://localhost:8000
PYTHON_BACKEND_URL=http://localhost:8000
```

### 3. Set up the database

Run the pgvector migration in your Supabase SQL editor (see `migrations/`) then seed mock data:

```bash
python seed_data.py
```

### 4. Start the backend

```bash
# macOS / Linux
./start_backend.sh

# Windows
start_backend.bat

# Or directly
python server.py
```

The FastAPI server starts on `http://localhost:8000`. You can verify it at `http://localhost:8000/health`.

### 5. Start the frontend

```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

---

## How It Works

### AI Query Interface

Type a natural language question (e.g. *"Summarise Dodd-Holt's churn risk comparing their metrics to QBR sentiment"*). The frontend opens a Server-Sent Events stream to the Python backend. While the LangGraph agent runs:

1. **Planner** identifies the customer and decides which tools to call
2. Tool status chips animate in the UI as each tool runs
3. **Synthesizer** writes an executive brief combining SQL metrics and vector search results
4. **Reflection** fact-checks the brief against the raw data
5. The final brief streams word-by-word into the assistant chat bubble

### Churn Risk Feed

On page load, the frontend calls `/api/churn-risk/proactive` which runs the agent against the top at-risk accounts (by ACV × sentiment). Each card shows:

- Risk score (0–100)
- 30-day sentiment trend sparkline
- AI-synthesized brief (expandable)
- Risk trigger tags
- Recommended action
- One-click outreach to the account manager

### Outreach

Click **Send to Account Manager** on any churn card. The modal pre-drafts a message using the brief content, risk score, and renewal timeline. Send via Email or Slack — both routes attempt the Python backend first, then fall back to a logged mock response.

---

## Configuration

### Circuit Breaker

`server.py` includes an `OpenAICircuitBreaker` that opens after 3 consecutive API failures and auto-resets after 60 seconds. Reset manually:

```bash
curl -X POST http://localhost:8000/api/reset
```

### Analysis Cache

Agent results are cached in-memory for 5 minutes per customer to avoid redundant LLM calls on the proactive insights feed. The cache and circuit breaker state are visible at:

```bash
curl http://localhost:8000/api/diagnostics/churn-risk
```

---

## Development

```bash
# Type-check the frontend
npm run build

# Run agent end-to-end
python orchestration.py
```

The frontend falls back to mock data from `lib/mock-data.ts` automatically if the Python backend is unreachable, so UI development can proceed without the backend running.

---

## Encoding Rules

All Python I/O enforces UTF-8. Apostrophes in LLM-generated text are HTML-encoded (`&#39;`) before storage to prevent rendering issues in the markdown pipeline.

---

## License

MIT
