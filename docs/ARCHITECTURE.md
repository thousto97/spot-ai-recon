# Spot — Architecture & Implementation Plan

> **Product:** Spot — The AI-powered accounting companion  
> **Tagline:** Spot it. Book it. Close it.  
> **Program:** IBM AI Builders Challenge — AI for Business  
> **Status:** Approved — implementation not yet started  
> **Last updated:** 2026-11-28  
> **Supersedes:** Initial architecture 2026-11-23

---

## Product Summary

**Spot** is an AI-powered accounting companion for financial close and reconciliation exception investigation.

The key distinction from generic reconciliation automation:

> **Traditional reconciliation automation identifies what does not match. Spot investigates why.**

The intended workflow is:

```
Financial data
→ deterministic reconciliation
→ unresolved exceptions
→ Spot investigation
→ evidence-supported finding
→ recommended accounting treatment
→ human decision
→ resolution / audit trail
```

**Spot does the searching. You make the call.**

Human accounting judgment remains the final control. Spot never automatically posts accounting entries.

---

## Data Independence

This project is completely independent from the developer's employer.

Do NOT assume or incorporate access to any employer financial data, code, internal reconciliation tools, schemas, APIs, documentation, prompts, proprietary processes, or system configurations.

All prototype data is synthetic, generated, public, or otherwise independently created. The architecture is vendor-neutral.

---

## 1. Technical Architecture

The system is organized into four horizontal layers with strict one-directional data flow:

```
┌─────────────────────────────────────────────────────────────────┐
│  PRESENTATION LAYER  (React + Vite)                             │
│  Dashboard | Spotlight | Investigation Workspace                │
│  Resolutions | Audit Trail | Data | Settings                    │
└─────────────────────────┬───────────────────────────────────────┘
                          │  HTTP (REST)
┌─────────────────────────▼───────────────────────────────────────┐
│  API LAYER  (FastAPI)                                           │
│  REST Endpoints                                                 │
└─────────────────────────┬───────────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────────┐
│  CORE LAYER  (Pure Python)                                      │
│  Ingestion & Normalization                                      │
│  Reconciliation Engine — deterministic, no I/O                  │
│  AI Investigation Layer (Spot)                                  │
│  Audit Manager                                                  │
└─────────────────────────┬───────────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────────┐
│  STORAGE LAYER                                                  │
│  SQLite (SQLModel) | CSV Files (source data)                    │
└─────────────────────────────────────────────────────────────────┘
```

**Key architectural principle:** The Reconciliation Engine is completely independent of AI. The AI layer only receives already-computed exception records as input, and its output is advisory only — it never writes directly to financial data.

**V1 transport:** Standard HTTP POST/GET with polling or manual refresh. WebSocket streaming is explicitly deferred — do not introduce WebSocket complexity in V1.

---

## 2. Technology Stack

| Concern | Choice | Rationale |
|---|---|---|
| Backend language | **Python 3.12** | Dominant data/AI ecosystem; judges expect it |
| API framework | **FastAPI** | Async, auto-docs, clean REST |
| ORM / schema | **SQLModel** | Pydantic + SQLAlchemy with minimal boilerplate |
| Database | **SQLite** | Zero-install, single-file, fully portable for demos |
| Data processing | **Pandas** | CSV ingestion, normalization, matching logic |
| AI provider abstraction | **LiteLLM** | Thin routing layer; swap IBM Granite ↔ OpenAI with one env var change |
| AI model (target) | **IBM Granite / watsonx.ai** | IBM-aligned for judges; evaluate credentials/API before dev begins |
| AI model (dev fallback) | **OpenAI GPT-4o-mini** | Only if IBM Granite is not accessible during active development |
| Frontend | **React 18 + Vite + TypeScript** | Fast dev server, modern component model |
| UI components | **shadcn/ui + Tailwind CSS** | Polished, accessible, copy-paste components, no license concerns |
| State management | **TanStack Query** | Server-state, caching, loading/error states out of the box |
| Charting | **Recharts** | Lightweight, React-native charts for the dashboard |
| Testing — Python | **pytest** | Simple, discoverable |
| Testing — TS | **Vitest** | Collocated with Vite, fast |
| Package management | **uv** (Python) + **pnpm** (Node) | Fast installs, reproducible lockfiles |
| Linting / formatting | **ruff** (Python) + **ESLint + Prettier** (TS) | Consistent code style |

Everything runs locally with `uvicorn` + `vite dev`. No Docker, no cloud services, no external databases required for a demo.

