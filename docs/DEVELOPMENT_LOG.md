# Development Log

> **Product:** Spot — The AI-powered accounting companion
> **Program:** IBM AI Builders Challenge — AI for Business
> **Architecture reference:** [docs/ARCHITECTURE.md](./ARCHITECTURE.md)

---

## How to Use This Log

Add an entry to the relevant section whenever:
- A phase or milestone is completed
- A significant technical decision is made (and why)
- A design changes from what was originally proposed in `ARCHITECTURE.md`
- A known issue or blocker is identified
- Next steps change

Entries are recorded newest-first within each section.

---

## Implementation Status

| Phase | Description | Status | Completed |
|---|---|---|---|
| Pre-Phase | AI Provider Evaluation | Not started | — |
| Phase 1 | Working Data Pipeline | ✅ Complete | 2026-11-23 |
| Phase 2 | Full Reconciliation Engine | Not started | — |
| Phase 3 | Spot AI Investigation Layer | Not started | — |
| Phase 4 | Human-in-the-Loop + Audit Trail | Not started | — |
| Phase 5 | Demo Polish | Not started | — |

---

## Milestones

### [2026-11-23] Phase 1 checkpoint — Working Data Pipeline

**What was completed:**
- `pyproject.toml` with Python 3.11+ dependencies (FastAPI, SQLModel, pandas, pydantic-settings, uvicorn)
- `backend/config.py` — Settings via pydantic-settings with `.env` override support
- `backend/db.py` — SQLite engine and `get_session` dependency factory
- `backend/models/` — Full SQLModel table definitions: `Transaction`, `ReconciliationRun`, `Match`, `ReconciliationException`, `IngestionSummary`; all enums
- `backend/core/ingestion/` — `SourceIngester` ABC with `make_id()` (sha256 hash), `parse_decimal()`, `parse_date()` helpers; adapters for GL, Bank, AP, Processor
- `backend/core/reconciliation/engine.py` — Pure `reconcile()` function with no I/O
- `backend/core/reconciliation/passes/exact.py` — Exact-match pass: GL↔Bank and GL↔AP using (reference, abs_amount, date) key; greedy one-to-one; O(1) index lookup
- `backend/core/reconciliation/materiality.py` — Materiality classifier (LOW/MEDIUM/HIGH thresholds)
- `backend/api/main.py` — FastAPI app with lifespan (table creation on startup)
- `backend/api/routes/` — `/runs`, `/exceptions`, `/data` route modules
- `backend/api/services/reconciliation_service.py` — Coordinates CSV ingestion, engine invocation, and DB persistence
- `backend/api/schemas.py` — Pydantic response schemas with `NaiveDatetime` to avoid SQLite/UTC issues
- `backend/seed/generate_seed_data.py` — Deterministic synthetic data for Meridian Hospitality Group (Nov 2026, seed=42); five planted exception scenarios with `ground_truth.json`
- `frontend/` — React 18 + Vite + TypeScript + Tailwind scaffold; Dashboard, Spotlight, ExceptionDetail, DataPage pages wired to live API via TanStack Query; Spot brand colors applied
- `README.md` — Full local setup instructions
- 50 automated tests: 7 seed, 10 ingestion, 10 materiality, 11 reconciliation, 12 integration API

**Checkpoint criteria met:**
- [x] All four CSV sources ingest without errors
- [x] Exact-match reconciliation runs deterministically
- [x] Exceptions are surfaced and queryable via REST API
- [x] Five planted scenarios survive as unresolved exceptions (verified by test)
- [x] All 50 tests pass with no failures or teardown errors
- [x] Backend starts cleanly (`uvicorn backend.api.main:app --reload`)
- [x] API returns correct data: `POST /api/v1/runs` → 201, `GET /api/v1/exceptions` → list, `GET /api/v1/data/sources` → 4 sources

