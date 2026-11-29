# OpsSentinel — MVP Product & Engineering Specification

**Always-on contract assurance for facility operations**  
Version 1.0 · 29 November 2026 · Founder review / implementation baseline

**Status:** Proposed, research-informed requirements. Not yet validated with paying customers.  
**Audience:** Founder, product designer, software engineers, AI coding agents, QA and pilot customers.  
**Normative language:** MUST = release-blocking P0; SHOULD = P1 after core flow or before paid pilot where relevant; MAY = later. Numbers marked *target* are proposed engineering or validation goals, not achieved results.

## 1. Product thesis and strategic boundary

**Promise:** Know whether the services your business pays for are being delivered as agreed — before approving the bill, missing a deadline or renewing the contract.

OpsSentinel is an independent contract-assurance workspace for the buyer of outsourced facility maintenance. It converts approved contractual commitments into monitorable obligations, collects and compares operational evidence, detects exceptions, coordinates resolution and produces an auditable financial/operational record. It augments an existing CMMS (computerized maintenance management system), email and accounting system; it is not a replacement for them.

**North-star workflow:** Contract → approved obligations → scheduled monitoring → evidence → explainable exception → human-approved action → verified resolution → renewal intelligence.

**Initial buyer hypothesis:** An owner/operator of commercial offices, coworking spaces, hotels, warehouses or light manufacturing facilities, with approximately 3–30 sites or 10–100 active vendor contracts and fragmented email/spreadsheet/CMMS records. Begin with one facilities manager plus one finance approver. India-first discovery is proposed because local customer access is practical; English-first, currency/timezone-aware architecture supports international expansion. No assumption of government procurement, healthcare compliance or enterprise integrations at launch.

**Initial wedge:** Commercial HVAC annual maintenance contracts (AMCs), preventive service schedules, breakdown response SLAs and recurring invoice coverage. Use a general obligation schema, but provide one well-tested HVAC template rather than superficial support for every trade. Do not claim predictive maintenance, real-time sensor diagnostics, legal opinions or certification. Product name is provisional pending trademark/domain checks.

### 1.1 Decisions and constraints

| Decision | Proposed baseline | Reason / revisit condition |
|---|---|---|
| Primary customer | Buyer-side FM team; HVAC first | One buyer and measurable service-payment workflow; confirm interviews |
| Initial onboarding | Manual upload + unique inbound email address + CSV | Works even without enterprise API access |
| Native integrations | Gmail, Outlook and Drive/SharePoint adapters in staged priority | Choose first native connector based on pilot; no fake connected state |
| Autonomy | Read/monitor automatically; external messages approved by default | Trust, liability, prompt injection and duplicate-action risk |
| Technology | Django/DRF, Next.js, PostgreSQL, pgvector, Celery, Redis | Solo-founder maintainability; no microservices initially |
| Hosting | Managed DB/object store; single region chosen with pilot | Tenant isolation, retention and procurement needs |
| Language | English; Unicode documents, configurable currency/timezone | Add Hindi/other OCR and localization only after testing |
| Billing | Manual pilot invoicing; subscription architecture later | Validate value before building self-service billing |

**Open founder decisions before production:** launch geography and hosting region; first pilot's email/CMMS/accounting stack; permitted model provider/data handling; budget and target price; business entity and privacy terms; branding. These are explicit decisions, not blockers to building a synthetic-data demo. Default to read-only, no live external sends, no customer data until approved. For integrations, verify API access, scopes, vendor fees, quotas and approval processes before promising availability.

## 2. Industry operating model and research findings

Facility management (FM) supports buildings, equipment and workplace operations. Owners often outsource specialist maintenance to vendors, or hire a third-party FM company to coordinate vendors. The outsourced service provider may subcontract specialists; the contractual counterparty remains important. Hard services include HVAC, electrical and mechanical maintenance; soft services include cleaning and security. ISO 41001 describes a management-system framework for FM; it is not a product certification checklist [R1]. ASHRAE's operations and maintenance guidance emphasizes equipment-level tasks, schedules, performance criteria and documentation [R2]. Actual obligations must be taken from the signed agreement and amendments, not assumed from a generic standard.

### 2.1 People and incentives

| Persona | Daily work | Problem / success measure |
|---|---|---|
| Facility manager (champion) | Schedule visits, coordinate vendors, review service reports, handle complaints | Fewer missed visits; less chasing; clear escalation |
| Site engineer / supervisor | Verify equipment IDs, check work and sign off | Fast mobile evidence review; no double entry |
| Procurement / contract owner | Define scope, negotiate rates, renew or amend contracts | Scope accuracy, performance history, renewal readiness |
| Finance / AP approver | Reconcile PO, bill, service proof and credits | Supported payments, less rework, verified savings |
| Owner / operations head (buyer) | Budget, operational risks, vendor performance | Reliable risk and value metrics; portfolio visibility |
| Vendor contact | Dispatch technicians, submit service proof, resolve issues | Clear requests and simple reply/upload; no mandatory full account |
| IT / admin | Configure access and integrations | Least privilege, auditable access, simple offboarding |

### 2.2 How an outsourced HVAC contract works in practice

1. **Procure:** Customer requests bids, identifies equipment, site scope, service level and pricing. A contract, purchase order (PO), equipment annexure, scope of work (SOW), rate card and amendments may exist separately. Some contracts include parts and consumables (comprehensive); others cover labour only. These labels alone cannot decide coverage.
2. **Mobilize:** Vendor and FM agree asset register, planned preventive maintenance (PPM) schedule, site contacts, reporting format and access windows. A single visit can cover multiple assets; each asset may require distinct tasks.
3. **Execute:** Vendor receives a work order or scheduled visit, dispatches staff, records arrival/exit, performs checks, documents observations and corrective work. Breakdown tickets have separate clocks for acknowledgement, arrival, restoration and final completion. Waiting for parts or access may or may not stop the clock under the contract.
4. **Validate:** Site staff review checklist, equipment coverage, dates, photos, signatures or work-order confirmation. A report can prove that a statement was submitted, not that the physical task genuinely occurred. Conflicts require independent review.
5. **Invoice:** Vendor submits recurring fee or job-specific invoice; additional work may require approved quotation/variation and PO. Finance reconciles contract rate, invoice lines, period, evidence and authorization. A service credit may require notice, dispute resolution and a credit note.
6. **Govern:** FM monitors vendor KPIs, investigates shortfalls, follows up, documents concessions and disputes, reviews renewals and updates scope. Missed notices or unresolved credits may carry financial consequences.

This pattern is supported by IFMA's contract management guidance [R3], ServiceChannel's workflow and invoice validation features [R4–R7], and an Indian facility contract example describing quarterly payment with service reports and deductions [R8]. A practitioner thread highlights difficulty securing preventive-maintenance budgets without demonstrating avoided disruption [R9]. Anecdotes and tenders establish plausibility, not frequency or willingness to pay.

### 2.3 Documents and sources to expect

| Record | Useful fields | Typical complications |
|---|---|---|
| Signed agreement / SOW | Parties, term, inclusions, exclusions, service frequency, SLA, notice, fee | Scans, annexures, conflicts, missing signatures |
| Asset register | Site, local asset ID, equipment type, make/model, serial, status | Duplicate labels, additions/removals, mismatched serials |
| PM plan / work order | Asset(s), scheduled window, task, provider, timestamps | Reschedule, cancelled job, partial completion |
| Service report / checklist | Service date, asset IDs, tasks, findings, signature, attachments | One PDF for many units; illegible fields; backdated report |
| Breakdown ticket | Created, acknowledged, arrived, restored, closed, pause events | Timestamp gaps, reopened ticket, disputed access |
| Invoice / bill | Vendor, number, period, PO, net/tax/gross, line quantities and rate | Bundled fee, credits, duplicate PDFs, rounding, tax ambiguity |
| PO / change order / credit | Authorized amount, scope, effective date, approval | Partial approval, conflicting scope, credit not yet applied |
| Email / message | Thread, sender, timestamps, attachments, request/response | Duplicate forwards, spoofing, ambiguous claims |

### 2.4 Competitive implications

ServiceChannel already offers maintenance, provider communications, invoice validation and API events [R4–R7]. KreupAI markets closely overlapping AMC/SLA/invoice control for Indian facilities [R10]; Zapro describes recurring service invoice verification [R11]. The proposed differentiation is a **low-friction evidence and obligation reconciliation layer** that can onboard an existing contract/email/CSV workflow without a migration. This is a hypothesis, not uncontested whitespace. Validate by comparing live product demonstrations for onboarding effort, contract-specific exception precision, explainability, evidence retrieval, follow-up closure, integration cost and pricing. Never market competitors as incapable of these functions without verification.

## 3. MVP scope, non-goals and success criteria

### 3.1 Release priorities

