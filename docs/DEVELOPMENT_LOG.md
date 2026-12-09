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
| Phase 4 | Human-in-the-Loop + Audit Trail | ✅ Complete | 2026-11-23 |
| Phase 5 | Demo Polish | Not started | — |

---

## Milestones

### [2026-12-09] Acceptance Cleanup & Structured Accounting Treatment

**What was completed:**

This pass closed all acceptance testing findings and added a structured accounting treatment capability to human resolution. No new phases or features added.

**Bug fixes / UI corrections:**

1. **Dashboard 896 vs 897 terminology** — `CloseProgress` now labels `(total - matched)` as "Unreconciled Transactions"; `ReconciliationCompleteCard` now shows `analytics.total_exceptions` (exception records) labeled "exception records to review". The user no longer sees two differently-sized "Exceptions" values.

2. **Duplicate AI CTA removed** — `SpotFindingPanel` now accepts a `showPlaceholder` prop (default `false`). When no investigation exists, the standalone "Investigate with Spot" placeholder button is suppressed. The Next Step panel in `ExceptionDetail` is the sole pre-investigation CTA. After investigation, the Next Step panel hides and the existing Spot's Finding / Human Review flow renders.

3. **Spot GIF for reconciliation running state** — Dashboard running state now shows `spot_loading_chase_second.gif` (with graceful `onError` fallback) and explicitly deterministic copy: "Spot is reconciling November 2026… Applying deterministic matching and accounting rules · No AI involved — deterministic reconciliation only". Zero Granite calls.

4. **Audit Trail card-per-event layout** — Each audit event now renders as a distinct `rounded-md border` card. Actor-based card shading: Spot AI = light blue tint, System = light gray, Accountant = white. Status transitions use `STATUS_LABELS` (human-readable) rather than raw enum values. Event type filter includes `MANUAL_RESOLUTION`.

5. **STATUS_LABELS: NEW → "Unreviewed"** — Display label only. Backend enum unchanged.

6. **EXCEPTION_RESOLVED audit summary** — Backend now generates human-readable summary: "Exception closed — Demo Accountant approved Spot's recommendation." (etc.) rather than raw enum wording.

**Structured Accounting Treatment:**

7. **`ResolutionType` enum** — Added to `backend/models/enums.py`: `NO_ADJUSTMENT_REQUIRED`, `RECLASSIFICATION`, `TIMING_ITEM`, `DUPLICATE_CORRECTION`, `MISSING_ENTRY`, `OTHER`.

8. **`HumanResolution` model** — Added `resolution_type`, `from_account_code`, `to_account_code`, `treatment_amount`, `treatment_memo`. All optional. Source transactions are never modified.

9. **`GET /api/v1/data/accounts`** — Returns distinct account codes + descriptions from loaded `Transaction` records. Sorted GL-first. No invented accounts. Read-only. Used by reclassification selectors.

10. **`ResolutionForm` rewrite** — Adds Resolution Type dropdown. For `RECLASSIFICATION`: exposes From Account / To Account selectors (populated from `useAccounts` hook), Amount, and Memo. Derives a balanced proposed JE `Dr [toAccount] $X / Cr [fromAccount] $X` automatically. `canSubmit` requires all reclassification fields when that type is selected. Same-account selection is blocked in-form before submit.

11. **Reclassification validation (backend)** — `resolve_exception()` rejects same `from_account_code == to_account_code`. Derived JE goes through existing deterministic JE validator. If unbalanced → HTTP 422.

12. **Post-resolution display** — `ExceptionDetail` now shows Resolution Type and a teal "Reclassification Treatment" card with From/To Account, Amount, Memo when applicable. Text: "Approved for downstream posting. Source transactions are unchanged — this treatment is for export only."

13. **Resolutions page** — Resolution type shown as secondary line under resolution summary in `ResolutionRow`.

14. **8 new tests** (`TestResolutionType`) — All passing.

**DB migration note:**
`HumanResolution` table gained new columns. Delete `spot.db` before running the app after this update (or run a migration). Tests use in-memory SQLite and are unaffected.

**Test baseline after Acceptance Cleanup: 306 passed, 0 failed**

---

### [2026-12-09] Final Workflow Completion — Run Reconciliation + Manual Resolution

