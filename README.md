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
| Phase 2 | Full Reconciliation Engine | ✅ Complete |
| Phase 3 | Spot AI Investigation Layer | ✅ Complete |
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
| `POST` | `/api/v1/runs` | Ingest data and run full reconciliation |
| `GET` | `/api/v1/runs/latest` | Latest run summary |
| `GET` | `/api/v1/exceptions` | Exception list — full filtering/sorting support |
| `GET` | `/api/v1/exceptions/{id}` | Exception detail with related evidence + investigation |
| `GET` | `/api/v1/exceptions/{id}/evidence` | Deterministic evidence bundle for AI investigation |
| `POST` | `/api/v1/exceptions/{id}/investigate` | Trigger Spot AI investigation (user-triggered only) |
| `GET` | `/api/v1/exceptions/{id}/investigation` | Return existing investigation result |
| `GET` | `/api/v1/analytics/exceptions` | Exception type/materiality/investigation breakdown |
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
py -m uv run python -m pytest tests/ -q
```

Expected: **211 passed, 0 failed** across unit and integration tests.

**Test coverage:**
- `tests/unit/test_seed_data.py` — 7 tests: seed generation correctness and determinism
- `tests/unit/test_ingestion.py` — 10 tests: all four CSV ingestion adapters
- `tests/unit/test_materiality.py` — 10 tests: materiality threshold classification
- `tests/unit/test_reconciliation_passes.py` — 11 tests: exact-match engine + planted scenario verification
- `tests/unit/test_phase2_passes.py` — 24 tests: individual pass unit tests (tolerance, fee, duplicate, missing, timing, residual)
- `tests/unit/test_phase2_scenarios.py` — 20 tests: all five scenario acceptance tests + AMBIGUOUS/UNCLASSIFIED semantics
- `tests/unit/test_phase3_evidence_builder.py` — 17 tests: evidence builder (ground truth exclusion, truncation, field presence)
- `tests/unit/test_phase3_validator.py` — 29 tests: schema validation, evidence ID validation, math validation
- `tests/unit/test_phase3_workflow.py` — 12 tests: confidence/materiality/escalation rules
- `tests/unit/test_phase3_mock_client.py` — 8 tests: mock client determinism, is_mock flag, per-type responses
- `tests/unit/test_phase3_persistence.py` — 12 tests: model/prompt/timestamp/mock persistence
- `tests/integration/test_api.py` — 41 tests: full API round-trip including Phase 3 investigate endpoint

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
│   ├── config.py                    ← Settings (amount_tolerance=0.01, date_tolerance_days=3)
│   ├── db.py                        ← SQLite engine and session factory
│   ├── models/                      ← SQLModel table models and enums
│   ├── core/
│   │   ├── ingestion/               ← Base ingester + GL, Bank, AP, Processor adapters
│   │   └── reconciliation/
│   │       ├── result.py            ← Shared ReconciliationResult container
│   │       ├── engine.py            ← 9-pass reconciliation pipeline
│   │       ├── materiality.py       ← Materiality classifier
│   │       └── passes/              ← One file per pass (exact → residual)
│   ├── api/
│   │   ├── main.py                  ← FastAPI app with lifespan
│   │   ├── schemas.py               ← Pydantic response schemas (Phase 2)
│   │   ├── routes/                  ← runs, exceptions, analytics, data
│   │   └── services/                ← Reconciliation service (coordinates I/O)
│   └── seed/
│       └── generate_seed_data.py    ← Deterministic Meridian Hospitality Group seed
├── frontend/
│   ├── src/
│   │   ├── pages/                   ← Dashboard, Spotlight, ExceptionDetail, Data, ...
│   │   ├── components/              ← AppShell, SpotLogo, MaterialityBadge, ...
│   │   ├── types/api.ts             ← TypeScript API types (mirrors schemas.py)
│   │   └── api/queries.ts           ← TanStack Query hooks
│   └── tailwind.config.js           ← Spot brand colors (navy/cream/blue/slate)
└── tests/
    ├── unit/                        ← 77 unit tests
    └── integration/                 ← 23 API integration tests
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

**AI model (Phase 3 — live):** IBM Granite `ibm/granite-4-h-small` via watsonx.ai REST API (direct httpx — no SDK dependency conflict). `SPOT_AI_PROVIDER=watsonx` to enable; `mock` for development.

For the full architecture, see [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Brand

Product name: **Spot**  
Tagline: *Spot it. Book it. Close it.*  
Core philosophy: *Spot does the searching. You make the call.*

Brand colors: `#173B5E` (navy) · `#F5F1E8` (cream) · `#8FB6D8` (blue) · `#A8B9C9` (slate)

See [`docs/BRAND.md`](docs/BRAND.md) for full guidelines.