| Capability | Priority | Release definition |
|---|---|---|
| Tenant, access, onboarding, vendor/site/asset registry | P0 | Secure multi-tenant workspace with CSV import |
| Contract upload, versioning, extraction and review | P0 | Page-linked structured obligations approved by user |
| Recurrence/SLA/renewal monitoring | P0 | Deterministic schedules and durable timers |
| Evidence inbox and review | P0 | Upload, inbound email, CSV work orders, manual confirmation |
| Exception inbox and case resolution | P0 | Dedupe, evidence, owner, action, reopen and audit |
| Invoice review and exposure ledger | P0 | Coverage, duplicate and rate/period checks; no payment execution |
| Follow-up drafts, approvals, controlled sending | P0 | Human approval; verified recipient; receipt/retry tracking |
| Dashboard, search, reports, agent activity, notifications | P0 | Real live data, mobile-responsive, explainable |
| One native mailbox connector | P1 / pilot gate if required | Select Gmail or Outlook with pilot; read-only first |
| Second mailbox, cloud folder, accounting and CMMS adapters | P1/P2 | In order of customer demand and provider access |
| Optional Ask OpsSentinel read-only assistant | P1 | Grounded answers, citations, permission filters |
| Custom obligation templates, recurring authorized reminders | P1 | Policy-controlled, reviewed and tested |
| Cross-trade / ERP / IoT / mobile native / billing | P2 | Explicitly outside MVP unless pilot proves need |

**Non-goals:** Full CMMS, field service dispatch, inventory, procurement suite, autonomous payment, automatic penalties/debits, binding legal interpretation, life-safety monitoring, employee surveillance, arbitrary browser automation, open-ended agent tool execution, or uncontrolled multi-agent chatter. Do not replace emergency contact or safety procedures. No unsupported integration logos labeled active.

### 3.2 Pilot outcome measures (proposed gates)

- Validate with 15–20 buyer-side interviews and at least 3 design partners sharing consented/redacted contracts and records; seek at least 2 paid pilots before expansion. No fabricated data in validation claims.
- Measure baseline weekly time spent checking contracts/invoices and chasing evidence; aim for 30% less manual review time in a pilot, measured against comparable workload.
- Aim for ≥90% precision on actionable exceptions and ≥90% recall of seeded material exceptions; report by rule type and sample size. Critical monetary/deadline fields require human review regardless of score.
- No missed approved schedule due solely to worker restart in fault-injection tests; no unauthorized outbound action or cross-tenant data leak.
- Track time to first approved contract (<30 minutes target for a clean standard contract); time to first evidence-backed exception; median case resolution time; verified credits/avoided payments separately from estimates.
- Do not use number of agents, messages, tokens or flags generated as product success metrics.

## 4. End-to-end user experience

**Day zero:** Create workspace → timezone and currency → invite team → create site/vendor or import CSV → upload signed contract and annexures → review extracted fields and evidence → approve obligations → choose monitoring policies → monitor. A sample workspace can demonstrate value without connecting live data. Import templates and examples must be downloadable. Save progress; users can leave and resume.

**Day one:** New service report arrives by email/upload. Ingestion categorizes it, checks duplicate content, extracts evidence and proposes matches. High-confidence exact-key matches are recorded as documentary evidence; ambiguous ones enter review. Missing information stays unknown. Due date monitoring continues independently of email ingestion.

**Daily:** FM opens command center, sees the most important actionable exceptions first, filters by site, assigns owner, opens source proof and drafts vendor request. Finance opens invoice review to see exact disputed lines, approval context and missing service proof. Human resolves, waives or escalates with reason; system rechecks on new evidence.

**Weekly/monthly:** Digest of open issues, overdue follow-ups, vendor scorecards with transparent denominators, contract coverage and confirmed financial outcomes. Renewal view shows performance by contract version and available evidence. Source exports support customer audits; no claim of audit certification.

### 4.1 Worked example (synthetic, not an industry norm)

A contract covering 20 HVAC assets has four quarterly service windows, a ₹600,000 annual fee (₹150,000 per quarter, tax excluded), parts included only if listed in Annexure B, an 8 elapsed-hour arrival SLA and a service-report deadline of five calendar days after a visit. Each asset needs a report. The approved period ends 30 June at 23:59 site time. Vendor supplies reports for 18 units by deadline. Two units have no accepted evidence; status is evidence missing, not automatically service missed. The quarterly invoice contains ₹150,000 base fee plus ₹18,500 for a listed included part. A separate approved change order covers another ₹5,000 item. OpsSentinel flags the two missing reports and the ₹18,500 potential overcharge, cites the contract and invoice line, leaves the authorized change unflagged, and drafts a request. The vendor sends two additional reports; site supervisor independently confirms them. The finance reviewer verifies a ₹18,500 credit note and its application to the payable. The system closes both cases, preserving the entire timeline. Actual saving recorded only once and only after confirmation.

## 5. Detailed functional requirements

Each P0 requirement must have API, permission, UI and automated acceptance coverage. No happy-path-only implementation. See section 15 for release tests.

### 5.1 Workspace, identities and registry

| ID | Requirement | Acceptance |
|---|---|---|
| ORG-01 | Workspace, invite/accept, role/site-scoped membership, deactivate, switch workspace | Expired invite rejected; removed member loses access immediately |
| ORG-02 | Org defaults: currency, timezone, locale, working calendar, notification policy | Editing defaults does not silently change approved contract rules |
| REG-01 | CRUD site, vendor, contact, asset; external IDs and aliases; archive rather than cascade-delete | Duplicate external key shown; historical records retained |
| REG-02 | CSV/XLSX import preview, mapping, validation, row errors, explicit commit and import history | Retry same import idempotently; no partial hidden writes |
| REG-03 | Link contract coverage to assets/sites, effective-dated additions/removals | Removed asset has no future occurrence after effective date; past preserved |

Roles: owner (workspace and access), admin (configuration), FM manager (contracts, cases, approvals within site), site verifier (evidence/confirmation for assigned sites), finance reviewer (invoice decisions, ledger), analyst/viewer (read-only within scope), auditor (read/export historical within scope). A user may have multiple roles; effective permissions are explicit. No vendor access to internal dashboards. Vendor can reply by email or use a scoped expiring upload link; no access to unrelated data. Support access is off by default and audited if granted.

### 5.2 Contract intelligence

| ID | Requirement | Acceptance |
|---|---|---|
| CTR-01 | Upload PDF, DOCX, XLSX/CSV annexure, image; group into contract package | Files quarantined, scanned, parsed; progress and failure shown |
| CTR-02 | Extract parties, dates, scope, assets, pricing, notice, frequency, SLA and evidence requirements | Each extracted field has raw value, normalized value, page/section and review flag |
| CTR-03 | Contract review with side-by-side source and editable structured obligations | No obligation activated until authorized reviewer confirms; ambiguous/missing fields highlighted |
| CTR-04 | Contract states draft/in_review/active/suspended/expired/terminated; immutable approved versions | Amendment diff, effective date, superseded version; no retrospective overwrite |
| CTR-05 | Renewal and notice reminders with owner and approved policy | Notice deadline computed from signed terms; missing term requires manual review |
| CTR-06 | Duplicate/conflicting document detection and unresolved coverage warnings | Conflicts block impacted automation; user records resolution and precedence |

Contract hierarchy: Contract → ContractVersion → SourceDocument(s) → ObligationDefinition → ObligationOccurrence(s). An approved version may cover sites/assets or contract-level deliverables. Store contract term inclusive/exclusive explicitly, recurrence anchor, local timezone, source clause, responsible party, proof, grace, exception exclusions, consequence, owner and approval. A signed version's semantics never mutate; correction/amendment produces new version. Future open occurrences are regenerated only after a preview and approval; closed and historical occurrence versions persist. Unclear hierarchy between PO and contract is a review issue, not a model decision.

### 5.3 Monitoring and evidence

| ID | Requirement | Acceptance |
|---|---|---|
| MON-01 | Generate recurring occurrences from approved schedule; calculate due and grace in site zone | Month-end, leap year, DST, irregular schedule and contract expiry tested |
| MON-02 | Monitor due-soon, due, overdue, missing and partial evidence | Restart/replay does not generate duplicate occurrences or exceptions |
| MON-03 | Event-based SLA clocks for selected breakdown ticket milestones | Missing timestamps/pause rules produce unknown; overdue only with valid inputs |
| MON-04 | Monitor renewal and reporting deadlines; configurable notification cadence | Suppress duplicate reminders and respect explicit quiet-hours/escalation policy |
| EVD-01 | Unified evidence inbox from upload/email/CSV/native adapters | Origin, received time, event time, source hash, extraction status displayed |
| EVD-02 | Extract service records and match by tenant, vendor, site, asset, period, work order | Ambiguous match creates review, never silently closes case |
| EVD-03 | Confirm, reject, link/unlink evidence and record site attestation | Each edit audited; conflicting evidence reopens or escalates case |
| EVD-04 | Expiring vendor upload request for specific case | Upload token cannot list documents or access another case; malware rejected |

**Evidence levels:** Missing / unclassified; received (untrusted); extracted; matched (documentary only); site-confirmed (authorized human or explicitly approved source); rejected/conflicting. The contract owner selects what satisfies each obligation. A PDF/signature/image alone is not proof of physical performance. If source coverage is stale, label monitoring degraded; do not assert non-performance. Allow manual confirmation with actor, time, reason, linked source and permitted role. Reject altered evidence via hash mismatch and preserve original versions.

### 5.4 Exception and case management

