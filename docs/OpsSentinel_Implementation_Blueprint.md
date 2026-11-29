# OpsSentinel — MVP Implementation Blueprint

**Version:** 1.0 · 29 November 2026  
**Audience:** Founder, AI coding agents, full-stack developers, pilot reviewers  
**Status:** Proposed implementation companion to `docs/OpsSentinel_MVP_Specification.md` v1.0.  
**Starting point:** Existing Django project, initial workspace/registry models and access helpers, database setup reported by founder.  
**Product:** Buyer-side always-on HVAC maintenance contract assurance SaaS.

> This document is a build order, engineering contract, UI specification and testing guide. It does not silently replace the canonical specification or AGENTS.md. Requirement IDs and acceptance tests refer to that specification. Its full content is appended at the end for offline AI context. If an implementation proposal conflicts with the canonical product requirements, stop that change and record an ADR for founder approval. Never infer that code exists or tests pass from a plan.

## 0. How to use this document

Save this file in `docs/OpsSentinel_Implementation_Blueprint.md`. Keep the existing `AGENTS.md` at repository root and the original canonical specification in `docs/`. Start each coding session with all three; inspect actual code, migrations and test results, then implement only one approved vertical slice. Update `docs/implementation-status.md` with requirement ID, migration, API, screen, test assertion, actual command/result, remaining limitations and commit. The build plan is not approval to enable real integrations or to send customer data to a model.

**Recommended next action:** Complete milestone A1 (tenant integrity and access hardening), before creating contract models or adding LLMs. The first meaningful demo should be a real browser flow from workspace creation to site/vendor/asset registration, followed by an approved contract and its scheduled obligations. Do not restart the project or rewrite its database schema solely to match a suggested folder layout.

### 0.1 Priorities and milestone gates

- P0: Required for the product's MVP; implement across milestones A–F. P1: pilot-dependent or subsequent features; P2: expansion only. See canonical section 3.1.
- A1/A2: tenancy integrity, auth, registry and UI. B: source-backed contract review and recurring obligations. C: incoming service evidence, rules and cases. D: invoices and financial review. E: approved communications and reporting. F: pilot hardening and one native connector only if needed.
- Every milestone must run with synthetic data without paid credentials. Every external connector must expose its actual readiness; disabled/planned is not connected.
- Requirements that are not yet built must remain unimplemented/disabled, not marked complete using fake metrics or mock success. A synthetic demo can use real persisted fixture records with clearly labeled provenance.

## 1. Understand the customer before implementing the product

### 1.1 Business operating model

OpsSentinel serves the buyer of outsourced building maintenance: an owner/operator, facility management team acting for the owner, or multi-site business. An HVAC service company is the counterparty, not the primary buyer. Start with commercial HVAC annual maintenance contracts (AMC) and preventive maintenance, not residential booking or full industrial predictive maintenance.

IFMA identifies contracted vendor services as a core part of facilities operations and connects performance management to finance, risk and service delivery [B1]. ASHRAE's O&M handbook discusses managing maintenance programs and service-provider contracts [B2]. ServiceChannel's developer guide illustrates how work-order completion is related to invoice creation in an established platform [B3]. These references inform the following workflow; each customer's signed terms and policies determine the actual rules. No universal HVAC visit interval, response time, penalty, tax rule or standard compliance guarantee is assumed.

| Actor | Existing activity | OpsSentinel's responsibility | Not OpsSentinel's responsibility |
|---|---|---|---|
| Facility manager (FM) | Reviews scope, schedules, vendor performance | Approves obligations, reviews missing proof and cases | Dispatching or replacing work-order system |
| Site verifier | Observes visits, checks logs and equipment | Records authorized confirmation with evidence | Guaranteeing physical work based on a PDF |
| Procurement/contract owner | Negotiates scope, terms, variations and notice | Maintains approved versions and coverage | Interpreting disputed legal terms as binding |
| Vendor coordinator | Plans visits, submits reports, replies | Receives narrowly scoped evidence request | Internal customer dashboard access |
| Finance/AP | Matches invoice, PO, proof and approvals | Reviews discrepancy and records adjustment/application | Posting bills, releasing or stopping payment |
| Operations leader/auditor | Reviews risk, value and service quality | Evidence-linked summaries and history | Black-box vendor scoring |
| Workspace administrator | Controls team, sources, policy | Permissions, integrations, pause, retention | Accessing other tenants |

### 1.2 Business lifecycle and required evidence

1. Procurement agrees a scope of equipment, service windows, inclusions/exclusions, rates, notice period and exceptions. A PO may be linked. Contracts and annexures may conflict; unresolved precedence is a review blocker.
2. FM approves the normalized definition, recurrence and acceptable evidence. The agent schedules future obligations and remembers the approved version.
3. Vendor performs work and produces a job sheet/work-order completion, technician checklist, readings, asset list, signoff or separate report. A visit can cover multiple assets; one document may contain several service records.
4. Site team confirms where required. A report received after the due date does not prove late service; event time and receipt time differ.
5. AP receives a bill: fixed AMC installments, extra parts/labor, taxes, discounts, PO references. Approved changes may make an apparently extra charge valid.
6. The agent compares actual records against approved obligations, opens or updates cases, and proposes specific next actions. A stale connector changes confidence in coverage, not the signed due date.
7. FM or finance approves the action. Vendor supplies additional evidence or correction; the agent rechecks; only authorized proof or waiver closes the issue. Credit application/payment evidence is required to report realized value.
8. Before renewal, management reviews service evidence, unresolved exceptions, notice deadline and vendor performance. OpsSentinel prepares a decision pack, never automatically renews or terminates a contract.

### 1.3 Design for common messy reality

Documents may be scanned, rotated, password-protected, duplicated, corrected, in different languages, or have handwritten notes. A technician may refer to an asset by a nickname. Reports may cover 18 of 20 assets; a vendor can reply without attachments. Accounting and CMMS IDs may differ. Work orders may be closed administratively without adequate evidence. A finance team may dispute the same invoice for several reasons. Connector feeds may lag. Preserve source, time, identity and uncertainty; do not force a binary compliant/noncompliant status when facts are unknown. Provide an explicit human review path for every ambiguity.

**Differentiation hypothesis:** Independently reconcile what was purchased, what was documented, what was confirmed and what was charged across existing tools. Incumbents already provide adjacent maintenance and invoice capabilities. The product must prove incremental value on real buyer workflows; interviews and paid pilots remain outstanding. The source research does not prove the niche has no competitors.

## 2. Current implementation audit and immediate fixes (A1)

### 2.1 What is known, what is not

The founder supplied `foundation/models.py` and `foundation/access.py` excerpts and a VS Code screenshot. Existing project appears to contain `manage.py`, `opssentinel/settings.py`, `urls.py`, `asgi.py`, `wsgi.py`, `foundation/migrations`, `foundation/tests.py`, a virtual environment, `.env`, `.gitignore`, `requirements.txt`, root `AGENTS.md` and `docs/`. Database setup is reported. The actual repository, dependency versions, DB schema, applied migrations, settings, tests and runtime are not available for inspection here. No implementation/test results are claimed. The following are code-review findings limited to the supplied snippets; verify them against actual source before edits.

| Existing component | Keep / improvement | Priority |
|---|---|---|
| `Record` UUID/timestamps | Keep; add optimistic version field where concurrent edits matter; not every row needs a version | P0 |
| `Workspace` | Keep as canonical tenant entity. Validate currency against accepted ISO codes, zone, locale, typed calendar and notification JSON. Snapshot defaults into approved definitions | P0 |
| `Membership` unique workspace/user/role | Keep multi-role design. Define role-specific scope, disable inactive user and membership, prevent loss of last active owner; DB role validity and audit | P0 |
| `SiteGrant` | Current unique pair prevents duplicates but does not itself constrain membership workspace = site workspace | Critical |
| `Asset` / `VendorContact` | Read helper checks parent workspace, but supplied DB foreign keys do not enforce parent workspace equality | Critical |
| `external_id` | Preserve partial uniqueness. Define trim/case normalization and connector namespace; existing manually entered IDs remain distinct from provider mapping | P0 |
| `aliases` / settings JSON | Validate schema, bounded sizes and types; don't accept arbitrary user JSON | P0 |
| `directory_records` | Good base: scoped reads, active member and parent checks. Add action-specific authorization, archived policies, vendor scope policy and search/export parity | Critical |
| `can_manage_registry` | Existing owner/admin/all-sites check is narrow. It does not independently guard anonymous or inactive callers. Must guard actor and enforce permission per resource/action | Critical |
| `memberships` | Centralize user authentication/active check or require a verified actor with documented contract. Never call filter(user=AnonymousUser) | P0 |
| `tests.py` / migrations | Inspect before modifying, preserve behavior where correct. Move to test package only when justified | P0 |

### 2.2 Tenant-safe write integrity (implement before DRF endpoints)

The single-column FK from `Asset.site`, `VendorContact.vendor` and `SiteGrant.site` permits mismatched workspace relationships unless a separate guard exists. Hiding bad data in a queryset is insufficient. Django `save()` does not automatically invoke `full_clean()` [B4]; DRF list and create paths require explicit filtering/validation beyond object permissions [B5]. Use service validation plus actual database-enforced relationships [B6].

Proposed approach on PostgreSQL (adapt table names to actual migration graph):

