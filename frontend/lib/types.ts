// Response shapes of the OpsSentinel /api/v1 endpoints (see assurance/api.py).
// TODO(ADR-0003): replace with types generated from an OpenAPI document covering these endpoints.

export type Money = string | null;
export type Page<T> = {items: T[]; next_cursor: string | null; as_of: string};
export type Severity = "critical" | "high" | "medium" | "low";

export type Session = {authenticated: boolean; username?: string; user_id?: number; name?: string; must_change_password?: boolean; workspace?: string | null; csrf_token: string};
export type Workspace = {id: string; name: string};
export type CapabilityValue = false | "all" | string[];
export type Capabilities = Record<string, CapabilityValue>;

export type CaseRow = {
  id: string; number: number; title: string; kind: string; rule_id: string; severity: Severity; state: string;
  state_label: string; site: string | null; vendor: string | null; amount: Money; currency: string | null;
  owner: string | null; opened_at: string; due_at: string | null; snoozed_until: string | null; next_action: string;
  revision: number;
};

export type TimelineEvent = {id: string; kind: string; actor_type: string; actor: string | null; message: string; created_at: string};

export type Draft = {
  id: string; status: string; status_label: string; to_email: string; contact: string; contact_verified: boolean;
  subject: string; body: string; content_hash: string; revision: number; approved_by: string | null;
  approved_at: string | null; approval_expires_at: string | null; sent_at: string | null; provider_message_id: string;
  generator: string; attempts: {outcome: string; detail: string; created_at: string}[];
};

export type Occurrence = {
  id: string; title: string; kind: string; period: string; window_start: string; due_date: string; due_at: string;
  grace_until: string; state: string; state_label: string; evidence_state: string; site: string | null;
  site_id: string | null; asset: string | null; asset_id: string | null; contract_id: string; contract: string;
  vendor: string; confirmation_required: boolean;
};

export type SourceRef = {document_id?: string; document?: string; page: number; quote: string};

export type CaseDetail = CaseRow & {
  summary: string; fingerprint: string; contract_id: string | null; contract: string | null; invoice_id: string | null;
  invoice: string | null; vendor_id: string | null; closed_at: string | null;
  evaluation: {rule: string; outcome: string; reasons: string[]; facts: Record<string, unknown>; evaluated_at: string;
               explanation?: Explanation};
  timeline: TimelineEvent[]; drafts: Draft[];
  contacts: {id: string; name: string; email: string; verified: boolean}[];
  exposure: {kind: string; label: string; amount: string; currency: string; note: string; created_at: string; actor: string | null}[];
  occurrences: Occurrence[]; source_refs?: SourceRef[];
};

export type Explanation = {headline: string; explanation: string; why_it_matters: string; next_steps: string[];
                           uncertainties: string[]; model: string; generated_at: string};

export type ActivityEvent = {id: string; kind: string; actor_type: "human" | "rule" | "model" | "system"; actor: string | null;
                             summary: string; subject_type: string; subject_id: string; occurred_at: string;
                             details: Record<string, unknown>};

export type Ledger = {potential: string; confirmed: string; realized: string; unknown: number};

export type Overview = {
  as_of: string; today: string; workspace: {name: string; currency: string; timezone: string};
  kpis: {
    open_cases: {value: number; snoozed: number; by_severity: Record<string, number>; definition: string};
    due_7_days: {value: number; definition: string};
    evidence_coverage: {numerator: number; confirmed: number; denominator: number; definition: string};
    exposure: Record<string, Ledger>;
  };
  queue: CaseRow[];
  upcoming: {date: string; title: string; site: string | null; vendor: string; contract_id: string; kind: string;
             count: number; documented: number}[];
  activity: ActivityEvent[];
  vendors: {vendor_id: string; vendor: string; eligible: number; documented: number; confirmed: number;
            sla_breaches: number; sla_events: number; open_cases: number}[];
  work_orders: {open: number; late: number; awaiting_verification: number; attention: number;
                items: {id: string; reference: string; site: string; vendor: string; status_label: string; late: boolean; next_step: string}[]};
  agent: {last_run_at: string | null; last_run_status: string | null; last_run_result: Record<string, number> | null;
          monitoring_paused: boolean; outbound_paused: boolean; contracts_monitored: number; last_evidence_at: string | null};
  setup: {sites: number; vendors: number | null; assets: number; contracts: number; active_contracts: number;
          evidence: number; invoices: number};
};

export type DocumentRow = {
  id: string; title: string; kind: string; status: string; mime: string; size: number; sha256: string; page_count: number;
  error: string; synthetic: boolean; created_at: string; receipts: {channel: string; filename: string; received_at: string}[];
  pages?: {number: number; text: string}[]; duplicate?: boolean;
};

export type Obligation = {
  id: string; key: string; kind: string; title: string; scope_kind: string; schedule: Record<string, unknown>;
  sla: Record<string, unknown>; proof: Record<string, unknown>; source_refs: SourceRef[]; notes: string;
};

export type TicketDetail = Ticket & {
  issues: {id: string; number: number; title: string; state: string}[];
  reports: {id: string; title: string; service_date: string | null; status: string; status_label: string}[];
  invoice_lines: {id: string; invoice_id: string; invoice: string; number: number; description: string; amount: Money; currency: string; decision_label: string}[];
  history: {id: string; summary: string; occurred_at: string; actor: string | null}[];
};

export type ExtractedField = {
  id: string; path: string; label: string; raw_value: string; normalized: unknown; status: string; status_label: string;
  source_refs: SourceRef[]; method: string; reviewed_by: string | null;
};