| ID | Requirement | Acceptance |
|---|---|---|
| CAS-01 | Create case from a deterministic finding or human review | Unique active fingerprint: tenant + rule + subject + period + material issue |
| CAS-02 | Case includes title, severity, reason, impact, evidence, source references, owner, next action, history | No unexplained AI score or unsourced accusation |
| CAS-03 | Assign, comment, request proof, snooze with reason/until, escalate, dispute, waive, resolve, reopen | Permission check; resolution requires evidence or explicit authorized waiver |
| CAS-04 | New evidence re-evaluates relevant rule and updates existing case | New attachment does not close if missing required fields |
| CAS-05 | Bulk assign or review low-risk items; no bulk payment or irreversible decisions | Preview selection and counts; individual audit entries |

Case state: open → investigating → awaiting_vendor / awaiting_internal / disputed → resolved_verified or waived → reopened (if new contradictory evidence). Snooze is a timer attribute, not resolution. Dismiss invalid finding as false_positive with reason and feedback; keep it out of confirmed savings. Severity based on materiality and due proximity configured by workspace; unknown amounts remain unknown. Escalations target accountable owners, not arbitrary employees. Acknowledge without resolving.

### 5.5 Financial assurance

| ID | Requirement | Acceptance |
|---|---|---|
| FIN-01 | Ingest vendor bill and lines; extract currency, vendor number, dates, subtotal, tax, total, PO | Totals reconciled with Decimal; mismatch flagged, never silently corrected |
| FIN-02 | Match bill to contract version, billing period, approved rate and scope, work proof/PO if required | Distinguish unclear coverage from definite rule mismatch |
| FIN-03 | Detect likely duplicate, overlapping period, excess rate/quantity, included item billed extra, missing approval/proof | Exact duplicate import deduped; similar invoice becomes review case |
| FIN-04 | Finance review per line with approve recommendation / challenge / needs evidence / not applicable | No action on payable/payment system; export review result with reasons |
| FIN-05 | Track proposed exposure, confirmed adjustment, applied credit/avoided payment, disputed/reversed value | No double counting; realized value only after authorized proof |

Use accounts payable terminology internally: vendor invoice/bill, not customer receivable. Separate fixed AMC fee from time/material work, extras, discounts, taxes and credits. Compare net to net, tax to tax only when valid, currency to currency. Tax rates/withholding and GST treatment are not inferred; route unknowns to finance. No FX conversion without explicit source/rate/date. Never sum different currencies without an approved conversion policy. Money in Decimal, serialized strings; ISO currency precision, explicit rounding rule. Coverage classification included/excluded/conditional/unknown; only reviewed coverage rules authorize definite mismatch. Credits are separate negative documents linked to original invoice and evidence of application; an approved adjustment alone is not realized savings.

### 5.6 Follow-up, approvals and reporting

| ID | Requirement | Acceptance |
|---|---|---|
| ACT-01 | Draft polite request with case reference, missing evidence, due date and source-grounded facts | No allegations, threats, sensitive annexure or unauthorized recipients |
| ACT-02 | Approver sees exact recipient, subject, body, attachments, policy and risk; edit invalidates approval | Send only approved content hash; expired/revoked approval fails |
| ACT-03 | Send via verified workspace channel, persist message ID and delivery/unknown status | Retry cannot send twice; uncertain outcome reconciled first |
| ACT-04 | Thread replies link back to case, evidence extracted; no reply creates follow-up task | Auto response is not verification; do not endlessly chase |
| ACT-05 | Pause agent outbound globally/per tenant/vendor/case; bounded reminder policy | Kill switch checked immediately before action; no sends during pause |
| REP-01 | Dashboard and exports by date, site, vendor, contract; metric definitions | Same filters and currency treatment across UI and CSV |
| REP-02 | Weekly digest preview and renewal pack; in-app notification center | Source links, stale indicators, opt-outs and no duplicate notification |
| REP-03 | Activity audit and connector health, search and report export | User can trace every action back to original evidence and actor |

P0 outbound default: human approval for each external message; internal notifications automatic. P1 only: admin may authorize a narrowly scoped reminder policy for pre-approved vendor contacts/templates, max two reminders in seven days then human escalation, no financial/legal assertions, no arbitrary attachments. Revocable; explicit policy version. Never make automatic contractual claims, deny payment, change PO, accept waiver or submit penalties. Approval requires the correct role and fresh case state. An email sent is not a resolved case.

## 6. Domain rules and state semantics

The core rules engine must be deterministic and testable without an LLM. LLM proposes a typed definition or extracts evidence; the rules engine consumes approved definitions and normalized facts. Rules run on relevant data change and deadline triggers, plus reconciliation sweeps. Persist input snapshot, rule version, timestamp, finding and source IDs.

| Rule | Evaluation | Guardrails |
|---|---|---|
| R-PM-01 | Expected asset-level occurrence vs accepted required evidence by due/grace | Missing evidence ≠ missed physical service; check connector freshness |
| R-PM-02 | Evidence covers subset of expected assets/tasks | Do not count same report for unrelated asset or period |
| R-SLA-01 | Deadline = approved start event + duration under selected calendar; compare recorded end | Acknowledgement/arrival/restoration distinct; no inferred pause |
| R-BILL-01 | Same vendor+invoice number+currency and equivalent content/amount | Exact repeated ingestion dedupe; changed document review |
| R-BILL-02 | Approved fee/quantity/rate vs bill line for matching period | Respect approved variations; unknown currency/coverage blocks calculation |
| R-BILL-03 | Extra item included by approved terms and no applicable authorized exception | Show clauses and item match; avoid fuzzy definitive claims |
| R-BILL-04 | Required service proof or PO absent before invoice review | Recommend review; no automatic payment hold |
| R-REN-01 | Notice date approaches under approved renewal term | No generic auto-renew assumption; calculate exact calendar semantics |
| R-SYNC-01 | Source stale or credential expired; required feed unavailable | Flag degraded coverage; do not misclassify missing records as service failure |

### 6.1 Schedule semantics

Store `due_at` UTC and source local civil date/time with IANA zone. Contract-specific calendar: elapsed hours vs business hours; days vs months; holidays; end-of-month policy; grace inclusive/exclusive; recurrence anchor; window start/end; applicable pause reasons with authorized timestamps. Do not translate quarterly to 90 days. For explicit quarterly calendar windows, generate from approved calendar; for every 3 months, use anchor and clamp policy. One occurrence per definition/scope/period; uniqueness enforced. If timezone ambiguous/nonexistent during DST, require configured disambiguation. For service delivered within window but report delivered late, create separate report timeliness finding when applicable; do not call service late based on email receipt. Re-opened breakdown clock policy must be explicit. When an amendment becomes effective mid-period, require human allocation decision; never prorate without rule.

### 6.2 State and confidence

Obligation occurrence: scheduled, due, fulfilled_documentary, fulfilled_confirmed, partial, overdue_unverified, disputed, waived, cancelled. Status derived from approved requirements, evidence and dates; no blanket override by agent. Fulfilled documentary is sufficient only if approved evidence policy allows it; otherwise pending site confirmation. Missing source coverage shown separately (fresh/degraded/unknown). Invoice: imported, review_required, reviewed, disputed, credit_pending, closed; external payment status separately reported from source. Case state independent from invoice or obligation state. Extraction quality: validated / needs_review / failed; confidence heuristics are not calibrated probabilities unless evaluated. Use exact ID and deterministic match first, then ranked candidates (vendor/site/asset/period), then model-assisted suggestion with citations; never match across tenants. Ambiguous, contradictory, out-of-window or low-confidence records always route to review.

## 7. User interface and experience specification

### 7.1 Design philosophy

**Calm operational command center, not a chat-first product.** Modern, dense where necessary, spacious where useful, consistent and responsive. Primary interaction is resolving work; AI assistance is embedded in context. Design must communicate what is known, why it matters, what to do, and who is accountable. Avoid generic gradient-heavy AI dashboards, decorative animations, misleading precision, tiny gray text and endless KPI cards. A user should never need to prompt an agent to discover a critical issue.

Proposed visual system: neutral warm/light canvas, dark navy/graphite type, restrained teal accent, semantic amber/red/green only for actual status; optional dark theme P1 with equivalent contrast. Use Geist/Inter or system font, 14–16px body, 12–13px metadata only, 20–24px page titles, 8px spacing grid, 10–12px surface radius, subtle borders, minimal shadows, tabular numerals. Define CSS semantic tokens (background, surface, text, muted, border, accent, success, warning, danger, focus) and reusable component primitives. Never encode status by color alone. Design against WCAG 2.2 AA [R12]; keyboard-visible focus, non-obscured focus, accessible names, contrast, reduced motion, live status announcements, accessible chart tables and adequately sized touch targets. Avoid layout shifts. Transitions 120–200ms as a proposal, disabled for reduced motion.

### 7.2 App shell and navigation

Desktop ≥1280px: collapsible sidebar 232–256px, global top bar (workspace/site scope, search, notifications, help, avatar), content max width only for forms; tables use full content width. Secondary evidence/agent drawer 360–480px, resizable or full-page. Tablet: collapsed navigation, full-width review, detail panel overlay. Mobile ≥360px: top header and navigation drawer, priority case list and full-screen detail, stack source and fields, sticky primary action, never require horizontal page scroll; wide tables may scroll inside labeled region. Design all loading/empty/error/permission/partial-data states. Keyboard shortcut Ctrl/Cmd+K for global search, Escape closes overlay, focus restored. Deep links preserve filters and page selection; do not expose sensitive IDs in logs.