**Competition story:** IBM Bob is the primary development tool. IBM Granite / watsonx.ai powers Spot's AI investigation capability. This should be genuine functionality, not a cosmetic model swap at submission time.

---

## 3. Application Components and Responsibilities

```
┌──────────────────────────────────────────────────────────────┐
│  INGESTION MODULE                                            │
│  • Read CSVs, validate schema, reject bad rows with reason   │
│  • Normalize to canonical Transaction model                  │
│  • Assign stable source_id (hash of source + row key)        │
│  • Abstract base class supports future ERP/API adapters      │
└─────────────────────┬────────────────────────────────────────┘
                      ▼
┌──────────────────────────────────────────────────────────────┐
│  RECONCILIATION ENGINE  (no AI, no I/O, pure function)       │
│  • Exact match pass   — amount + reference + date            │
│  • Tolerance pass     — amount ± $0.01, date ± N days        │
│  • One-to-many pass   — split/combined transactions          │
│  • Duplicate pass     — flag suspected duplicate GL entries  │
│  • Missing-side pass  — bank/AP with no GL counterpart       │
│  • Timing pass        — period-end crossing transactions     │
│  • Residual pass      — classify remaining as AMBIGUOUS      │
│  • Assign preliminary exception_type hint per exception      │
└─────────────────────┬────────────────────────────────────────┘
                      ▼
┌──────────────────────────────────────────────────────────────┐
│  SPOT AI INVESTIGATION LAYER                                 │
│  • Receives: Exception record + pre-fetched evidence bundle  │
│  • Builds Evidence Trail (ordered list of related records)   │
│  • Sends structured prompt to LLM (IBM Granite target)       │
│  • Returns full structured JSON result (not streaming)       │
│  • Deterministic math validator checks LLM arithmetic        │
│  • Produces: InvestigationResult with:                       │
│      - root cause + explanation (Spot's Finding)             │
│      - confidence score                                      │
│      - risk / materiality                                    │
│      - Evidence Trail                                        │
│      - recommended accounting action                         │
│      - proposed journal entry when appropriate               │
│      - math_validated flag                                   │
└─────────────────────┬────────────────────────────────────────┘
                      ▼
┌──────────────────────────────────────────────────────────────┐
│  RESOLUTION & AUDIT MODULE                                   │
│  • Accepts accountant decision (approve/modify/reject/       │
│    escalate) with optional comment                           │
│  • Immutably appends to audit log — never updates in place   │
│  • Generates Resolutions export package (CSV / JSON)         │
│  • Never posts entries; only exports proposals               │
└──────────────────────────────────────────────────────────────┘
```

---

## 4. Data Model

```python
# Canonical normalized transaction (all sources map to this)
class Transaction(SQLModel, table=True):
    id: str                        # sha256(source + raw_id)
    source: SourceSystem           # GL | BANK | AP | PROCESSOR
    transaction_date: date
    amount: Decimal                # always Decimal, never float
    reference: str | None
    description: str
    account_code: str | None
    entity_id: str | None          # vendor, merchant, customer
    raw_payload: JSON              # original CSV row preserved
    ingested_at: datetime

# A reconciliation run groups all activity for one close period
class ReconciliationRun(SQLModel, table=True):
    id: UUID
    period: str                    # e.g. "2024-10"
    created_at: datetime
    status: RunStatus              # RUNNING | COMPLETE | FAILED

# Match record — links ≥2 transactions as reconciled
class Match(SQLModel, table=True):
    id: UUID
    run_id: UUID
    match_type: MatchType          # EXACT | TOLERANCE | ONE_TO_MANY
    confidence: float              # 0–1, deterministic
    transaction_ids: JSON          # list[str]
    variance: Decimal              # residual after matching
    matched_at: datetime

# Unresolved exception — one per unmatched transaction cluster
class ReconciliationException(SQLModel, table=True):
    id: UUID
    run_id: UUID
    preliminary_type: ExceptionType  # engine hint
    transaction_ids: JSON
    total_exposure: Decimal
    materiality: Materiality         # LOW | MEDIUM | HIGH
    status: ExceptionStatus
    created_at: datetime

# AI investigation output — Spot's Finding
class InvestigationResult(SQLModel, table=True):
    id: UUID
    exception_id: UUID
    root_cause: ExceptionType
    root_cause_explanation: str      # Spot's Finding narrative
    confidence: float                # 0–1, LLM self-reported + calibrated
    risk_level: RiskLevel
    evidence_trail: JSON             # ordered list[EvidenceItem] — the Evidence Trail
    recommended_action: str
    draft_journal_entry: JSON | None
    math_validated: bool             # did deterministic layer confirm LLM math?
    is_mock: bool                    # True if MockAIClient produced this result
    model_name: str                  # which LLM produced this (recorded for audit)
    prompt_version: str              # e.g. "investigate_v1"
    prompt_tokens: int
    completion_tokens: int
    investigated_at: datetime

# Human resolution — append-only
class AuditEntry(SQLModel, table=True):
    id: UUID
    exception_id: UUID
    actor: str                       # user identifier
    action: ResolutionAction         # APPROVED | MODIFIED | REJECTED | ESCALATED
    original_recommendation: JSON
    final_resolution: JSON           # accountant's version if modified
    comment: str | None
    timestamp: datetime              # server-assigned, never client-supplied
```

