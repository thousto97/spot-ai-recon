# Spot — AI-Powered Financial Close & Reconciliation

> **Spot it. Book it. Close it.**

**Spot** is a competition prototype built for the **IBM AI Builders Challenge — AI for Business track**.

It demonstrates how deterministic financial reconciliation and IBM Granite-powered investigation can work together to accelerate the month-end close process, reduce manual exception research, and maintain rigorous human oversight and accounting controls.

---

## The Problem

Accounting teams spend significant time during month-end close investigating unresolved reconciliation exceptions across multiple systems — General Ledger, bank, accounts payable, and payment processors. Traditional rule-based tools reconcile the straightforward matches, but the remaining exceptions require an accountant to manually:

- Research multiple financial sources
- Determine the root cause
- Identify the correct accounting treatment
- Document the conclusion

This manual investigation work is repetitive, slow, and difficult to audit consistently.

---

## Spot's Solution

Spot separates what can be **proven deterministically** from what requires **contextual judgment**, and handles each appropriately:

| Layer | Responsibility |
|---|---|
| **Deterministic Engine** | Arithmetic, exact matching, tolerance matching, duplicate detection, materiality classification, JE balance validation |
| **IBM Granite** | Root cause interpretation, evidence synthesis, resolution recommendation — when explicitly triggered by an accountant |
| **Accountant** | Final decision — always required. Spot never resolves an exception autonomously. |

### Core Workflow

```
Load CSV data
  → Run Reconciliation (deterministic — zero AI calls)
    → Auto-reconciled transactions
    → Spotlight exceptions (classified by type, materiality, risk)
      → Path A: Resolve Manually
          Accountant already understands the exception.
          Rationale + summary required. Structured accounting treatment optional.
          RESOLVED_MANUALLY action → audit event → RESOLVED status
      → Path B: Investigate with Spot
          IBM Granite analyzes evidence on explicit accountant request.
          Returns root cause, confidence, evidence trail, recommended action.
          Accountant reviews → Approve / Modify / Reject / Escalate
          → Resolution record → audit event → RESOLVED / ESCALATED status
  → Resolutions page (all human decisions, structured treatment)
  → Audit Trail (append-only event log — System, Spot AI, Accountant)
```

---

## IBM Technology

| Component | Technology |
|---|---|
| AI investigation | **IBM Granite `ibm/granite-4-h-small`** via watsonx.ai REST API |
| AI prompt | Custom `spot-investigation-v3` — structured JSON output, no raw IDs in prose, no invented account purposes, no autonomous posting |
| API client | Direct `httpx` — no SDK dependency conflict |
| AI toggle | `SPOT_AI_PROVIDER=watsonx` (live) · `mock` (development/testing — default) |

> Run Reconciliation and manual resolution make **zero Granite calls**. AI is strictly opt-in per exception, triggered only by an explicit accountant action.

---

## Demo Data

Synthetic financial data for the fictional company **Meridian Hospitality Group** — a mid-size hotel and restaurant operator.

- **Period:** November 2026 close
- **~2,650 source records** across four systems
- **~1,749 auto-reconciled** by deterministic matching (~66%)
- **~896 exception records** surfaced for accountant review
- **Five planted scenarios** that demonstrate distinct investigation paths:

| Scenario | Type | Description |
|---|---|---|
| 1 | Processor Fee | Gross GL settlement vs. net bank receipt after processing fees |
| 2 | Duplicate Transaction | Multiple GL records appear to map to one external transaction |
| 3 | Missing GL Entry | Bank + AP evidence exists; no corresponding GL activity |
| 4 | Timing Difference | Legitimate cross-period transaction; not an accounting error |
| 5 | Ambiguous / Miscoded | Incorrect account classification; AI evaluates evidence and recommends reclassification |

Seed data is generated deterministically (random seed 42) and stored in `data/demo/`.

> `ground_truth.json` is for evaluation only. Application logic never reads it.

---

## Responsible AI Controls

Spot is designed around the principle that AI should assist accountants, not replace their judgment.

| Control | Implementation |
|---|---|
| **AI is never autonomous** | Every Granite investigation requires explicit accountant action to trigger |
| **AI cannot resolve exceptions** | `APPROVED`, `MODIFIED`, `REJECTED` require a `HumanResolution` record — no exceptions |
| **Low-confidence findings are escalated** | Granite flags insufficient evidence; `ESCALATED_BY_HUMAN` is always available without investigation |
| **Spot never posts to an ERP** | No write path to any external system exists. Resolutions are stored in Spot for downstream export only. |
| **Source transactions are immutable** | Reclassification and other structured treatments document intended accounting — they do not modify source records |
| **Deterministic JE validation** | All structured accounting treatments pass a deterministic debit = credit balance check before acceptance |
| **Append-only audit trail** | Every system event, AI finding, and human decision is logged permanently. Records cannot be edited or deleted. |
| **AI output is never fabricated** | Manual resolutions store no AI root cause or confidence. Fields are null, not invented. |