**What was completed:**

This work closes the last two product workflow gaps without adding new features. No backend functionality was rebuilt.

**Backend (pre-existing — 298 tests passing):**
- `RESOLVED_MANUALLY` added to `ResolutionAction` enum
- `MANUAL_RESOLUTION` added to `AuditEventType` enum
- `resolution_service.py`: `RESOLVED_MANUALLY` allowed without `InvestigationResult`; `_JE_BLOCKING_ACTIONS` includes `RESOLVED_MANUALLY`; `action_label` mapping updated
- `reconciliation_service.py`: `RUN_COMPLETED` SYSTEM audit event appended at end of `run_full_pipeline` with match/exception/exposure summary
- `GET /api/v1/data/status` endpoint returns `DataReadinessSchema` — per-source file availability and row counts (no run required)
- `run_full_pipeline` made idempotent — returns existing COMPLETE run without re-processing
- 14 new backend tests (10 `TestManualResolution`, 4 `TestRunCompletedAuditEvent`) — all passing

**Frontend:**
- `api.ts`: `RESOLVED_MANUALLY` and `MANUAL_RESOLUTION` added to union types; `DataSourceStatus` and `DataReadiness` interfaces added
- `queries.ts`: `useDataStatus` hook added; `useTriggerRun` now invalidates `audit` and `data-status` caches on success
- `Dashboard.tsx`: Full pre-run / running / complete flow — pre-reconciliation state shows source file availability from `/data/status`; "Run Reconciliation" CTA; running spinner; `ReconciliationCompleteCard` banner after trigger success; "Re-run Reconciliation" secondary button
- `ExceptionDetail.tsx`: **Next Step panel** — shown when no investigation exists and exception is unresolved; two-path card layout: "Already know how to resolve this?" → Resolve Manually button (`RESOLVED_MANUALLY` action); "Need help investigating?" → Investigate with Spot button; Human Review panel now filters to AI-review actions only (`AI_REVIEW_ACTIONS`) when investigation exists
- `AuditTrail.tsx`: `MANUAL_RESOLUTION` added to `EVENT_LABELS` and `EVENT_COLOR` maps (teal dot)
- `Resolutions.tsx`: `RESOLVED_MANUALLY` added to `ACTION_DISPLAY` map (teal badge); "Not investigated" label shown for items with no `investigation_id`; page description updated

**Final product workflow:**

```
Load CSV data
  → Run Reconciliation (POST /api/v1/runs)
    → Auto-reconciled transactions (deterministic matching)
    → Spotlight exceptions (deterministic classification)
      → Path A: Resolve Manually (accountant knows the answer)
          → ResolutionForm (rationale + summary required, JE optional)
          → RESOLVED_MANUALLY action → MANUAL_RESOLUTION audit event → RESOLVED status
      → Path B: Investigate with Spot (accountant wants AI assistance)
          → IBM Granite investigation (user-triggered only)
          → Spot's Finding (root cause, confidence, evidence, recommendation)
          → Human Review (Approve / Modify / Reject / Escalate)
          → Resolution record → audit event → RESOLVED / ESCALATED status
  → Resolutions page (all human decisions)
  → Audit Trail (append-only event log)
```

**Responsibilities by component:**

| Responsibility | Owner |
|---|---|
| Arithmetic matching, duplicate detection, date/amount tolerances | Deterministic engine |
| Exception classification (PROCESSOR_FEE, DUPLICATE, MISSING_GL, TIMING_DIFFERENCE, AMBIGUOUS) | Deterministic engine |
| Materiality thresholds | Deterministic engine |
| JE balance validation | Deterministic engine (`je_validator.py`) |
| Root cause interpretation, evidence synthesis, recommendation | IBM Granite (optional) |
| Manual resolution without AI | Accountant (no Granite call) |
| Final approval/rejection/escalation | Accountant (always required) |
| Automatic ERP posting | ❌ Never |