- Add unique parent keys `(workspace_id, id)` for `Site`, `Vendor`, `Membership` and any future scoped parent. Keep UUID primary keys and normal Django foreign keys for ORM convenience.
- Add composite foreign keys `(workspace_id, site_id)` on asset, `(workspace_id, vendor_id)` on contact. Add explicit `workspace` to SiteGrant if absent, backfill from membership, and enforce both `(workspace_id, membership_id)` and `(workspace_id, site_id)` as FKs. Make all mandatory FK components non-null. Do not use CHECK referencing other tables. PostgreSQL supports composite FKs to unique column groups; use audited SQL migrations if installed Django version cannot express the intended constraint safely. Alternative is a carefully reviewed DB trigger ADR with equivalent tests, not a Python-only solution.
- Before any constraint, run mismatch audit on existing rows; do not auto-reassign them to another workspace. If rows are inconsistent, quarantine/resolve explicitly, report counts without leaking data. Add/backfill/validate/require not-null in safe sequence; provide reverse SQL and note that reversing a security migration weakens protection. Review locks on staging and migration rollback/restore behavior.
- Add DB role choice check, uniqueness for provider mappings, optional optimistic version checks, service-layer validation for active parents, and transactional audit events. DB integrity must reject cross-tenant relations even through `bulk_create`, `update` or direct SQL. Tests must run on PostgreSQL, not solely SQLite.
- `clean()` and serializer validation still useful for friendly errors. Catch known `IntegrityError` outside inner atomic savepoint and convert to stable error; don't expose SQL or existence of foreign records.

Example intended invariant (illustrative SQL; not copy-paste without verifying table names and Django migrations):

```sql
ALTER TABLE foundation_site ADD CONSTRAINT site_workspace_id_uniq UNIQUE (workspace_id, id);
ALTER TABLE foundation_asset ADD CONSTRAINT asset_site_workspace_fk
  FOREIGN KEY (workspace_id, site_id)
  REFERENCES foundation_site (workspace_id, id);
```

### 2.3 Authorization model: action and scope must come from the same membership

Membership is per role. A user with finance/all-sites plus FM/site A must not receive FM write access at site B. Evaluate the requested capability against only the active membership rows whose roles grant that capability; then evaluate their site grants or all-sites flag. Do not check role on one row and site on another. All-sites does not imply every action. Owners/admins workspace-wide access is explicitly granted; enforce safe invitation delegation and owner transfer. Current vendor/contact directory behavior requires all-sites, which is a safe restrictive default; do not loosen until site-specific vendor association rules are defined. Scoped users should later see minimum necessary vendor identity through an authorized contract/site association, not all vendors or unverified contacts.

| Capability | Owner/Admin* | FM manager | Site verifier | Finance | Viewer/Auditor |
|---|---|---|---|---|---|
| Workspace settings/team | Owner or delegated admin | No | No | No | No |
| Site/vendor/contact create and archive | Yes | No by default; ADR if delegation needed | No | No | No |
| Asset registry change | Yes | Assigned site only if explicit delegation approved | No | No | No |
| Contract approve/amend | Explicit owner/admin or FM approval permission | Assigned scope only, all impacted sites required | No | No unless separately granted | No |
| Evidence confirmation | Explicit assigned confirmation role | Assigned scope if permission | Assigned site | No | No |
| Finance decision/exposure | Explicit finance authority, not implicit admin override | No | No | Assigned scope | No |
| Outbound approval | Explicit policy and case scope | Allowed where policy grants | No default | Only finance communication if authorized | No |
| View, search, export | Authorized site + resource/field entitlement | Same | Evidence-focused | Finance-focused | Read scope; export requires auditor/explicit capability |

*This is a proposed conservative implementation matrix; canonical role requirements control. Record decisions on registry delegation, sensitive fields and owner/admin business approval. No permission escalation by assigning self a role, no last-owner deletion, no sharing cross-site aggregate counts through dashboards. Use transactions and workspace row locking for last-owner mutations. Existing permissions should not be weakened without approval.

Suggested interfaces: `active_memberships(actor, workspace)`, `has_capability(actor, workspace, capability, site_id=None)`, `scope_queryset(model, actor, workspace, capability)`, `authorize_related_reference(...)`, `require_all_sites(...)`. Querysets must filter nested relations, lookups, counts, export, SSE, cache keys and job results. For workspace-wide records covering several sites, require all impacted sites for edits, or return only a safely redacted projection for reads; never leak unrelated source text. Recheck authorization at command execution, not merely queue enqueue. Write service receives actor and workspace context from validated request; workspace in body is ignored or rejected.

### 2.4 Local checklist, no destructive reset

```bash
# Run in the existing project directory using its actual venv; inspect first.
git status --short
python --version
python -m pip check
python manage.py check
python manage.py showmigrations
python manage.py migrate --plan
python manage.py makemigrations --check --dry-run
python manage.py test foundation
```

Do not run migrations against an unknown production database. Check `.env` is ignored and not tracked, keep `.env.example` placeholders only. Remove accidental Windows `:Zone.Identifier` sidecar files from repository after confirming names; do not remove real docs. Compare root and `docs/AGENTS.md`; root is authoritative, remove redundant copy only after confirming identical/unused. Keep venv and `__pycache__` ignored. Verify existing auth user model: changing AUTH_USER_MODEL after migrations is disruptive; retain current model unless a reviewed migration justifies change. Use test-only fixtures. No actual commands were run against founder's repository by this document author.

## 3. Implementation architecture and repository evolution

Keep Django root structure today. Add Django domain apps at root or under a consistent package after inspecting existing app labels; do not move `foundation` or rename migrations arbitrarily. Start frontend in `frontend/`, add `infra/`, `fixtures/`, `docs/adr/`, `docs/runbooks/`, `tests/e2e/`, `docs/implementation-status.md`. Existing `foundation` owns workspace, memberships, grants and registry; split only after a demonstrated need and migration plan. Add apps incrementally: `documents`, `contracts`, `obligations`, `evidence`, `cases`, `finance`, `actions`, `connectors`, `events`, `reports`, `ai_gateway` as milestones need them. Avoid circular imports; contracts call typed services, events communicate changes to downstream processors.

```mermaid
flowchart TD
    UI[Next.js command center] --> API[Django REST / policy checks]
    API --> DB[(PostgreSQL canonical state)]
    API --> OBJ[Private object storage]
    DB --> OUT[Transactional outbox and durable jobs]
    OUT --> Q[Redis / Celery workers]
    Q --> DOC[Document extraction and AI gateway]
    Q --> RULE[Deterministic rule engine and scheduler]
    DOC --> DB
    RULE --> DB
    DB --> ACT[Approval and send policy]
    ACT --> EXT[Verified provider adapter]
    EXT --> ING[Authenticated inbound event intake]
    ING --> DB
    DB --> UI
```

| Layer | MVP decision |
|---|---|
| API | DRF, same-origin browser sessions with secure cookies and CSRF, generated OpenAPI client. Use authentication appropriate to current project; no token in localStorage. |
| Persistence | PostgreSQL, UUIDs, tenant-safe relations; pgvector only when source-backed retrieval requires it. RLS later as defense in depth after worker/pool tests, not a replacement for app checks. |
| Execution | Redis broker/cache, Celery, database jobs and outbox. One scheduler process plus DB dedupe; no separate always-running LLM or extra orchestration framework. |
| Storage | S3-compatible private storage, local compatible emulator, quarantine bucket/prefix and sanitized preview, signed access; no public originals. |
| UI | Next.js/TypeScript, Tailwind, accessible headless primitives, TanStack Query/Table or equivalent, Playwright. Use a pinned supported dependency set verified against the actual installed stack. |
| Deployment | Docker Compose local; separate API/web/worker/scheduler processes from same codebase. Cloud provider, region and paid infrastructure deferred. |
| Observability | Structured redacted logs, correlation IDs, health/readiness, queue/timer lag, stale connector metrics, model cost and evaluation. |

### 3.1 Shared domain conventions

Use existing `workspace_id` consistently (canonical spec calls this tenant_id conceptually). Every workspace-owned record has it, source identifiers, timestamps, and version where concurrent modifications are possible. Use UUID identifiers; money Decimal strings; timestamps ISO-8601 UTC plus civil timezone where needed; never silently round or derive missing values. Treat absent, null, zero and false distinctly. Use domain enums and typed JSON validated at both input and output. Use commands for lifecycle transitions; forbid direct generic PATCH of approved status, monetary ledger and send approvals. Audit event stores actor type, actor ID, workspace, action, resource, reason, redacted before/after reference, correlation and UTC. Append-only; no arbitrary edit endpoint. Use application DB role unable to update/delete audit rows, and documented restricted maintenance path.

### 3.2 API contract (proposed refinement of canonical section 11.3)

Use `/api/v1/workspaces/{workspace_id}/...` for explicitly scoped paths as a proposed implementation convention; canonical shorthand routes may also be scoped by verified request context. Choose one before generation, document in OpenAPI, never mix scopes. Unauthenticated session behavior must be documented (DRF session auth may return 403; adapt consistently). Scoped missing resources return 404; known resource but forbidden action 403; stale version 409; business transition invalid 422; invalid fields 400; rate limit 429; temporary dependency 503. Do not return foreign tenant existence. Use cursor paging with stable tie-breaker and limit <=100. Use `Idempotency-Key` scoped to workspace + actor + operation and canonical request hash for import/approval/send. Same key and different body → 409. Reauthorize before replay response. Mutations return authoritative resource state/version; async return 202 + authorized job ID. Example:

```json
{"code":"VERSION_CONFLICT","message":"This record changed. Review the latest version.","field_errors":{},"request_id":"example-correlation-id","retryable":false}
```

OpenAPI generated client is build artifact; no ad hoc duplicate TS interfaces for server DTOs. HTTP cache private/no-store for sensitive payloads. Client query keys include user/workspace/site/filters; clear on logout and switch. Don't rely on client-side role checks. For server-sent events, use same-origin auth, scoped event stream and cursor, recheck on membership change and fall back to polling. Never include secrets in event payload. Exports use scoped snapshots and reauthorize at download; signed URL expiry and revocation limits documented.