---

## Product Views

### Close Dashboard
Reconciliation progress, source file availability, one-click Run Reconciliation, auto-reconciled transaction count, unreconciled transaction count, exception records to review.

### Spotlight (Exception Queue)
Filterable, sortable exception queue by type, materiality, risk, status, and exposure. Priority scoring surfaces the highest-risk items first.

### Investigation Workspace (Exception Detail)
- Deterministic evidence panel (source transactions, related records, exposure)
- **Next Step** panel for uninvestigated exceptions — clear choice between Resolve Manually and Investigate with Spot
- Spot's AI Finding — root cause, confidence, evidence trail, recommended action (after investigation)
- Human Review panel — Approve / Modify / Reject / Escalate
- Resolution Type and structured reclassification treatment (From Account → To Account, Amount, proposed JE)
- Post-resolution structured treatment display

### Resolutions & Audit Trail
Complete record of all human decisions with resolution type, structured accounting treatment, and full append-only event history (System → Spot AI → Accountant).

---

## Architecture

```
frontend/                           React + TypeScript + Tailwind + TanStack Query
  pages/
    Dashboard.tsx                   Pre-run state, running state, complete state
    Spotlight.tsx                   Exception queue with filters and pagination
    ExceptionDetail.tsx             Investigation workspace — Next Step / AI / Human Review
    Resolutions.tsx                 All resolved exceptions with structured treatment
    AuditTrail.tsx                  Card-per-event audit log with actor styling

backend/
  core/
    ingestion/                      CSV adapters (GL, Bank, AP, Processor)
    reconciliation/
      engine.py                     9-pass deterministic pipeline
      passes/                       exact_match, tolerance, fee_net, duplicate,
                                    missing_entry, timing, ap_match, residual, classifier
      materiality.py                Threshold classifier (LOW / MEDIUM / HIGH / CRITICAL)
    ai/
      prompts.py                    spot-investigation-v3 (active), v1/v2 archived
      watsonx_client.py             IBM Granite via httpx (live)
      mock_client.py                Deterministic mock (development / CI)
      investigation_service.py      Orchestrates evidence → AI → validation → persist
    je_validator.py                 Deterministic Dr/Cr balance validation
    audit.py                        Append-only event log writer
  api/
    routes/                         runs, exceptions, analytics, resolutions, audit, data
    services/
      reconciliation_service.py     Pipeline orchestration + RUN_COMPLETED audit event
      resolution_service.py         Human resolution — APPROVED/MODIFIED/REJECTED/
                                    ESCALATED_BY_HUMAN/RESOLVED_MANUALLY
  models/
    enums.py                        ExceptionStatus, ResolutionAction, ResolutionType,
                                    AuditEventType, ExceptionType, RootCause, …
    resolution.py                   HumanResolution — structured treatment fields
    audit.py                        AuditLog — append-only
```

**Tech stack:** FastAPI · SQLModel · SQLite · Pydantic v2 · httpx · React 18 · Vite · Tailwind CSS · TanStack Query · lucide-react

---

## Test Results

```
306 passed, 0 failed
```

| Test file | Count | Covers |
|---|---|---|
| `test_seed_data.py` | 7 | Seed generation correctness and determinism |
| `test_ingestion.py` | 10 | All four CSV ingestion adapters |
| `test_materiality.py` | 10 | Materiality threshold classification |
| `test_reconciliation_passes.py` | 11 | Exact-match engine + planted scenario verification |
| `test_phase2_passes.py` | 24 | Individual pass unit tests |
| `test_phase2_scenarios.py` | 20 | All five scenario acceptance tests |
| `test_phase3_evidence_builder.py` | 17 | Evidence builder (ground truth exclusion, truncation) |
| `test_phase3_validator.py` | 29 | Schema/evidence/math validation |
| `test_phase3_workflow.py` | 12 | Confidence / materiality / escalation rules |
| `test_phase3_mock_client.py` | 8 | Mock client determinism, is_mock flag |
| `test_phase3_persistence.py` | 12 | Model/prompt/timestamp/mock persistence |
| `test_api.py` (integration) | 41 | Full API round-trip including investigate endpoint |
| `test_phase4_resolution.py` | 105 | Resolution service, JE validation, audit immutability, human-vs-AI separation, manual resolution, run audit event, structured resolution types, reclassification validation, source-data immutability |

No automated test makes a live Granite call. All AI tests use the deterministic mock client.

---

## Local Setup

### Prerequisites

- **Python 3.11+**
- **`uv`** package manager — accessed via `py -m uv` on Windows
- **Node.js 18+** and **pnpm** — for the frontend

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

### 3. Configure AI provider (optional)

