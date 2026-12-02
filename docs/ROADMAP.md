# OpsSentinel — Product vision, current state and roadmap

**Date:** 30 November 2026 · **Companion to:** `OpsSentinel_MVP_Specification.md` (canonical) and `OpsSentinel_Implementation_Blueprint.md`.
This document does not change accepted requirements; scope changes go through the ADRs in `docs/adr/`.

## 1. End vision

> Know whether the services your business pays for are being delivered as agreed — before approving the bill, missing a deadline or renewing the contract.

OpsSentinel is an **independent assurance layer** for the buyer of outsourced facility maintenance. It sits on top of the
customer's existing CMMS, mailbox and accounting system and continuously reconciles four things that today live in
different places and nobody compares:

| What was purchased | What was documented | What was confirmed | What was charged |
|---|---|---|---|
| Approved, cited contract obligations | Vendor reports, job sheets, tickets | Site attestations | Invoice lines, credits, POs |

The north-star loop: **contract → approved obligations → always-on monitoring → evidence → explainable exception →
human-approved action → verified resolution → renewal intelligence.**

### Where this wins against incumbents (research summary)

ServiceChannel, Facilio, Corrigo and KreupAI FaciOS already market work-order and invoice matching; Facilio explicitly
advertises AI matching of invoice ↔ work order ↔ contract rates. Competing on "AI invoice matching" alone is a losing
position. OpsSentinel's defensible edge is narrower and deeper:

1. **Contract-cited, not rate-card-only.** Every finding links to the exact clause, page and quote that created the obligation.
2. **Evidence levels.** Documentary ≠ site-confirmed ≠ physical performance. A missing report is labelled a documentation gap, never an accusation.
3. **Honest money.** Potential ≠ confirmed ≠ realized. Realized value needs a credit note or payment proof; nothing is double-counted.
4. **No migration.** Works from upload, CSV and email forwarding on day one; native connectors are additive.
5. **Trustworthy autonomy.** Read and monitor automatically; every outbound message needs exact-content approval, with kill switches.

Buyers describe the problem as "value leakage" (vendor-published figures of 25 % contract value lost are unverified
marketing claims; we will measure our own pilot baselines instead). Human-in-the-loop research consistently shows
approval screens get rubber-stamped unless they show the action, evidence, risk and policy — which is how the case
and approval UI is designed.

## 2. What exists today (built in this repository)

| Area | Requirement IDs | Status | Notes |
|---|---|---|---|
| Workspaces, roles, site grants, invites | ORG-01, ORG-02 | Built (A1) | Composite tenant FKs, last-owner guard, audited team events |
| Registry + CSV/XLSX import | REG-01, REG-02 | Built (A2) | Archive-not-delete, versioned edits, idempotent all-or-nothing import |
| Capability authorization | §2.3 blueprint, T01 | Built | Role and site scope from the same membership; 404 outside scope |
| Secure document intake | CTR-01 (partial) | Built | Magic-byte sniffing, size/page limits, SHA-256 dedupe with per-receipt history, private storage. No malware scan / OCR yet |
| Contract extraction | CTR-02 | Built | Deterministic pattern extractor + LiteLLM model extractor with server-side citation verification |
| Contract review & approval | CTR-03, CTR-04 | Built | Source viewer with quote highlight, field accept/correct, blockers, preview, idempotent approval, **DB-trigger immutability**, amendments with mid-period guard |
| Coverage | REG-03 | Built | Effective-dated asset coverage |
| Recurrence engine | MON-01 | Built | Calendar quarter/month, every-N-months with month-end clamp, annual, fixed dates; DST-safe deadlines; unit-tested |
| Monitoring sweep | MON-02, MON-04 | Built | Idempotent sweep, durable JobRun, Celery Beat task + management command |
| SLA clocks | MON-03 | Built (elapsed hours) | Business-hour calendars intentionally not supported until approved |
| Evidence matching & attestation | EVD-01..03 | Built | Exact ID → alias → review; documentary vs site-confirmed; ambiguity never auto-closes |
| Cases | CAS-01..04 | Built | Fingerprint dedupe (partial unique index), guarded transitions, rule-verified auto-resolution, timeline |
| Invoice assurance | FIN-01..05 | Built | Arithmetic, duplicate, base-fee, included-part with authorization exceptions, proof-for-period; exposure ledger |
| Follow-ups | ACT-01..03, ACT-05 | Built (sandbox) | Template + AI drafts, exact-hash approval, edit invalidation, policy re-check, replay-safe send, kill switches |
| AI gateway | §9, §10.1 | Built | LiteLLM routing by `provider/model`, key/provider validation, friendly errors, budgets, AgentRun metadata |
| Overview, reports, activity, search | REP-01, REP-03 (partial) | Built | Denominators, per-currency ledger, vendor performance, labelled actor types, ⌘K search, grounded "Ask" |
| Command-center UI | §7 | Built | Light/dark, responsive 390–1440, keyboard (⌘K, ⌘J, /), loading/empty/error states, no page overflow |