export type Version = {
  id: string; number: number; status: string; revision: number; effective_start: string | null; effective_end: string | null;
  timezone: string; currency: string; annual_value: Money; notice_days: number | null; auto_renews: boolean | null;
  fee_schedule: {label: string; period: string; amount: string}[]; included_items: {code: string; description: string}[];
  amendment_note: string; monitoring_from: string | null; approved_by: string | null; approved_at: string | null; snapshot_hash: string;
  documents: DocumentRow[]; obligations: Obligation[];
  coverage: {site_id: string; site: string; asset_id: string | null; asset: string | null; equipment_type: string | null;
             effective_from: string | null; effective_to: string | null}[];
  fields: ExtractedField[];
  renewal: {term_end: string | null; notice_days: number | null; auto_renews: boolean | null; notice_deadline: string | null; days_left: number | null};
  blockers: string[];
  preview: {key: string; title: string; kind: string; periods: {key: string; start: string; due: string}[];
            period_count?: number; scope_count: number; error: string | null}[];
};

export type Contract = {
  id: string; reference: string; title: string; status: string; trade: string; vendor_id: string; vendor: string;
  synthetic: boolean; updated_at: string; current_version: number | null; term: {start: string | null; end: string | null} | null;
  currency: string | null; annual_value: Money; has_draft: boolean; sites: string[]; assets: number; open_cases: number;
  renewal?: Version["renewal"]; coverage_stats?: {eligible: number; documented: number}; versions?: Version[];
};

export type EvidenceLink = {
  id: string; state: string; level: string; method: string; asset_ref: string; reason: string; occurrence_id: string;
  period: string; obligation: string; asset: string | null; due_date: string; confirmed_at: string | null;
  confirmed_by: string | null; service_record_id: string;
};

export type EvidenceRecord = {
  id: string; vendor: string; vendor_id: string; site: string | null; site_id: string | null; service_date: string | null;
  asset_refs: string[]; work_order_ref: string; channel: string; received_at: string; status: string; status_label: string;
  match_notes: {level: string; asset?: string; text: string}[]; synthetic: boolean; document: DocumentRow | null;
  accepted: number; candidates: number; links?: EvidenceLink[];
  choices?: {id: string; label: string; period: string; due_date: string; site: string | null; asset: string | null; evidence_state: string}[];
};

export type ResponseCheck = {
  key: string; title: string; hours: number; end_event: string; outcome: string; deadline: string | null;
  late_minutes: number | null; contract: string | null; contract_id: string | null; version: number | null;
};

export type Ticket = {
  id: string; reference: string; vendor: string; vendor_id: string; site: string; site_id: string; asset: string | null; asset_id: string | null;
  description: string; reported_at: string | null; acknowledged_at: string | null; arrived_at: string | null; restored_at: string | null;
  timezone: string; revision: string; contract_match: "matched" | "ambiguous" | "no_term";
  response_checks: ResponseCheck[];
  status: "open" | "in_progress" | "awaiting_verification" | "verified" | "cancelled"; status_label: string;
  priority: "low" | "normal" | "high" | "critical"; priority_label: string;
  next_step: string; open_issues: number; status_note: string; verified_at: string | null; verified_by: string | null;
};
export type WorkOrderPage = Page<Ticket> & {counts: {attention: number; open: number; all: number}};

export type Extra = {id: string; reference: string; vendor: string; description: string; item_code: string; amount: Money; currency: string;
                     valid_from: string; valid_to: string | null};

export type InvoiceLine = {
  id: string; number: number; description: string; category: string; item_code: string; quantity: string | null;
  unit_rate: Money; amount: Money; decision: string; decision_label: string; decision_reason: string;
  decided_by: string | null; cases: CaseRow[];
  work_order_ref: string;
  work_order: {id: string; reference: string; status: Ticket["status"]; status_label: string; match: string; outcome: string | null;
               late_minutes: number | null; hours: number | null; end_event: string | null} | null;
};

export type Invoice = {
  id: string; number: string; kind: string; vendor: string; vendor_id: string; contract_id: string | null;
  contract: string | null; site: string | null; currency: string; issue_date: string | null; period_start: string | null;
  period_end: string | null; subtotal: Money; tax: Money; total: Money; status: string; status_label: string;
  revision: number; synthetic: boolean; created_at: string; open_cases: number; potential: Money;
  ledger: Ledger | null; lines?: InvoiceLine[]; invoice_cases?: CaseRow[];
  approved_terms?: {version: number; fee_schedule: Version["fee_schedule"]; included_items: Version["included_items"];
                    currency: string; term: [string, string]; monitoring_from: string | null} | null;
  contract_options?: {id: string; reference: string; title: string}[];
  document?: DocumentRow | null; duplicate?: boolean;
};

/** Customer view of the AI assistant. Configuration belongs to OpsSentinel and is never exposed. */
export type AIStatus = {ready: boolean; message: string};

export type Person = {
  user_id: number; name: string; email: string; username: string; last_login: string | null; active: boolean;
  roles: string[]; all_sites: boolean; sites: {id: string; name: string}[]; can_reset_password: boolean; must_change_password: boolean;
};

export type AIResult<T> = ({ok: true} & T) | {ok: false; code: string; message: string; retryable: boolean};

export type RegistryItem = {
  id: string; name: string; external_id: string; aliases: string[]; archived_at: string | null; version: string;
  site_id?: string; vendor_id?: string; equipment_type?: string; serial?: string; email?: string; timezone?: string;
  verified_at?: string | null;
};