To use live IBM Granite, create a `.env` file:

```env
SPOT_AI_PROVIDER=watsonx
WATSONX_API_KEY=your-api-key
WATSONX_PROJECT_ID=your-project-id
WATSONX_URL=https://us-south.ml.cloud.ibm.com
```

Leave unset (or set `SPOT_AI_PROVIDER=mock`) for deterministic mock responses — no IBM credentials required.

### 4. Start the backend API

```bash
py -m uv run uvicorn backend.api.main:app --reload --port 8000
```

API available at `http://localhost:8000` · Interactive docs at `http://localhost:8000/docs`

> **First run after any schema change:** delete `spot.db` before starting the backend. SQLite tables are created automatically on startup.

### 5. Start the frontend

```bash
cd frontend
pnpm install
pnpm dev
```

Frontend available at `http://localhost:5173` · Requires a running backend.

### 6. Run a reconciliation

Open the Dashboard at `http://localhost:5173` and click **Run Reconciliation** — or via the API:

```bash
curl -X POST "http://localhost:8000/api/v1/runs?period=2026-11"
```

### 7. Run tests

```bash
py -m uv run python -m pytest tests/ -q
```

Expected: **306 passed, 0 failed**

---

## Key API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/runs` | Run full deterministic reconciliation |
| `GET` | `/api/v1/runs/latest` | Latest run summary |
| `GET` | `/api/v1/exceptions` | Exception list with filtering, sorting, pagination |
| `GET` | `/api/v1/exceptions/{id}` | Exception detail + evidence + investigation |
| `POST` | `/api/v1/exceptions/{id}/investigate` | Trigger Spot AI investigation (user-triggered only) |
| `POST` | `/api/v1/exceptions/{id}/resolve` | Submit human resolution decision |
| `GET` | `/api/v1/analytics/exceptions` | Breakdown by type, materiality, status |
| `GET` | `/api/v1/audit` | Full audit trail with filtering and pagination |
| `GET` | `/api/v1/data/status` | Source file availability (pre-run state) |
| `GET` | `/api/v1/data/accounts` | Available account codes from loaded data |
| `GET` | `/api/v1/resolutions` | All resolved exceptions |

---

## Project Structure

```
recon-ai/
├── AGENTS.md                        ← Permanent product context for AI agents
├── data/demo/                       ← Generated seed data
├── docs/
│   ├── ARCHITECTURE.md              ← Full architecture document
│   ├── BRAND.md                     ← Brand guidelines
│   └── DEVELOPMENT_LOG.md           ← Milestone decision log
├── backend/
│   ├── config.py                    ← Settings (tolerances, AI provider, prompt version)
│   ├── models/                      ← SQLModel table models + enums
│   ├── core/
│   │   ├── ingestion/               ← Base ingester + GL/Bank/AP/Processor adapters
│   │   ├── reconciliation/          ← 9-pass engine, materiality classifier
│   │   ├── ai/                      ← Granite client, mock client, investigation service
│   │   ├── je_validator.py          ← Deterministic JE balance validation
│   │   └── audit.py                 ← Append-only audit event writer
│   ├── api/
│   │   ├── routes/                  ← runs, exceptions, resolutions, audit, analytics, data
│   │   └── services/                ← Reconciliation + resolution orchestration
│   └── seed/
│       └── generate_seed_data.py    ← Meridian Hospitality Group seed (seed=42)
├── frontend/
│   ├── public/                      ← Brand assets including Spot loading GIF
│   └── src/
│       ├── pages/                   ← Dashboard, Spotlight, ExceptionDetail, Resolutions, AuditTrail
│       ├── components/              ← SpotFinding, AppShell, MaterialityBadge, StatusBadge
│       ├── types/api.ts             ← TypeScript types (mirrors backend schemas)
│       └── api/queries.ts           ← TanStack Query hooks
└── tests/
    ├── unit/                        ← Unit tests (all passes, services, AI layer)
    └── integration/                 ← Full API round-trip tests
```

---

## Brand

Product name: **Spot**  
Tagline: *Spot it. Book it. Close it.*  
Core philosophy: *Spot does the searching. You make the call.*

Brand colors: `#173B5E` (navy) · `#F5F1E8` (cream) · `#8FB6D8` (blue) · `#A8B9C9` (slate)

See [`docs/BRAND.md`](docs/BRAND.md) for full guidelines.

---

## Documentation

| Document | Description |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Full 14-section architecture — data model, reconciliation passes, AI layer, human controls |
| [`docs/DEVELOPMENT_LOG.md`](docs/DEVELOPMENT_LOG.md) | Milestone log with decision rationale |
| [`docs/BRAND.md`](docs/BRAND.md) | Brand identity and Tailwind configuration |
| [`AGENTS.md`](AGENTS.md) | Permanent product context for AI development agents |
