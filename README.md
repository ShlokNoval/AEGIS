# AEGIS — Autonomous Multi-Agent Intelligence War Room

> **AI-Driven Early Warning Intelligence & Strategic Decision Support System**  
> *Final Year B.Tech Computer Science Project*  
> **Authors:** Shlok Noval (Lead AI Architect) & Aditya (Lead Platform Engineer)

---

## 1. Executive System Overview

**AEGIS** is an orchestrator-led multi-agent intelligence platform engineered to produce transparent, evidence-grounded strategic briefs with **risk assessment, market impact analysis, multi-horizon outcome forecasting, and actionable execution roadmaps**. Rather than relying on single-prompt LLM responses, AEGIS deploys a coordinated swarm of specialized AI operatives that gather live open-source intelligence (OSINT), financial market dynamics, and geopolitical/regulatory signals, cross-validate findings against a persistent **Hybrid GraphRAG** knowledge base, self-challenge assumptions through multi-round adversarial debate, and score claim confidence quantitatively.

### Core Architecture Pillars
1. **Zero-Mock Live Pipeline:** All intelligence claims, briefings, confidence scores, system status counters, and Knowledge Graphs are generated from live LLM reasoning, live web/market/policy retrieval, and persistent databases—with no stub agents or mock demo fallbacks.
2. **Multi-Agent Specialization:** Parallel **Reconnaissance**, **Financial**, and **Geopolitical** operatives orchestrated via **LangGraph**, combining live retrieval (`ddgs`, Wikipedia, `yfinance`, GDELT/RSS) with local ChromaDB + GraphRAG context and subject-token filtering.
3. **Adversarial Self-Validation:** A dedicated **Devil's Advocate** operative inspects primary claims for counter-evidence, entity conflation, or missing caveats, triggering targeted operative revisions (`challenge_review`) across configurable debate rounds.
4. **Comprehensive Strategic Dossier Synthesis:** The **Synthesis Engine** produces:
   - Executive Summary & Key Findings
   - **Risk-Based Impact Assessment** (severity, likelihood, impact drivers, and analysis across key risk dimensions)
   - **Market, Financial & Organizational Impact** (revenue/margin outlook, competitive landscape, workforce & operations shift, and opportunity vectors)
   - **Probability-Weighted Scenario Matrix** & **30 / 90 / 180-Day Timeline Horizons**
   - **Actionable Next Steps (`action_roadmap`)** & strategic recommendations with one-click Markdown export
5. **Resilient Multi-Pool Gemini Routing (`google.genai`):** Prioritizes high-quota `gemini-3.5-flash-lite` / `gemini-3.1-flash-lite-preview` for fast operative passes and `gemini-3.5-flash` / `gemini-3-flash-preview` (with `flash-lite` / `gemma-4-31b-it` failover and separate daily vs transient `429`/`503` cooldowns) for Devil's Advocate and Synthesis.
6. **Hybrid GraphRAG & Unified Knowledge Graph:** Combines persistent **ChromaDB** vector embeddings with **Neo4j** (when Docker/Bolt is running) or **SQLite Graph Store** (`backend/data/aegis.db`) + spaCy NER + causal LLM graph extraction (`Organization`, `Technology`, `Market`, `Risk`, `Policy`, `Action`, `Country` nodes with semantic directional edges). Both the Sidebar and Results views synchronize on `/api/graph/subgraph` with a mission/corpus selector.
7. **Persistent SQLite Store & Token Auth (`local_db.py`):** Provides local salted-SHA256 authentication, session bearer tokens, query/briefing persistence, system config persistence, and optional remote Supabase synchronization when configured and reachable.
8. **Confidence Quantification Engine:** Computes normalized `0–100` integer metrics (`global_score`, `evidence_richness`, `consensus_score`, `challenge_survival_rate`) from live claims and debate revisions.

---

## 2. Architecture & Tech Stack

