# Spot — The AI-powered accounting companion

> *Spot it. Book it. Close it.*

**Spot** is a competition prototype built for the IBM AI Builders Challenge — AI for Business track.

It demonstrates how deterministic financial reconciliation and AI-powered investigation can work together to accelerate the month-end close process, reduce manual exception research, and maintain human oversight and accounting controls.

---

## What Spot Does

During financial close, accounting teams spend significant time investigating unresolved reconciliation exceptions across multiple systems. Spot:

1. **Ingests** financial data from four sources: General Ledger, Bank, Accounts Payable, and Payment Processor Settlements
2. **Reconciles** transactions using deterministic exact-match logic
3. **Surfaces** unresolved exceptions with materiality classifications
4. **Investigates** exceptions using an AI layer (Phase 3) — classifying root causes, explaining evidence, and recommending resolutions
5. **Presents** findings to an accountant for approval, modification, or escalation
6. **Maintains** an append-only audit trail of every decision

Spot never auto-posts accounting entries.

---

## Demo Data

Spot uses synthetic financial data for the fictional company **Meridian Hospitality Group** — a mid-size hotel and restaurant operator.

- **Period:** November 2026 close
- **~2,750 source records** across four systems
- **Five planted exception scenarios:** Processor Fee, Duplicate Transaction, Missing GL Entry, Timing Difference, Ambiguous/Miscoded Transaction

Seed data is generated deterministically (random seed 42) and stored in `data/demo/`.

---

## Project Status

| Phase | Description | Status |
|---|---|---|
| Phase 1 | Working Data Pipeline | ✅ Complete |
| Phase 2 | Full Reconciliation Engine | Not started |
| Phase 3 | Spot AI Investigation Layer | Not started |
| Phase 4 | Human-in-the-Loop + Audit Trail | Not started |
| Phase 5 | Demo Polish | Not started |

---

## Local Setup

### Prerequisites

- **Python 3.11+** (tested with 3.11.2)
- **`uv`** package manager — accessed via `py -m uv` on this machine
- **Node.js 18+** and **pnpm** — for the frontend (not required to run the API)

### 1. Clone and install Python dependencies

```bash
git clone <repo-url>
cd recon-ai
py -m uv sync
```

### 2. Generate seed data

```bash
py -m uv run python backend/seed/generate_seed_data.py
```

Output: `data/demo/gl.csv`, `bank.csv`, `ap.csv`, `processor.csv`, `ground_truth.json`

> `ground_truth.json` is for evaluation only — application logic never reads it.

### 3. Start the backend API

```bash
py -m uv run uvicorn backend.api.main:app --reload --port 8000
```

The API is now available at `http://localhost:8000`.

**Key endpoints:**

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/api/v1/runs?period=2026-11` | Ingest data and run reconciliation |
| `GET` | `/api/v1/runs/latest` | Get the latest run summary |
| `GET` | `/api/v1/exceptions` | List all unresolved exceptions |
| `GET` | `/api/v1/exceptions/{id}` | Exception detail with transactions |
| `GET` | `/api/v1/data/sources` | Source system ingestion summary |

**Interactive docs:** `http://localhost:8000/docs`

### 4. Run a reconciliation

```bash
curl -X POST "http://localhost:8000/api/v1/runs?period=2026-11"
```

Or use the interactive docs at `/docs`.

### 5. Start the frontend (requires Node.js + pnpm)

```bash
cd frontend
pnpm install
pnpm dev
```

The frontend will be available at `http://localhost:5173`. It connects to the backend at `http://localhost:8000`.

> **Note:** The frontend requires a running backend. Start the backend first (step 3), then run a reconciliation (step 4), then open the frontend.

---

## Running Tests

```bash
py -m uv run pytest tests/ -v
```

Expected: **50 passed** across unit and integration tests.

**Test coverage:**
- `tests/unit/test_seed_data.py` — 7 tests: seed generation correctness and determinism
- `tests/unit/test_ingestion.py` — 10 tests: all four CSV ingestion adapters
- `tests/unit/test_materiality.py` — 10 tests: materiality threshold classification
- `tests/unit/test_reconciliation_passes.py` — 11 tests: exact-match engine + planted scenario verification
- `tests/integration/test_api.py` — 12 tests: full API round-trip via FastAPI TestClient

---

## Project Structure

```
recon-ai/
├── AGENTS.md                        ← Permanent product context for AI agents
├── pyproject.toml                   ← Project config and dependencies
├── data/demo/                       ← Generated seed data (run generate_seed_data.py)
├── assets/brand/                    ← Approved brand assets (do not modify)
├── docs/
│   ├── ARCHITECTURE.md              ← Full approved architecture (14 sections)
│   ├── BRAND.md                     ← Brand guidelines and Tailwind config
│   └── DEVELOPMENT_LOG.md           ← Decision log
├── backend/
│   ├── config.py                    ← Settings via pydantic-settings
│   ├── db.py                        ← SQLite engine and session factory
│   ├── models/                      ← SQLModel table models and enums
│   ├── core/
│   │   ├── ingestion/               ← Base ingester + GL, Bank, AP, Processor adapters
│   │   └── reconciliation/          ← Pure reconciliation engine + exact-match pass
│   ├── api/
│   │   ├── main.py                  ← FastAPI app with lifespan
│   │   ├── schemas.py               ← Pydantic response schemas
│   │   ├── routes/                  ← Route handlers (runs, exceptions, data)
│   │   └── services/                ← Reconciliation service (coordinates I/O)
│   └── seed/
│       └── generate_seed_data.py    ← Deterministic Meridian Hospitality Group seed
├── frontend/
│   ├── src/
│   │   ├── pages/                   ← Dashboard, Spotlight, ExceptionDetail, Data, ...
│   │   ├── components/              ← AppShell, SpotLogo, MaterialityBadge, ...
│   │   └── api/queries.ts           ← TanStack Query hooks
│   └── tailwind.config.js           ← Spot brand colors (navy/cream/blue/slate)
└── tests/
    ├── unit/                        ← Unit tests for core modules
    └── integration/                 ← API integration tests
```

---

## Architecture Principles

**Deterministic vs. AI responsibilities are deliberately separated:**

- **Deterministic code** handles arithmetic, exact matching, reference matching, date/amount tolerances, duplicate detection, materiality thresholds, and math validation of proposed resolutions.
- **AI is used** for interpreting inconsistent descriptions, evaluating related records, classifying root causes, explaining evidence, recommending accounting actions, and deciding when to escalate.

**Human oversight is enforced:**

- AI recommendations require accountant approval before any resolution is recorded
- High-value or low-confidence exceptions are escalated automatically
- All decisions create an append-only audit trail
- Spot never auto-posts journal entries

**AI model target:** IBM Granite via watsonx.ai. Fallback: OpenAI GPT-4o-mini. Provider abstraction via LiteLLM.

For the full architecture, see [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Brand

Product name: **Spot**  
Tagline: *Spot it. Book it. Close it.*  
Core philosophy: *Spot does the searching. You make the call.*

Brand colors: `#173B5E` (navy) · `#F5F1E8` (cream) · `#8FB6D8` (blue) · `#A8B9C9` (slate)

See [`docs/BRAND.md`](docs/BRAND.md) for full guidelines.