## 3. Roadmap (vertical slices, in order)

Each slice ships DB → services → API → UI → tests → docs, per AGENTS.md.

### Slice F1 — Pilot hardening (next)
- Malware scanning and isolated parser worker (no network, resource limits); OCR for scanned pages (CTR-01).
- Duplicate/conflicting document detection and precedence decisions (CTR-06).
- Transactional outbox dispatcher + per-event idempotent consumers (event-driven re-evaluation instead of sweep-only).
- Server-side async exports with permission re-check, formula-injection guard and audited download (REP-01/03).
- Notification center and weekly digest preview (REP-02); quiet hours applied to notifications.
- OpenAPI document for every endpoint and a generated TypeScript client (ADR-0003).
- MFA for admin/finance via Django auth provider or OIDC; shared Redis rate limits.
- Retention jobs, legal hold and tombstones (T21); backup/restore drill (T23).

### Slice F2 — Inbound evidence at scale
- Per-workspace inbound email alias with a signed provider webhook, MIME parsing and quarantine (EVD-01).
- Scoped, expiring vendor upload links for a single case (EVD-04).
- CSV work-order import → WorkOrder milestones (SLA coverage without a CMMS integration).
- Source-freshness model per connector (R-SYNC-01: degraded coverage is never treated as a gap).

### Slice F3 — Controlled outbound
- Verified sender domain + transactional provider adapter behind the existing send-intent protocol (ACT-03), reconciliation of
  uncertain deliveries (T15), reply threading back to cases (ACT-04). **Founder decision required.**
- Optional P1 bounded reminder policy (max two reminders in seven days, then human escalation).

### Slice F4 — Intelligence depth
- Retrieval over approved contract text (pgvector + lexical, tenant-filtered) to power richer grounded Q&A with page citations.
- Evaluation harness: golden contracts and reports, per-field exact match, citation accuracy, per-rule precision/recall (≥ 90 % targets),
  model-upgrade regression gate.
- Renewal decision pack: performance by version, unresolved exceptions, confirmed value, notice deadline.

### Slice F5 — Native connectors (pilot-driven only)
Gmail *or* Outlook (one, read-only), then Drive/SharePoint, Zoho Books / QuickBooks read-only, ServiceChannel/MaintainX where the
customer holds API entitlement. Each connector reports real health; planned connectors stay labelled planned.

### Later (P2, only with pilot evidence)
More trades (elevators, DG sets, fire systems) after domain validation; Slack/Teams notifications; WhatsApp reminders with consent;
optional IoT/BMS evidence. Never: autonomous payments, automatic penalties, binding legal interpretation.

## 4. Pilot gates (from the specification)

- 15–20 buyer interviews; ≥ 3 design partners with redacted documents; ≥ 2 paid pilots before expansion.
- ≥ 90 % precision on actionable exceptions and ≥ 90 % recall on seeded material exceptions, reported per rule with sample size.
- Time to first approved contract < 30 minutes; 30 % less manual review time against a measured baseline.
- Zero unauthorized outbound actions and zero cross-tenant exposure in the automated suite.

## 5. Founder decisions still open

| Decision | Current safe default | Needed before |
|---|---|---|
| Model provider and data terms | Configurable via env; synthetic data only | Sending any customer document to a model |
| Outbound email provider and sender domain | Sandbox provider only | Any real vendor message |
| Hosting region and managed services | Local Docker Compose | Processing customer records |
| First native connector | Upload + CSV + (planned) inbound email | Pilot onboarding |
| Pricing and billing | Manual pilot invoicing | First commercial agreement |
| CI workflow | `.github/workflows/foundation.yml` is deleted in the working tree | Restore/extend it (see README) |