```
┌─────────────────────────────────────────────────────────────────────────┐
│                             USER BROWSER                                │
│   React 19 + TypeScript + Vite + Tailwind CSS v4 + shadcn/ui            │
│   ┌───────────────┐ ┌──────────────────┐ ┌───────────────────────────┐  │
│   │ Operation     │ │ Live Telemetry   │ │ Strategic Dossier (Risk,  │  │
│   │ Center (/app) │ │ & LangGraph DAG  │ │ Market, Roadmap, Scenarios│  │
│   └──────┬────────┘ └────────▲─────────┘ │ + Unified Knowledge Graph)│  │
│          │ REST (Auth/Query) │ WebSocket └─────────────▲─────────────┘  │
└──────────┼───────────────────┼─────────────────────────┼────────────────┘
           │                   │                         │ REST
┌──────────▼───────────────────┼─────────────────────────▼────────────────┐
│                      FASTAPI BACKEND (Python 3.10+)                     │
│                                                                         │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  LangGraph Multi-Agent StateGraph                                 │  │
│  │  ┌──────────────┐ ┌───────────────┐ ┌───────────────────┐         │  │
│  │  │    Recon     │ │   Financial   │ │   Geopolitical    │ ← Async │  │
│  │  │ (flash-lite) │ │ (flash-lite)  │ │   (flash-lite)    │         │  │
│  │  └──────┬───────┘ └───────┬───────┘ └─────────┬─────────┘         │  │
│  │         └─────────────────┼───────────────────┘                   │  │
│  │                  ┌────────▼────────┐                              │  │
│  │                  │ Devil's Advocate│ ← gemini-3.5-flash pool      │  │
│  │                  │ & Claim Revision│   (Adversarial challenge)    │  │
│  │                  └────────┬────────┘                              │  │
│  │                  ┌────────▼────────┐                              │  │
│  │                  │ Synthesis Engine│ ← Dossier, Risk, Market,     │  │
│  │                  │ & Graph Extract │   Roadmap & Causal Graph     │  │
│  │                  └────────┬────────┘                              │  │
│  │                  ┌────────▼────────┐                              │  │
│  │                  │ Confidence      │                              │  │
│  │                  │ Engine          │                              │  │
│  │                  └─────────────────┘                              │  │
│  └───────────────────────────────────────────────────────────────────┘  │
│                                                                         │
│  ┌────────────────┐  ┌──────────────────┐  ┌─────────────────────────┐  │
│  │ ChromaDB       │  │ SQLite (Primary) │  │ Live Feeds & Tools      │  │
│  │ Persistent     │  │ Auth + Missions  │  │ ddgs Web Search, Wiki,  │  │
│  │ Vector Store   │  │ + Graph Store    │  │ yfinance, GDELT/RSS     │  │
│  └────────────────┘  │ (+ Optional      │  └─────────────────────────┘  │
│                      │  Neo4j/Supabase) │                               │
│                      └──────────────────┘                               │
└─────────────────────────────────────────────────────────────────────────┘
```

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Radix UI / shadcn/ui, Lucide Icons, React Router v7.
- **Backend API:** FastAPI, Uvicorn, Pydantic v2, native WebSockets, Python 3.10+.
- **Multi-Agent Orchestration:** LangGraph `StateGraph`, `asyncio` parallel dispatch.
- **AI Models:** Google Gemini (`gemini-3.5-flash-lite`, `gemini-3.1-flash-lite-preview`, `gemini-3.5-flash`, `gemini-3-flash-preview`, `gemma-4-31b-it` fallback) via `google-genai`.
- **Vector Store:** Persistent embedded ChromaDB (`backend/chroma_db`).
- **Knowledge Graph:** Persistent SQLite Graph Store (`backend/data/aegis.db`) + optional Neo4j Community Edition (`bolt://localhost:7687`) + spaCy NER + causal LLM extraction.
- **Application DB & Auth:** Persistent SQLite (`local_db.py`) for user registration/login, session tokens, query history, briefings, and runtime swarm config, with optional remote Supabase sync.

---

## 3. Quick Start & Running Locally

### Prerequisites
- **Python 3.10+** (with project virtualenv at `backend\.venv` on Windows)
- **Node.js 20+** and **npm**
- **Docker Desktop** *(optional — only needed if enabling live Neo4j alongside SQLite)*

### Step 1: Clone & Configure Environment Variables
```powershell
git clone https://github.com/ShlokNoval/AEGIS.git
cd AEGIS
```

Create `backend/.env`:
```env
# Required for live Gemini intelligence synthesis
GEMINI_API_KEY=your_gemini_api_key_here

# Optional: Live Neo4j container (Docker)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_neo4j_password

# Optional: Remote Supabase PostgreSQL sync (SQLite works automatically if omitted)
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_SERVICE_KEY=your_supabase_service_key
SUPABASE_ANON_KEY=your_supabase_anon_key
```

### Step 2: Ingest Domain Dossiers into ChromaDB & Graph Store *(First-time setup)*
```powershell
backend\.venv\Scripts\python.exe backend/scripts/ingest_corpus.py --docs-dir data/documents --collection general_docs
```

### Step 3: Run AEGIS

**Option A — Unified PowerShell / Batch Launchers (Windows):**
```powershell
.\start.ps1
```
*(Or use `start.bat` / `start_aegis.bat` from Command Prompt.)*

**Option B — Two Separate Terminals:**

*Terminal 1 (FastAPI Backend — Port `8000`):*
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
- **Health Check:** `http://localhost:8000/health`
- **API Docs (Swagger):** `http://localhost:8000/docs`

*Terminal 2 (React Frontend — Port `5173`):*
```powershell
cd frontend
npm install
npm run dev
```
- Open `http://localhost:5173`, register or sign in, and deploy missions from `/app`.