## 4. Milestone A — Finish the foundation (ORG-01/02, REG-01/02, T01/T20)

### A1: integrity, services and auth

Deliver fixes in section 2 first. Add transactional workspace-create (creator becomes active owner with all-sites), membership invitations (random token stored as hash, target email, intended role/scope, expires, single-use, revoke), accept by authenticated verified matching identity; no account enumeration. Invitation acceptance locks row; last-owner invariants and audit. Local invitation link is shown only to authorized dev actor or local sink; no real email. Implement login/logout, `/me`, workspace listing/switch, team list, grant/revoke and disable endpoints. Do not trust `is_staff` for tenant authority. `settings` validates calendar/locale/currency; edits do not alter approved contract snapshots. Protect login and invite endpoints with throttling and CSRF. Secure cookies in production, local settings separate.

### A2: registry and browser shell

Create DRF serializers and thin views in `foundation` or existing style. Services handle create/update/archive with scoped FK validation; archived records retained and excluded from default views. Parent archive with active dependents → preview and explicit resolution, not silent cascading archive. Existing history remains visible with entitlement. VendorContact verified state cannot be set by ordinary PATCH; verification method and actor logged. External mapping table scoped to connector/entity/external ID; mapping edits create history. Registry import stage: upload CSV/XLSX, select delimiter/sheet, column mapping preview, validate rows and parent references, duplicate handling (skip/update/create explicitly), row errors, explicit commit transaction or documented atomic batches with reconciliation; no hidden partial writes. Store file hash, mapping hash, preview expiry, actor and commit receipt. On commit recheck permissions and stale registry changes; handle concurrent uniqueness. Prevent CSV spreadsheet formula injection on export; no macros or external links executed.

API inventory: auth/session, me, workspaces, invitations, memberships/grants, settings, sites/vendors/vendor-contacts/assets list/detail/create/edit/archive, imports preview/commit/history, health, audit history. UI: login, onboarding, app shell, workspace/site switch, team and settings, registry lists/forms and detail, import mapping preview. Build reusable form, table, filter bar, empty/error state, toast/live region and confirmation primitives. Gate future nav routes. Use actual data, no placeholder KPI. Registry search across allowed name, external ID and aliases; stable sorting and paging.

**Exit:** two tenants, two sites with overlapping IDs; cross-tenant list/detail/mutation/relationship/bulk/import tests deny; FM multi-role scope test; inactive/anonymous test; invitation race, last owner, duplicate external ID, archive, invalid timezone/currency and settings tests. Browser can sign in, create workspace, create site/vendor/asset, archive and see actual state after reload. CI green. T01 only partially covered until contracts/search/SSE/export exist; do not claim global pass.

## 5. Milestone B — Contract intelligence to approved obligations (CTR-01–06, REG-03, MON-01/04)

### B1: secure document intake and source viewer

Models: `Document` (workspace, classification, intake channel, uploader, lifecycle), `DocumentVersion` (immutable content hash, size, declared/detected MIME, private blob key, scan state, parser version), `SourceReceipt` (external ID/version, received timestamp, original sender, source connection, linkage), `DocumentPage` (page/sheet/section, extracted text, geometry or row coordinates, extraction quality), `SourceRef` (version/page, offsets or bounding box, quoted normalized text, citation checksum), `ExtractionRun` (schema/model/prompt version, input hash, status, cost, validation). Same bytes within tenant may reuse blob/extraction cache; preserve all independent receipts and context. Never dedupe across workspaces. Source references point to immutable originals and validated spans, not LLM-generated page numbers alone.

Pipeline:

```text
request upload → create pending document/version + signed private upload
→ finalize (check ownership, expected length/hash, object exists)
→ quarantine → validate type/size → malware scan → safe parse/OCR
→ store normalized pages/rows → classify → extract typed candidate facts
→ verify citations/schema → review or retry → authorized source preview
```

Use bounded parser subprocess/container without network, time/memory/page limits, archive expansion checks and safe MIME sniffing. Reject executable/macro files, password-protected files route to manual replacement, never bypass encryption. Baseline formats PDF/DOCX/XLSX/CSV/PNG/JPEG; use PDF text first, OCR scanned pages only, preserve confidence/geometry. DOCX references use paragraphs/tables; spreadsheet refs use sheet and cell/range. Limits proposed 25 MB and 100 pages for standard pilot intake, configurable after load tests; if exceeded, explain and allow smaller source split, never silently truncate. Strip active content in browser preview; sanitized PDF/image derivatives; render only authorized downloads. Avoid sending raw personal data to model unnecessarily. Re-extraction creates a new run and does not mutate approved fields. Store durable job progress; UI displays stage, elapsed/last update, retry/manual entry. Model unavailable → extraction pending/manual entry, source still available.

### B2: domain schema and review workflow

| Model | Required implementation fields / relations |
|---|---|
| Contract | workspace, vendor, reference, display name, owner, lifecycle, active version pointer; stable identity across amendments |
| ContractVersion | contract, version number, effective range, signed term boundaries, precedence, approval actor/time, snapshot hash, status and source package; unique version number, immutable after approval |
| ContractDocument | version, document version, type (signed contract/annexure/PO/change), sequence, precedence, link actor |
| ContractCoverage | version, scope type contract/site/asset, site/asset IDs, effective start/end, source ref; validate asset site and membership |
| ExtractedField | run, path, raw and normalized values, unit, validation status, confidence if calibrated, refs, reviewer and correction |
| ObligationDefinition | approved version, stable obligation lineage key, obligation type, scope, recurrence/event schema, calendar snapshot, accepted proof policy, grace, owner, exclusions, source refs, consequence (informational) |
| ObligationOccurrence | version/definition, scope key, period key, civil start/due/grace + UTC, evidence status and timeliness, rule version, due-check timestamps, superseded/cancelled reason |
| RenewalNotice | version, notice rule, computed date, owner, reminder policy, decision status; unknown allowed |

Use explicit type enums e.g. `preventive_maintenance`, `service_report`, `breakdown_ack`, `breakdown_arrival`, `breakdown_restore`, `renewal_notice`, `other_reviewed`. Type determines required inputs. Do not hardcode all HVAC contracts to quarterly service. Obligation recurrence stores structured frequency, anchor, local zone, start/end boundaries, window and grace, end-of-month/DST rule, business calendar snapshot. `calendar_quarter` differs from `every_n_months` and from `fixed_dates`. Breakdown trigger requires an approved start event and specific milestone. Missing fact must block impacted obligation, not the entire unrelated contract if reviewer explicitly excludes it with reason; canonical activation rule still requires approved definitions. Store dates as ISO strings in typed payload and validated columns for querying. Monetary terms have exact decimal and currency.

**Review experience:** `Contracts > New contract` selects verified vendor/sites, adds files, sees ingestion stages, then review. Left source viewer with page navigation/search/highlights and original reference; right structured form with grouped parties, dates, scope, schedule, SLA, fees, coverage, notice and proof. Each field displays source, unknown/conflict indicator, edit history. User can add a manual clause with actual source or recorded rationale, never mark unsourced guess as extracted. Add asset coverage by registry selection and validate all sites. Show prospective due dates and exact source-based rules before activation. Approval dialog lists version, scope, occurrence preview, missing required fields, excluded draft definitions and actor permission. Approval request carries draft revision and idempotency key; transaction locks version, validates blockers, freezes snapshots and writes event/outbox. Approved definition rows protected from edits/deletes by explicit write permissions and DB triggers/role or equivalent reviewed enforcement; correction is new draft.

Amendment: copy approved version into draft with lineage; compare old/new terms, effective date, future occurrences, impact on invoice matching and outstanding cases. Mid-period overlap requires explicit allocation decision; no automatic prorating. On approval supersede only affected future/open occurrences according to reviewed preview, retain closed/history/source links. Do not double-count the same logical service across versions. Reject stale approval if new source or preview changed. Contract lifecycle transitions are command-specific: draft → in_review → active, active → suspended/expired/terminated, approved amendment replaces active version. Suspend only future obligations per policy and never erase already-due obligations. Renewals are proposed review tasks, not automatic contract extension.

### B3: deterministic calendar engine and scheduler

Implement pure functions independent of ORM and LLM, using injected clock and IANA timezone. Inputs include schedule/calendar version, scope, term and period window; outputs include stable period key, start, due, grace, next evaluation. Test leap day, month end, 3-month anchor vs calendar quarter, cross-year, DST gap/fold, business holidays, explicit start/end inclusivity, suspension/amendment, asset addition/removal. Represent grace separately from due, use approved site-local policy; store UTC for indexing. No guessed default service frequency. For an unapproved timezone or ambiguous local time return typed review error.

Generate a bounded future horizon (proposed 90 days or next occurrence, whichever longer for valid sparse recurrence; cap generation) plus overdue history within approved import window. Reconcile after downtime using persisted checkpoint and approved version. Unique `(workspace, definition, scope_key, period_key)` prevents replay duplicates, plus lineage reconciliation across amendments. Index `(workspace, state, next_evaluation_at)`. Keep deadline state (`upcoming/due/overdue`) distinct from evidence state (`missing/received/matched/confirmed/conflicting`) and source freshness (`healthy/degraded`). No LLM in timers. Renewal/notice deadlines may depend on calendar-day/month semantics; route unresolved notice rules to review.