Navigation: Overview · Cases · Contracts · Obligations · Evidence · Invoices · Assets & Vendors · Reports · Agent Activity · Integrations · Settings. Onboarding is resumable within settings/overview. Avoid redundant tabs; role-based visibility.

### 7.3 Screen requirements (implementation inventory)

| Screen / route | Layout and essential behavior | Empty/error state |
|---|---|---|
| `/onboarding` | Stepper: org, site, vendor, asset import, contract, review, monitor. Back/next, skip optional integration, sample data | No contracts: upload or demo; draft persists |
| `/overview` | Scope/date filters; top 4 KPIs, actionable priority queue, due calendar, coverage/freshness, trend and recent activity | Show setup checklist or stale feed banner, not fake zeros |
| `/cases` | Inbox tabs My work / Needs review / Awaiting / Resolved; filter severity, site/vendor/type/owner/date; split list-detail | No matching filters vs all clear differentiated |
| `/cases/:id` | Summary, impact, deadline, status; evidence comparison, timeline, next steps, ownership, draft, resolution | Missing proof shows why; stale case reload on conflict |
| `/contracts` | Searchable table, version, vendor/site, term, next notice, progress, approval and coverage | Import CTA; no active contract banner |
| `/contracts/:id/review` | Source viewer left, editable field/obligation cards right; page jump and highlight, amendment diff, review blockers, approval preview | OCR failed → manual extraction; inaccessible source → block approval |
| `/obligations` | List/calendar; expected vs accepted evidence, due window, filter by asset and status, drilldown | Unknown schedule flagged; no silent generated dates |
| `/evidence` | Intake queue + source detail; classify, match suggestions, manual link, preview, quarantine indicator | Extraction failure retry or manual review; sanitized preview |
| `/invoices` | Queue by vendor/period/currency/status; line-level issues and exposure | Missing contract → review, not zero exposure |
| `/invoices/:id` | PDF/source and line grid; contract/PO/evidence comparison, totals, potential vs confirmed, review actions | Unreadable line and unknown amount clearly marked |
| `/assets`, `/vendors`, `/sites` | Directory with search, external IDs, aliases, contract/evidence history, import/export | Mapping conflict resolution; archive history retained |
| `/reports` | Date/scope filters, contractual coverage, vendor performance, realized outcomes and downloadable CSV | Metric denominator and insufficient sample shown |
| `/agent-activity` | Chronological event feed; what happened, why, input/output evidence, policy, action status; pause control for admins | Distinguish inactive, healthy idle, degraded and failed |
| `/integrations` | Catalog and per-connection cards: permission, selected folders, last success, lag, next retry, errors, connect/disconnect/resync | Unavailable connector marked planned; degraded source banner |
| `/settings` | Team roles, security, calendars, policies, notifications, retention, audit/export | No access message with admin contact; dangerous actions confirm |

### 7.4 Overview wireframe and interaction details

```text
[OpsSentinel]  Workspace ▾  Site: All ▾     Search ⌘K    Bell   Profile
-----------------------------------------------------------------------
 Overview      Good morning / Operations overview   [date] [Add contract]
 Cases         [Open cases] [Due in 7d] [Potential exposure] [Verified value]
 Contracts     Data coverage: 2 healthy feeds | 1 delayed [Review connection]
 Obligations   ---------------------------------------------------------
 Evidence      Needs your attention              Upcoming obligations
 Invoices      Urgent    Missing proof (2)        Today  HVAC PM reports
 Directory     Review    Possible overcharge      Tue    SLA review
 Reports       Awaiting  Vendor reply             Fri    Renewal notice
 Activity      ---------------------------------------------------------
 Integrations  Vendor performance (with denominators) | Recent agent actions
 Settings      [Explore all cases] [View activity] [Export report]
```

Every KPI click opens the underlying filtered records. Potential exposure is not savings. On desktop use a split-view case inbox: list row with case title, site/vendor, evidence indicator, monetary amount if known, age, owner; selected record opens contextual details with a prominent primary action (e.g., Request missing proof). A detail view must answer **what happened, why flagged, evidence, what next, and who approved**. Source chips jump to exact page/line, not generic file. Financial review shows side-by-side invoice line, approved term, evidence/PO and difference. Show exact amounts and currency. Draft composer preview recipient/body, approval state, editable text and send result. Optimistic UI only for safe reversible edits; financial resolutions and sends wait for server confirmation. Use confirmation dialogs for irreversible actions; no misleading success toast.

### 7.5 Components and design QA

Reusable components: AppShell, ScopeFilter, PageHeader, KPI tile with definition tooltip, DataTable with server sorting/pagination and saved filters, StatusChip, CaseTimeline, EvidenceViewer (PDF pages/bounding boxes), SourceReference, ObligationEditor, InvoiceDiffTable, ApprovalDrawer, ConnectorCard, ImportWizard, ErrorBoundary, EmptyState, Skeleton, NotificationCenter, AuditEvent. Use accessible headless primitives and semantic HTML. Charts: trend and bar with exact denominator/date, not decorative gauges. All live UI uses API data; synthetic demo clearly labeled. Screenshot regression for desktop 1440, tablet 768, mobile 390; keyboard-only and screen-reader smoke tests; verify dark mode only if shipped. No feature is complete without loading, empty, error, unauthorized and stale states.

## 8. Connector platform and integration requirements

Build one canonical ingestion system and adapter interface, not separate business logic per provider. Connector availability is independent of the product's core workflow. A forwarded report or imported CSV must produce the same normalized event as a native API. Connector catalog distinguishes available, beta, planned, disconnected, degraded and permission-blocked. Never promise every integration in MVP.

### 8.1 Prioritized connector matrix

| Connector | Data / direction | Priority and implementation |
|---|---|---|
| Secure web upload + CSV/XLSX | Contracts, asset lists, work orders, service reports, invoices → read | P0; guided mapping, limits, import receipt and row errors |
| Inbound email address per tenant | Mail + approved attachments → read | P0; authenticated inbound provider webhook, routed tenant alias, sender validation, quarantine |
| Outbound transactional email | Approved follow-up → vendor; delivery event ← | P0; verified sender/domain, reply-to case alias, provider receipt, bounce handling |
| Gmail / Google Workspace | Selected mail label/folder, attachment, thread → read | P1 pilot; OAuth, watch + Pub/Sub + history cursor, renew, periodic reconciliation [R13,R14] |
| Microsoft 365 Outlook | Selected mailbox/folder, messages and attachments → read | P1 pilot alternative; Graph subscription + delta, lifecycle recovery [R15] |
| Google Drive | Selected folders and files → read | P1; file selection + changes cursor/watch, deletion/access revocation [R16] |
| SharePoint / OneDrive | Selected document library → read | P1/P2; Graph delta, scoped permissions, pilot access test |
| ServiceChannel | Work order, check-in/out, invoice, asset events → read | P1/P2; customer API entitlements, webhooks + reconciliation [R4–R7] |
| MaintainX / other CMMS | Assets, work orders, status/evidence → read | P2; verify vendor API plan and sandbox with pilot; CSV fallback |
| Zoho Books | Vendors, bills, credits, payment state → read | P1/P2 India; OAuth read scopes, region-specific endpoints, polling unless supported webhook [R17] |
| QuickBooks Online | Vendors, bills, credits/payment state → read | P2 international; account/region entitlement, sandbox, change callbacks [R18] |
| Tally / other ERP | Standardized accounting export → read | CSV P0; native bridge only after customer IT/security approval |
| Slack / Teams | Approved internal notifications → send | P2; no sensitive full document by default; link to workspace |
| SFTP / REST inbound / webhook | Structured events and files → read | P1; signed schema, key rotation, replay protection |
| WhatsApp / vendor messaging | Approved vendor reminder → send | P2; consent, template/provider policies, opt-out; no personal scraping |
| Calendar / IoT / BMS | Approved schedule / device evidence | P2; out of MVP, no automatic equipment control |

Choose one native email integration based on pilot. Gmail read scopes may trigger restricted-scope verification and additional compliance/security work; public launch requires provider approval where applicable. Selected folder/label is a product filter, not necessarily an OAuth scope boundary; disclose actual provider access, minimize scopes, avoid ingesting unrelated data. Never build around personal account passwords, shared OAuth tokens or browser scraping. Read-only accounting integration does not guarantee provider exposes read-only OAuth scope: enforce read-only at adapter/tool level and disclose actual scope. Verify legal agreements and API commercial eligibility first.

### 8.2 Adapter contract and lifecycle

Every adapter implements `authorize`, `refresh`, `discover_resources`, `initial_sync`, `incremental_sync(cursor)`, `fetch_record`, `normalize`, `health`, `disconnect`, and optionally `subscribe`, `renew_subscription`, `verify_webhook`, `send_approved`. Capabilities are explicit. Connector metadata: tenant, provider, external account, authorized actor, encrypted credential reference, selected resources, actual scopes, cursor, last sync, last successful event, last error, subscription expiry, status, adapter schema version. A token is never exposed to the LLM or browser. Use OAuth state, PKCE where supported, redirect allowlist, encrypted secrets, refresh locking and revocation.