**Notes:**
- Python 3.11.2 (not 3.12) confirmed in environment; `requires-python` updated to `>=3.11`
- `uv` is accessible as `py -m uv` on this machine (not on PATH directly)
- Node.js is not installed; frontend files written manually — user runs `pnpm install && pnpm dev`
- Phase 1 match rate ~45.6% (exact-match only); will improve significantly in Phase 2 with tolerance matching
- `spot.db` is the live SQLite database (created on first run; committed to repo for convenience)
- Two dev dependency sections exist in `pyproject.toml` (`[project.optional-dependencies]` and `[dependency-groups]`) — harmless artifact of `uv add --dev` during session

<!--
Template — copy and fill in when a milestone is reached:

### [YYYY-MM-DD] Phase N checkpoint — {description}

**What was completed:**
-

**Checkpoint criteria met:**
- [ ]

**Notes:**
-->

---

## Technical Decisions

### [2026-11-28] Product identity, UX, and AI strategy amendments — Spot v1

**Decision:** Significant product and architectural amendments approved. Full updated architecture written to `docs/ARCHITECTURE.md`. Key changes from the 2026-11-23 baseline are recorded below.

**Product identity:**
- Product is now officially named **Spot — The AI-powered accounting companion**
- Tagline: *Spot it. Book it. Close it.*
- Core philosophy: *Spot does the searching. You make the call.*
- Repository (`recon-ai`) retains its name; all application-facing content uses "Spot"
- Product language guidelines added to `AGENTS.md`

**Data independence:**
- Explicit data-independence clause added: no employer data, schemas, APIs, or processes may be incorporated
- All prototype data must be synthetic, generated, public, or independently created

**AI model strategy (amended):**
- IBM Granite / watsonx.ai is now the **target AI engine from development onward**, not a last-minute competition swap
- OpenAI GPT-4o-mini remains available as a fallback only if IBM Granite is inaccessible during development
- A Pre-Phase AI Provider Evaluation step is added before Phase 3 to confirm Granite API access
- LiteLLM provider abstraction preserved; model selection remains a single environment variable

**WebSocket streaming (removed from V1):**
- WebSocket/token streaming explicitly deferred from V1
- V1 uses HTTP POST to `/exceptions/{id}/investigate` with a "Spot is following the evidence..." loading state
- Streaming may be added after core product is stable if trivially implementable

**Mock AI behavior (amended):**
- `MockAIClient` retained, but `InvestigationResult.is_mock` field added
- Mock results must set `is_mock = True`; UI must display a `MockDataBanner` when mock data is active
- Mock results must never be presented as live AI output

**Frontend navigation (amended):**
- "Exception Queue" → **Spotlight** (branded product feature name)
- Pages: Dashboard | Spotlight | Resolutions | Audit Trail | Data | Settings
- New pages added: Resolutions, Data, Settings
- New components: `EvidenceTrail`, `SpotFinding`, `MathValidationStatus`, `MockDataBanner`

**Evidence Trail (new first-class feature):**
- The Evidence Trail is a named Spot product feature — an ordered visual sequence of related records across financial sources
- Reinforces brand identity, improves AI explainability, aids non-accounting judges
- Stored as `evidence_trail` JSON on `InvestigationResult` (renamed from `evidence_items`)

**ExceptionStatus enum (amended):**
- Old: `NEW | INVESTIGATING | AWAITING_REVIEW | RESOLVED`
- New: `NEW | INVESTIGATED | READY_FOR_REVIEW | REQUIRES_REVIEW | ESCALATED | RESOLVED`

**Other model additions:**
- `InvestigationResult.is_mock` — boolean, identifies mock-generated results
- `InvestigationResult.prompt_version` — records prompt version for audit traceability
- `InvestigationResult.evidence_trail` — renamed from `evidence_items`, ordered list

**Dashboard numbers:**
- All dashboard metrics must be derived from actual seed data, not hard-coded in UI

**Ground truth / future evaluation:**
- Seed data generator must record `expected_exception_type`, `expected_root_cause`, `expected_resolution` per scenario
- Enables future accuracy evaluation without a benchmarking framework in V1