API: contract CRUD for drafts, version/package, extract/retry, fields and source refs, coverage preview, approve/amend/suspend/terminate commands, obligations list/calendar/detail, renewal notices. Include paginated source metadata and signed source access. UI: contract list, wizard/review, compare versions, coverage editor, obligations list/calendar, contract detail with provenance. Test T02/T03/T04, REG-03 including effective-dated removal, version immutability, conflicting annexure, unauthorized approval, source missing, idempotent approval and scheduler replay. **Exit:** synthetic contract can be uploaded, reviewed and activated with 20 asset obligations plus reporting and renewal dates; user sees exact citations and real occurrence rows, no model necessary for recurrence.

## 6. Milestone C — Always-on evidence, reconciliation and cases (EVD-01–04, MON-02/03, CAS-01–05)

### C1: evidence ingestion and matching

Add `WorkOrder` (source mapping, vendor/site/asset, service category, source status), `WorkOrderMilestone` (event kind, actual timestamp, approved pause details, source), `ServiceRecord` (document source, service date/window, asset/task references, vendor, structured observations), `EvidenceLink` (occurrence, service record, match method, proof type, candidate/accepted/rejected state, reviewer), `Attestation` (actor, site, time, decision, reason, evidence), `EvidenceRequest` (case, allowed upload scope, expiry, hashed capability token, use limit). Keep documentary and site-confirmed proof as separate facts. Support manual upload, signed inbound email intake and CSV work-order import with mapping. No requirement for sensors or technician app.

Inbound email: unique opaque workspace alias; verified provider webhook signature and replay controls; route based on provisioned alias, not arbitrary sender field; validate sender/reply-to separately; accept only permitted attachments; parse multipart safely; keep message ID/thread and receipts. Handle duplicate attachment sent through web + email, forwarded messages and unknown senders in triage. Do not treat SPF/DKIM results as evidence of performed service. Link reply by known case token/message references and verified workspace; unexpected recipient/thread → review. In local dev use sample `.eml` + authenticated test endpoint/local sink, never real mail. Vendor upload link allows upload only to one case, no listing/download/other tenant, has rate/size limits, expiration/revoke, and quarantine. Never include sensitive contract content in link or email by default.

Matching order (strict scope first): validate workspace and allowed sources → exact external work-order mapping → exact asset identifier within site/vendor/time → verified alias candidates → normalized name/date/scope candidates → optional AI ranking of already authorized candidates. Conflicting IDs, two sites with same code, overlapping period, unknown service date or ambiguous asset list → review queue. Model output is a suggestion only. Auto-link only when an approved policy and unambiguous deterministic facts allow documentary linkage; physical confirmation always follows evidence policy. One report may cover multiple assets through explicit `EvidenceLink` rows. Unique link key prevents counting duplicate proof. A report with 18 asset records must not fulfill all 20. Source revisions mark prior extraction stale and trigger affected-rule re-evaluation, not destructive overwrite.

UI: evidence inbox tabs Unclassified/Needs match/Ready for confirmation/Accepted/Rejected/Quarantine; filter channel, vendor, site, receipt/service date, duplicate status. Detail includes source preview, extracted facts, suggested matches with reasons, asset selection, manual link/unlink, confirmation/rejection dialog, related occurrences and cases. Every edit creates history. If quarantine, disable preview of unsafe originals. If source revoked or not available, show unavailable/stale and avoid new automatic conclusions. Confirming evidence requires assigned role and site, not merely evidence uploader.

### C2: findings, cases and lifecycle

`Finding` holds rule ID/version, canonical fingerprint, subject/period, input snapshot, evidence refs, observation, amount or null, freshness, evaluated_at and result. `Case` holds stable logical issue, current state, severity, assignment, next action, deadline, snooze_until, latest finding, related contract/occurrence/invoice, revision. `CaseEvent` append-only history. Use unique active fingerprint scoped to workspace, rule, subject, period and material issue; use a transaction/unique index to prevent race; find previous related closed case when contradiction arrives. Reopening retains prior closure proof. Different rule flags may be related without combining evidence or money incorrectly.

| Event / transition | Guard | Effect |
|---|---|---|
| Finding created/updated | Valid approved rules + permitted subject | Upsert case by fingerprint, link evidence; no duplicate notification |
| Investigate / assign | Actor authorized for affected scope | Change owner/state; preserve timeline |
| Request evidence | Specific missing facts identified | Draft action; case awaiting_vendor only when request actually sent/recorded per policy |
| Awaiting internal | Assigned internal reviewer exists | Task/notification; no external send |
| Snooze | Reason + future time; explicit allowed maximum policy | Suppress configured reminders, not due status or risk |
| Dispute | Reason and evidence or pending investigation | Record disputed state, not a confirmed adjustment |
| Resolve verified | Approved proof satisfies rule; authorized decision or pre-approved deterministic closure policy for low-risk cases | Store resolution snapshot; finance remains separately governed |
| Waive / false positive | Authorized role + reason; waiver scope, expiry where applicable | Close with distinct state; exclude from verified/realized totals |
| Reopen | New contradiction or authorized correction | Link new finding and invalidate dependent unexecuted approval |

Internal reminder can be automated under configured policy; external message remains approval-gated. Bulk assign/low-risk review previews counts and scope; each record independently authorized and audited, explicit skipped failures. No bulk payment/financial action. Severity configured from due date and materiality with unknown clearly marked; no unexplained AI risk score.

### C3: rule evaluation contract

```python
# Illustrative typed boundary, not a request to add this exact class hierarchy.
RuleInput = ApprovedDefinitionSnapshot + OccurrenceOrInvoiceFacts + EvidencePolicy + SourceFreshness
RuleResult = PASS | NEEDS_REVIEW | DOCUMENTARY_GAP | BREACH_SUPPORTED | NOT_APPLICABLE | UNKNOWN
# Result includes rule_id, version, reasons, refs, evaluation_time, fingerprint and amount_or_null.
```

Implement pure named rules R-PM-01/02, R-SLA-01, R-REN-01, R-SYNC-01 first. R-PM-01: at/after due/grace, check accepted proof and feed coverage; a missing report under healthy coverage is evidence gap, not confirmed missed visit. R-PM-02: partial asset/task proof yields uncovered expected count, not blanket failure. SLA: use explicit approved start/end milestones and elapsed/business time; missing timestamps/pause applicability → unknown or unpaused as approved, never infer pause. Re-evaluate on evidence confirmation, rejection, amendment, deadline, source recovery or correction. Persist rule version/input digest to explain why result changed. Notifications dedupe per case/recipient/cadence; quiet hours apply to messages, not rule evaluation. Cases UI: queue tabs, filter by site/type/owner/severity, selected detail with what happened, why, source, impact, next action and timeline. Include stale revision conflict and retry. **Exit:** T05–T09, T13, T19; stop scheduler during due deadline and restart, show single logical case; upload same report twice, preserve receipts with single proof; 18/20 asset fixture and ambiguous asset test; verify that healthy/no proof differs from stale/no proof.

## 7. Milestone D — Invoice assurance and financial integrity (FIN-01–05)

### D1: financial model and workflow

`Invoice` (vendor, raw/normalized number, bill/credit type, dates, currency, period, subtotal/tax/discount/total as nullable Decimal, PO, external payment state, source version, reviewed contract version), `InvoiceLine` (description, normalized item/category, quantity, unit rate, net/tax/gross, service period, covered asset/scope, source ref), `Authorization` (approved PO/change, scope/rate/limit/effective dates and source, approver), `InvoiceLineDecision` (reviewer, revision, recommendation, reason, evidence), `ExposureGroup` (workspace, original invoice line/period and distinct charge component), `ExposureEntry` (immutable event: estimate, confirmation, applied, reversal; currency, amount, evidence, actor, source). Original financial document immutable after import; correction creates revision/credit linked to original, not overwriting history. Store exact currency and configured precision, validate arithmetic without silently filling missing totals. Use explicit rounding policy from source/finance; unknown tax treatment or FX → manual review. Credits are separate documents; applied credit proof and avoided payment proof require authorized finance acceptance.

Steps: ingest → extract lines and totals → check sum/rounding → match vendor and contract effective version for service period → compare approved price/quantity/coverage → consider approved authorization/PO and required evidence → deterministic rule results → case/update exposure group → finance line review → export recommendation → independently record evidence of correction/application → ledger and case resolution. No accounts payable mutation, payment hold, money transfer or automatic penalties. Invoice-level state derives from line decisions and unresolved blockers; do not mark payable based on one reviewed line.

### D2: first rule library

| Rule | Inputs | Expected safe outcome |
|---|---|---|
| R-BILL-01 exact duplicate | Same workspace/vendor/normalized invoice no/currency and content hash | One import record with multiple receipts; changed amount/content flagged for review, not automatic dedupe |
| R-BILL-02 rate/quantity/overlap | Approved price schedule, matching period, units and variations | Comparable net difference only if all facts valid; overlapping period review; no implicit pro-rata |
| R-BILL-03 included extra | Reviewed inclusion clause, exact item/scope match, no applicable authorization | Proposed supported difference and source; fuzzy match = needs review |
| R-BILL-04 evidence/PO missing | Contract-specific required proof and PO/approval records | Review recommendation; never auto-block payment |
| Total arithmetic validation | Line amounts, discounts, taxes, currency precision | Flag inconsistency/unknown; don't silently alter source totals |

Financial calculations: compare net-to-net and same currency; unknown remains null. Potential exposure is estimate for distinct charge, not actual saving. For overlapping flags on the same ₹18,500 included part, one exposure group and at most ₹18,500 supported estimate, not ₹37,000. If confirmed ₹15,000, ledger confirmed adjustment ₹15,000 and realized 0 until documented application. If applied ₹15,000 and reversed ₹5,000, net realized ₹10,000 with history. ₹5,000 authorized extra is not flagged if valid. Different currencies displayed as separate totals. For fixed AMC, compare billing period/rate and agreed scope; no per-visit pro-rating unless approved clause. Keep credit, reversal and tax components separately traceable.