**Key enum types:**

```python
ExceptionType    = PROCESSOR_FEE | DUPLICATE | MISSING_GL | TIMING_DIFFERENCE | AMBIGUOUS
SourceSystem     = GL | BANK | AP | PROCESSOR
Materiality      = LOW | MEDIUM | HIGH
RiskLevel        = LOW | MEDIUM | HIGH | CRITICAL
ResolutionAction = APPROVED | MODIFIED | REJECTED | ESCALATED
RunStatus        = RUNNING | COMPLETE | FAILED
MatchType        = EXACT | TOLERANCE | ONE_TO_MANY
ExceptionStatus  = NEW | INVESTIGATED | READY_FOR_REVIEW | REQUIRES_REVIEW | ESCALATED | RESOLVED
```

**Note on `is_mock`:** When `InvestigationResult.is_mock = True`, the UI must display a visible indicator (e.g. "Demo data — not live AI"). Mock results must never be presented as live AI output.

---

## 5. Deterministic Reconciliation Engine

The engine runs as a pure function: `reconcile(transactions: list[Transaction]) -> ReconciliationResult`. No I/O inside the engine — data is loaded before calling it, results are persisted after.

### Pass Sequence (order matters)

**Pass 1 — Exact match**  
Group by (amount, reference). Any GL↔BANK or GL↔AP pair that matches exactly → `Match(EXACT, confidence=1.0)`.

**Pass 2 — Tolerance match**  
Remaining transactions. Amount within ±$0.01 AND date within ±3 days AND reference similarity > 0.8 → `Match(TOLERANCE, confidence=0.95)`.

**Pass 3 — One-to-many / many-to-one**  
For each unmatched GL entry, attempt to find a set of BANK/AP records whose amounts sum to the GL amount (within tolerance). Uses a bounded subset-sum search with a max cardinality limit (e.g. 5) to stay fast. → `Match(ONE_TO_MANY, confidence=0.90)`.

**Pass 4 — Duplicate detection**  
Among unmatched GL entries: flag pairs within (amount ±0.001, date ±1 day, description similarity > 0.85) as candidate duplicates. → `Exception(DUPLICATE)`, not a match.

**Pass 5 — Missing-side detection**  
Any remaining BANK or AP/PROCESSOR record with no GL counterpart → `Exception(MISSING_GL)`.

**Pass 6 — Timing window**  
Remaining unmatched GL entries whose date falls within N days of period-end → `Exception(TIMING_DIFFERENCE)` with lower urgency flag.

**Pass 7 — Residual**  
Everything else → `Exception(AMBIGUOUS)`.

### Materiality Thresholds

```python
MATERIALITY_HIGH   = Decimal("10000.00")
MATERIALITY_MEDIUM = Decimal("1000.00")
# below medium → LOW
```

Thresholds are configurable via Settings (stored in `config.py` / `.env`).

The engine produces no natural-language output. All classification outputs are structured types. This is what makes it testable and auditable independently of the AI layer.

---

## 6. AI Investigation Layer — Spot's Finding

The AI layer is a consumer, not a collaborator. The contract is strict:

```
Deterministic engine  →  Exception record + evidence bundle  →  Spot AI layer
Spot AI layer         →  InvestigationResult (advisory)      →  Human
Human                 →  Decision                            →  Audit log
```

### Evidence Bundle Construction (deterministic, pre-AI)

Before calling the LLM, `build_evidence_bundle(exception_id)`:
1. Fetches all transactions linked to the exception.
2. Queries for related transactions within ±7 days from the same entity or reference.
3. Fetches any existing matches that share references with these transactions.
4. Computes arithmetic validation facts (sum of amounts, variance, fee percentages).
5. Assembles the **Evidence Trail** — an ordered sequence of records showing the financial path, e.g. `Bank Transaction → Payment Register → Processor Settlement → GL Entry`.
6. Packages as a compact JSON evidence bundle — typically under 2,000 tokens.