**Decisions preserved unchanged:**
- Python 3.12 + FastAPI + SQLModel + SQLite backend
- React 18 + Vite + TypeScript + shadcn/ui + Tailwind CSS frontend
- TanStack Query for state management
- Reconciliation engine as a pure function with no I/O
- AI has no write path to financial data
- Post-LLM math validator required before persisting any `InvestigationResult`
- Auto-escalation for `confidence < 0.5` or `materiality = HIGH`
- Append-only audit log
- No authentication, Docker, or multi-tenancy in V1
- Five demo exception scenarios unchanged

**Rationale:** See `docs/ARCHITECTURE.md` (updated 2026-11-28) for full detail.

---

### [2026-11-23] Initial architecture approved

**Decision:** The architecture and technology stack proposed in the initial planning session were approved.

**Key decisions captured:**
- Python 3.12 + FastAPI + SQLModel + SQLite for the backend
- React 18 + Vite + TypeScript + shadcn/ui + Tailwind CSS for the frontend
- LiteLLM as the AI provider abstraction layer
- `MockAIClient` fixture fallback for offline demo reliability
- Reconciliation engine implemented as a pure function with no I/O
- AI layer is strictly a consumer of deterministic engine output; has no write path to financial data
- Post-LLM math validator required before any `InvestigationResult` is persisted
- Auto-escalation for `confidence < 0.5` or `materiality = HIGH`
- Audit log is append-only; no in-place updates to resolution records
- No authentication, Docker, or multi-tenancy in V1

**Rationale:** See `docs/ARCHITECTURE.md` section 12 (risks and complexity to avoid) for the full rationale behind scope constraints.

---

<!--
Template — copy and fill in when a technical decision is made:

### [YYYY-MM-DD] {Short decision title}

**Context:** 

**Decision:** 

**Alternatives considered:** 

**Rationale:** 

**Impact on architecture:** 
-->

---

## Known Issues

_No open issues._

### [2026-11-23] Duplicate scenario AP record caused unresolved exception to be matched  `RESOLVED`

**Description:** Seed Scenario 2 (Duplicate Transaction) included an AP record with the same reference/amount/date as the two duplicate GL entries. The exact-match engine matched GL1→Bank and GL2→AP, leaving nothing unresolved — defeating the test.

**Impact:** `test_duplicate_scenario_has_unresolved_transactions` failed.

**Resolved:** 2026-11-23 — Removed the AP record from Scenario 2. Scenario now has 2 GL entries + 1 bank; GL1 matches bank, GL2 is unresolved. AP evidence is no longer part of this scenario's story (now framed as a manual journal entry with no AP workflow).

### [2026-11-23] Ground truth used raw source IDs; tests compared hashed IDs  `RESOLVED`

**Description:** Ground truth `involved_ids` stored raw source IDs (e.g. `GL-01185`) but exception transaction IDs are 32-char sha256 hex hashes (from `make_id()`). They never matched.

**Impact:** 3 of 11 reconciliation unit tests failed.

**Resolved:** 2026-11-23 — Added `_hash_gt_ids()` helper in test module to convert raw IDs to hashed IDs before comparison.

### [2026-11-23] Windows PermissionError on test teardown  `RESOLVED`

**Description:** `TemporaryDirectory` cleanup failed with `WinError 32` because the SQLAlchemy engine held a file lock on the temp SQLite DB file.

**Impact:** 1 integration test fixture teardown error (tests all passed but teardown printed an error).

**Resolved:** 2026-11-23 — Added `test_engine.dispose()` after dependency override cleanup in the `test_client` fixture.

<!--
Template:

### [YYYY-MM-DD] {Issue title}  `OPEN` / `RESOLVED`

**Description:**

**Impact:**

**Resolution / workaround:**

**Resolved:** [YYYY-MM-DD] — {how it was resolved}
-->

---

## Next Steps