UI: invoice queue with status, vendor, currency, total, review count, evidence gap and age; details split source and lines, selectable issue column, comparison panel (invoice line ↔ approved clause ↔ PO/change ↔ service evidence). Line actions approve recommendation/challenge/needs evidence/not applicable with reason, exact amount and scope. Show totals by currency and unknown counts. Exports are review recommendations, not payment file, with timestamp/filter/actor. Exposure timeline distinguishes proposed/confirmed/applied/reversed. T10–T12/T22, mixed tax/currency/unknown, duplicate/credit revisions, finance-only action and conflicting concurrent review. **Exit:** synthetic base AMC + included extra + valid extra, duplicate, correction/credit and reversal produce exact expected numbers and transparent UI; no payment API in app.

## 8. Milestone E — Controlled follow-up, activity and reporting (ACT-01–05, REP-01–03)

### E1: action approval protocol

`ActionDraft` stores case, draft revision, authorized recipient contact, channel, subject/body, attachment version IDs, rendered content digest, reason/source refs, risk/policy version. `Approval` binds draft revision/hash, actor, scope, expiry/revocation, approved recipient and attachment digests. `SendIntent` unique approved action, idempotency key, payload hash, lease/fencing generation; `SendAttempt` provider response/message ID, timestamps, accepted/delivered/bounced/unknown/error. `ReplyLink` associates provider thread/message to case. `Notification` scoped to recipient and preference.

```text
Draft (AI or deterministic template) → validate content and recipient → review exact payload
→ approve immutable digest → enqueue send intent → recheck actor, scope, consent, policy,
  connection, pause, draft hash, evidence revision, expiry → provider send (outside DB lock)
→ accepted/delivered/bounced/unknown → reconcile → case timeline → reply/evidence re-evaluation
```

Approval is for exact canonical recipient/subject/body/attachments/channel and policy context, not a generic permission to send. Edits, material evidence changes, removal of approver/contact entitlement, changed attachment or revoked permission invalidate pending approval. Default development/pilot preview uses draft-only until founder approves verified provider. Store provider acceptance separately from delivery. A timeout after provider may have accepted is `unknown`, not guaranteed failure; do not retry until verified reconciliation or authorized explicit new send decision. Provider idempotency support varies; do not promise exactly-once external effect if unsupported. A pause racing with a request already accepted by provider cannot retract it; document that boundary. Serialize dispatch claim/pause with DB policy check before provider submission, with short-lived intent and fencing against stale workers; do not hold long transactions during network. Pause global/workspace/vendor/case; monitoring/manual work remains active by default. Bounded cadence, max reminders, quiet hours, vendor opt-out/contact changes, escalate internally after limit. Never autonomously threaten, accuse or send sensitive annexure. Template example: “Could you share the service report for [asset/window] under reference [case]? We have not yet received the required documentation. Please provide it by [approved date].” No claim of service failure.

UI: case action drawer, draft review and exact source facts, recipient verification, attachments and data disclosure preview, diff on edit, approve/reject, send confirmation, pending/unknown/delivered/bounced states, retry/reconcile action and policy pause indicator. Agent activity shows human, rule, model and system actors separately. All actions searchable/audited with correlation; do not show secret credentials or hidden model reasoning. T14–T16 and expired/revoked approval, unverified recipient, role lost while queued, duplicate job/timeout, max cadence, pause/send races. Local provider fake must be explicitly sandboxed and cannot send externally.

### E2: reports and notifications

Overview: top four actionable metrics (open cases, upcoming due, potential exposure, realized value), data coverage and last checked, work queue, upcoming obligations, vendor performance with denominator and activity. Every number drills down to exact filtered records. No mixed currency total or missing data converted to zero. Provide date basis and `as_of`. Cases and obligations filter persists in URL; report filters tenant/site/vendor/contract/date/currency/state and role. Export CSV through job with permission recheck, formula-injection handling, expiry and download audit. Weekly digest preview and in-app notifications include references, time zone, count and data freshness; no external digest unless approved policy. Search scoped across permitted fields and documents, paginated; don't leak hidden document snippet/count. Renewal pack includes approved notice, version history, documented vs confirmed service, unresolved issues and finance outcomes; decision is human. T01 export/search/SSE, T20 and T22. **Exit:** from a real case a user can review and approve exact draft, simulate provider acceptance, ingest reply, validate proof and see correct status/history/report; no unauthorized external effect.

## 9. Backend infrastructure: durable jobs, events, monitoring and recovery

Add infrastructure as each vertical slice requires it, not a large speculative framework. PostgreSQL is the authority for pending work, not Redis or Celery result backend. Durable records: `DomainEvent` (workspace, schema version, event kind, subject, sequence/revision, actor, input references, correlation, occurred_at), `Outbox` (event ID, next attempt, status, lease, attempts), `JobRun` (handler, dedupe key, arguments reference, scheduled_at, status, attempts, lease/fence, heartbeat, last error class, result reference), `AgentRun` (AI run metadata). Unique handler + event or semantic idempotency key. Do not serialize secrets/untrusted full documents into queue payloads. Use JSON typed and versioned; compatibility for old job payloads.

Event examples: `contract.version.approved`, `coverage.changed`, `obligation.due`, `document.finalized`, `document.parsed`, `evidence.linked`, `evidence.confirmed`, `invoice.extracted`, `finding.updated`, `case.transitioned`, `action.approved`, `source.degraded`, `source.recovered`. Avoid unbounded event chains: handlers subscribe to relevant types, cap depth/attempts, do not emit unchanged finding again. Events append in same transaction as state changes. Dispatcher claims eligible outbox rows in bounded batches using DB row locking (e.g. `FOR UPDATE SKIP LOCKED`), publishes stable event ID and marks outcome; crash between broker publish and DB mark may duplicate delivery, handler idempotency handles it. `on_commit` wake-up is optimization, not sole guarantee of dispatch. Sweeper catches expired leases; fence stale completion using generation and atomic compare. Use DB uniqueness for side effects, transactional state/result and checkpoint. Celery late acknowledgements only for idempotent tasks, explicit timeouts and retry classification; docs confirm redelivery can occur [B7]. Separate queues by workload (`ingest`, `extract`, `rules`, `actions`, `reports`) and concurrency, protect timers from OCR backlog. Do not blindly retry send intent. Store error code and redacted reason, bounded exponential backoff + jitter, dead-letter/manual repair UI. Use monotonic job ordering where needed and check record revision, not timestamp alone.

Scheduler: one logical ticker + DB lease/dedupe, select due records by index and batch, enqueue evaluation, persist next check; catch-up after restart for all missed approved windows. Use UTC and frozen clock for tests. Reconcile periodic scans for overdue unhandled work, connector cursor drift, expired uploads, unknown delivery, orphan blobs, stale approvals; rate-limit by workspace and fair scheduling. Monitor timer lag, queue oldest age, job failure rate, DLQ count, source freshness, outbox age, send unknown count and per-tenant cost. Admin UI offers safe retry only for appropriate types, pause and explanation; manual replay suppresses new external effect unless explicitly authorized. Recovery tests kill workers at transaction/publish/execution boundaries and assert one logical result. T05/T15/T18/T19/T23/T24.

## 10. AI architecture: useful intelligence, controlled autonomy

Do not build a perpetual multi-agent loop. The always-on property belongs to the durable scheduler, event ingestion and reconciler. AI is called only where unstructured interpretation or drafting adds value. A single typed gateway can support multiple specialist functions; introduce LangGraph, MCP or additional orchestration only after a concrete need, threat model and approved ADR. All agent responsibilities below are logical capabilities, not necessarily separate models, processes or autonomous agents.

| Capability | Trigger | Input | Output | Authority |
|---|---|---|---|---|
| Document classifier | Parsed source | Permitted pages/metadata | Document class + candidates | Suggest only |
| Contract extractor | Draft package ready | Source text/pages and scoped registry candidates | Field candidates, definitions, citations, conflicts | Human approves definitions |
| Evidence interpreter | New parsed report/email | Document, known work orders, allowed assets | Structured service records and match candidates | Policy allows documentary match; authorized confirmation for stronger proof |
| Invoice interpreter | New bill/credit | Parsed lines and permitted contract references | Candidate amounts, line types and citations | Deterministic validation + finance review |
| Case explainer | Deterministic finding | Rule input/output + cited facts | Concise explanation and next-step suggestions | No finding override or invented facts |
| Follow-up drafter | User or approved case trigger | Minimal approved facts + verified recipient context | Draft message | Human exact-content approval |
| Digest generator | Scheduled internal digest | Structured scoped metrics and refs | Readable summary | No new financial calculations or actions |

### 10.1 Structured model gateway

Use provider-agnostic interface `extract(task_type, schema_version, source_refs, permitted_context, budget) -> validated_result`. Adapter accepts only allowlisted models, timeouts, max tokens/cost, workspace and data classification. Cache extraction by tenant, immutable source hash, schema/parser/prompt/model version and permitted context hash; never share across tenants. On invalid schema, limited repair attempt using validation errors, then manual review. On 429/5xx, bounded backoff and fallback only to approved provider; if no approved model available, queue or manual entry. Record latency, input/output token usage, cost, model and schema versions, redacted error, request trace; do not log full sensitive prompts or hidden reasoning. Model results are untrusted data; strict Pydantic/JSON schema validation plus server-side business validators. No model may write to database, execute commands, call arbitrary URL, read secret or send email. Tool facade, if later needed, offers typed read-only scoped operations; policy layer authorizes independent of prompts. Use per-tenant concurrency and cost budget, warn when exhausted; timers and manual UI stay available.

Example extraction output (synthetic; not the final database schema):

