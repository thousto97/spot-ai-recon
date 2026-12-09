# AGENTS.md

This file provides permanent product context and working conventions for agents operating in this repository.

---

## Product

**Spot** — The AI-powered accounting companion  
**Tagline:** Spot it. Book it. Close it.  
**Core philosophy:** Spot does the searching. You make the call.

Spot is an AI-powered accounting companion designed around financial close and reconciliation exception investigation. The name and product identity are inspired by a search dog: Spot follows financial evidence across systems, identifies what may have gone wrong, and brings the accountant a supported finding.

This project is an entry in the **IBM AI Builders Challenge — AI for Business**.

**IBM Bob** is the primary development tool.  
**IBM Granite / watsonx.ai** is the target AI investigation engine.

The repository directory is named `recon-ai`. The application, documentation, UI, and all competition materials refer to the product as **Spot**.

---

## Data Independence

This project is completely independent from the developer's employer.

Do NOT assume or incorporate access to any employer financial data, code, internal reconciliation tools, schemas, APIs, documentation, prompts, proprietary processes, or system configurations.

All prototype data is synthetic, generated, public, or otherwise independently created.

---

## Brand Reference

Full brand guidelines are documented in [`docs/BRAND.md`](docs/BRAND.md).

**Approved brand assets** are located under `assets/brand/`. These files are authoritative:

| File | Description |
|---|---|
| `assets/brand/spot_logo.svg` | Authoritative scalable Spot logo — **preferred in UI** |
| `assets/brand/spot_logo.png` | Raster fallback / reference |
| `assets/brand/spot_palette.png` | Approved color palette reference |
| `assets/brand/spot_loading_chase_second.gif` | Approved animated asset for investigation loading state |

**Do NOT redesign, regenerate, retrace, or replace any asset under `assets/brand/` without explicit instruction from the user.**

Approved brand colors (exact hex values — do not substitute):

| Name | Hex | Role |
|---|---|---|
| Dark Blue | `#173B5E` | Primary brand / navigation / buttons |
| Off-white / Beige | `#F5F1E8` | Application background / warm surfaces |
| Light Blue | `#8FB6D8` | Accent / investigation / charts |
| Blue-gray | `#A8B9C9` | Borders / neutral / secondary |

Tailwind config key: `spot.navy`, `spot.cream`, `spot.blue`, `spot.slate` — see [`docs/BRAND.md`](docs/BRAND.md).

---

## Architecture Reference

Full architecture is documented in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
Implementation progress is tracked in [`docs/DEVELOPMENT_LOG.md`](docs/DEVELOPMENT_LOG.md).

Key architectural principles (do not violate without documenting a decision):

- Deterministic reconciliation engine is fully independent of AI — no I/O inside core engine logic
- AI layer is a consumer of deterministic engine output; has no write path to financial records
- Post-AI deterministic math validation is required before persisting any `InvestigationResult`
- Confidence and materiality are treated as independent dimensions
- Auto-escalation fires when `confidence < 0.5` OR `materiality = HIGH`
- Audit log is append-only — never update in place
- Spot never automatically posts accounting entries — approved outputs are exported only
- No authentication, multi-tenancy, Docker, or unnecessary enterprise infrastructure in V1
- Mock AI mode must be visibly identified to the user; never presented as live AI output

---

## Stack

| Concern | Choice |
|---|---|
| Backend language | Python 3.11.2 (confirmed) |
| API framework | FastAPI |
| ORM / schema | SQLModel |
| Database | SQLite |
| Data processing | Pandas |
| AI provider abstraction | LiteLLM |
| AI model (V1 target — verified) | IBM Granite `ibm/granite-4-h-small` via watsonx.ai |
| AI model (optional future fallback) | OpenAI GPT-4o-mini |
| Frontend | React 18 + Vite + TypeScript |
| UI components | shadcn/ui + Tailwind CSS |
| State management | TanStack Query |
| Charting | Recharts |
| Testing — Python | pytest |
| Testing — TypeScript | Vitest |
| Package management | uv (Python) + pnpm (Node) |

---

## IBM watsonx.ai / Granite Status

Verified before Phase 3 begins:

| Field | Value |
|---|---|
| Provider | IBM watsonx.ai Runtime |
| Plan | Lite |
| Region | Dallas / us-south |
| Model ID | `ibm/granite-4-h-small` |
| Prompt Lab tested | ✅ Yes |
| Structured JSON output tested | ✅ Yes |
| Reconciliation reasoning tested | ✅ Yes |
| Status | **Verified intended V1 AI investigation model** |

OpenAI GPT-4o-mini is an optional future fallback only. It is NOT the primary model.

---

## Commands

```bash
# Delete old database (required when models change)
Remove-Item spot.db

# Backend dev server (PowerShell)
py -m uv run uvicorn backend.api.main:app --reload --port 8000

# Run all tests
py -m uv run python -m pytest tests/ -q

# Run a reconciliation (after backend starts)
Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/runs' -Method POST

# Regenerate seed data
py -m uv run python backend/seed/generate_seed_data.py

# Frontend (run from frontend/)
pnpm install
pnpm dev
```

---

## Frontend Navigation

The five primary pages are:

| Page | Route | Purpose |
|---|---|---|
| Dashboard | `/` | Close period status, reconciliation metrics, attention items |
| Spotlight | `/spotlight` | Exception queue — branded feature name for the exception investigation list |
| Resolutions | `/resolutions` | Approved accounting actions and export |
| Audit Trail | `/audit` | Append-only record of all Spot and human decisions |
| Data | `/data` | Ingested financial source status and CSV upload |
| Settings | `/settings` | Tolerances, materiality thresholds, escalation rules |

The term **Spotlight** (not "Exception Queue") must be used consistently throughout the application.

---

## Product Language

Use Spot's personality sparingly and professionally:

- ✅ "Spot is following the evidence..."
- ✅ "Spot found 4 related records."
- ✅ "Spot couldn't establish a reliable explanation. This exception requires human review."
- ✅ "Spot does the searching. You make the call."
- ❌ Dog jokes, barking language, paw-print decorations, cartoon imagery

The application should feel like modern enterprise accounting software powered by AI — not a chatbot, not a toy.

---

## Code Style

- Python: type hints on all function signatures; `Decimal` for all financial arithmetic (never `float`)
- TypeScript: strict mode; no `any` types without documented reason
- Reconciliation engine passes live under `backend/core/reconciliation/passes/` — one file per pass
- `ReconciliationResult` is the shared container returned by all passes; imported from `result.py`
- Evidence bundle endpoint (`GET /exceptions/{id}/evidence`) is fully deterministic — no AI output
- Phase 2 test count: **100 passed, 0 failed** (23 integration + 77 unit)
- Phase 3 test count: **211 passed, 0 failed** (106 unit + 105 integration)
- Phase 4 test count: **248 passed, 0 failed** (adds 37 resolution/audit unit tests)
- Final Workflow Completion test count: **298 passed, 0 failed** (adds 14 manual-resolution + run-audit tests)
- Acceptance Cleanup test count: **306 passed, 0 failed** (adds 8 structured-resolution tests)

## Implementation Status

| Phase | Description | Status |
|---|---|---|
| Pre-Phase | AI Provider Evaluation | ✅ Complete |
| Phase 1 | Working Data Pipeline | ✅ Complete |
| Phase 2 | Full Reconciliation Engine | ✅ Complete |
| Phase 3 | Spot AI Investigation Layer | ✅ Complete |
| Phase 4 | Human-in-the-Loop + Audit Trail | ✅ Complete |
| Polish | Final Product / Competition Demo Polish | ✅ Complete |
| WFC | Final Workflow Completion | ✅ Complete |
| AC | Acceptance Cleanup & Structured Accounting Treatment | ✅ Complete |

## Phase 4 — Human-in-the-Loop + Audit Trail

**Backend models:**
- `HumanResolution` SQLModel table — stores actor, action, rationale, final resolution summary, final accounting treatment (JE), JE validation result, AI confidence snapshot at review time
- `AuditLog` SQLModel table — append-only; actor must be one of `SYSTEM`, `SPOT_AI`, or human actor name
- `ResolutionAction` enum — `APPROVED | MODIFIED | REJECTED | ESCALATED_BY_HUMAN`
- `AuditEventType` enum — `INVESTIGATION_COMPLETED | RESOLUTION_APPROVED | RESOLUTION_MODIFIED | FINDING_REJECTED | HUMAN_ESCALATED | EXCEPTION_RESOLVED | ...`