### Evidence Trail

The Evidence Trail is a first-class product feature. It represents Spot following an exception across financial sources. Example sequences:

```
Processor Fee:
  Processor Settlement → Bank Transaction → GL Entry (gross amount)

Duplicate:
  Bank Transaction → Payment Register → GL Entry #1 (likely valid) → GL Entry #2 (potential duplicate)

Missing GL:
  Bank Transaction → Payment Register → [No GL entry found]
```

The UI represents this as a clean visual sequence/timeline. The Evidence Trail serves three purposes:
1. Reinforces the search-dog brand identity
2. Improves AI explainability
3. Makes the demo understandable to non-accounting judges

### LLM Prompt Structure

```
System:  You are Spot, a financial reconciliation analyst.
         Respond only with valid JSON matching the provided schema.
         Do not speculate. If evidence is insufficient, set confidence < 0.5
         and recommended_action to "ESCALATE".

User:    <exception_type_hint>
         <evidence_bundle JSON>
         <arithmetic_facts JSON>
         <response_schema JSON>
```

The response schema is provided inline in the prompt — the LLM returns structured JSON, not prose. This avoids fragile parsing.

### V1 Interaction Pattern (non-streaming)

```
User clicks Investigate
→ POST /exceptions/{id}/investigate
→ backend builds evidence bundle, calls LLM, validates math
→ 200 OK with complete InvestigationResult JSON
→ UI renders Spot's Finding, Evidence Trail, recommended action
```

The UI displays "Spot is following the evidence..." during the backend request. Token-by-token streaming is explicitly deferred from V1; do not introduce WebSocket complexity unless streaming later proves trivially addable after core product is stable.

### Post-LLM Validation (deterministic, post-AI)

Before persisting the `InvestigationResult`:
1. **`math_validated` flag:** re-compute any arithmetic the LLM cited (e.g. "fee = 2.9% of gross") against actual numbers. Set `math_validated = False` if the LLM's math doesn't hold.
2. **Confidence calibration:** if `math_validated = False`, cap confidence at 0.6.
3. **Auto-escalate:** if `confidence < 0.5` OR `materiality = HIGH` → set `status = REQUIRES_REVIEW` and add an escalation note.

The UI must clearly indicate the `math_validated` status (e.g. "✓ Mathematical validation passed" or "⚠ Mathematical validation failed — human review required").

---

## 7. AI Provider Implementation

### IBM Granite / watsonx.ai as Target

Before beginning Phase 3 implementation, evaluate IBM watsonx.ai / Granite API access:
- Confirm participant credentials or trial access are available
- Confirm the Granite model supports JSON-mode structured output
- Confirm pricing / token limits are workable for a prototype

If IBM Granite is confirmed accessible, it should be the genuine AI engine from development onward — not a last-minute swap. This is the preferred competition story:

> **IBM Bob** is the primary development tool. **IBM Granite / watsonx.ai** powers Spot's AI investigation.

### LiteLLM as Provider Abstraction

```python
# ai/client.py
import litellm

async def investigate(evidence_bundle: dict, model: str) -> dict:
    response = await litellm.acompletion(
        model=model,
        messages=[...],
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)
```

### Configuration-Driven Model Selection

```python
# config.py
AI_MODEL = os.getenv("AI_MODEL", "watsonx/ibm/granite-13b-instruct-v2")
# Dev fallback: "openai/gpt-4o-mini"
```

Switching AI providers requires only an environment variable change — no code changes.

### Mock AI Client

`MockAIClient` returns pre-authored investigation results from fixture JSON files. It is used for:
- automated testing (CI never calls a real LLM)
- offline development
- deterministic UI development
- demo recovery if an external AI service becomes unavailable

**Mock results must set `is_mock = True` on the `InvestigationResult`.** The UI must display a visible indicator when mock data is in use. Mock results must never be intentionally presented as live AI output.

### Prompt Versioning

Prompts are stored as plain text templates in `ai/prompts/`. Each template carries a version suffix (e.g. `investigate_v1.txt`). The version used is recorded in `InvestigationResult.prompt_version`. This makes prompt iteration traceable in the audit trail.

---

## 8. Frontend Experience

### Design Principles

Spot should feel like modern enterprise accounting software — not an AI chatbot.

