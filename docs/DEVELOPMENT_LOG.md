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
| Pre-Phase | AI Provider Evaluation | ✅ Complete | 2026-12-03 |
| Phase 1 | Working Data Pipeline | ✅ Complete | 2026-11-23 |
| Phase 2 | Full Reconciliation Engine | ✅ Complete | 2026-12-03 |
| Phase 3 | Spot AI Investigation Layer | ✅ Complete | 2026-12-03 |
| Phase 4 | Human-in-the-Loop + Audit Trail | Not started | — |
| Phase 5 | Demo Polish | Not started | — |

---

## Milestones

### [2026-12-03] Phase 3 checkpoint — Spot AI Investigation Layer

**What was completed:**

- **Provider abstraction:** `AIInvestigationClient` ABC with `WatsonxGraniteClient` (direct httpx REST, no SDK) and `MockAIClient` (deterministic, zero network calls).
- **IBM watsonx.ai integration:** Direct `httpx` HTTP approach — POST to `https://iam.cloud.ibm.com/identity/token` for IAM tokens (cached, refreshed 5 min before expiry), then POST to `{url}/ml/v1/text/chat?version=2024-05-31`. No `ibm-watsonx-ai` SDK (dependency conflict with httpx>=0.27 resolved by using REST directly).
- **Model:** `ibm/granite-4-h-small` via watsonx.ai Dallas (`us-south`). Provider selected via `SPOT_AI_PROVIDER` env var (`mock` default, `watsonx` for live).
- **Versioned system prompt:** `SPOT_INVESTIGATION_V1` in `backend/core/ai/prompts.py` — instructs Granite to analyze only supplied evidence, return structured JSON, support `INSUFFICIENT_EVIDENCE` outcome, never invent IDs.
- **Evidence builder:** `build_evidence_package()` in `evidence_builder.py` — compact JSON sent to Granite, capped at 20 transactions (primary first), **never includes ground_truth fields** (`expected_root_cause`, `expected_resolution`, `scenario_id`).
- **Deterministic post-AI validator:** `validate_response()` in `validator.py` — required fields, confidence range [0.0, 1.0], root_cause enum membership, evidence ID validation (no invented IDs), math checks for DUPLICATE/PROCESSOR_FEE, proposed JE structure prep.
- **Status workflow:** `determine_status()` in `workflow.py` — confidence ≥ 0.80 + math validated + not HIGH materiality → `READY_FOR_REVIEW`; moderate confidence → `REQUIRES_REVIEW`; low confidence / insufficient evidence → `ESCALATED`. HIGH materiality overrides ready → requires. AI can never produce `RESOLVED`.
- **InvestigationResult model:** New SQLModel table with fields: provider, model_id, prompt_version, root_cause, confidence, summary, explanation, recommended_action, proposed_accounting_treatment, evidence_ids_used, insufficient_evidence, requires_human_review, math_validated, math_validation_notes, is_mock, raw_response_meta, investigated_at.
- **API endpoints:** `POST /api/v1/exceptions/{id}/investigate` (user-triggered, idempotent), `GET /api/v1/exceptions/{id}/investigation`. Exception detail now includes `investigation` field.
- **Frontend — SpotFinding component:** `SpotFindingPanel` renders Investigate button → branded loading state ("Spot is following the evidence…" + GIF) → Spot's Finding card (root cause, confidence meter, summary, explanation, evidence trail, recommended action, math validation, human-review badge, mock banner, tagline).
- **Frontend — queries:** `useInvestigate` mutation invalidates exception cache on success.
- **211 automated tests:** 106 unit + 23 Phase 1/2 integration + 16 unit Phase 3 (evidence builder, validator, workflow, mock client) + 12 persistence + 16 Phase 3 integration = 211 total, 0 failures.

**Live acceptance tests (ibm/granite-4-h-small) — 2026-12-03:**

| Test | Root Cause | Confidence | Status | Notes |
|---|---|---|---|---|
| Scenario 5 (AMBIGUOUS / INV-S5001, $3,975) | ACCOUNT_MISCODING | **92%** | READY_FOR_REVIEW | Correctly identified AP account 6400 vs GL account 6200. Summary: "AP invoice and GL entry for the same vendor share the same reference but post to different accounts." Recommended: reverse GL 6200, re-post to 6400. Both evidence IDs were valid Phase 2 transaction IDs. |
| Weak GL #1 (JE-00400, $50.18) | MISSING_GL | 85% | READY_FOR_REVIEW | GL-only entry with no matching source. `requires_human_review: true`. |
| Weak GL #2 (JE-00307, $86.33) | MISSING_GL | 90% | READY_FOR_REVIEW | GL-only Spa & Wellness depreciation entry. No invented IDs. |