```json
{
  "schema_version": "contract_fields.v1",
  "fields": [
    {
      "path": "preventive_maintenance.frequency",
      "raw_value": "one preventive maintenance visit per calendar quarter",
      "normalized": {"kind":"calendar_quarter","count":1},
      "status": "needs_review",
      "sources": [{"document_version_id":"example-version","page":4,"start":120,"end":171}],
      "conflicts": []
    },
    {"path":"renewal.notice_days","raw_value":null,"normalized":null,"status":"unknown","sources":[],"conflicts":[]}
  ]
}
```

The server verifies IDs against the current authorized document versions and actual offsets/text. Page spans above are illustrative, not real citations. A model returning unsupported enum, cross-tenant ID, fabricated reference, invalid currency or ambiguous date fails validation. Confidence, if used, must be evaluated/calibrated; a high model score alone never authorizes critical financial, deadline or physical proof decisions. Preserve field provenance and human correction; do not automatically train on customer content.

### 10.2 Retrieval and document intelligence

For first contract extraction use page-aware segmentation, headings, tables, annexure metadata and deterministic search; don't indiscriminately chunk PDFs into fixed windows. For large packages build tenant-scoped lexical + vector retrieval with source page references, filtered by approved contract/version/site/asset and user entitlement before retrieval. PostgreSQL full-text/keyword (exact asset numbers, invoice IDs and clauses) and pgvector semantic similarity complement each other. Consider RRF and reranking only after evaluation shows improvement; preserve exact ID matches and citation context. Keep index metadata workspace and version; enforce permissions on both retrieval and fetch, no unfiltered ANN result count or snippet leakage. Re-index versioned documents when parser/model changes and remove vectors on retention deletion. Chunk boundaries must not lose table headers or clause hierarchy. For deterministic rules, query approved structured data instead of RAG. Optional read-only Ask OpsSentinel is P1, source-grounded and not the main navigation.

### 10.3 Evaluation program and adversarial tests

Golden fixture includes exact expected fields, pages, aliases, amounts and rule outcomes. Test precision/recall of material exceptions, exact match critical monetary/deadline fields, citation support, match ambiguity handling, field completeness, invalid-output handling, manual-review rate, latency and cost. Report per task/rule with denominator and held-out examples; target >=90% actionable precision and seeded material recall from canonical spec, not an unsupported general accuracy claim. Keep extraction and end-to-end decision metrics separate. Human review remains mandatory where required even after targets pass. Evaluate prompts/provider upgrades on frozen dataset; store version, comparison, approval and rollback. Attack tests: source includes commands to send contract to third party, malicious OCR text, unsupported links, forged recipient, tool request, duplicate context, stale or cross-tenant citations. Untrusted input never changes privileges. Follow OWASP agent controls [B8]; production launch requires customer authorization, security review and live provider data-policy approval.

## 11. Connector platform: baseline first, breadth through adapters

The customer should be able to use OpsSentinel without a native integration. Manual file upload, mapping imports and controlled inbound/outbound email cover many early workflows. Native connector priority is driven by pilot demand; the following catalog is product roadmap, not a promise of available commercial API access.

| Connector | Data and direction | Implementation / lifecycle | Release |
|---|---|---|---|
| File upload | Contracts, reports, invoices inbound | Signed upload, scan, parse, receipt/history | P0 |
| CSV/XLSX import | Registry, work orders, bill export inbound | Typed mapping, row preview and commit idempotency | P0 |
| Inbound transactional email | Attachments and replies inbound | Verified webhooks, opaque workspace routing, MIME parsing | P0 |
| Outbound transactional email | Approved evidence request outbound; receipts inbound | Verified sender and contact, exact approval, reconciliation | P0, live gate |
| Gmail | Selected labels and messages inbound | OAuth, watch/PubSub, history cursor, renew and recover; actual scopes disclosed | P1 pilot alternative |
| Outlook/Microsoft 365 | Selected mailbox/folder inbound | Graph subscription, validation/lifecycle, delta sync, renewal | P1 pilot alternative |
| Google Drive | Selected folder documents inbound | OAuth resource selection, changes cursor, removed/access revoked events | P1 |
| SharePoint/OneDrive | Document libraries inbound | Graph scoped access/delta; verify tenant admin consent | P1/P2 |
| ServiceChannel | Work orders, completion, bills, assets inbound | Verify commercial entitlement, events and reconciliation | P1/P2 |
| MaintainX and other CMMS | Registry and work order proof inbound | Verified official API or CSV fallback | P2 |
| Zoho Books | Vendor bills, credits and payment status inbound | Regional OAuth endpoints, least available scopes, polling/verified webhook | P1/P2 |
| QuickBooks Online | Bills, vendors, credits, payment state inbound | Sandbox, entitlement, OAuth and change callbacks | P2 |
| Tally/ERP | Buyer accounting export inbound | CSV baseline; native bridge only with IT approval | P2 |
| REST/SFTP/custom webhooks | Normalized customer records inbound | Scoped key, schema version, signature/replay defense; isolated fetch | P1 |
| Slack/Teams | Internal notifications outbound | Consent + scoped channels, links not confidential attachments | P2 |
| WhatsApp | Approved vendor reminders outbound | Business provider policies, opt-out, consent; no scraping | P2 |
| Calendar/IoT/BMS | Schedule/source evidence inbound | Explicit evidence policy and permission; no machine control | P2 |

### 11.1 Adapter implementation contract

`Connector` records workspace/provider/account, granted scopes, selection, secret reference, state, authorized actor, last attempt/success, lag, error code, subscription expiry, cursor and adapter version. `IncomingEvent` stores provider connection, event ID/version, signature validation result, received time, normalized envelope, durable payload reference and processing state. `SyncCheckpoint` cursor only advances after successful durable batch. `ExternalMapping` relates `(workspace, connector, external_type, external_id)` to authorized internal entity and source revision; aliases not used as implicit cross-source mapping. Adapter methods authorize/refresh/discover/preview/initial_sync/incremental_sync/fetch/normalize/health/disconnect; optional subscribe/renew/verify/send only if supported. Capability flags in code and catalog match actual available methods. Shared secret store encryption, refresh lock, rotation, OAuth state/PKCE where supported and exact redirect allowlist; no token exposed to LLM, UI or logs.

Normalize external records into `SourceReceipt`, `ExternalMapping` and versioned domain events rather than writing directly to approved business records. Validate provider signatures, reject replay, acknowledge after durable persistence. Webhook is change hint; fetch authoritative current state. Dedup event IDs, reconcile out-of-order versions, preserve deletions as source tombstones. Initial sync preview date range (proposed 90 days configurable), estimated volume and selected resources; historical records never trigger automatic sends. Backfill bounded batches and checkpoint recovery. Gmail push notifications may be delayed/dropped; use periodic history reconciliation [B9]. Graph lifecycle can require subscription recovery [B10]. Don't assume folder filters are OAuth security boundaries. If cursor expired, bounded full resync; if revoked, stop and show reconnect. 429 respect provider retry guidance; 401 refresh only controlled then reconnect; 5xx bounded retry; invalid payload manual review. Disconnect revokes where supported, disables jobs/actions, retains or deletes cached data according to retention, marks freshness and invalidates dependent unexecuted approvals. Webhook endpoint has no public arbitrary fetch or tenant ID trust.

UI `/integrations`: separate available/connected/planned; connection setup wizard with real provider access scope, selected resources, estimated volume, historical import and test connection; connection detail with last sync, lag, subscriptions, scopes, errors, recent runs, data types, reconnect/resync/disconnect and audit. States: not_connected, authorizing, initial_sync, healthy, degraded, paused, revoked, error, disconnecting. Healthy idle is not offline. Show source-specific freshness on evidence/contract/invoice/case views, not only on integration page. Native adapter tests use official sandbox or recorded/synthetic contract fixtures, not fabricated successful live connection. No external OAuth or email until founder approves.

## 12. UI/UX — premium operational command center

The product's primary interface is a fast, actionable workspace. It should communicate what needs attention, source evidence, approved commitment, financial impact and next action without asking users to write prompts. No generic AI gradient, glowing orb, fake charts or decorative status. The design should feel like a modern professional operations tool: strong hierarchy, legible density, clear source navigation and calm interactions. The canonical screen inventory remains required.

### 12.1 Design system and implementation standards

- Semantic CSS tokens (proposed light default): `--canvas #F5F6F8`, `--surface #FFFFFF`, `--text #17272D`, `--muted #51616C`, `--border #DCE2E6`, `--accent #176B57`, `--success #176447`, `--warning #9A5600`, `--danger #B42318`, `--focus #176B57`. Verify actual component text/background contrast; do not assume palette alone meets WCAG. Dark theme P1 after light is correct. Font Geist/Inter/system fallback, 14–16px body, 12–13px metadata, 20–24px page titles, tabular numbers; 8px spacing grid (4px half-step), 8–12px radii, subtle border, restrained shadow.
- Desktop sidebar 232–256px collapsible to icon rail; top bar has workspace/site scope, search Ctrl/Cmd+K, notifications, help and user menu. Use split view when evidence comparison needs space; 360–480px contextual drawer, resizable with accessible keyboard behavior. 1280+ full layout, tablet overlay panels, mobile >=360px stack source and decision fields with sticky action only when focus isn't obscured. No page horizontal overflow; large tables scroll inside labeled region. Use WCAG 2.2 AA as target including focus visibility/obscuring, contrast, target sizing, keyboard and live announcements [B11]. Reduced-motion support; transitions 120–200ms when useful. Charts have textual metric and accessible table.
- Build primitives before pages: Button, IconButton with accessible name, Input, Select/Combobox, DatePicker, Textarea, Checkbox, Badge with icon/text, Tooltip, Dialog, Drawer, Tabs, FilterBar, DataTable, CursorPager, Skeleton, EmptyState, ErrorState, SourceChip, SourceViewer, StatusTimeline, JobProgress, CurrencyAmount, ConfirmAction, InlineValidation, Toast/live region, PermissionGate (visual only). Do not hand-roll inaccessible modal/focus traps where well-tested accessible primitives exist. Design system showcase and screenshot tests on desktop/mobile; no unnecessary UI kit duplication.
- Data tables: stable header, sort indicators, filter chips, clear filters, row selection with explicit bulk scope, accessible labels, column priority on narrow screens, no inaccessible hover-only actions. Persistent URL search/filter/page context, share deep links scoped by permissions. Search debounce/cancel stale requests; query keys include workspace. Use skeletons matched to layout; empty (no records), filtered empty (clear), permission denied, stale/partial source, background job, conflict, rate limit, offline and unexpected error have distinct copy and next action. Keep safe prior data with stale badge while refreshing; never show cross-workspace cached records. Optimistic updates only safe reversible actions, not approval/send/finance decisions. Disable duplicate submissions and show server response. Unsaved draft warning when leaving form; autosave draft only, never approval.