- Light mode first
- Clean neutral background
- Strong typography
- Restrained brand accent
- Clear status/risk colors (avoid neon or glow effects)
- Substantial whitespace
- Polished financial tables
- Modern but conservative cards

Avoid: neon AI aesthetics, glowing orbs, glassmorphism, cartoon imagery, excessive dog imagery.

### Navigation

| Page | Route | Description |
|---|---|---|
| Dashboard | `/` | Close period status, reconciliation metrics, attention items |
| Spotlight | `/spotlight` | Exception queue — **Spot's branded exception investigation feature** |
| Resolutions | `/resolutions` | Approved accounting actions and export |
| Audit Trail | `/audit` | Append-only record of all Spot and human decisions |
| Data | `/data` | Ingested financial source status and CSV upload |
| Settings | `/settings` | Tolerances, materiality thresholds, escalation rules |

### Dashboard

Communicates close period status immediately. Metrics derived from actual demo dataset:

- Close period
- Total transactions analyzed
- Automatically reconciled
- Reconciliation percentage
- Unresolved exceptions
- Spot-investigated exceptions
- Exceptions requiring review
- High-risk exceptions
- Financial exposure

All numbers must be internally consistent and generated from the actual seed data, not hard-coded for visual effect.

### Spotlight

**Spotlight** is the branded name for the exception investigation queue. The descriptor: *Exceptions requiring your attention.*

Exceptions are prioritized by: risk, materiality, exposure, AI confidence, exception type, status.

Statuses: `New | Investigated | Ready for Review | Requires Review | Escalated | Resolved`

Users can filter by risk, materiality, amount, confidence, type, and status.

### Investigation Workspace — The Hero Experience

This page receives disproportionate design attention. It opens from Spotlight when a user selects an exception.

Sections:
1. **Exception header** — ID, exposure, risk, materiality
2. **Spot's Finding** — probable root cause, concise explanation, confidence score
3. **Evidence Trail** — visual sequence of related records across financial sources
4. **Deterministic Validation** — arithmetic facts, `math_validated` status, explicit pass/fail indicator
5. **Recommended Resolution** ("Book it") — recommended accounting action
6. **Proposed Journal Entry** — debit/credit preview when appropriate
7. **Human Controls** — Approve / Modify / Reject / Escalate buttons

If Spot could not establish a reliable explanation, it must say so explicitly and route to human review.

### Resolutions

Shows approved downstream accounting actions. Columns: exception, approved treatment, journal entry, debit, credit, approval status. Provides CSV/JSON export. Does not post to ERP.

### Audit Trail

Shows the full append-only decision history. For each entry: exception, source records, Spot's original finding, confidence, model/version used, `math_validated` status, human action, modifications, comment, timestamp.

### Data Page

Shows ingestion status for each financial source: record counts, validation status, last loaded. Supports CSV upload for V1. Notes that adapters could later be replaced by ERP/bank/processor APIs.

### Settings

Lightweight controls page exposing: amount tolerance, date tolerance, materiality thresholds, AI escalation threshold, mandatory-review rules. Demonstrates that Spot operates within accounting controls rather than as an unconstrained AI agent.

---

## 9. Project / Folder Structure

