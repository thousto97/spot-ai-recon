# Architecture & Implementation Plan

> **Project:** AI-Powered Financial Close & Reconciliation Investigation  
> **Program:** IBM AI Builders Challenge — AI for Business  
> **Status:** Approved — implementation not yet started  
> **Last updated:** 2026-11-23

---

## 1. Recommended Technical Architecture

The system is organized into four horizontal layers with strict one-directional data flow:

```
┌─────────────────────────────────────────────────────────────────┐
│  PRESENTATION LAYER  (React + Vite)                             │
│  Close Dashboard | Exception Queue | Investigation Workspace    │
│  Audit Trail / Resolution                                       │
└─────────────────────────┬───────────────────────────────────────┘
                          │  HTTP / WebSocket
┌─────────────────────────▼───────────────────────────────────────┐
│  API LAYER  (FastAPI)                                           │
│  REST Endpoints | WebSocket – Investigation Stream              │
└─────────────────────────┬───────────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────────┐
│  CORE LAYER  (Pure Python)                                      │
│  Ingestion & Normalization                                      │
│  Reconciliation Engine — deterministic, no I/O                  │
│  AI Investigation Layer                                         │
│  Audit Manager                                                  │
└─────────────────────────┬───────────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────────┐
│  STORAGE LAYER                                                  │
│  SQLite (SQLModel) | CSV Files (source data)                    │
└─────────────────────────────────────────────────────────────────┘
```

**Key architectural principle:** The Reconciliation Engine is completely independent of AI. The AI layer only receives already-computed exception records as input, and its output is advisory only — it never writes directly to financial data.

---

## 2. Recommended Technology Stack

| Concern | Choice | Rationale |
|---|---|---|
| Backend language | **Python 3.12** | Dominant data/AI ecosystem; judges expect it |
| API framework | **FastAPI** | Async, auto-docs, streaming support for AI output |
| ORM / schema | **SQLModel** | Pydantic + SQLAlchemy with minimal boilerplate |
| Database | **SQLite** | Zero-install, single-file, fully portable for demos |
| Data processing | **Pandas** | CSV ingestion, normalization, matching logic |
| AI provider | **LiteLLM** | Thin routing layer; swap OpenAI ↔ watsonx.ai with one config change |
| AI model | **GPT-4o-mini** (dev) / **watsonx Granite** (competition) | Cost-effective for prototype; IBM-aligned for judges |
| Frontend | **React 18 + Vite + TypeScript** | Fast dev server, modern component model |
| UI components | **shadcn/ui + Tailwind CSS** | Polished, accessible, copy-paste components, no license concerns |
| State management | **TanStack Query** | Server-state, caching, loading/error states out of the box |
| Charting | **Recharts** | Lightweight, React-native charts for the dashboard |
| Testing — Python | **pytest** | Simple, discoverable |
| Testing — TS | **Vitest** | Collocated with Vite, fast |
| Package management | **uv** (Python) + **pnpm** (Node) | Fast installs, reproducible lockfiles |

Everything runs locally with `uvicorn` + `vite dev`. No Docker, no cloud services, no external databases required for a demo.

---

## 3. Application Components and Responsibilities

```
┌──────────────────────────────────────────────────────────────┐
│  INGESTION MODULE                                            │
│  • Read CSVs, validate schema, reject bad rows with reason   │
│  • Normalize to canonical Transaction / JournalEntry models  │
│  • Assign stable source_id (hash of source + row key)        │
└─────────────────────┬────────────────────────────────────────┘
                      ▼
┌──────────────────────────────────────────────────────────────┐
│  RECONCILIATION ENGINE  (no AI, no I/O)                      │
│  • Exact match pass   — amount + reference + date            │
│  • Tolerance pass     — amount ± $0.01, date ± N days        │
│  • One-to-many pass   — split/combined transactions          │
│  • Duplicate pass     — flag suspected duplicate GL entries  │
│  • Missing-side pass  — bank/AP with no GL counterpart       │
│  • Classify remaining unmatched rows as exceptions           │
│  • Assign preliminary exception_type hint                    │
└─────────────────────┬────────────────────────────────────────┘
                      ▼
┌──────────────────────────────────────────────────────────────┐
│  AI INVESTIGATION LAYER                                      │
│  • Receives: Exception record + pre-fetched evidence bundle  │
│  • Sends structured prompt to LLM                            │
│  • Streams response tokens back through WebSocket            │
│  • Parses structured JSON from LLM response                  │
│  • Deterministic engine validates any math in LLM output     │
│  • Produces: InvestigationResult (root cause, confidence,    │
│    risk, evidence, recommended action, draft journal entry)  │
└─────────────────────┬────────────────────────────────────────┘
                      ▼
┌──────────────────────────────────────────────────────────────┐
│  RESOLUTION & AUDIT MODULE                                   │
│  • Accepts accountant decision (approve/modify/reject/       │
│    escalate) with optional comment                           │
│  • Immutably appends to audit log — never updates in place   │
│  • Generates export package (CSV / JSON) on approval         │
│  • Never posts entries; only exports proposals               │
└──────────────────────────────────────────────────────────────┘
```

