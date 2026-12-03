/**
 * Spot API types — mirrors backend Pydantic schemas.
 * Keep in sync with backend/api/schemas.py.
 */

export type RunStatus = 'RUNNING' | 'COMPLETE' | 'FAILED'
export type SourceSystem = 'GL' | 'BANK' | 'AP' | 'PROCESSOR'
export type ExceptionType =
  | 'PROCESSOR_FEE'
  | 'DUPLICATE'
  | 'MISSING_GL'
  | 'TIMING_DIFFERENCE'
  | 'AMBIGUOUS'
  | 'UNCLASSIFIED'
export type ExceptionStatus =
  | 'NEW'
  | 'INVESTIGATED'
  | 'READY_FOR_REVIEW'
  | 'REQUIRES_REVIEW'
  | 'ESCALATED'
  | 'RESOLVED'
export type Materiality = 'LOW' | 'MEDIUM' | 'HIGH'
export type RootCause =
  | 'DUPLICATE'
  | 'MISSING_GL'
  | 'TIMING_DIFFERENCE'
  | 'PROCESSOR_FEE'
  | 'ACCOUNT_MISCODING'
  | 'OTHER'
  | 'INSUFFICIENT_EVIDENCE'

// Spotlight sort options
export type ExceptionSort =
  | 'exposure_desc'
  | 'exposure_asc'
  | 'date_desc'
  | 'date_asc'
  | 'materiality_desc'
  | 'type'

export interface RunSummary {
  id: string
  period: string
  status: RunStatus
  total_transactions: number
  matched_count: number
  unresolved_count: number
  reconciliation_pct: number
  created_at: string
  completed_at: string | null
}

export interface IngestionSource {
  source: SourceSystem
  filename: string
  total_rows: number
  valid_rows: number
  rejected_rows: number
  ingested_at: string
}

export interface Transaction {
  id: string
  source: SourceSystem
  transaction_date: string
  amount: string
  reference: string | null
  description: string
  account_code: string | null
  entity_id: string | null
}

export interface ExceptionListItem {
  id: string
  run_id: string
  preliminary_type: ExceptionType
  status: ExceptionStatus
  materiality: Materiality
  total_exposure: string
  primary_transaction_id: string | null
  source: SourceSystem | null
  transaction_date: string | null
  description: string | null
  reference: string | null
  entity_id: string | null
  created_at: string
}

export interface InvestigationResult {
  id: string
  exception_id: string
  provider: string
  model_id: string
  prompt_version: string
  root_cause: RootCause
  confidence: number
  summary: string
  explanation: string
  recommended_action: string
  proposed_accounting_treatment: string | null
  evidence_ids_used: string[]
  insufficient_evidence: boolean
  requires_human_review: boolean
  math_validated: boolean
  math_validation_notes: string | null
  is_mock: boolean
  investigated_at: string
}

export interface ExceptionDetail {
  id: string
  run_id: string
  preliminary_type: ExceptionType
  status: ExceptionStatus
  materiality: Materiality
  total_exposure: string
  primary_transaction_id: string | null
  created_at: string
  related_transaction_ids: string[]
  deterministic_facts: Record<string, unknown>
  transactions: Transaction[]
  related_transactions: Transaction[]
  investigation: InvestigationResult | null
}

export interface ArithmeticFact {
  label: string
  value: string
  note: string | null
}

export interface EvidenceBundle {
  exception_id: string
  exception_type: ExceptionType
  materiality: Materiality
  total_exposure: string
  status: ExceptionStatus
  primary_transactions: Transaction[]
  related_transactions: Transaction[]
  source_systems: SourceSystem[]
  references: string[]
  entities: string[]
  date_range: { earliest: string; latest: string } | null
  classification_method: string
  deterministic_facts: Record<string, unknown>
  arithmetic_facts: ArithmeticFact[]
  period: string | null
}

export interface ExceptionTypeBreakdown {
  exception_type: ExceptionType
  label: string
  count: number
  total_exposure: string
}

export interface ExceptionAnalytics {
  run_id: string
  period: string
  total_exceptions: number
  total_exposure: string
  high_materiality_count: number
  by_type: ExceptionTypeBreakdown[]
  by_materiality: { LOW: number; MEDIUM: number; HIGH: number }
  // Phase 3 investigation metrics
  investigated_count: number
  ready_for_review_count: number
  requires_review_count: number
  escalated_count: number
}

export interface ExceptionFilters {
  type?: ExceptionType
  status?: ExceptionStatus
  materiality?: Materiality
  source?: SourceSystem
  search?: string
  start_date?: string
  end_date?: string
  min_exposure?: string
  max_exposure?: string
  sort?: ExceptionSort
}