**Checkpoint criteria met:**
- [x] Run Reconciliation exposed through Dashboard UI — not just backend API
- [x] Pre-run state shows data source availability before triggering run
- [x] Post-run state shows reconciliation summary and links to Spotlight
- [x] Accountant can resolve an exception without AI investigation
- [x] RESOLVED_MANUALLY action requires rationale + summary; JE optional
- [x] If JE supplied for RESOLVED_MANUALLY, deterministic balance check applies
- [x] RESOLVED_MANUALLY creates HumanResolution record + MANUAL_RESOLUTION audit event
- [x] RESOLVED_MANUALLY requires zero Granite calls
- [x] APPROVED/MODIFIED/REJECTED still require InvestigationResult
- [x] ESCALATED_BY_HUMAN still available without investigation
- [x] Resolutions page shows "Resolved Manually" badge and "Not investigated" label
- [x] AuditTrail renders MANUAL_RESOLUTION events with teal dot
- [x] TypeScript: 0 errors
- [x] 298 backend tests, 0 failures — all existing tests preserved

**Notes:**
- No new features added beyond the two workflow gaps. No existing pages redesigned.
- `SPOT_AI_PROVIDER=mock` (default) — no live Granite calls during development or testing.
- `spot.db` does not need to be deleted for this update (no new tables; only enum values added).

---

### [2026-11-23] Phase 4 checkpoint — Human-in-the-Loop + Audit Trail

**What was completed:**

- **Backend models:** `HumanResolution` SQLModel table (resolution record per exception), `AuditLog` SQLModel table (append-only event log).
- **Enums:** `ResolutionAction` (`APPROVED | MODIFIED | REJECTED | ESCALATED_BY_HUMAN`), `AuditEventType` (10 event types covering run, exception, investigation, and resolution lifecycle).
- **JE validator:** `backend/core/je_validator.py` — deterministic journal entry balance check; requires `$` prefix in amount strings to avoid matching account code numbers; validates that sum(debits) = sum(credits) using `Decimal`.
- **Audit helper:** `backend/core/audit.py` — `append_event()` helper; named constants `ACTOR_SYSTEM`, `ACTOR_SPOT_AI`, `DEFAULT_HUMAN_ACTOR` = "Demo Accountant".
- **Resolution service:** `backend/api/services/resolution_service.py` — creates `HumanResolution`, updates exception status, appends `AuditLog` event in one transaction; only `APPROVED` / `MODIFIED` produce `RESOLVED` status; `SPOT_AI` actor is blocked from resolving at service level.
- **Investigation service amended:** now appends `INVESTIGATION_COMPLETED` / `INVESTIGATION_REFRESHED` audit events on completion.
- **New routes:** `POST /exceptions/{id}/resolve`, `GET /resolutions`, `GET /resolutions/{id}`, `GET /audit`, `GET /audit/exception/{id}` — all registered in `main.py`.
- **Schemas:** `ResolveRequestSchema`, `HumanResolutionSchema`, `AuditLogEntrySchema`; `ExceptionDetailSchema.resolution` field; `ExceptionAnalyticsSchema.resolved_count`.
- **Frontend — ExceptionDetail:** Human Review panel (Approve / Modify & Approve / Reject / Escalate buttons); `ResolutionForm` modal pre-filled with Spot's recommendation; post-resolution summary with JE balance badge; per-exception `AuditLog` activity timeline.
- **Frontend — Resolutions:** Summary bar (total resolved, total exposure, action breakdown chips); resolution table with exception type, action badge, resolution text, exposure, outcome, reviewer — all rows click through to Exception Detail.
- **Frontend — AuditTrail:** Timeline view with color-coded event dots; actor icons (Spot AI 🤖 / System 🖥 / Accountant 👤); filterable by actor and event type; exception deep-links.
- **Frontend — Dashboard:** Metric cards row 2 expanded from 3 → 4 cards (Investigated by Spot, Ready for Review, Requires Review, Escalated); new row 3 (Escalated, Resolved); all deep-link correctly to Spotlight with matching status filter or Resolutions page.
- **Frontend — Spotlight:** Status filter added (All Statuses / New / Investigated / Ready for Review / Requires Review / Escalated / Resolved); URL param `?status=READY_FOR_REVIEW` now works (used by Dashboard deep-links).
- **Frontend — DataPage:** Demo Environment disclosure box with synthetic data notice, scenario coverage, amounts, AI provider info, production use warning.
- **Frontend — Settings:** Removed unused icon import; corrected HIGH materiality display from $10,000 → $5,000.
- **Materiality HIGH threshold:** Changed from $10,000 → $5,000. Seed AP payments range $150–$8,500; $10,000 threshold produced zero HIGH exceptions. $5,000 creates meaningful exception stratification across demo data.
- **Prompt version:** Upgraded to `spot-investigation-v2` — tighter recommendation language, clearer JE format, reinforced human control language.
- **248 automated tests:** All 248 pass, 0 failures. 37 new Phase 4 unit tests: JE validation (balanced, unbalanced, insufficient lines, missing `$`, single-entry), resolution service (each action, immutability of InvestigationResult, AI-cannot-resolve guard), audit log (append-only, multi-event sequence).

