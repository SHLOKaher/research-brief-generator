export interface KeyFigure {
  label: string;
  value: string;
  unit: string;
  period: string;
  citation_ids: number[];
  claim_ids?: string[];
}

export interface BriefSection {
  heading: string;
  text: string;
  citation_ids: number[];
  claim_ids?: string[];
}

export interface ConflictValue {
  publisher: string;
  value: string;
  unit: string;
  period: string;
  citation_id: number;
  claim_id?: string;
}

export interface ConflictEntry {
  metric: string;
  values: ConflictValue[];
  citation_ids: number[];
  note: string;
}

export interface SourceEntry {
  id: number;
  title: string;
  publisher: string;
  url: string;
  published_date: string | null;
  accessed_at: string;
  tier: 1 | 2 | 3;
  domain?: string;
  recency_status?: 'current' | 'stale_flagged' | 'rejected_old' | 'unknown';
}

export interface FactCheckSummary {
  claims_extracted: number;
  verified: number;
  unverified: number;
  dropped: number;
  conflicts: number;
}

export interface Brief {
  title: string;
  topic: string;
  generated_at: string;
  executive_summary: string;
  key_figures: KeyFigure[];
  sections: BriefSection[];
  conflicts: ConflictEntry[];
  sources: SourceEntry[];
  fact_check_summary: FactCheckSummary;
  limitations: string[];
}

export interface ClaimRecord {
  claim_id: string;
  run_id: string;
  page_id: string;
  statement: string;
  value: string;
  unit: string;
  year_or_period: string;
  source_url: string;
  source_title: string;
  publisher: string;
  published_date: string | null;
  supporting_quote: string;
  tier: 1 | 2 | 3;
  verification_status: 'verified' | 'unverified' | 'mismatch' | 'pending';
  verification_details: string;
  entailment_status?: string;
  entailment_reason?: string;
  conflict_group_id: string | null;
  evidence_excerpt?: string;
  recency_status?: string;
}

export interface EvidencePageRecord {
  page_id: string;
  run_id: string;
  url: string;
  domain: string;
  title: string;
  publisher: string;
  published_date: string | null;
  fetched_at: string;
  content_hash: string;
  cleaned_text: string;
  tier: 1 | 2 | 3;
  tier_reason: string;
  recency_status: 'current' | 'stale_flagged' | 'rejected_old' | 'unknown';
  is_duplicate: boolean;
  duplicate_of: string | null;
  status: 'fetched' | 'skipped' | 'failed';
  error_reason: string | null;
}

export interface TraceEvent {
  event_id: string;
  run_id: string;
  step: string;
  tool_name: string;
  status: 'started' | 'completed' | 'warning' | 'error' | 'skipped';
  message: string;
  duration_ms: number | null;
  details: Record<string, unknown>;
  timestamp: string;
}

export interface ErrorPayload {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

export interface RunRecord {
  run_id: string;
  topic: string;
  region: string | null;
  time_range: string | null;
  status: 'running' | 'completed' | 'failed' | 'clarification_needed';
  demo_mode: boolean;
  created_at: string;
  completed_at: string | null;
  brief: Brief | null;
  error: ErrorPayload | null;
  trace: TraceEvent[];
  claims: ClaimRecord[];
  pages: EvidencePageRecord[];
}

export interface RunHistoryItem {
  run_id: string;
  topic: string;
  region: string | null;
  time_range: string | null;
  status: string;
  demo_mode: boolean;
  created_at: string;
  completed_at: string | null;
  title: string;
  fact_check_summary: FactCheckSummary | null;
  source_count: number;
}

export interface HealthResponse {
  status: string;
  demo_mode: boolean;
  gemini_configured: boolean;
  search_provider: string;
  model: string;
}