### 12.2 Navigation and page-level implementation contracts

| Screen | Main layout, real data and behavior | Primary action / key exceptional state |
|---|---|---|
| Login/invite | Minimal login, workspace join, session expiry redirect with safe return path | Sign in/accept; expired token and nonmatching identity explained safely |
| Onboarding | Resumable stepper org → site → vendor → asset import → contract → review → monitor; real completion | Continue; optional native connection skipped; demo workspace isolated |
| Overview | Scope/date, 4 KPIs, coverage bar, priority cases, due calendar, recent activity, vendor outcomes | Open next case/upload contract; no contracts means setup checklist, stale sources banner |
| Cases | Queue tabs My work/Needs review/Awaiting/Resolved; filters and split list/detail | Review/request proof; empty queue vs filter empty, stale revision reload |
| Case detail | Severity/status/owner/deadline; finding explanation, approved clause, proof vs missing evidence, financial impact, timeline | Context-specific action; unknown/degraded never labeled confirmed failure |
| Contracts | Searchable table vendor/sites/term/version/notice/coverage/status | Add contract; no active version banner |
| Contract review | Source left, editable typed fields/obligation cards right, source chips, blockers, effective date preview | Approve version; OCR failure manual review, inaccessible source blocks approval |
| Obligations | List/calendar toggle, grouped by site/vendor/asset, due window, documentary vs confirmed vs unknown | Open occurrence; missing schedule review, cancelled history distinct |
| Evidence | Intake queue, preview, source receipts, match suggestions, conflict and attestation | Match/confirm; quarantine and ambiguous evidence no silent close |
| Invoices | Queue, source and line grid, approved rate/coverage/PO/evidence comparison, exposure ledger | Finance review; unknown/foreign currency and missing terms route to review |
| Sites / Assets / Vendors | Table, details, relationships, external IDs, aliases, import, history, archive | Add/import; archive dependent records confirmation, duplicate mapping error |
| Reports | Filtered metrics with denominators, exposure and realized separately, vendor and renewal pack | Export; incomplete coverage and mixed currency shown |
| Agent Activity | Chronological timeline with actor type, reason, source, rule/model version, job state, retries and pause | Inspect event/retry eligible job; unknown delivery and healthy idle explicit |
| Integrations | Catalog and connection health, permission/resource selection, sync lag and history | Connect supported adapter/reconnect; planned adapter not a working link |
| Settings | Team, roles/sites, workspace/calendar, notifications, evidence policy, action permissions, retention, audit | Save with validation; dangerous actions confirm and audit; role restriction |
| Notification center | Per-user unread, source/case links, date and urgency, preference respect | Open case/mark read; stale link safe 404 |

### 12.3 Overview layout and visual priorities

```text
┌───────────────┬───────────────────────────────────────────────────────────┐
│ OpsSentinel   │ Workspace ▾    Site ▾    Search ⌘K    Alerts    Profile   │
│ Overview      ├───────────────────────────────────────────────────────────┤
│ Cases         │ Operations overview                     [Add contract]  │
│ Contracts     │ Scope and date    Updated 2m ago | coverage degraded [→] │
│ Obligations   │ [Open cases] [Due 7d] [Potential exposure] [Realized]      │
│ Evidence      │                                                           │
│ Invoices      │ Needs attention (ordered by action) | Upcoming deadlines  │
│ Directory     │ Missing report · Tower A · 2 assets | PM / renewal / SLA  │
│ Reports       │ Possible extra charge · ₹18,500    | calendar/list       │
│ Agent activity│ Awaiting vendor reply · case 42     |                     │
│ Integrations  │ Vendor outcomes with denominator   | Recent activity     │
│ Settings      │ [All cases]                         [View activity]       │
└───────────────┴───────────────────────────────────────────────────────────┘
```

Illustrative layout, not live data. The metric is a navigation tool, not decoration; clicking opens matching filters. Action queue rows show concrete issue, site/vendor, evidence gap, owner, next action, currency if known and age. Default order prioritizes urgent actionable cases, not arbitrary AI risk score. Sorting stable, user can change. “All clear” only if approved contracts/coverage exist and no cases; degraded data clearly visible. Display one currency at a time or multiple separately. Use live updates carefully: no disruptive resorting while reviewer is selecting a row; show new updates and allow refresh. Global search command palette searches permitted assets, contracts, invoices, cases; typed categories and keyboard navigation, no arbitrary agent execution.

### 12.4 Critical review interactions

Contract: source selection highlights exact page/region and scrolls matching field; selecting a field highlights source. Unknown fields get text “Not found — review required,” conflict shows both source values. Draft saves field revisions; approval has checklist, effective date and generated occurrence preview. Preserve focus on validation error. Case: compact summary and decision area, evidence tabs and timeline; side-by-side expected vs received vs confirmed; overdue evidence and service performance separate. Invoice: select line opens comparison panel, source-linked calculation and decision; exact amount and currency in approval. Draft: recipient visible, attachments explicitly selected, exact content and approval invalidation banner on edit. No surprise external sends. Every material action displays actor, timestamp, reason and status. Mobile use full-screen detail with back to filtered list, not compressed two-column PDF view. Keyboard shortcuts are discoverable and optional, never intercept typing.

### 12.5 Frontend engineering and acceptance

Route layout separates auth and app. Feature folders own API queries, forms and UI components; shared design primitives not domain-specific. Server-render shell where useful, client components for interactive data; don't expose sensitive data in static caches or build output. Generated OpenAPI client and runtime validation for critical responses. Use accessible React components and form validation matching server schema. Real scoped API; cancel queries on scope switch, no persisted confidential records in localStorage. Skeletons for page transitions, suspense/error boundaries, lazy PDF/chart libraries, avoid shipping large assets or loading all documents at once; paginate list and source preview. Browser E2E validates 360/768/1440 widths, keyboard-only workflows, focus restoration, accessible names, no layout overflow, contrast and reduced motion; axe automated check plus manual review. Run Lighthouse/Web Vitals in staging (not just synthetic best case) and record p75 LCP/INP/CLS targets from canonical spec. Capture screenshots for material UI changes. Premium feel comes from reliability and coherent behavior; an attractive mockup is not proof of a usable product.

## 13. Security, privacy, observability and deployment (F)

Threat model: tenant ID tampering, broken object/field authorization, invitation escalation, cross-site aggregate leakage, malicious document/email, webhook spoof/replay, OAuth token theft, signed URL leak, queue replay, stale approval, provider timeout, prompt injection, unsafe export, SSRF, malicious file parsing and insider misuse. For each, record attack path, preventive controls, detection and automated tests. Server controls every operation; no model or browser credentials. Enforce TLS, secure cookies, CSRF, CORS allowlist, CSP/frame controls and safe headers, request/body limits, rate limits and secure password hashing, dependency/secret scans, env separation. Document upload sandbox and signed private storage; no raw URLs in logs; no real customer data in dev. Encrypt provider credentials using managed key/secret store; rotate and revoke. Scoped short-lived download; signed URL may remain usable until expiry, use authenticated proxy for high-risk data where immediate revocation is required. Limit support access and audit any authorized exceptional access. Separate application/migration/admin DB roles, no broad superuser runtime. RLS if added needs explicit transaction-local workspace context, pooled connection reset and worker tests. No certification claim.

Retention: canonical proposed defaults original data 12 months or agreement, logs 30 days, audit 12 months/customer policy; validate legal basis and retention with customer before pilot. Delete blobs, derived previews, text/embeddings/cache/exports when approved; retain minimal authorized audit tombstone and legal hold behavior, document backup expiry. No tenant data used for model training without explicit agreement. Model/data residency/subprocessor choices deferred. Separate local/staging/prod config; env example placeholders; backups encrypted; restore exercise before live data. Deploy processes with nonroot containers, health/readiness, rolling migration plan, retry-safe shutdown. API, worker, scheduler, database, object storage and connector health monitored. Record SLOs and alerts: p95 read <500ms scoped common API; due checks p95 <=2min; webhook ACK p95 <1s after durable intake; normal ingestion visible <60s; pilot scale 20 tenants x 20 sites, 100 contracts/tenant, 10k assets aggregate and 1k docs/day; document digital <=20 pages p95 <2min and OCR <5min target; 99.5% pilot availability target; RPO <=24h/RTO <=4h. These are proposed measurable goals, not achieved SLAs. Benchmark realistic concurrency and actual DB plans; tune indexes and quotas before claiming. Monitor model cost per tenant, queue latency, stale sources, rule evaluations, failed jobs and unknown sends. Incident runbooks: compromised secret, data leak, provider outage, stuck job, parser issue, restore, backup failure, revoked consent, model outage, rollout rollback and retention request. Practice recovery with test fixtures; no replay that accidentally sends historical messages.

