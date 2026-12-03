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