---

## 4. Proposed Data Model

```python
# Canonical normalized transaction (all sources map to this)
class Transaction(SQLModel, table=True):
    id: str                        # sha256(source + raw_id)
    source: SourceSystem           # GL | BANK | AP | PROCESSOR
    transaction_date: date
    amount: Decimal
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
    status: ExceptionStatus          # NEW | INVESTIGATING | AWAITING_REVIEW | RESOLVED
    created_at: datetime

# AI investigation output
class InvestigationResult(SQLModel, table=True):
    id: UUID
    exception_id: UUID
    root_cause: ExceptionType
    root_cause_explanation: str
    confidence: float               # 0–1, LLM self-reported + calibrated
    risk_level: RiskLevel
    evidence_items: JSON            # list[EvidenceItem]
    recommended_action: str
    draft_journal_entry: JSON | None
    math_validated: bool            # did deterministic layer confirm LLM math?
    model_name: str                 # which LLM produced this
    prompt_tokens: int
    completion_tokens: int
    investigated_at: datetime

# Human resolution — append-only
class AuditEntry(SQLModel, table=True):
    id: UUID
    exception_id: UUID
    actor: str                      # user identifier
    action: ResolutionAction        # APPROVED | MODIFIED | REJECTED | ESCALATED
    original_recommendation: JSON
    final_resolution: JSON          # accountant's version if modified
    comment: str | None
    timestamp: datetime             # server-assigned, never client-supplied
```

**Key enum types:**

```python
ExceptionType    = PROCESSOR_FEE | DUPLICATE | MISSING_GL | TIMING_DIFFERENCE | AMBIGUOUS
SourceSystem     = GL | BANK | AP | PROCESSOR
Materiality      = LOW | MEDIUM | HIGH          # thresholds configurable in settings
RiskLevel        = LOW | MEDIUM | HIGH | CRITICAL
ResolutionAction = APPROVED | MODIFIED | REJECTED | ESCALATED
RunStatus        = RUNNING | COMPLETE | FAILED
MatchType        = EXACT | TOLERANCE | ONE_TO_MANY
ExceptionStatus  = NEW | INVESTIGATING | AWAITING_REVIEW | RESOLVED
```

---

## 5. How the Deterministic Reconciliation Engine Should Work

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

Thresholds are configurable constants in `config.py`.

The engine produces no natural-language output. All classification outputs are structured types. This is what makes it testable and auditable independently of the AI layer.

---

## 6. How the AI Investigation Layer Interacts with the Deterministic Engine

The AI layer is a consumer, not a collaborator. The contract is strict:

```
Deterministic engine  →  Exception record + evidence bundle  →  AI layer
AI layer              →  InvestigationResult (advisory)      →  Human
Human                 →  Decision                            →  Audit log
```

### Evidence Bundle Construction (deterministic, pre-AI)

Before calling the LLM, `build_evidence_bundle(exception_id)`:
1. Fetches all transactions linked to the exception.
2. Queries for other transactions within ±7 days from the same entity or reference.
3. Fetches any existing matches that share references with these transactions.
4. Computes arithmetic validation facts (sum of amounts, variance, fee percentages).
5. Assembles a compact JSON evidence bundle — typically under 2,000 tokens.

### LLM Prompt Structure

```
System:  You are a financial reconciliation analyst.
         Respond only with valid JSON matching the provided schema.
         Do not speculate. If evidence is insufficient, set confidence < 0.5
         and recommended_action to "ESCALATE".

User:    <exception_type_hint>
         <evidence_bundle JSON>
         <arithmetic_facts JSON>
         <response_schema JSON>
```

The response schema is provided inline in the prompt — the LLM returns structured JSON, not prose. This avoids fragile parsing.

### Post-LLM Validation (deterministic, post-AI)