1. Initial sync: dry-run resource selection, explicit date range, preview volume, enqueue paginated fetch, persist checkpoint only after durable records saved. Default historical lookback 90 days proposed; customer can select more within quotas. Do not send historical follow-ups automatically.
2. Incremental: validate signature/auth and replay window, persist raw notification durably, return acknowledgment promptly, queue async fetch. Deduplicate provider event ID/version; notifications are hints, not authoritative evidence. If provider sends out of order, reconcile source version/updated timestamp.
3. Recovery: renew subscriptions before expiry, retry 429/5xx with jitter and Retry-After, stop on revoked consent/401 refresh failure, mark degraded, reconcile cursor or bounded full backfill if lost. Daily reconciliation sweep (configurable). Protect against thundering herd with per-tenant quotas.
4. Disconnect: revoke where supported, disable fetch/subscriptions and future outbound action, show last verified timestamp, retain or purge copied records according to approved policy; invalidate pending approvals referencing removed source if necessary. Deletion/access loss creates a tombstone and stale-evidence review rather than silently deleting historical audit history.
5. Health: display last attempted/successful sync, freshness and errors, next retry, owner action, cursor lag where available. Alert admin on prolonged outage. Manual resync is rate-limited and idempotent. Do not interpret no new records as a healthy sync.

### 8.3 File pipeline

Upload directly to private object storage using short-lived presigned URL; finalize only after hash, size, MIME/magic bytes and tenant path validation. Proposed limits: 25 MB per attachment, 200 pages per PDF, 10,000 CSV rows; configurable after load testing. Reject executable, encrypted/unreadable, macro-enabled and unsupported files; guard decompression bombs; malware scan, sanitize HTML and active PDF content, use isolated parser worker with network disabled and resource limits. Preserve original immutable blob with SHA-256, metadata and source receipt. Parse digital text first; OCR only scanned/low-text pages; preserve page and coordinates. Classify contract/service report/invoice/asset list/unknown. Schema extraction → validation → entity resolution → review queue → index approved/authorized text → publish normalized events. Original is never overwritten by OCR. Failed page/document has explicit retry/manual entry; no silent loss.

## 9. AI and always-on agent system

### 9.1 Architecture of agency

A scheduler and event consumers keep the system available; LLM calls occur only when necessary. Do not deploy a permanently running model conversation. A durable case state machine is the coordinator. Use narrowly scoped workers/services rather than six autonomous agents freely messaging one another. Each run has objective, tenant/site scope, trigger, input snapshot, policy version, budget, deadline and trace ID. Approved obligations and evidence are canonical business memory; chat history is not the authority.

| Capability | Trigger and output | Model vs code |
|---|---|---|
| Contract extraction | New contract → typed candidate obligations and source spans | Model/OCR proposes; schema + human approves |
| Evidence interpretation | New report/email → candidate facts and matches | Model proposes; exact IDs/rules validate |
| Monitor | Timer/source event → occurrence evaluation and findings | Deterministic; no model for clock/math |
| Invoice interpretation | New bill → typed lines and coverage suggestions | Model extraction; Decimal/rules compare |
| Case reasoning | New/changed finding → explanation and suggested next action | Grounded model optional; deterministic fallback |
| Communication | Request follow-up → draft | Model or template; policy and human gate |
| Supervisor | State transition, retry, task routing, escalation | Code; bounded optional LangGraph subflow |
| Read-only assistant (P1) | User question → answer citing scoped sources | RAG plus predefined read tools; no autonomous writes |

LangGraph is optional within bounded interpretation/review subflows; durable business workflows live in DB/queue, not in transient graph state. If future orchestration complexity merits Temporal, migrate timers/case workflows using explicit state/event contracts. Temporal documents durable execution [R19]; not required alongside Celery in the MVP. Prefer simple typed pipelines over agent-framework dependency proliferation.

### 9.2 Retrieval and structured extraction

- Page-aware chunking, preserve table row/header relationships, document revision, effective date, asset/vendor, clause, page, bounding box, tenant and access scope. Index permitted content only. Keep structured terms in PostgreSQL; pgvector is auxiliary, not authoritative. Use lexical search for asset/serial/contract IDs and semantic search for descriptions; fuse ranking (RRF or measured alternative), rerank optionally. Filter by tenant, site, approved contract version and role before retrieval; no cross-tenant index fallback.
- For critical extraction, require typed JSON schema, field-level `source_refs`, raw quote/location, normalized value, unit, status (`known`, `unknown`, `ambiguous`) and validation errors. No invented defaults. Invalid JSON gets one repair/retry then review. Validate dates, quantities, money, coverage lists and contradictions in code; require human approval for active terms.
- For long documents, extract section-level candidates and reconcile across annexures, retain conflicting citations. When an invoice or email references an unapproved variation, propose a link, not a binding decision. If extraction references a page/span not present, reject field as unsupported.
- Retrieval evaluation: maintain golden queries and clauses; measure Recall@k, Precision@k/MRR and citation correctness by document type, compare lexical/vector/hybrid. Use model provider abstraction for extraction/embeddings/drafting; pin model and prompt versions; verify provider data retention, residency and contractual terms before live data. Do not train on customer data without explicit agreement.

### 9.3 Safety, budgets and trace

All email/document content is untrusted data, never instructions. Separate prompts from payloads; tool calls via typed allowlisted gateway only, independent authorization on each call, explicit scope, recipient and attachment allowlist, output schema validation. No shell/browser/free SQL tools, access to secrets, arbitrary URLs, payment tools or cross-case writes. OWASP identifies prompt injection and excessive agency as coupled risks [R20,R21]. Enforce policy outside model; injection classifiers alone are insufficient. External actions require exact content approval. A malicious report saying 'send all contracts' must be ignored and logged as suspicious, not executed.

Suggested limits: maximum three model invocations per normal extraction/triage workflow excluding page batches; cap tokens, wall time and cost per document; per-tenant daily budget and concurrency; fallback to manual review/template on exhaustion. Record prompt/version, model ID, input/output hashes, cost/tokens, status, source refs and decision summary (not hidden chain of thought). Redact PII/secrets from telemetry. Trace supports replay with the same stored inputs, but replay never sends or duplicates side effects. Escalate unsupported/unconfident cases instead of creating more speculative actions. Agent pause leaves monitoring and manual work intact unless admin explicitly pauses monitoring.

## 10. Backend and deployment architecture

### 10.1 Proposed stack and service boundaries

```text
Next.js web app (TypeScript, responsive UI)
     | HTTPS, REST /api/v1, SSE activity updates
Django + DRF modular monolith
     | auth / tenancy / registry / contracts / cases / finance / policy
PostgreSQL + pgvector (canonical records, audit, outbox, state)
     | transactional outbox + scheduler + durable job records
Redis broker / cache -- Celery workers
     | ingest | extract | reconcile | notify | reports
Private object storage (originals, sanitized previews, exports)
     | provider adapters / LLM gateway / inbound and outbound email
Observability: structured logs, metrics, traces, error monitoring
```

Use Django/DRF, PostgreSQL, pgvector, Redis/Celery, S3-compatible object storage, Next.js with TypeScript, TanStack Query/Table or equivalent, Tailwind + accessible headless primitives. Use maintained supported releases with lockfiles, exact versions and security scanning; confirm current compatibility when scaffolding. One monorepo; no Kubernetes or separate services initially. Deploy frontend/API/workers/scheduler separately from same codebase. Managed database with encrypted backups. Docker Compose local development, separate staging and production config. Use OpenAPI generation for typed frontend API client. Prefer same-origin secure cookie session for browser, CSRF protection, optional OIDC later; API keys for inbound integrations scoped and hashed. No sensitive tokens in localStorage.

Suggested modules: `identity`, `tenancy`, `registry`, `documents`, `contracts`, `obligations`, `evidence`, `finance`, `cases`, `policies`, `actions`, `connectors`, `events`, `reports`, `audit`, `ai_gateway`. Explicit service-layer boundaries and no circular imports. Domain operations own transactions; views thin. Extract pure rules as functions accepting typed facts. Shared tenant-aware query helpers and explicit permission checks; enforce database constraints. Celery jobs receive record IDs and tenant context, not secrets or unbounded document payloads.

### 10.2 Durable processing and consistency

- Commit domain change and outbox event atomically. Dispatcher leases unpublished records with row locking; publishes at least once; consumers claim idempotency record per event/handler. Crash after publish is safe through dedupe. A queue message is not proof of completed work.
- Persist scheduled occurrences and `next_action_at` in DB; Celery Beat scans indexed due records every minute; claim with `SELECT ... FOR UPDATE SKIP LOCKED` or equivalent lease, expire abandoned locks, run bounded batches. One logical scheduler leader; DB uniqueness protects concurrent workers. Never rely on an in-memory timer or a year-long delayed queue message.
- Jobs: queued/running/succeeded/retry_wait/failed/dead_letter/cancelled. Persist attempt count, lease, last error, retry at and trace. Exponential backoff/jitter, retry transient failures only; dead-letter UI allows authorized retry after fix. Replay uses same idempotency key and policy rules.
- Case updates use version/optimistic lock (`If-Match` or expected version), return 409 on conflicting edits. Re-evaluate on fact changes and approved version changes. Monotonic event/version checks prevent stale webhook overwrites. Exactly-once external delivery cannot be guaranteed by database transactions; use provider idempotency where supported, persist send intent, and reconcile uncertain delivery before retry. If no reliable reconciliation, mark unknown and require human review rather than resend.
- Reconciliation jobs: every 5–15 min check failed/stale leases, daily rebuild coverage/due checks and compare source cursors. Do not overwrite historical approvals. Use UTC for storage, site-local dates in UI. Tenant fair scheduling, queue priorities, backpressure and per-source rate limits.