**Core services:**
- `backend/core/je_validator.py` — deterministic JE validation; requires `$` in amount strings to prevent matching account codes; validates debits = credits
- `backend/core/audit.py` — `append_event()` helper; actors: `ACTOR_SYSTEM`, `ACTOR_SPOT_AI`, `DEFAULT_HUMAN_ACTOR` = "Demo Accountant"
- `backend/api/services/resolution_service.py` — orchestrates `HumanResolution` creation, `AuditLog` append, status update; only `APPROVED` and `MODIFIED` produce `RESOLVED` status

**AI cannot resolve:** `SPOT_AI` actor is blocked from producing `RESOLVED` status at both service and test level.

**New API endpoints:**
- `POST /api/v1/exceptions/{id}/resolve` — `ResolveRequest` body with action, rationale, summary, optional accounting treatment
- `GET /api/v1/resolutions` — list all human resolutions
- `GET /api/v1/resolutions/{id}` — single resolution
- `GET /api/v1/audit` — full audit trail (filterable by actor, event_type, exception_id)
- `GET /api/v1/audit/exception/{id}` — audit trail for a specific exception

**Frontend Phase 4:**
- `ExceptionDetail.tsx` — Human Review panel (Approve / Modify & Approve / Reject / Escalate buttons); resolution form modal pre-filled with Spot's recommendation; post-resolution summary showing accountant rationale, final resolution, JE treatment with balance validation badge; per-exception activity log
- `Resolutions.tsx` — Summary bar (total resolved, exposure, action breakdown chips); resolution table with clickthrough to exception detail
- `AuditTrail.tsx` — Timeline view with actor icons (Spot AI / System / Accountant); filterable by actor and event type; color-coded event dots; exception deep-links
- `Dashboard.tsx` — Metric cards expanded: Investigated by Spot, Ready for Review, Requires Review, Escalated, Resolved — all deep-link to correctly filtered Spotlight or Resolutions
- `Spotlight.tsx` — Added Status filter (All / New / Investigated / Ready for Review / Requires Review / Escalated / Resolved)
- `DataPage.tsx` — Demo Environment disclosure section with synthetic data notice, AI provider info, production use warning

**Materiality threshold change:**
- HIGH threshold changed from $10,000 → **$5,000**
- Documented rationale: illustrative configurable threshold appropriate to the synthetic transaction environment. Production thresholds must be established by organizational accounting policy.

**Prompt upgraded to `spot-investigation-v2`:**
- Tighter recommendation language emphasizing human control
- Clearer JE format requirements

## Final Product / Competition Demo Polish

**Changes applied after Phase 4 acceptance corrections:**

**Dashboard:**
- Removed Exceptions by Type chart (Unclassified dominated; chart was operationally useless)
- Added `CloseProgress` bar with reconciled / total / unreconciled transaction counts and % bar
- Added `WorkQueueSummary` table: Needs Investigation / Ready for Review / Requires Review / Escalated / Resolved — all rows deep-link to Spotlight with correct filters
- KPI cards reduced to 4: Transactions Analyzed, Unresolved Exceptions, Total Exposure (compact), High Materiality
- `formatCompact` currency: $2.9M / $842K / $8.4K / $975

**Spotlight:**
- Queue tabs: Priority | Needs Investigation | Ready for Review | Requires Review | Escalated | All Active
- Default tab: **Priority** — HIGH materiality, escalated/requires review/ready for review, then exposure desc — deterministic only, no AI confidence for uninvestigated exceptions
- Filters collapsed into compact bar; More Filters panel for advanced options
- Pagination: 25 records per page with page number nav and "Showing X–Y of Z"
- Exposure summary in filter bar: `{n} exceptions · $X.XM exposure`
- Dashboard deep-links map to correct tabs via URL (`?queue=`, `?status=`, `?investigated=`)

**Audit Trail:**
- Default scope: **Human + Spot AI** (hides hundreds of SYSTEM EXCEPTION_CREATED events by default)
- Scope tabs: Human + Spot AI | Human Decisions | Spot AI | All Activity | System
- Search: matches by reference (e.g. INV-S5001), summary text
- Pagination: 25 events per page
- All existing actor/event-type filtering preserved