Before persisting the `InvestigationResult`:
1. **`math_validated` flag:** re-compute any arithmetic the LLM cited (e.g. "fee = 2.9% of gross") against actual numbers. Set `math_validated = False` if the LLM's math doesn't hold.
2. **Confidence calibration:** if `math_validated = False`, cap confidence at 0.6.
3. **Auto-escalate:** if `confidence < 0.5` OR `materiality = HIGH` → set `status = AWAITING_REVIEW` and add an escalation note.

This keeps AI math from being accepted blindly while still surfacing it for human review.

---

## 7. How AI Functionality Should Be Implemented for a Prototype

### LiteLLM as Provider Abstraction

```python
# ai/client.py
import litellm

async def investigate(prompt: str, model: str) -> AsyncIterator[str]:
    response = await litellm.acompletion(
        model=model,
        messages=[...],
        stream=True,
        response_format={"type": "json_object"},
    )
    async for chunk in response:
        yield chunk.choices[0].delta.content or ""
```

### Configuration-Driven Model Selection

```python
# config.py
AI_MODEL = os.getenv("AI_MODEL", "openai/gpt-4o-mini")
# For IBM competition: "watsonx/ibm/granite-13b-instruct-v2"
```

Switching to watsonx.ai requires only an environment variable change — no code changes.

### Streaming to the Frontend

The `/investigate/{exception_id}` endpoint uses a WebSocket so the frontend can display the AI reasoning as it arrives, making the investigation feel live and transparent to judges.

### Demo Reliability Fallback

Include a `MockAIClient` that returns pre-authored investigation results from fixture JSON files. If the LLM is unavailable or over-budget, the app continues to function and can be demoed offline. The UI does not reveal whether a mock was used.

### Prompt Versioning

Store prompts as plain text templates in `ai/prompts/`. Each template has a version suffix (e.g. `investigate_v1.txt`). The version used is recorded in `InvestigationResult.model_name`. This makes prompt iteration traceable.

---

## 8. Recommended Project / Folder Structure

```
recon-ai/
│
├── backend/
│   ├── api/
│   │   ├── routes/
│   │   │   ├── reconciliation.py   # POST /runs, GET /runs/{id}
│   │   │   ├── exceptions.py       # GET /exceptions, GET /exceptions/{id}
│   │   │   ├── investigation.py    # WS /investigate/{id}
│   │   │   └── resolution.py       # POST /exceptions/{id}/resolve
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
│   │   │   ├── engine.py           # main reconcile() function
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
│   │   │   ├── client.py           # LiteLLM wrapper
│   │   │   ├── mock_client.py      # offline fallback
│   │   │   ├── evidence_builder.py
│   │   │   ├── investigator.py     # orchestrates evidence→prompt→validate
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
│       └── generate_seed_data.py   # generates all five demo scenarios
│
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx
│   │   │   ├── ExceptionQueue.tsx
│   │   │   ├── InvestigationWorkspace.tsx
│   │   │   └── AuditTrail.tsx
│   │   │
│   │   ├── components/
│   │   │   ├── ExceptionCard.tsx
│   │   │   ├── EvidencePanel.tsx
│   │   │   ├── ConfidenceBadge.tsx
│   │   │   ├── RiskBadge.tsx
│   │   │   ├── JournalEntryPreview.tsx
│   │   │   ├── ResolutionActions.tsx
│   │   │   └── AuditTimeline.tsx
│   │   │
│   │   ├── api/                    # TanStack Query hooks
│   │   │   ├── useExceptions.ts
│   │   │   ├── useInvestigation.ts
│   │   │   └── useResolution.ts
│   │   │
│   │   ├── types/                  # mirrors backend models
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
│   └── demo/                       # generated seed CSVs for the demo
│
├── docs/
│   ├── ARCHITECTURE.md             # this file
│   └── DEVELOPMENT_LOG.md
│
├── AGENTS.md
├── pyproject.toml                  # uv-managed, dev + test deps
├── .env.example
└── README.md
```

---

## 9. Testing Strategy

**Principle:** test the deterministic layer exhaustively; test the AI layer by contract, not by LLM output.