```
recon-ai/
│
├── backend/
│   ├── api/
│   │   ├── routes/
│   │   │   ├── reconciliation.py   # POST /runs, GET /runs/{id}
│   │   │   ├── exceptions.py       # GET /exceptions, GET /exceptions/{id}
│   │   │   ├── investigation.py    # POST /exceptions/{id}/investigate
│   │   │   ├── resolution.py       # POST /exceptions/{id}/resolve
│   │   │   └── data.py             # POST /data/upload, GET /data/sources
│   │   └── main.py                 # FastAPI app, middleware, CORS
│   │
│   ├── core/
│   │   ├── ingestion/
│   │   │   ├── base.py             # abstract SourceIngester
│   │   │   ├── gl.py
│   │   │   ├── bank.py
│   │   │   ├── ap.py
│   │   │   └── processor.py
│   │   │
│   │   ├── reconciliation/
│   │   │   ├── engine.py           # main reconcile() function — pure function
│   │   │   ├── passes/
│   │   │   │   ├── exact.py
│   │   │   │   ├── tolerance.py
│   │   │   │   ├── one_to_many.py
│   │   │   │   ├── duplicate.py
│   │   │   │   ├── missing_side.py
│   │   │   │   ├── timing.py
│   │   │   │   └── residual.py
│   │   │   └── materiality.py
│   │   │
│   │   ├── ai/
│   │   │   ├── client.py           # LiteLLM wrapper (async, non-streaming)
│   │   │   ├── mock_client.py      # offline fallback — sets is_mock=True
│   │   │   ├── evidence_builder.py # builds Evidence Trail + arithmetic facts
│   │   │   ├── investigator.py     # orchestrates: evidence → prompt → validate
│   │   │   ├── math_validator.py   # post-LLM arithmetic check
│   │   │   └── prompts/
│   │   │       └── investigate_v1.txt
│   │   │
│   │   └── audit/
│   │       └── manager.py
│   │
│   ├── models/                     # SQLModel table definitions
│   │   ├── transaction.py
│   │   ├── match.py
│   │   ├── exception.py
│   │   ├── investigation.py
│   │   └── audit.py
│   │
│   ├── db.py                       # engine, session factory
│   ├── config.py                   # settings via pydantic-settings
│   └── seed/
│       └── generate_seed_data.py   # generates all five demo scenarios with ground truth
│
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx
│   │   │   ├── Spotlight.tsx           # was: ExceptionQueue
│   │   │   ├── InvestigationWorkspace.tsx
│   │   │   ├── Resolutions.tsx         # new: approved accounting actions + export
│   │   │   ├── AuditTrail.tsx
│   │   │   ├── Data.tsx                # new: data sources status + CSV upload
│   │   │   └── Settings.tsx            # new: accounting controls
│   │   │
│   │   ├── components/
│   │   │   ├── ExceptionCard.tsx
│   │   │   ├── EvidenceTrail.tsx       # new: visual Evidence Trail sequence
│   │   │   ├── SpotFinding.tsx         # new: Spot's Finding card
│   │   │   ├── ConfidenceBadge.tsx
│   │   │   ├── RiskBadge.tsx
│   │   │   ├── MathValidationStatus.tsx # new: pass/fail indicator
│   │   │   ├── JournalEntryPreview.tsx
│   │   │   ├── ResolutionActions.tsx
│   │   │   ├── AuditTimeline.tsx
│   │   │   └── MockDataBanner.tsx      # new: visible mock mode indicator
│   │   │
│   │   ├── api/                        # TanStack Query hooks
│   │   │   ├── useExceptions.ts
│   │   │   ├── useInvestigation.ts
│   │   │   └── useResolution.ts
│   │   │
│   │   ├── types/                      # mirrors backend models
│   │   └── App.tsx
│   │
│   ├── index.html
│   ├── vite.config.ts
│   └── package.json
│
├── tests/
│   ├── unit/
│   │   ├── test_reconciliation_passes.py   # one file per pass
│   │   ├── test_materiality.py
│   │   ├── test_evidence_builder.py
│   │   └── test_math_validator.py
│   ├── integration/
│   │   ├── test_full_reconciliation_run.py
│   │   └── test_investigation_flow.py
│   └── fixtures/
│       ├── gl.csv
│       ├── bank.csv
│       ├── ap.csv
│       ├── processor.csv
│       └── mock_investigations.json
│
├── data/
│   └── demo/                           # generated seed CSVs for the demo
│
├── docs/
│   ├── ARCHITECTURE.md                 # this file
│   └── DEVELOPMENT_LOG.md
│
├── AGENTS.md
├── pyproject.toml                      # uv-managed, dev + test deps
├── .env.example
└── README.md
```

---

## 10. Testing Strategy

**Principle:** test the deterministic layer exhaustively; test the AI layer by contract, not by LLM output.

| Layer | Approach | Coverage target |
|---|---|---|
| Each reconciliation pass | Unit test with minimal in-memory fixtures. Each of the five demo scenarios has a corresponding passing test. | 100% of pass logic |
| Materiality thresholds | Parameterized boundary tests at LOW/MEDIUM/HIGH edges | 100% |
| Evidence builder + Evidence Trail | Unit test: given known transactions, assert correct trail order and arithmetic facts | 90% |
| Math validator | Unit test with known-good and known-bad LLM responses | 100% |
| AI investigator | Integration test against `MockAIClient` only — never calls real LLM in CI | Contract only |
| `is_mock` flag | Assert mock investigations always set `is_mock = True` | 100% |
| API routes | FastAPI `TestClient` for each endpoint: status codes, response schema, audit entry creation | Happy path + key error paths |
| Frontend | Vitest component tests for `ConfidenceBadge`, `RiskBadge`, `ResolutionActions`, `MockDataBanner` | Key UI logic |