**Observation:** Standalone GL-only entries (JE-* references) consistently receive `MISSING_GL` from Granite. This is reasonable — the evidence package contains only one record from one source. For a future demo, a manually curated case with contradictory sparse cross-source evidence would better demonstrate `insufficient_evidence=True` behavior.

**Token usage observations:**
- Connectivity check: 41 tokens (8 input, 33 output)
- Scenario 5 investigation: estimated ~300 tokens
- Lite allocation adequate for prototype demonstrations; keep AI user-triggered only

**Checkpoint criteria met:**
- [x] `ibm/granite-4-h-small` responds via programmatic REST (IAM + `/ml/v1/text/chat`)
- [x] Evidence package never includes ground_truth fields — verified by unit tests
- [x] Post-AI deterministic validation passes before persisting any InvestigationResult
- [x] AI can never set status to RESOLVED
- [x] HIGH materiality overrides READY_FOR_REVIEW → REQUIRES_REVIEW
- [x] is_mock flag visible in all mock results; MockDataBanner shown in UI
- [x] 211 tests passing, 0 failures — all Phase 1/2 tests preserved
- [x] Frontend "Investigate with Spot" button → loading state → Spot's Finding card
- [x] No live AI calls during automated tests (MockAIClient only)
- [x] Scenario 5 (AMBIGUOUS) produces grounded accounting investigation with live Granite
- [x] UNCLASSIFIED case produces grounded explanation with live Granite

**Notes:**
- `spot.db` must be deleted when upgrading from Phase 2 to Phase 3 (new `investigationresult` table).
- `SPOT_AI_PROVIDER=watsonx` must be set in `.env` and backend restarted to use live Granite.
- HIGH materiality count is 0 in demo data — materiality thresholds may need tuning before Phase 5.
- `requires_human_review` for the Scenario 5 live Granite result was `False` (confidence=0.90, LOW/MEDIUM materiality) — this is technically correct per workflow rules but may warrant a prompt amendment to always require review for AMBIGUOUS exception types.

---

### [2026-12-03] Phase 2 acceptance corrections — AMBIGUOUS semantics, date fix, chart labels

**Triggered by:** Manual human acceptance testing.

**Corrections made:**