---

## 4. Automated Testing & Verification

### Backend Pytest Suite
```powershell
backend\.venv\Scripts\python.exe -m pytest backend/tests/ -v
```
Covers:
- `test_confidence_engine_scoring`
- `test_global_confidence_metrics`
- `test_local_db_auth_and_persistence`
- `test_workflow_execution`

### Additional Pipeline Verification Scripts
```powershell
# Run end-to-end LangGraph workflow on a single test query
backend\.venv\Scripts\python.exe backend/test_workflow.py

# Run 4 multi-domain intelligence scenarios
backend\.venv\Scripts\python.exe backend/test_scenarios.py

# Verify Hybrid GraphRAG retrieval
backend\.venv\Scripts\python.exe backend/test_graphrag.py
```

### Frontend Typecheck, Lint & Production Build
```powershell
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

---

## 5. API Endpoints & Frontend Routes

### Backend REST & WebSocket Endpoints
- **Auth:** `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`
- **Health & Swarm Config:** `GET /health`, `GET /api/config`, `POST /api/config`
- **Intelligence Execution & Results:** `POST /api/query`, `GET /api/query/{query_id}`, `WS /ws/{query_id}`, `GET /api/history`
- **Unified Knowledge Graph:** `GET /api/graph/subgraph` *(supports `query_id`, `query`, `scope=corpus|mission`, and `hops`)*

### Frontend Application Routes
- **Public:** `/` (`Home`), `/login` (`Login`), `/signup` (`Signup`)
- **Authenticated (`/app`):**
  - `/app` — Operation Center (`Dashboard`)
  - `/app/query/:id` — Live LangGraph Execution & WebSocket Telemetry (`QueryExecution`)
  - `/app/results/:id` — Strategic Dossier, Risk/Market/Roadmap Matrices & Export (`Results`)
  - `/app/graph` — Unified Entity & Causal Impact Knowledge Graph (`KnowledgeGraph`)
  - `/app/history` — Threat & Mission Logs (`History`)
  - `/app/settings` — Live Swarm Parameters & Telemetry (`AgentConfig`)

---

## 6. Operational Demo Scenarios

The Operation Center supports any custom strategic question as well as 4 preconfigured dossiers in `data/documents/`:
1. **Multilateral Lithography & Packaging Chokepoints** — ASML DUV export controls, sub-7nm limits, and AI accelerator substitution.
2. **EU AI Act High-Risk Governance** — Compliance exposure under Regulation 2024/1689 Annex III.
3. **Gallium & Germanium Dual-Use Export Bans** — Defense AESA radar supply chains and secondary scrap mitigation.
4. **Taiwan Strait Maritime Trade Disruption** — Container diversion routes and war-risk insurance pricing.

---

## 7. Repository Structure

```
AEGIS/
├── backend/
│   ├── app/
│   │   ├── agents/          # base, recon, financial, geopolitical, devil_advocate, synthesis
│   │   ├── orchestrator/    # LangGraph StateGraph workflow & conditional debate routing
│   │   ├── retrieval/       # Chunking, embeddings, ChromaDB, Neo4j/SQLite graph, hybrid RAG
│   │   ├── confidence/      # Claim & global confidence scoring engine
│   │   ├── database/        # local_db.py (SQLite persistence/auth) + supabase_client.py
│   │   ├── shared/          # schemas, constants, multi-pool Gemini llm.py, neo4j_client, websocket_manager
│   │   └── main.py          # FastAPI app, REST endpoints & WebSocket streaming
│   ├── scripts/
│   │   └── ingest_corpus.py # ChromaDB + Graph store ingestion pipeline
│   ├── tests/
│   │   └── test_engine.py   # Pytest test suite (4 tests)
│   ├── test_graphrag.py
│   ├── test_scenarios.py
│   └── test_workflow.py
├── data/
│   └── documents/           # Source strategic dossiers (.txt)
├── docs/                    # Architecture review, roadmap, team ownership, PROCESS_LOG.md
├── frontend/
│   ├── src/
│   │   ├── components/      # Layout (Sidebar, Header), AgentCard, ConfidenceBadge, LoadingSpinner, ui/
│   │   ├── hooks/           # useAgentStream.ts WebSocket hook
│   │   ├── pages/           # Home, Login, Signup, Dashboard, QueryExecution, Results, KnowledgeGraph, History, AgentConfig
│   │   ├── services/        # Typed FastAPI client & auth token storage (api.ts)
│   │   └── App.tsx          # Public & ProtectedRoute router setup
│   └── package.json
├── docker-compose.yml       # Optional Neo4j + containerized services
├── start.ps1 / start.bat / start_aegis.bat
└── README.md
```

---

## 8. License & Academic Citation
Developed for final-year B.Tech Computer Science capstone presentation. All rights reserved.