**Golden-path integration test:**  
A single test loads the demo CSV fixtures, runs the full reconciliation engine, asserts each of the five demo exceptions was classified correctly, calls the mock AI investigator on each, asserts each investigation result passes math validation, and asserts the Evidence Trail contains the expected source sequence. This becomes the demo reliability check before every competition run.

**Ground truth preservation:**  
The seed data generator records expected exception type, expected root cause, and expected resolution for each scenario. This enables future accuracy evaluation without a separate benchmarking framework.

---

## 11. Phased Implementation Roadmap

### Pre-Phase — AI Provider Evaluation (before Phase 3)  ✅ COMPLETE

Confirmed before Phase 3 begins:
- [x] IBM watsonx.ai / Granite API access available to participant
- [x] Granite model supports JSON-mode structured output — tested in Prompt Lab
- [x] Token limits and pricing acceptable for prototype
- [x] LiteLLM supports the specific Granite endpoint version

**Result:** IBM Granite `ibm/granite-4-h-small` verified as intended V1 model.
Provider: IBM watsonx.ai Runtime · Plan: Lite · Region: Dallas/us-south.
OpenAI GPT-4o-mini remains optional future fallback only.

### Phase 1 — Working Data Pipeline (Days 1–3)  ✅ COMPLETE
- Scaffold backend: FastAPI + SQLModel + SQLite + uv project
- Scaffold frontend: Vite + React + Tailwind + shadcn/ui with Spot brand
- Implement ingestion for all four CSV sources
- Implement exact-match reconciliation pass only
- Seed data generator for the five demo scenarios (deterministic, reproducible, with ground truth)
- GET `/runs/{id}` and GET `/exceptions` returning real data
- Basic Spotlight UI (read-only)

**Checkpoint met:** All five seed scenarios ingest cleanly; exact matches fire correctly; exceptions visible in Spotlight. 50 tests passing.

### Phase 2 — Full Reconciliation Engine (Days 4–6)  ✅ COMPLETE (accepted)
- 9-pass deterministic pipeline: exact → date tolerance → amount tolerance → processor fee → one-to-many → duplicate → missing GL → timing → residual
- All five planted scenarios correctly handled with no AI involvement:
  - **Scenario 1 (PROCESSOR_FEE):** GL+Bank+Processor matched as a PROCESSOR_FEE reconciled match — not an exception. Successfully resolved; does not appear in Spotlight.
  - **Scenario 2 (DUPLICATE):** GL2 classified as DUPLICATE exception with GL1+Bank as related evidence.
  - **Scenario 3 (MISSING_GL):** Bank+AP classified as MISSING_GL exception.
  - **Scenario 4 (TIMING_DIFFERENCE):** Bank(Dec 1) classified as TIMING_DIFFERENCE via Pattern B.
  - **Scenario 5 (AMBIGUOUS):** AP classified as AMBIGUOUS via Case B — account code mismatch (AP: 6400 Events, GL: 6200 Rooms) signals potential miscoding.
- **Corrected AMBIGUOUS/UNCLASSIFIED semantics:** AMBIGUOUS fires only when meaningful conflicting cross-source evidence exists. Routine unmatched records remain UNCLASSIFIED.
  - Case A: unmatched transaction shares reference with other currently-unmatched records from a different source
  - Case B: unmatched AP shares reference with consumed GL but account codes differ (potential miscoding)
- `related_transaction_ids` + `deterministic_facts` on exception model
- `GET /exceptions/{id}/evidence` — deterministic evidence bundle
- `GET /analytics/exceptions` — exception type/materiality breakdown
- Full filtering + sorting on `GET /exceptions` (type, source, materiality, status, search, dates, exposure)
- Dashboard: exception-type bar chart with Count/Exposure toggle + per-bar labels + clickthrough to filtered Spotlight
- Spotlight: full filter set + sort + URL state (`/spotlight?type=DUPLICATE&materiality=HIGH`)
- ExceptionDetail: deterministic evidence panel (classification method, arithmetic facts, related evidence); creation timestamp fixed to `formatDateTime`

**Checkpoint met:** All five scenarios correctly classified; 105 tests passing (82 unit + 23 integration); match rate 66.1%. AMBIGUOUS count = 1 (Scenario 5 only); UNCLASSIFIED = 892.