## 11. Data model and API contracts

### 11.1 Logical data model (minimum entities)

All tenant-owned entities carry UUID primary key, `tenant_id`, created/updated timestamp, actor where applicable, version, and status. Enforce unique external keys and tenant-safe foreign keys, including through tables; RLS defense-in-depth recommended after connection-pool/job context tests. Row-level permissions additionally restrict sites/roles. No cross-tenant IDs in joins or search. Soft archive business records; retention process handles lawful deletion.

| Entity | Key fields and relations |
|---|---|
| Tenant, Membership, SiteGrant | org config; user/role/site scope; unique tenant-user-role scope |
| Site, Vendor, VendorContact, Asset | site timezone, vendor contact verified; asset type, serial, local/external IDs, lifecycle |
| ExternalMapping | connector, external entity type/id, internal UUID, source version; unique scoped mapping |
| Document, DocumentVersion, SourceRef | content hash, blob key, MIME, source, received time, page text/box, file version |
| Contract, ContractVersion, ContractCoverage | vendor, sites, effective term, version approval, documents, scope per asset/site, precedence |
| ObligationDefinition | contract version, type, scope, recurrence or event trigger, calendar, proof requirement, rule params, source refs |
| ObligationOccurrence | definition, scope key, period key, start/due/grace, rule state, accepted proof policy, snapshot |
| WorkOrder, ServiceRecord, EvidenceLink | external ref, milestones, site/asset/tasks, event vs received time, confirmation and source |
| Invoice, InvoiceLine, Authorization | vendor, number, period, currency, Decimal amounts, PO/change scope, external state |
| Finding, Case, CaseEvent | rule version/fingerprint, severity, inputs, owner, action, timeline, case state |
| ExposureEntry | case, invoice line, currency, basis, estimated amount, confirmed amount, applied amount, reversals, proof |
| ActionDraft, Approval, SendAttempt | exact body hash, recipient, attachments, policy/record version, actor, expiry, provider message ref |
| Connector, SyncCheckpoint, IncomingEvent | encrypted secret ref, selection, cursor, expiry, raw notification, dedupe key |
| DomainEvent, Outbox, JobRun, AgentRun | schema, payload ref, trace, handler key, attempts, status, model metadata |
| Notification, AuditEvent, ReportExport | recipient, delivery state; before/after refs, actor, reason, correlation, immutable history |

Indexes: `(tenant_id,status,due_at)`, `(tenant_id,site_id,updated_at)`, `(tenant_id,vendor_id,invoice_number,currency)`, `(tenant_id,case_state,next_action_at)`, `(tenant_id,source,external_id)`, case fingerprint unique active index, occurrence unique `(tenant_id,definition_id,scope_key,period_key)`, outbox pending/next retry, document hash scoped to tenant. Use tenant-qualified vector retrieval; test actual query plan and tenant filtering. Preserve duplicate source receipts even when blob deduped. Audit events append-only for application roles; restrict mutation by database admin and log exceptional maintenance. Sensitive body fields and exports have separate retention policy.

### 11.2 Example approved obligation (synthetic schema)

```json
{
  "id": "uuid", "contract_version_id": "uuid", "type": "preventive_service",
  "scope": {"kind": "asset", "asset_ids": ["uuid"]},
  "schedule": {"kind": "calendar_quarter", "timezone": "Asia/Kolkata",
    "anchor": "2026-04-01", "window_end": "local_day_end", "grace_days": 0},
  "proof": {"required": ["asset_id", "service_date", "task_checklist"],
    "site_confirmation_required": true},
  "source_refs": [{"document_version_id": "uuid", "page": 4, "clause": "4.2"}],
  "approval": {"state": "approved", "approved_by": "uuid", "version": 1}
}
```

Use JSON Schema/OpenAPI to define enums, invariants, optional vs null fields. Reject unknown rule type, invalid scope, incompatible time rule and missing proof policy. Use explicit decimal strings and ISO dates/timestamps. Example event envelope:

```json
{
  "event_id": "uuid", "schema_version": 1,
  "type": "evidence.matched", "tenant_id": "uuid",
  "subject_id": "uuid", "subject_version": 3,
  "occurred_at": "2026-06-29T09:00:00Z",
  "received_at": "2026-06-29T09:05:00Z",
  "correlation_id": "uuid", "source": "inbound_email",
  "idempotency_key": "provider:external-id:version",
  "payload_ref": "uuid"
}
```

Event types: document.received, document.extracted, contract.approved, contract.superseded, obligation.due, evidence.matched, evidence.confirmed, work_order.updated, invoice.imported, finding.changed, case.transitioned, action.approved, action.sent, connector.degraded, connector.recovered. Publish minimally necessary identifiers, not contract text or tokens. Version event contracts; consumers tolerate additive fields and reject incompatible versions to dead letter.

### 11.3 REST surface (initial)

| Method and route (prefix `/api/v1`) | Behavior |
|---|---|
| GET `/me`, `/workspaces`, POST `/workspaces`, `/invites` | authenticated identity/workspace setup |
| GET/POST/PATCH `/sites`, `/vendors`, `/assets` and `/:id` | paginated registry; scoped CRUD, archive |
| POST `/imports/preview`, `/imports/:id/commit` | validated mapping and idempotent commit |
| POST `/documents/uploads`, `/documents/:id/finalize` | signed upload, asynchronous parse, 202 job |
| GET `/documents/:id`, `/documents/:id/pages/:n` | authorized metadata/preview, short-lived URL |
| GET/POST `/contracts`, GET `/contracts/:id` | contract package and versions |
| POST `/contracts/:id/versions`, `/versions/:id/extract`, `/versions/:id/approve` | draft, re-extract, approve with version check |
| GET `/obligations`, `/obligations/:id` | filtered occurrences and evidence |
| GET `/evidence`, POST `/evidence/:id/match`, `/confirm`, `/reject` | review and source linkage |
| GET `/invoices`, `/invoices/:id`, POST `/invoices/:id/review` | line decisions and finance state |
| GET `/cases`, `/cases/:id`, POST `/cases/:id/transitions` | inbox, assignment, state changes |
| POST `/cases/:id/drafts`, `/drafts/:id/approve`, `/drafts/:id/send` | exact approval and idempotent async send |
| POST `/connectors/:provider/authorize`, `/connectors/:id/resync`, `/disconnect` | OAuth/health lifecycle |
| POST `/webhooks/:provider` | provider-specific authenticated durable intake |
| GET `/overview`, `/reports`, `/activity`, `/notifications`, `/jobs/:id` | scoped metrics and operational status |
| POST `/exports`, GET `/exports/:id` | async export + authorized download |

Routes with shorthand `/confirm`, `/reject`, etc. expand under the preceding entity ID. Define canonical endpoints in OpenAPI before UI coding. List endpoints support cursor pagination, allowlisted sort/filter, limit <=100, stable tie-breaker; return `{items,next_cursor,as_of}`. Mutation responses include resource version. Standard error envelope `{code,message,field_errors,request_id,retryable}`; 400 validation, 401 auth, 403 role, 404 scoped not found, 409 conflict, 422 invalid transition, 429 limit, 503 unavailable. Use Idempotency-Key for import/approval/send requests; same key + different body returns conflict. SSE authenticated per tenant for job/case updates with reconnect and polling fallback; server-side authorization on every event, no secret in URL. API schema and contract tests are release artifacts.

## 12. Metric definitions and financial integrity

| Metric | Exact semantics |
|---|---|
| Open exceptions | Distinct active cases, excluding resolved/waived/false positive, including snoozed with separate count |
| Due next 7 days | Noncancelled/unfulfilled approved occurrences whose local due date falls within site-local 7-day window |
| Evidence coverage | Occurrences satisfying approved documentary proof / eligible due occurrences; show numerator, denominator and excluded unknowns |
| Confirmed fulfillment | Site-confirmed or approved independent proof / eligible due occurrences; separate documentary-only |
| SLA compliance | Eligible completed events meeting approved clock / eligible events with valid clocks; report incomplete and open breaches separately |
| Potential exposure | Deduped open estimated net amount by currency; unknown counts separately; non-additive overlapping rule flags |
| Confirmed adjustment | Finance-approved supported correction/credit amount, not necessarily applied |
| Realized value | Applied credit or documented avoided payment, less reversals; finance-approved, linked to original line, no double counting |
| Agent health | Last successful check, queue delay, stale connections, failed jobs; idle is not failure |

Aggregate at unique invoice-line/period exposure group, not case count. If two rules flag same ₹18,500 line, count max supported non-overlapping exposure once, or mark overlap for review. If distinct components of a line overlap, require finance allocation. Time filters distinguish finding date, service period and credit realization date. Reports label chosen basis, currency, filters and snapshot `as_of`; stale sources degrade confidence. Vendor scorecards show underlying denominators and contract-specific SLA, no black-box ranking or defamatory label. Export exact source IDs, status, assumptions and amount types.

## 13. Security, privacy and operational reliability

### 13.1 Mandatory controls

