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
export type ResolutionAction = 'APPROVED' | 'MODIFIED' | 'REJECTED' | 'ESCALATED_BY_HUMAN' | 'RESOLVED_MANUALLY'
export type ResolutionType =
  | 'NO_ADJUSTMENT_REQUIRED'
  | 'RECLASSIFICATION'
  | 'TIMING_ITEM'
  | 'DUPLICATE_CORRECTION'
  | 'MISSING_ENTRY'
  | 'OTHER'
export type AuditEventType =
  | 'RUN_COMPLETED'
  | 'EXCEPTION_CREATED'
  | 'INVESTIGATION_COMPLETED'
  | 'INVESTIGATION_REFRESHED'
  | 'STATUS_CHANGED'
  | 'RESOLUTION_APPROVED'
  | 'RESOLUTION_MODIFIED'
  | 'FINDING_REJECTED'
  | 'HUMAN_ESCALATED'
  | 'MANUAL_RESOLUTION'
  | 'EXCEPTION_RESOLVED'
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

export interface HumanResolution {
  id: string
  exception_id: string
  investigation_id: string | null
  actor: string
  action: ResolutionAction
  resolution_type: ResolutionType | null
  rationale: string
  final_resolution_summary: string
  final_accounting_treatment: string | null
  from_account_code: string | null
  to_account_code: string | null
  treatment_amount: string | null
  treatment_memo: string | null
  je_validated: boolean
  je_validation_notes: string | null
  ai_root_cause_snapshot: RootCause | null
  ai_confidence_snapshot: number | null
  previous_status: ExceptionStatus
  resulting_status: ExceptionStatus
  resolved_at: string
  // Denormalized
  exception_type?: ExceptionType | null
  reference?: string | null
  entity_id?: string | null
  total_exposure?: string | null
}

export interface AccountOption {
  code: string
  description: string | null
  label: string
  source: string
}

export interface AuditLogEntry {
  id: string
  event_type: AuditEventType
  actor: string
  exception_id: string | null
  investigation_id: string | null
  resolution_id: string | null
  previous_status: ExceptionStatus | null
  new_status: ExceptionStatus | null
  summary: string
  occurred_at: string
  reference: string | null
  exception_type: ExceptionType | null
}

export interface ResolveRequest {
  action: ResolutionAction
  rationale: string
  final_resolution_summary: string
  final_accounting_treatment?: string | null
  actor?: string
  // Structured accounting treatment
  resolution_type?: ResolutionType | null
  from_account_code?: string | null
  to_account_code?: string | null
  treatment_amount?: string | null
  treatment_memo?: string | null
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
  resolution: HumanResolution | null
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
  // Phase 4
  resolved_count: number
  // Polish — work-queue counts + exposures
  needs_investigation_count: number
  needs_investigation_exposure: string
  ready_for_review_exposure: string
  requires_review_exposure: string
  escalated_exposure: string
}

export interface DataSourceStatus {
  source: string
  label: string
  filename: string
  available: boolean
  row_estimate: number
}

export interface DataReadiness {
  period: string
  all_sources_ready: boolean
  sources: DataSourceStatus[]
}

export interface ExceptionFilters {
  type?: ExceptionType
  status?: ExceptionStatus
  materiality?: Materiality
  source?: SourceSystem
  investigated?: boolean
  search?: string
  start_date?: string
  end_date?: string
  min_exposure?: string
  max_exposure?: string
  sort?: ExceptionSort
  page?: number
  page_size?: number
}