### Phase 3 — Spot AI Investigation Layer (Days 7–10)
- IBM Granite (`ibm/granite-4-h-small`) via watsonx.ai as V1 model — LiteLLM client + MockAIClient fallback
- Evidence builder + Evidence Trail construction
- Investigation prompt v1
- Post-LLM math validator
- POST `/exceptions/{id}/investigate` endpoint
- Investigation Workspace UI: Spot's Finding, Evidence Trail, confidence badge, risk badge, math validation indicator, mock data banner
- "Spot is following the evidence..." loading state

**Checkpoint:** All five exceptions can be investigated (via mock AI offline; via real LLM with API key). Math validation works. Auto-escalation fires for HIGH materiality. `is_mock` correctly set and displayed.

### Phase 4 — Human-in-the-Loop + Audit Trail (Days 11–13)
- Resolution actions (Approve / Modify / Reject / Escalate)
- Audit log persistence and display
- Resolutions page with export (CSV/JSON)
- Journal entry preview component
- Data page with source status

**Checkpoint:** Complete workflow from exception → Spot investigation → accountant decision → audit log entry → Resolutions export.

### Phase 5 — Demo Polish (Days 14–16)
- End-to-end demo script: seed → reconcile → investigate → resolve in < 45 seconds
- Dashboard numbers from actual seed data telling a coherent story
- One-click demo reset (re-seeds database, clears audit log)
- Settings page with accounting controls
- UI refinements: loading states, mobile-responsive layout
- README with one-command setup instructions

**Checkpoint:** Any judge can run `make demo` and experience the full Spot workflow within two minutes of cloning the repo.

---

## 12. Major Technical Risks and Complexity to Avoid

| Risk | Avoidance Strategy |
|---|---|
| LLM hallucinated math presented as fact | Post-LLM math validator; `math_validated` flag and visible UI indicator |
| LLM unavailability crashing a live demo | `MockAIClient` fixture fallback; "Spot is following the evidence..." gracefully degrades |
| Mock results mistaken for live AI output | `is_mock = True` on all mock `InvestigationResult` records; `MockDataBanner` component always shown |
| IBM Granite not accessible during development | LiteLLM abstraction layer allows OpenAI fallback; evaluate Granite before Phase 3 |
| Over-engineering ingestion for "future ERP flexibility" | Simple abstract base class is sufficient; don't build an ETL framework |
| Subset-sum search hanging on large datasets | Hard cardinality limit (max 5) + time limit on the one-to-many pass |
| SQLite concurrency under simultaneous reconciliation runs | Single-run-at-a-time constraint enforced at API layer for V1 |
| Frontend over-complexity | No Redux/Zustand; TanStack Query handles all server state |
| WebSocket complexity added "for visual effect" | V1 uses HTTP POST/response with loading state; streaming deferred |
| Prompt engineering rabbit hole | Write one good prompt, version it, ship it. Iterate only if demo breaks |
| Unnecessary auth/multi-tenancy | Single-user prototype; no login screen in V1 |
| Docker required to run the demo | Local SQLite + local vite means zero infrastructure dependencies |
| AI output directly modifying financial data | Enforced structurally: `InvestigationResult` has no write path to `Transaction` or `Match` |
| Hard-coded dashboard numbers | All metrics derived from actual seed data via API; never hard-coded in UI |

**The simplicity rule:** if a component isn't directly demonstrated in the 45-second demo flow, it should not exist in V1.

---

## 13. Core Demo Journey (45 Seconds)

The frontend optimizes for this exact flow:

| Step | Action | Product moment |
|---|---|---|
| 1 | Open Spot Dashboard | Show November 2026 close — 10,000 transactions, 96.1% reconciled, 5 exceptions |
| 2 | Open Spotlight | Exceptions requiring attention, sorted by risk |
| 3 | Select high-risk exception | Enter Investigation Workspace |
| 4 | Show Spot's Finding | Root cause, confidence, risk — **"Spot it."** |
| 5 | Show Evidence Trail | Financial path across sources |
| 6 | Show math validation | "✓ Mathematical validation passed" |
| 7 | Show recommended treatment + proposed JE | **"Book it."** |
| 8 | Accountant approves | Decision written to audit trail, metrics update |
| 9 | Return to Dashboard | Exception resolved, exposure reduced — **"Close it."** |

---

## 14. Future Evaluation (Ground Truth)

The seed data generator records for each scenario:
- `expected_exception_type`
- `expected_root_cause`
- `expected_resolution`

This enables future accuracy evaluation:
- Exception/root-cause classification accuracy
- Evidence retrieval accuracy
- Resolution recommendation accuracy
- Escalation behavior
- False-confidence behavior
- Processing time

Do not implement a benchmarking framework during Phase 1. Preserve ground truth in the seed generator.