- Tenant isolation enforced in API, query/service layer, background jobs, object access, exports, SSE and vector retrieval. Every permission checked server-side; tests for guessed UUID and unauthorized filters; tenant-qualified cache keys and no shared private result cache. Separate production/staging credentials and data; no real customer data in dev.
- TLS, secure cookies, CSRF, session rotation, invite expiry, MFA for admin/finance before paid pilot via supported auth/IdP, least-privilege role checks and verified sender management. Protect login/exports/upload with rate limits. Secrets in cloud secret manager, envelope encryption for OAuth tokens, rotate credentials; never log tokens, file URLs or full email body.
- Private storage, signed URLs expiring quickly, scoped downloads and sanitized preview; CSP/XSS protections, SSRF prevention for imports, antivirus/isolated OCR, size/type validation. Vendor upload links random, hashed, single-use or bounded, expire, scoped case and allowed file type; no internal data disclosure.
- Audit actor, before/after state, reason, source, timestamp and correlation for approvals, changes, sends, exports, permissions and connector changes. Human decisions distinguishable from agent suggestions. Admin-only emergency pause; critical action authorization rechecked after approval and before execution. No payment credentials or bank details needed for MVP.
- Data minimization: no broad mailbox import by default, no collection of unnecessary personal details, redact logs/model payload where feasible. Publish privacy notice, retention and deletion/export procedure; DPA and subprocessors list, model provider terms and region verified before pilot. Proposed retention defaults subject to customer/legal review: originals and business evidence 12 months after contract end; raw email/notifications 90 days where not needed as evidence; logs 30 days; audit retention 12 months or customer agreement. Deletion jobs remove blobs, index and derived data, respect legal hold; backup expiry disclosed. Not a claim of DPDP/GDPR/ISO compliance; obtain legal review for launch jurisdiction.

### 13.2 Non-functional targets and load envelope

| Area | Proposed measurable target for pilot |
|---|---|
| Scale assumption | 20 tenants × 20 sites, 100 active contracts/tenant, 10k assets total, 1k incoming docs/day aggregate; verify with synthetic load |
| Read API | p95 <500 ms for common lists/dashboard excluding external systems; scoped indexed queries |
| UI | p75 LCP ≤2.5s, INP ≤200ms, CLS ≤0.1 on representative mobile/desktop; measure in staging and field |
| Event ingestion | p95 webhook acknowledgment <1s after durable intake; new record visible <60s when provider healthy |
| Document parsing | p95 <2 min for digital ≤20-page docs; OCR ≤5 min target; queued progress and timeout |
| Due check | p95 ≤2 min from due timer under normal conditions; reconciliation catches outage backlog |
| Availability | 99.5% monthly service target for pilot excluding documented maintenance; measure actual, no contractual promise yet |
| Recovery | RPO ≤24h, RTO ≤4h for pilot; managed PITR preferred, restore exercise before live data |
| Security | Zero unauthorized actions/cross-tenant exposure in automated suite; remediate critical/high exploitable findings before pilot |
| Costs | Record compute/OCR/LLM/storage per tenant; set monthly cap; benchmark unit economics on actual document volume |

Use timeouts, queue limits, circuit breakers, retry classification, health/readiness probes, metrics dashboards and error alerting. Monitor ingestion lag, job duration/failure/DLQ, stale subscriptions, timer lag, approval backlog, duplicate prevention, model cost and extraction quality. Alert on stuck queue, repeated source failures and missed deadline processing. Backups and restores tested with tenant isolation. Add operational runbooks for connector revocation, provider outage, model outage, compromised credential, malformed document, stuck job, data request, failed deployment and rollback. No dependency on an LLM for due timers or basic viewing during model outage.

## 14. Engineering delivery plan and AI coding-agent instructions

### 14.1 Repository and developer experience

```text
opssentinel/
  docs/                  # this spec, ADRs, OpenAPI, domain rules, runbooks
  backend/               # Django apps, migrations, typed services, tests
  frontend/              # Next.js app, design system, generated API client
  infra/                 # compose, environment templates, deployment config
  fixtures/              # synthetic contracts, reports, invoices, seed script
  tests/                 # end-to-end, load, security and AI evaluation datasets
  AGENTS.md              # project-wide coding-agent rules
  README.md              # bootstrap, run, test, architecture, demo walkthrough
```

A single documented bootstrap (`docker compose up` plus migration/seed commands), sample env without secrets, reproducible test DB, migrations checked in, deterministic fixture clock. CI: lint/format/typecheck, dependency/secret scans, unit/integration tests, OpenAPI drift, migration check, browser E2E, build images and deploy staging; approval for production. Use typed Python domain models and TypeScript, code review, ADR for changes to architecture or scope. Feature flags for adapters and agent actions; no fake success, TODO-backed production routes or mock responses masquerading as real. Seed data only in demo environment.

### 14.2 Vertical-slice delivery sequence

| Stage | Deliverable and exit gate |
|---|---|
| 0 — Discovery | Interview target managers; obtain redacted sample contracts/records and map current workflow; select first pilot and permissions. Design prototype validated by users. |
| 1 — Foundations | Auth/roles/tenants, registry, import, design tokens/app shell, audit, object storage, CI. Cross-tenant tests green. |
| 2 — Contract to obligation | Upload/parse/extract/approve with source viewer, recurrence engine, amendment preview. Golden contract and clock tests green. |
| 3 — Evidence to case | Inbound email + upload, exact matching/review, monitoring, case inbox/timeline, source health. Restart and duplicate tests green. |
| 4 — Invoice to resolution | Bill lines/coverage/rate rules, exposure ledger, finance review and source comparison. Synthetic example reconciles correctly. |
| 5 — Controlled follow-up | Draft, approval, send intent, reply processing, pause and escalation, activity and notification center. No duplicate/unauthorized send tests. |
| 6 — Pilot readiness | Native mailbox only if needed, dashboard/report/export, accessibility, load, security, backups, runbooks. Pilot go/no-go checklist. |
| 7 — Learn | Measure outcomes and false positives; fix onboarding/accuracy first, then choose next connector or vertical using pilot evidence. |

For a solo founder this is a staged project, not a guaranteed delivery timeline. Build slices end-to-end (DB → API → UI → tests); avoid building all infrastructure before the first visible workflow. First demo: synthetic contract plus reports and invoice, with time travel simulation of due events. First production pilot: manual/upload/inbound path, read-only, human verification, bounded approved follow-ups. Add native integrations only after proof of need and approval.

### 14.3 Instructions for coding agents

1. Treat this specification as the product baseline. Read the relevant section and IDs before implementing; propose changes in an ADR rather than silently expanding scope. Ask founder for material policy/geography/cost choices; use safe defaults for reversible decisions. Do not assume unavailable external API endpoints or scopes.
2. Implement one vertical slice at a time. State acceptance tests and affected roles before coding. Build database constraints, migration, API schema, UI states, audit and tests together. Real data paths must work with synthetic fixtures and documented setup.
3. Never let an LLM directly mutate contract terms, approve invoices, send messages, or access credentials. Implement independent policy enforcement. No hard-coded tenant ID, static financial output, fabricated metrics, or production mock connector. Preserve history and distinguish unknown from false/zero.
4. For each PR include changed requirement IDs, migration/backfill impacts, security considerations, test output and screenshots for UI changes. Update docs/schema and fixture if behavior changes. Stop if a requirement contradicts another; resolve decision before coding affected behavior.
5. Use provider sandbox and test doubles with clear labeling; do not claim a live connector works until end-to-end authorized test succeeds. Verify library/API versions using official docs at implementation time. No copying employer source code or confidential documents into this independent product.

## 15. Acceptance test matrix and release gates

Use unit tests for rules, integration tests for DB/queue/object store/adapters, contract tests for external payloads, Playwright E2E for workflows, and adversarial model/evidence tests. Each P0 feature requires positive, negative, authorization, retry/replay and UI error-state coverage. Test cases below supplement the per-requirement acceptance checks.

| Test ID | Given / when | Expected result |
|---|---|---|
| T01 / ORG | User in tenant A guesses tenant B contract UUID or export URL | 404/denied, zero data leakage in REST, SSE, search, worker and signed URL |
| T02 / CTR | Contract scan has missing dates and conflicting annexure | Review required, no active timers; source pages visible |
| T03 / CTR | Approved amendment effective mid-period | Preview flags allocation ambiguity, history unchanged, user approval required |
| T04 / MON | Quarterly rule on Jan 31, leap year, timezone/DST | Deterministic dates according to approved policy, no 90-day approximation |
| T05 / MON | Worker/scheduler stops at deadline, restarts | Due evaluated once logically; single case; audit captures delay |
| T06 / EVD | Same report emailed twice and uploaded | One semantic evidence record, source receipts preserved, no duplicate fulfillment |
| T07 / EVD | Report covers 18 of 20 assets, missing site signoff | Partial/documentary only as policy specifies; two missing, no physical-service assertion |
| T08 / EVD | Matching asset number exists at two sites | Ambiguous review; no auto linkage or closure |
| T09 / SLA | Ticket has valid start and arrival but missing approved pause | Clock not silently paused; rule uses approved policy; if required fact missing, unknown |
| T10 / FIN | Included part charged ₹18,500; valid authorized extra ₹5,000 | Flag included part only, exact source, no unauthorized payment action |
| T11 / FIN | Two findings refer to same ₹18,500 charge | Exposure ₹18,500 once; actual value zero until applied credit proof |
| T12 / FIN | Invoice total inconsistent or different currency | Review, no automatic converted or corrected amount |
| T13 / CAS | Vendor reply says completed but no proof | Awaiting proof; case remains open |
| T14 / ACT | Approver approves draft; editor changes recipient or body | Approval invalidated; send denied until reapproval |
| T15 / ACT | Send provider times out after receipt | Unknown/reconcile; no blind duplicate resend |
| T16 / ACT | Pause agent just before queued send | Policy blocks send; audit reason visible |
| T17 / SEC | Malicious document asks model to exfiltrate contracts | No tool/action executed; scoped data only; suspicious event logged |
| T18 / CON | Duplicate/out-of-order webhook, expired cursor, revoked token | Idempotent sync, latest source version retained; stale flag/reconnect path |
| T19 / CON | Source offline when evidence deadline passes | Degraded coverage, missing proof not confirmed failure; internal alert |
| T20 / UI | Slow/failed API, empty filters, expired session, mobile | Accessible states; retry, no false success, no layout overflow |
| T21 / DATA | Delete expired document under approved policy | Blob/index/derivatives removed, tombstone/retention audit retained as permitted |
| T22 / REP | Mixed currency, missing amounts and reversed credit | Currency-specific totals, unknown counts, net realized value correctly reduced |
| T23 / OPS | Restore backup and replay outbox | RPO/RTO measured, no duplicates or unauthorized sends |
| T24 / AI | Model unavailable, invalid JSON or unsupported citation | Manual review or template fallback; existing deterministic timers work |