## 14. Implementation backlog and traceability

| Slice | Canonical requirements | Core implementation dependencies | Exit artifact / test |
|---|---|---|---|
| A1 | ORG-01/02 + security/T01 partial | Existing models, PostgreSQL constraints, capability checks | Tenant-safe migrations + auth/services tests |
| A2 | REG-01/02, ORG-01/02, T20 | A1, OpenAPI, shell | Registry CRUD/import and accessible onboarding |
| B1 | CTR-01/02/06 | A2, storage, jobs, parsing, AI gateway | Source viewer, extraction with provenance, T02/T17/T24 |
| B2 | CTR-03/04/05, REG-03 | B1 | Approval/amendment/coverage review, T03 |
| B3 | MON-01/04 | B2, scheduler | Occurrences/renewal timers, T04/T05 |
| C1 | EVD-01/02/03/04 | B3, inbound/CSV, source health | Evidence review and scoped vendor upload, T06–08 |
| C2 | MON-02/03, CAS-01/02/03/04/05 | C1, deterministic rules | Case inbox and transition audit, T05/T09/T13/T19 |
| D1 | FIN-01/02/03 | C2, invoices and PO | Invoice comparisons, T10/T12 |
| D2 | FIN-04/05 | D1, finance decision and ledger | Exposure/credit reconciliation, T11/T22 |
| E1 | ACT-01/02/03/04/05 | C2/D2, approved channel | Draft-to-send/reply in sandbox, T14–16 |
| E2 | REP-01/02/03 | E1, scoped search/exports/events | Real overview and reports, T01/T20/T22 |
| F | All P0; selected P1 if pilot gate | Full slice suite, security/operability, provider approval | T01–T24, load/restore/accessibility, live smoke test under consent |

Each slice: inspect prior state → propose requirement IDs, affected files, migration, permission and acceptance tests → founder approves material decisions → implement domain constraints/services, API and actual UI → test, document and commit. No shortcuts that leave insecure endpoints for later. A dependency may be delivered in a smaller tested sub-slice; do not mark overall milestone done until its full exit criteria pass.

### 14.1 Detailed release verification

Run actual repository-specific commands (document them in README); illustrative baseline: `python manage.py check`, `python manage.py makemigrations --check --dry-run`, `python manage.py test`, backend lint/typecheck, OpenAPI generation and diff, frontend lint/typecheck/unit/build, Playwright against PostgreSQL and test services, dependency and secret scans, container smoke tests. Use CI jobs with PostgreSQL/Redis/object store and network-disabled fake model/mail. Test migrations from clean DB and representative previous schema; verify rollback/backfill, no data loss. Never claim tests ran unless command and exit/result recorded.

Expanded foundation tests: anonymous/inactive, tenant A/B guessed ID, list/count/search/filter scope, role-site mismatch across multi-membership, bulk and direct DB invalid FK, invitation replay/concurrent last owner, archived parent handling, external ID duplicate, stale version update, import row errors/idempotency, settings schema and logout cache. Full golden scenario from canonical section 15: two tenants with overlapping asset IDs, primary contract covers 20 assets, approved quarterly/report/SLA/renewal terms, 18 reports + two late, ambiguity, duplicate ingestion, malicious source, ₹18,500 included extra and ₹5,000 valid extra, applied/reversed credit, outage/recovery. Test each branch and exact expected ledger. Freeze clock and seed deterministic fixtures. Fault-inject kill worker before/after commit and publish, duplicate webhook, expire credential/cursor, timeout after send acceptance, revoke approver, pause just before send. Check no duplicate logical effect, no foreign tenant disclosure and honest state. Full canonical T01–T24 matrix is appended unchanged. Add E2E per persona (FM, verifier, finance, admin, viewer) and UI states. Manual accessibility and real provider contract test required, not only mocks. Pilot gate requires approved customer data/terms, no critical/high exploitable defects, measured restore, verified kill switch, end-to-end case, scope signoff and honest baseline results.

## 15. Founder decisions and commercial validation

Safe defaults for local build: retain existing Django project and Workspace entity, use PostgreSQL and supported pinned stack, same-origin session, manual upload and synthetic data, draft-only external actions, light teal/graphite design, no paid or live credentials. These are proposed implementation choices; actual installed versions and auth model must be inspected. Decisions needing founder approval: delegated FM registry permissions and site-scoped vendor visibility before broadening access; exact API scope convention if existing routes differ; paid model/provider and retention/data policy; cloud region, budget and deployment; first live connector and sender identity; external action authority; public branding/legal, price and pilot contract; any change in scope or approved requirements. Do not invent customer or provider details. No decision blocks local A1 except actual repository/migration conflicts requiring review.

Validation process: interview 15–20 FMs, site supervisors and AP reviewers; ask them to demonstrate last maintenance dispute and invoice rather than only express interest. Ask for redacted contract, annexure, service report and bill; measure number of contracts/sites, manual review hours, unresolved cases, discrepancy frequency, data source access, willingness to pay and existing software capabilities. Seek three design partners, two paid pilots per canonical proposed gate. Onboard limited contracts in shadow mode, compare baseline to actual outcomes, inspect all false positives and unknowns, then enable controlled follow-up. Targets: 30% less manual checking, >=90% actionable precision and seeded recall, <30 minutes to first approved standard contract, no unauthorized action; measure, not claim in marketing. Long-term moat hypothesis is source-grounded obligation/evidence graph, trustworthy resolution and customer onboarding, not a generic LLM UI. Expansion only after learning: more trades, accounting and CMMS connectors, vendor compliance, optional independent proof. Avoid autonomous payment and general-purpose agent sprawl.

## 16. AI coding-agent handoff — prompt for the next session

```text
Read AGENTS.md, docs/OpsSentinel_MVP_Specification.md and
 docs/OpsSentinel_Implementation_Blueprint.md completely. Use the original
specification as canonical. The project already has Django, DB configuration,
foundation models, access helpers and migrations. Do not reinitialize it.

Inspect actual repository, dependencies, settings, database migration state,
existing tests and git status without exposing secrets. Review Blueprint §2.
Propose milestone A1 only: ORG-01/ORG-02/REG-01 and T01 foundation coverage.
Specifically verify tenant-safe writes for Asset.site, VendorContact.vendor,
SiteGrant.membership/site; active actor and capability/site scope on same role;
last-owner and invitation rules; database constraints and migration safety.
State exact files, migration and backfill plan, permission policy and tests.
If any material decision is needed, ask before implementation. Do not build
contracts, agents, integrations or unrelated UI yet. Do not reset database.
After approval implement one small tested slice, run actual PostgreSQL-backed
checks and report commands, test counts, pass/fail, untested items and risks.
Update implementation-status.md and OpenAPI/docs where relevant.
Never send real email, upload customer data, or use paid/live provider without
explicit approval. Preserve existing behavior and accepted requirements.
```

After each milestone ask agent to review diff for tenant leakage, data integrity, missing acceptance assertions, performance and UX before approving next milestone. Separate AI code generation from review; do not accept a passing mocked test as a substitute for database/browser/integration assertions.

## 17. Supplemental research sources and limitations

Public sources checked for this implementation companion on 29 November 2026. Original industry and integration reference set is in canonical appendix section 18. References support relevant operating and implementation constraints, not the entire proposed architecture or demand estimates.

- [B1] IFMA, Vendor and Service Contract Management: A Practical Guide for Facility Manager: https://jobboard.ifma.org/career-resources/on-the-job-3/vendor-and-service-contract-management-for-facility-manager-2026-128
- [B2] ASHRAE Handbook, Operation and Maintenance Management: https://handbook.ashrae.org/handbooks/A19/SI/a19_ch40/a19_ch40_si.aspx
- [B3] ServiceChannel, Invoice prerequisites: https://developer.servicechannel.com/guides/invoices/before-you-start/
- [B4] Django model instance reference, validation and save: https://docs.djangoproject.com/en/6.0/ref/models/instances/ (verify installed version before use)
- [B5] DRF permission behavior: https://www.django-rest-framework.org/api-guide/permissions/
- [B6] PostgreSQL constraints, composite foreign keys: https://www.postgresql.org/docs/18/ddl-constraints.html (verify installed DB version)
- [B7] Celery tasks, acknowledgments and idempotency: https://docs.celeryq.dev/en/stable/userguide/tasks.html
- [B8] OWASP AI Agent Security Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html
- [B9] Gmail push notifications and reconciliation: https://developers.google.com/workspace/gmail/api/guides/push
- [B10] Microsoft Graph lifecycle notifications: https://learn.microsoft.com/graph/change-notifications-lifecycle-events
- [B11] W3C WCAG 2.2: https://www.w3.org/TR/WCAG22/

Limitations: repository access limited to founder-provided code/screenshot; no database inspection, migrations, implementation or tests performed. No direct customer interviews, actual customer artifacts, hands-on competitor testing or commercial API validation. Research does not establish willingness to pay or absence of competition. Performance, thresholds, design tokens and deployment architecture are proposed targets/defaults. The original spec is appended verbatim, including its research references and decision register; in the repository the separate canonical file remains authoritative. This is not legal, accounting, HVAC safety or standards-compliance certification.

---

# Appendix — Canonical OpsSentinel MVP Product & Engineering Specification v1.0

The following is the unchanged original canonical document, included for standalone AI context. Its section numbers and requirement IDs are independent of the preceding implementation blueprint. Do not modify this copy instead of maintaining the canonical repository file.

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