**Checkpoint criteria met:**
- [x] Human Review panel visible on investigated exceptions — Approve / Modify & Approve / Reject / Escalate
- [x] Resolution form pre-fills from Spot's recommendation; accountant can override
- [x] Only `APPROVED` and `MODIFIED` produce `RESOLVED` status — all other actions stop short
- [x] `SPOT_AI` actor cannot produce `RESOLVED` — enforced at service layer, verified by unit test
- [x] Original `InvestigationResult` remains unchanged after human decision (immutable)
- [x] JE balance validation runs deterministically before persisting any accounting treatment
- [x] `AuditLog` is append-only — no updates to existing events
- [x] `Resolutions` page shows all human decisions with action breakdown and exposure totals
- [x] `Audit Trail` page shows chronological event log with actor icons, filters, exception deep-links
- [x] Dashboard metric cards deep-link to correctly filtered Spotlight or Resolutions
- [x] Spotlight status filter correctly routes from Dashboard deep-links
- [x] DataPage has Demo Environment synthetic data disclosure
- [x] 248 tests passing, 0 failures — all Phase 1/2/3 tests preserved

**Notes:**
- `spot.db` must be deleted when upgrading from Phase 3 to Phase 4 (`humanresolution` and `auditlog` tables are new).
- After deleting `spot.db`, restart backend and re-run `POST /api/v1/runs` to seed a fresh run.
- Investigation must exist before Human Review panel appears (resolve endpoint validates `investigation_id`).
- `ESCALATED_BY_HUMAN` action changes status to `ESCALATED` (same status value as AI-escalated); resolution record distinguishes cause via `action` field.

---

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

> Updated: 2026-11-23 (Phase 4 complete)

1. **Begin Phase 5 — Demo Polish**
   - Full end-to-end demo walkthrough (45-second value proposition)
   - Responsive layout improvements for presentation screen
   - Loading state polish (Spot animation, skeleton loaders)
   - Demo script and guided scenario walkthrough
   - Competition submission preparation

2. **Demo scenario review**
   - Confirm all five exception scenarios have clear, compelling investigation stories in mock mode
   - Consider adding a brief "Before Spot / After Spot" comparison to dashboard
   - Ensure all five exception types appear in Spotlight and are ready to investigate

---

## Session Notes

### [2026-11-23] Phase 4 implementation complete

- All backend Phase 4 work was completed in a prior session: `HumanResolution`, `AuditLog` models, `JEValidator`, `audit.py` helper, `resolution_service.py`, resolution and audit routes, 37 new unit tests, Phase 4 integration tests, TypeScript types (`api.ts`), TanStack Query hooks (`queries.ts`).
- This session completed all Phase 4 frontend pages:
  - `ExceptionDetail.tsx` — Human Review panel + resolution form modal + resolution summary panel + per-exception activity log
  - `Resolutions.tsx` — replaced placeholder; full resolution table with summary bar
  - `AuditTrail.tsx` — replaced placeholder; timeline with actor icons, filters, deep-links
  - `Dashboard.tsx` — metric cards expanded (5 investigation-state cards + Resolved card); all deep-link correctly
  - `Spotlight.tsx` — Status filter added; URL sync for `?status=` works correctly
  - `DataPage.tsx` — Demo Environment synthetic data disclosure added
  - `Settings.tsx` — removed unused `SettingsIcon` import; corrected HIGH threshold display to $5,000
- TypeScript compiled with 0 errors after import cleanup.
- 248 backend tests: all pass, 0 failures. Frontend TypeScript: 0 errors.
- `spot.db` must be deleted before restarting (new tables: `humanresolution`, `auditlog`).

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