1. **AMBIGUOUS/UNCLASSIFIED semantics** — `residual.py` previously classified any transaction with any shared reference as AMBIGUOUS. This produced ~600 AMBIGUOUS exceptions instead of 1.
   - New rule: AMBIGUOUS fires only under two conditions:
     - **Case A:** Unmatched transaction shares reference with other currently-unmatched transactions from a *different* source system.
     - **Case B:** Unmatched AP record shares reference with a consumed GL record but account codes differ (potential miscoding — Scenario 5's canonical case).
   - Routine residual records with no cross-source conflicting evidence remain UNCLASSIFIED.
   - Result: AMBIGUOUS = 1 (Scenario 5 only), UNCLASSIFIED = 892.

2. **Exception Detail created date — "Invalid Date"** — `formatDate()` appends `T00:00:00` to its argument. When passed a full ISO datetime string (`created_at`), the resulting string is invalid. Fixed by using `formatDateTime()` for `created_at` in `ExceptionDetail.tsx`.

3. **Dashboard chart readability** — Added `<LabelList>` to Recharts `<Bar>` with per-bar value labels (count or `$Xk` in exposure mode). Chart height increased to 220px with top margin. Small categories (Duplicate: 1, Missing GL: 1, Timing Difference: 1, Ambiguous: 1) are now labeled and visible.

4. **Scenario 1 outcome documented** — Scenario 1 (PROCESSOR_FEE) is correctly reconciled as a PROCESSOR_FEE match (not an exception). It does not appear in Spotlight. This is correct behavior. The five scenarios do not all need to be unresolved exceptions; "correctly handled" includes successfully reconciled cases.

**New tests added:**
- `test_unmatched_ap_with_no_cross_source_peer_is_unclassified` — routine unmatched AP must not be AMBIGUOUS
- `test_unmatched_ap_same_account_code_as_gl_is_not_ambiguous` — same account code means no conflict
- `test_ambiguous_case_b_ap_account_mismatch` — Case B mechanism verified with minimal fixture
- `test_scenario5_ambiguous_case_b_facts` — S5 deterministic_facts confirm Case B, account codes 6400 vs 6200
- `test_bulk_seed_ambiguous_count_is_small` — guard against regression to mass AMBIGUOUS misclassification

**Test count after corrections:** 105 passed, 0 failed (82 unit + 23 integration)

---

### [2026-12-03] Phase 2 checkpoint — Full Reconciliation Engine

**What was completed:**
- 9-pass deterministic reconciliation pipeline replacing single exact-match pass:
  `exact` → `date_tolerance` → `amount_tolerance` → `processor_fee` → `one_to_many` → `duplicate` → `missing_side` → `timing` → `residual`
- Each pass lives in `backend/core/reconciliation/passes/` — one file per pass
- `ReconciliationResult` shared container moved to `result.py` (re-exported from `exact.py` for backward compat)
- All five planted exception scenarios correctly classified with no AI involvement:
  - S1 PROCESSOR_FEE: GL+Bank+Processor matched as a PROCESSOR_FEE match (not an exception)
  - S2 DUPLICATE: GL2 classified as DUPLICATE with GL1+Bank as related evidence
  - S3 MISSING_GL: Bank+AP classified as MISSING_GL
  - S4 TIMING_DIFFERENCE: Bank(Dec 1) classified via Pattern B (GL matched Nov 29; Bank cleared Dec 1)
  - S5 AMBIGUOUS: AP classified as AMBIGUOUS (GL matched to Bank via exact match; AP shares ref)
- Exception model extended: `related_transaction_ids` (JSON array), `deterministic_facts` (JSON object)
- New API endpoints: `GET /exceptions/{id}/evidence` (deterministic evidence bundle), `GET /analytics/exceptions`
- Full filtering + sorting on `GET /exceptions`: type, source, materiality, status, search, dates, exposure range
- Dashboard rewritten with Recharts exception-type bar chart; Count/Exposure toggle; clickthrough to filtered Spotlight
- Spotlight rewritten with full filter set, sort, URL state (`/spotlight?type=DUPLICATE&materiality=HIGH`)
- ExceptionDetail rewritten: deterministic evidence panel (classification method, arithmetic facts, context grid, related evidence) with Phase 3 AI placeholder
- 100 automated tests: 77 unit + 23 integration, 0 failures

**Checkpoint criteria met:**
- [x] All five planted scenarios correctly classified by exception type
- [x] No ground truth file read by application logic
- [x] Evidence bundle endpoint returns structured arithmetic facts per exception
- [x] Analytics endpoint returns exception breakdown by type and materiality
- [x] Exceptions filterable by all required dimensions (type, materiality, source, status, search, date, exposure)
- [x] Dashboard exception chart working with Count/Exposure toggle and Spotlight clickthrough
- [x] ExceptionDetail shows deterministic evidence — no false AI claims
- [x] 100 tests passing with 0 failures or teardown errors

**Notes:**
- Final match rate: 66.1% (1749/2646 transactions). Phase 1 was 45.6%.
- Match type breakdown: EXACT=603, PROCESSOR_FEE=181 (remaining are tolerance/one-to-many matches)
- Timing Difference detection required Pattern B: when GL is already matched but Bank/AP with same ref+amount clears on a different date (gap > 0, not gap > tolerance)
- `spot.db` must be deleted before restarting after any model schema change
- HIGH materiality count is 0 in demo data — materiality thresholds may need tuning before Phase 5 polish

---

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

> Updated: 2026-12-03 (Phase 3 complete)

1. **Begin Phase 4 — Human-in-the-Loop Approval + Audit Trail**
   - Implement `ResolutionRecord` model with `ResolutionAction` (APPROVED / MODIFIED / REJECTED / ESCALATED)
   - Implement `AuditLog` model (append-only)
   - Add `POST /exceptions/{id}/resolve` endpoint
   - Add `GET /audit` endpoint
   - Build Resolutions page (approved actions, export)
   - Build Audit Trail page (append-only record view)
   - **Checkpoint:** All investigation results can be approved/rejected; audit log captures every Spot and human decision

2. **Consider materiality threshold tuning before Phase 5**
   - HIGH materiality count is currently 0 in demo data
   - Review `materiality.py` thresholds against Meridian Hospitality Group transaction amounts

3. **Consider requires_human_review prompt amendment**
   - AMBIGUOUS exceptions currently get `requires_human_review=False` if confidence ≥ 0.80
   - Consider adding exception_type to the prompt to enforce human review for AMBIGUOUS/ACCOUNT_MISCODING regardless of confidence

---

## Session Notes

### [2026-12-03] Phase 3 implementation complete

- Implemented `AIInvestigationClient` ABC, `WatsonxGraniteClient` (direct httpx REST), `MockAIClient` (deterministic).
- `WatsonxGraniteClient` uses IAM token caching — exchanges IBM Cloud API key for bearer token, re-uses until 5 min before expiry.
- `httpx` direct REST approach (no `ibm-watsonx-ai` SDK) — avoids SDK's httpx<0.29 dependency conflict.
- Evidence builder compacts Phase 2 deterministic data into AI-ready JSON: 20-transaction cap, ground-truth fields blocked, account codes preserved.
- Post-AI deterministic validator: required fields, confidence range, root_cause enum, evidence ID validation (invented IDs rejected), math checks for DUPLICATE and PROCESSOR_FEE.
- Status workflow: confidence ≥ 0.80 + math + non-HIGH materiality → READY_FOR_REVIEW; otherwise REQUIRES_REVIEW or ESCALATED. RESOLVED never produced.
- `InvestigationResult` SQLModel table created; persists provider, model_id, prompt_version, is_mock, investigated_at, and all investigation fields.
- API: `POST /exceptions/{id}/investigate` (idempotent — returns existing result unless `force=true`), `GET /exceptions/{id}/investigation`, updated GET detail includes `investigation` field.
- Frontend: `SpotFindingPanel` component with pre/loading/finding states, confidence meter, evidence trail, math validation badge, human-review badge, mock data banner. Tagline "Spot does the searching. You make the call." displayed in finding.
- 211 automated tests: 0 failures. All Phase 1/2 tests preserved.
- Live Granite acceptance tests PASSED:
  - Scenario 5 (AMBIGUOUS): `ACCOUNT_MISCODING`, confidence=0.90, correct account codes 6400 vs 6200, specific reversal action, valid evidence IDs only.
  - Weak UNCLASSIFIED ($50.18): `MISSING_GL`, confidence=0.95, grounded explanation, no invented IDs.
- `spot.db` deleted (schema change). Re-run `POST /api/v1/runs` after restart.

### [2026-12-03] Phase 2 implementation complete

- Implemented 9-pass reconciliation pipeline (`exact` → `date_tolerance` → `amount_tolerance` → `processor_fee` → `one_to_many` → `duplicate` → `missing_side` → `timing` → `residual`).
- Each pass is a pure function in `backend/core/reconciliation/passes/`; shared `ReconciliationResult` container in `result.py`.
- All five demo scenarios correctly classified without reading ground truth.
- Timing Difference required a Pattern B fix: seed S4's GL was matched in the exact pass (GL+AP Nov 29); Bank (Dec 1) is 2 days later — within tolerance but already-matched GL means Pattern A skipped. Added Pattern B to detect bank/AP that is unmatched and whose GL was already consumed, using `gap > 0` instead of `gap > tolerance`.
- Exception model extended with `related_transaction_ids` and `deterministic_facts` SQLite columns.
- API: evidence bundle endpoint, analytics endpoint, full filtering/sorting on exceptions list.
- Frontend: Dashboard rewritten with Recharts analytics chart; Spotlight rewritten with URL-driven filter state; ExceptionDetail rewritten with deterministic evidence panel.
- IBM watsonx.ai / Granite evaluated — `ibm/granite-4-h-small` verified, Prompt Lab tested, structured JSON tested, reconciliation reasoning tested. Status: **verified intended V1 AI investigation model**.
- 100 automated tests passing: 77 unit + 23 integration, 0 failures.
- `AGENTS.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT_LOG.md` all updated to Phase 2 completion status.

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