**Backend API enhancements:**
- `GET /api/v1/exceptions` — pagination (`page`, `page_size`; default 50), `X-Total-Count` header
- `GET /api/v1/audit` — `scope` param (`human_ai` default), `search`, `page`, `page_size`
- `GET /api/v1/analytics/exceptions` — 5 new fields: `needs_investigation_count`, `needs_investigation_exposure`, `ready_for_review_exposure`, `requires_review_exposure`, `escalated_exposure`

**Prompt v3 (`spot-investigation-v3`):**
- HARD RULE 1: internal IDs never in prose fields (summary/explanation/recommended_action)
- HARD RULE 2: no invented account purpose, type, department, or financial-statement classification
- HARD RULE 3: Spot never posts — human-control language enforced
- evidence_used preserved for deterministic validation
- Active prompt: `ACTIVE_INVESTIGATION_PROMPT = SPOT_INVESTIGATION_V3`
- Config and `.env.example` updated to v3

**Tests:**
- 284 total (up from 266): +18 new tests for pagination, audit search, audit scope, v3 safeguards, compact formatting
- All 284 pass, 0 failures
- TypeScript: 0 errors

## Final Workflow Completion (WFC)

**Purpose:** Close the last two product workflow gaps — Run Reconciliation via UI and manual exception resolution without AI.

**New enum values:**
- `ResolutionAction.RESOLVED_MANUALLY` — accountant-only resolution path; requires no `InvestigationResult`
- `AuditEventType.MANUAL_RESOLUTION` — event written when RESOLVED_MANUALLY action is recorded

**Run Reconciliation workflow:**
- `GET /api/v1/data/status` — returns `DataReadinessSchema` with per-source file availability and row counts; no run required
- `run_full_pipeline` is idempotent — returns existing COMPLETE run without re-processing
- After `run_full_pipeline` completes, a `RUN_COMPLETED` SYSTEM audit event is appended with match/exception/exposure summary
- Dashboard pre-run state shows source availability; "Run Reconciliation" CTA triggers run; post-run shows `ReconciliationCompleteCard`

**Manual resolution rules:**
- `RESOLVED_MANUALLY` does NOT require `InvestigationResult` — accountant proceeds directly
- `RESOLVED_MANUALLY` DOES require: rationale (> 5 characters), resolution summary
- Accounting treatment (JE) is optional; if supplied, deterministic balance check applies
- `RESOLVED_MANUALLY` is in `_JE_BLOCKING_ACTIONS` — unbalanced JE is rejected
- Zero Granite calls are made during manual resolution
- Produces `RESOLVED` status and a `MANUAL_RESOLUTION` audit event

**ExceptionDetail Next Step panel (shown when `!isResolved && !investigationResult`):**
- Path A: "Already know how to resolve this?" → Resolve Manually button → `setPendingAction('RESOLVED_MANUALLY')`
- Path B: "Need help investigating?" → Investigate with Spot button → `investigate.mutate({ force: false })`
- Once investigation exists, Next Step panel is hidden; existing Human Review panel appears
- Human Review panel filters to `AI_REVIEW_ACTIONS` only (excludes RESOLVED_MANUALLY from post-AI buttons)

**Frontend pages updated for WFC:**
- `Dashboard.tsx` — pre-run / running / complete states; re-run button
- `ExceptionDetail.tsx` — Next Step panel; `AI_REVIEW_ACTIONS` filter on Human Review buttons
- `AuditTrail.tsx` — `MANUAL_RESOLUTION` in `EVENT_LABELS` and `EVENT_COLOR`
- `Resolutions.tsx` — `RESOLVED_MANUALLY` in `ACTION_DISPLAY`; "Not investigated" label for null `investigation_id`

**Do NOT change (approved, stable):**
- Dashboard Close Progress / Work Queue layout
- Spotlight queue tabs, filters, pagination
- Audit Trail scope tabs, search, pagination
- Resolutions table beyond RESOLVED_MANUALLY display
- SpotFindingPanel / `spot-investigation-v3`

**Test baseline after WFC: 298 passed, 0 failed**