> Updated: 2026-11-23 (Phase 1 complete)

1. **Pre-Phase — Evaluate IBM Granite / watsonx.ai API access**
   Before Phase 3 begins, determine whether participant credentials exist for IBM watsonx.ai / Granite. Document the outcome in this log. This does not block Phase 2.

2. **Begin Phase 2 — Full Reconciliation Engine**
   - Add tolerance-based matching pass (amount within configurable ±% threshold)
   - Add date-tolerance matching pass (same reference/amount, date within N days)
   - Add processor fee matching (GL gross = Bank net + fee from Processor record)
   - Improve preliminary exception type classification (TIMING_DIFFERENCE, PROCESSOR_FEE, DUPLICATE candidate detection, MISSING_GL)
   - Target match rate: 70–80% (up from 45.6% at Phase 1)
   - Add `GET /api/v1/exceptions/{id}/evidence` endpoint returning related transactions across sources
   - Verify Phase 2 checkpoint: all five planted scenarios correctly classified by type

3. **After Phase 2 checkpoint passes**, complete AI Provider Evaluation (if not already done) before beginning Phase 3.

---

## Session Notes

### [2026-11-23] Phase 1 implementation complete

- Full backend implemented: config, DB, models, ingestion adapters, exact-match reconciliation engine, materiality classifier, FastAPI routes, reconciliation service, Pydantic schemas.
- Frontend scaffold implemented: React + Vite + TypeScript + Tailwind; Dashboard, Spotlight, ExceptionDetail, DataPage wired to live API.
- Seed data generated: Meridian Hospitality Group, November 2026, five planted exception scenarios.
- 50 automated tests passing: seed (7), ingestion (10), materiality (10), reconciliation (11), integration API (12).
- Three test issues resolved:
  - **Planted-scenario ID mismatch:** Ground truth stored raw source IDs (e.g. `GL-01185`) but tests compared against hashed transaction IDs (32-char sha256 hex from `make_id()`). Fixed by adding `_hash_gt_ids()` helper in the test module to convert raw IDs before comparison.
  - **Duplicate scenario design flaw:** Scenario 2 had an AP record that allowed the duplicate GL entry to be matched (GL↔AP pass), leaving nothing unresolved. Fixed by removing the AP record — scenario now has 2 GL entries and 1 bank entry, so GL1 matches bank and GL2 is unresolved.
  - **Windows teardown PermissionError:** SQLAlchemy engine held a file lock on the temp SQLite DB when `TemporaryDirectory.__exit__` attempted cleanup. Fixed by calling `test_engine.dispose()` after clearing dependency overrides.
- `asyncio_default_fixture_loop_scope = "function"` added to suppress pytest-asyncio deprecation warning.
- `README.md` written with full local setup instructions.
- `docs/DEVELOPMENT_LOG.md` updated with Phase 1 completion.
- Phase 1 match rate: ~45.6% (exact-match only, as designed). Phase 2 tolerance passes will significantly improve this.

### [2026-11-28] Product identity and architecture amendments

- Product named **Spot — The AI-powered accounting companion**.
- Tagline confirmed: *Spot it. Book it. Close it.*
- Extensive product and UX requirements reviewed.
- `AGENTS.md` rewritten with full product context.
- `docs/ARCHITECTURE.md` updated: product summary, data independence clause, Spotlight branding, Evidence Trail feature, non-streaming V1 AI interaction, IBM Granite as target AI, mock data visibility requirement, revised ExceptionStatus enum, Resolutions/Data/Settings pages, updated folder structure, demo journey, ground truth preservation.
- `docs/DEVELOPMENT_LOG.md` updated with amendments.
- No application implementation files created yet.
- One unresolved item before Phase 3: confirm IBM watsonx.ai / Granite API access.

### [2026-11-23] Project kickoff

- Requirements reviewed and architecture proposed in full.
- Architecture document saved to `docs/ARCHITECTURE.md`.
- Development log created.
- No files outside `docs/` created.