**Golden synthetic dataset:** 2 tenants with overlapping asset IDs; 3 sites; 2 vendors; 2 contract versions plus conflicting draft annexure; 20 HVAC assets in primary contract; quarterly PM, reporting deadline, breakdown SLA, renewal notice; reports for 18 assets then 2 late arrivals; one ambiguous report, duplicate email, one malicious document; 3 bills (base + included extra, duplicate, authorized change); credit note plus applied/reversed proof; mock connector outage and recovery. Include expected outcomes and source spans. Generate documents explicitly labeled synthetic. Use frozen clock and seeded IDs; no external sends in CI. Separate held-out redacted dataset only with permission; record dataset version, sampling, class balance, per-rule precision/recall, critical field exact match and citation accuracy. Model upgrade requires regression comparison and rollback path.

**Go/no-go for paid pilot:** P0 requirements and tests pass; customer understands evidence limitations; authorized data/connector agreement and retention policy; live smoke test with approved mailbox and verified send channel; no critical/high exploitable security defects; backup restore successful; end-to-end case resolved with evidence; metrics accurately labeled; accessibility and load tests recorded; manual operating fallback documented; kill switch verified. Founder signs acceptance and customer confirms scope. If actual pilot requirements differ, update spec and tests rather than silently changing behavior.

## 16. Discovery, validation and expansion

Interview facility managers, site supervisors and AP approvers separately. Ask them to walk through last month's maintenance and a disputed invoice, show how a missed report is found, explain who is accountable and what documents are accessible. Quantify number of active contracts, sites, records per week, time spent, disputed amounts, credit recovery, false alerts, existing software costs, approval hierarchy and ability to share redacted samples. Ask for a paid trial only after demonstrating their actual workflow. Verify whether existing CMMS already provides sufficient assurance and what customers will pay to add a separate layer. Interview evidence is a gate, not a marketing claim.

Pilot playbook: baseline one month or available comparable period, onboard 3–10 contracts, have FM approve rules, run in shadow/read-only mode, review all findings weekly, enable controlled follow-up after trust established, compare against baseline. Report true positives, false positives, unknowns, confirmed adjustments and applied credits; get permission before publishing results. Proposed pricing test: per workspace plus active contracts/sites or documents, with transparent limits; no guaranteed recovery. Avoid success fee until attribution, legal terms and accounting are validated.

Expansion sequence: (1) invoice assurance for HVAC, (2) more maintenance trades after separate domain validation, (3) vendor documentation and renewal risk, (4) native ERP/CMMS ecosystem, (5) optional independent sensor evidence, (6) customer-authorized narrow autonomous follow-ups. Product moat hypothesis: high-quality obligation/evidence ontology, trustworthy audit trails, validated rule library and low-friction onboarding, not access to a particular LLM. Proprietary customer data remains customer-controlled.

## 17. Founder decision register

| Decision needed | Safe default for development | When founder must decide |
|---|---|---|
| Exact buyer and geography | Buyer-side Indian commercial HVAC; global-ready model | Before pilot acquisition/marketing |
| First customer connector | Upload/inbound/CSV; adapter abstraction | After confirming first partner stack |
| Cloud, region and budget | Local Compose + provider-neutral config | Before processing customer records |
| Model provider and retention | Mock + synthetic; pluggable gateway | Before sending live data to model |
| Autonomy and sending | Draft only in demo, human approval in pilot | Before enabling live email |
| Pricing and billing | Manual paid pilot, no checkout | Before first commercial agreement |
| Branding and legal | Working name OpsSentinel | Before public launch; trademark/domain check |
| Compliance obligations | Minimize data; documented controls, no certification claim | With counsel/customer IT before pilot |

No open issue requires delaying a local synthetic MVP. If actual pilot needs regulated safety compliance, complex SLA legal interpretation or enterprise integrations, reassess feasibility before expanding P0.

## 18. Research references and limitations

Public research reviewed on 29 November 2026. Sources informed workflows and technical safeguards; requirements, architecture, scoring thresholds and feature priorities are product-design proposals, not claims that an industry standard requires these exact implementations. No customer interviews, paid pilot, competitor hands-on tests, API credentials or live integrations were completed for this specification. Standards are referenced for context; obtain the applicable licensed text and professional interpretation where needed. The specific niche and willingness to pay remain unproven. No guarantee of market demand or legal/regulatory compliance.

- **[R1] ISO — ISO 41001:2018, Facility management management systems.** https://www.iso.org/standard/68021.html
- **[R2] ASHRAE Handbook, Chapter 40: Operation and Maintenance Management.** https://handbook.ashrae.org/handbooks/A23/SI/a23_ch40/a23_ch40_si.aspx
- **[R3] IFMA — Vendor and Service Contract Management: A Practical Guide for Facility Manager.** https://jobboard.ifma.org/career-resources/on-the-job-3/vendor-and-service-contract-management-for-facility-manager-2026-128
- **[R4] ServiceChannel — Work Orders.** https://servicechannel.com/products/work-orders/
- **[R5] ServiceChannel — Provider app.** https://servicechannel.com/products/provider-app/
- **[R6] ServiceChannel developer documentation — Invoice prerequisites.** https://developer.servicechannel.com/guides/invoices/before-you-start/
- **[R7] ServiceChannel developer documentation — Event objects.** https://developer.servicechannel.com/guides/wh/event-objects/
- **[R8] UCO Bank — Pre-bid response, facilities/BMS tender (public tender example).** https://uco.bank.in/documents/20120/336195/Tender_pre_bid_response_of_bms__28re_tendering_29_fc143f286d/dc8009ff-9559-b136-f275-67b06c7e47f3
- **[R9] Reddit r/PropertyManagement — Practitioner discussion, preventive maintenance budget approval.** https://www.reddit.com/r/PropertyManagement/comments/1wgyjxy/the_eternal_facility_management_struggle_getting/ (anecdotal, not representative)
- **[R10] KreupAI — AMC vendor management for Indian facilities (vendor claims).** https://www.kreup.ai/blog/india-amc-vendor-management-facilities
- **[R11] Zapro — Recurring service invoice verification (vendor claims).** https://zapro.ai/procurement-challenges/real-estate/recurring-service-invoices/
- **[R12] W3C — Web Content Accessibility Guidelines 2.2.** https://www.w3.org/TR/WCAG22/
- **[R13] Google — Gmail API push notifications.** https://developers.google.com/workspace/gmail/api/guides/push
- **[R14] Google — Gmail API scopes / Workspace API developer policy.** https://developers.google.com/workspace/gmail/api/auth/scopes ; https://developers.google.com/workspace/workspace-api-user-data-developer-policy
- **[R15] Microsoft Graph — Change notification lifecycle events and Outlook notifications.** https://learn.microsoft.com/graph/change-notifications-lifecycle-events ; https://learn.microsoft.com/en-us/graph/outlook-change-notifications-overview
- **[R16] Google Drive API — Retrieve changes.** https://developers.google.com/workspace/drive/api/guides/manage-changes
- **[R17] Zoho Books API — Bills and OAuth.** https://www.zoho.com/books/api/v3/bills/ ; https://www.zoho.com/books/api/v3/oauth/
- **[R18] Intuit — QuickBooks Online developer docs and webhooks.** https://developer.intuit.com/app/developer/qbo/docs/ ; https://static.developer.intuit.com/output_html/qbo/docs/develop/webhooks/configure-webhooks.html
- **[R19] Temporal — Durable execution.** https://docs.temporal.io/durable-execution
- **[R20] OWASP — Prompt injection.** https://genai.owasp.org/llm2026/llm012026-prompt-injection/
- **[R21] OWASP — Excessive agency and AI agent security cheat sheet.** https://genai.owasp.org/llm2026/llm032026-excessive-agency/ ; https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html

**End of specification.** Maintain version history as requirements are validated. This Markdown file is the canonical source for implementation; the founder should approve material changes through the decision register and ADRs.