| Layer | Approach | Coverage target |
|---|---|---|
| Each reconciliation pass | Unit test with minimal in-memory fixtures. Each of the five demo scenarios has a corresponding passing test. | 100% of pass logic |
| Materiality thresholds | Parameterized boundary tests at LOW/MEDIUM/HIGH edges | 100% |
| Evidence builder | Unit test: given known transactions, assert correct bundle shape and arithmetic facts | 90% |
| Math validator | Unit test with known-good and known-bad LLM responses | 100% |
| AI investigator | Integration test against `MockAIClient` only — never calls real LLM in CI | Contract only |
| API routes | FastAPI `TestClient` for each endpoint: status codes, response schema, audit entry creation | Happy path + key error paths |
| Frontend | Vitest component tests for `ConfidenceBadge`, `RiskBadge`, `ResolutionActions` state transitions | Key UI logic |

**Golden-path integration test:**  
A single test loads the demo CSV fixtures, runs the full reconciliation engine, asserts each of the five demo exceptions was classified correctly, calls the mock AI investigator on each, and asserts each investigation result passes math validation. This becomes the demo reliability check before every competition run.

---

## 10. Phased Implementation Roadmap

### Phase 1 — Working Data Pipeline (Days 1–3)
- Scaffold backend: FastAPI + SQLModel + SQLite + uv project
- Scaffold frontend: Vite + React + Tailwind + shadcn/ui
- Implement ingestion for all four CSV sources
- Implement exact-match reconciliation pass only
- Seed data generator for the five demo scenarios (deterministic, reproducible)
- GET `/runs/{id}` and GET `/exceptions` returning real data
- Basic Exception Queue UI (read-only)

**Checkpoint:** All five seed scenarios ingest cleanly; exact matches fire correctly; exceptions visible in UI.

### Phase 2 — Full Reconciliation Engine (Days 4–6)
- Implement remaining reconciliation passes (tolerance, one-to-many, duplicate, missing-side, timing, residual)
- Implement materiality classification
- Close Dashboard UI with live stats (Recharts)
- Exception Queue filtering by type, risk, status

**Checkpoint:** All five demo exceptions correctly classified by the deterministic engine with no AI involvement.

### Phase 3 — AI Investigation Layer (Days 7–10)
- LiteLLM client + mock fallback
- Evidence builder
- Investigation prompt v1
- Post-LLM math validator
- WebSocket streaming endpoint
- Investigation Workspace UI with streaming AI output
- Confidence badge and risk badge components

**Checkpoint:** All five exceptions can be investigated (via mock AI offline; via real LLM with API key). Math validation works. Auto-escalation fires for HIGH materiality.

### Phase 4 — Human-in-the-Loop + Audit Trail (Days 11–13)
- Resolution actions (approve / modify / reject / escalate)
- Audit log persistence and display
- Journal entry preview component
- Export to CSV/JSON on approval

**Checkpoint:** Complete workflow from exception → AI investigation → accountant decision → audit log entry.

### Phase 5 — Demo Polish (Days 14–16)
- End-to-end demo script: seed → reconcile → investigate → resolve in < 45 seconds
- Dashboard numbers that tell a story (e.g. "847 transactions reconciled automatically, 5 exceptions require review, $24,350 financial exposure")
- One-click demo reset (re-seeds database, clears audit log)
- UI refinements: loading states, streaming animation, mobile-responsive layout
- README with one-command setup instructions

**Checkpoint:** Any judge can run `make demo` and see the full workflow within two minutes of cloning the repo.

---

## 11. Major Technical Risks and Complexity to Avoid

| Risk | Avoidance Strategy |
|---|---|
| LLM hallucinated math presented as fact | Post-LLM math validator; `math_validated` flag visible in UI |
| LLM unavailability crashing a live demo | `MockAIClient` fixture fallback; graceful degradation in UI |
| Over-engineering ingestion for "future ERP flexibility" | Simple abstract base class is enough; don't build an ETL framework |
| Subset-sum search hanging on large datasets | Hard cardinality limit (max 5) + time limit on the one-to-many pass |
| SQLite concurrency under simultaneous reconciliation runs | Single-run-at-a-time constraint enforced at API layer for V1 |
| Frontend over-complexity | No Redux/Zustand; TanStack Query handles all server state |
| Prompt engineering rabbit hole | Write one good prompt, version it, ship it. Iterate only if demo breaks |
| Unnecessary auth/multi-tenancy | Single-user prototype; no login screen unless a judge specifically asks |
| Docker required to run the demo | Local SQLite + local vite means zero infrastructure dependencies |
| AI output directly modifying financial data | Enforced structurally: `InvestigationResult` has no write path to `Transaction` or `Match` |

**The simplicity rule:** if a component isn't directly demonstrated in the 45-second demo flow, it should not exist in V1.
