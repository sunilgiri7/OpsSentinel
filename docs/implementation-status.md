# Implementation status

## A1 tenant integrity and registry authorization

The first A1 change covers parts of ORG-01, REG-01, and T01. Workspace role grants and registry relationships are the scope of this change. The auth and registry APIs and browser screens are pending.

- Migration `foundation.0002_tenant_integrity` checks existing assets, contacts, and grants for workspace mismatches. It aborts with aggregate counts if it finds any. It backfills valid grants from their memberships, makes the workspace required, and installs four PostgreSQL composite foreign keys and a role check.
- Run the migration during a maintenance window after checking the database and taking a backup. The audit locks the affected PostgreSQL tables against concurrent writes. Reversing to `foundation.0001_initial` removes the added keys, role check, and derived grant workspace column, weakening tenant write protection.
- Directory reads require an active user and membership, plus a site grant or workspace-wide scope. Vendor and contact reads require workspace-wide scope. Registry management requires an owner or admin role and workspace-wide scope on the same membership.
- `env/bin/python manage.py check` passed. `env/bin/python manage.py makemigrations --check --dry-run` found no model drift and warned that PostgreSQL was unavailable for migration history checks.
- `PYTHONPATH=/tmp env/bin/python manage.py test foundation --settings=opssentinel_foundation_test_settings` used temporary in-memory SQLite settings. Six tests passed and the PostgreSQL-only test was skipped. PostgreSQL 16 single-user smoke testing independently verified all four foreign key violations and removal of the keys by the reverse SQL.
- Full Django migration and test verification on PostgreSQL remains pending. The configured local database was unreachable and the workspace denied socket binding for an isolated PostgreSQL server. The configured database received no migrations.
- A1 still needs transactional workspace and owner management, invitations, audit, settings validation, and session endpoints. T01 also requires coverage for later contract, export, search, event, and worker paths.

Commit pending.

## A1 workspace and team lifecycle

ORG-01 now has session login/logout, workspace creation with an initial owner, listing/switching, scoped invitations, revocation, membership disabling and site grant replacement. An owner manages team access. Workspace owners and workspace-wide admins can update ORG-02 defaults. Each team mutation records its audit event in the same database transaction. Membership changes serialize on the workspace row. The new schema is additive. Reversing migration 0003 drops invitation, verification and team audit history.

The local workflow uses synthetic Django users. Create the accounts with the usual Django account administration tools, set unique email addresses, and attest a test recipient with `env/bin/python manage.py verify_demo_email USERNAME`. Fetch `GET /api/v1/me` for the CSRF token, send it as X-CSRFToken on POST with the browser session cookie, and use the rotated token returned by login. A workspace owner can create a local invitation and give the returned token to the synthetic recipient for the accept request. Tokens expire after seven days. A verified identity must match both the invitation and the current account email. The endpoint for issuing local tokens is disabled when DJANGO_DEBUG is false.

The session routes use the installed Django authentication and CSRF middleware. See [workspace OpenAPI](api/workspaces.json). DRF was unavailable in the local package environment. The A2 registry API, generated browser client, and application screens remain pending. The local email attestation command and per-process throttle are development facilities. A shared throttle, production identity verification and database-level audit immutability require further work before pilot use.

Verification used `env/bin/python manage.py test foundation --settings=opssentinel.test_settings` (13 passed, 3 PostgreSQL-specific tests skipped), `env/bin/python manage.py check` (passed), and `env/bin/python manage.py makemigrations --check --dry-run` (no drift). Running the suite with the project's PostgreSQL settings stopped during test database creation because the configured server was unreachable. The PostgreSQL CI workflow runs migrations and the full suite, including two concurrent invite acceptances and simultaneous owner removals. A successful hosted CI run is pending. No migration was applied to the configured database.

## A2 directory and imports

REG-01 adds site, vendor, contact, and asset list/detail/create/edit/archive endpoints. The workspace owner or workspace-wide admin can mutate records. Updates and archives check record versions under a workspace lock. Active child records block parent archival. Contact verification records the actor and method, and changes to the email or vendor clear verification. Provider mapping changes retain an audit event. Scoped exports select rows using the grant that authorizes export.

REG-02 adds CSV/XLSX preview, explicit mappings and duplicate policies, row errors, actor-owned history, and transactional commit. A committed import can be replayed with its original key. A stale preview fails the entire batch. Migration 0004 creates import records and 0005 creates source mappings and tenant keys. Neither migration rewrites existing registry data. Rollback removes the new tables and their history. The user reported the preceding migrations applied on their PostgreSQL installation.

The Next.js directory provides sign-in, workspace switching, registry forms, search, asset site filters, settings, team invitations, import preview and history. The browser uses the same-origin API proxy. Browser acceptance tests cover creating a workspace, site, vendor and asset, reloading, and archiving at three viewport sizes. See the root README for local bootstrap.

Foundation tests now live in the foundation/tests package. The isolated SQLite test run passed 23 out of 26 tests and skipped three PostgreSQL-only checks. Django system checks passed and the migration drift check detected no changes. The configured PostgreSQL connection failed during runserver startup. Local npm installation failed resolving registry.npmjs.org, so frontend build, type generation, browser tests, accessibility inspection, and screenshots still require verification. No hosted CI result was observed.

## B–E core assurance loop, AI gateway and command-center UI (30 November 2026)

Scope (requirement IDs): CTR-01 (partial: no malware scan/OCR), CTR-02, CTR-03, CTR-04, CTR-05, REG-03, MON-01..04 (SLA: elapsed hours only),
EVD-01..03, CAS-01..04, FIN-01..05, ACT-01..03 and ACT-05 (sandbox provider only), REP-01 and REP-03 (partial), T01, T03..T14, T16, T17, T20 (partial).
Not in scope yet: CTR-06, EVD-04, CAS-05, ACT-04, REP-02, connectors, retention (T21), restore drill (T23), T15 (no live provider), T18/T19 (no connectors).

New apps and migrations (all additive; no existing table rewritten):
- `activity` 0001 (DomainEvent, JobRun, AgentControl) and 0002 (PostgreSQL append-only trigger on DomainEvent).
- `documents` 0001 (Document, DocumentReceipt, DocumentPage). Blobs live under `PRIVATE_STORAGE_ROOT` (default `var/private`, git-ignored).
- `contracts` 0001–0002 and 0003 (PostgreSQL triggers: approved/superseded versions, their obligations and coverage cannot be updated or deleted).
- `assurance` 0001–0003 (WorkOrder, ServiceRecord, EvidenceLink, Authorization, Invoice, InvoiceLine, Case with partial unique active fingerprint, CaseEvent, ExposureEntry, ActionDraft, SendAttempt).
- `ai_gateway` 0001 (AgentRun metadata).
Rollback: reversing these migrations drops the new tables and their history; reversing contracts 0003 / activity 0002 removes database-enforced immutability.

Authorization: `foundation/capabilities.py` maps capabilities to roles and takes site scope from the same membership rows. Site-less (workspace-level)
records require workspace-wide scope. Finance decisions require the finance role (owners are not implicitly finance). Out-of-scope IDs return 404.

AI: LiteLLM gateway (ADR-0002) configured only by environment; key/provider validation and friendly errors; per-workspace daily budget; metadata-only
`AgentRun`; model output re-validated in code (verbatim citation check, typed re-parsing, draft policy screen). No model participates in deadlines, money or rules.
No model was called during development (no key configured); provider calls are covered with mocked `litellm.completion`.

Verification actually run:
- `manage.py check` — no issues. `makemigrations --check --dry-run` — no changes.
- `manage.py test foundation contracts assurance ai_gateway` on PostgreSQL 16 (Docker, pgvector image): **63 tests, OK**.
- Same suite with `--settings=opssentinel.test_settings` (SQLite): **63 tests, OK, 4 skipped** (PostgreSQL-only trigger/locking tests).
- `manage.py seed_demo` builds the golden synthetic scenario through the service layer; expected findings (R-PM-02 for HVAC-B07/B08, R-BILL-03 ₹18,500,
  no flag for the authorized ₹5,000 part, R-SLA-01 breach 3h30m and an "unknown" ticket, R-REN-01, R-BILL-01, R-BILL-04, R-PM-03) are asserted in `assurance/tests/test_golden.py`.
- Frontend: `npm run typecheck` clean; `npm run build` (Next 16.4.6) succeeds for 17 routes.
- Playwright (official 1.65.1 container against the running stack): **6/6 passed** — registry journey and golden assurance journey at 1440, 768 and 390 px.
  A scripted walkthrough of 30 screen/theme/viewport combinations reported zero console errors and zero horizontal page overflow.

Known limitations: no malware scanning or OCR (scanned PDFs route to manual entry); outbox rows are written but there is no dispatcher yet (re-evaluation
happens synchronously and in the sweep); search is substring-based; exports of new entities are client-side CSV only; OpenAPI covers foundation endpoints
only (ADR-0003); the `.github/workflows/foundation.yml` file is deleted in the working tree, so no CI ran. Nothing was committed.

## Customer team administration and environment-only AI (30 November 2026)

- ORG-01 extended: owners and workspace-wide administrators add people directly (roles + site scope + temporary password),
  edit access, reset passwords and remove people (`foundation/people.py`, `/api/v1/workspaces/{id}/people…`, `/team`).
  Guardrails: no owner changes by administrators, no self-editing by administrators, password resets only for accounts the
  workspace created and that belong to no other workspace, last-owner protection, team history events. First sign-in forces a
  password change (`AccountProfile.must_change_password`, `/api/v1/me/password`); Django password validators are now enabled.
  Migration `foundation.0006_account_profile` is additive.
- AI configuration is environment-only (ADR-0002 final update). `ai_gateway` migrations 0003–0004 created and then removed the
  short-lived in-app settings tables (no data was stored). `manage.py check_ai [--test]` verifies configuration, including Azure.
- Verification: backend suite 69 tests OK on PostgreSQL (includes cross-tenant password-reset and escalation tests); frontend
  typecheck and production build clean; Playwright suite at three viewports (see run below).

## Fee periods and weekly schedules (2 December 2026)

Found while testing a real-format contract (monthly ₹45,000 fee, weekly inspections):
- Contract fees can be monthly, quarterly or yearly (`fee_schedule[].period` ∈ calendar_month / calendar_quarter / annual).
  R-BILL-02 compares the billed contract fee with the approved fee × whole periods covered (e.g. a quarterly invoice under a
  monthly fee = 3 × monthly); partial periods are never pro-rated and route to review. Accepting an extracted monthly or
  quarterly fee updates the matching fee-schedule entry.
- New schedule kind `calendar_week` (ISO weeks, clipped to the term).
- Extraction: monthly fee term; weekly frequency; dates written "X through Y"; sentences re-joined across PDF line wraps;
  "Not found" terms no longer show page links.
- Verification: 77 backend tests OK on PostgreSQL (Docker); frontend typecheck clean; Docker images rebuilt
  (`docker compose up -d --build`), migrate exited 0, all services healthy.

## Invoice cases follow contract changes (2 December 2026)

- Open bills are re-checked by every monitoring sweep (each minute) and right after a contract version is approved, so cases
  created before a fee was approved close automatically ("Re-checked against the approved contract: this issue no longer applies").
- R-BILL-04 counts only visits whose deadline has passed; future visits are never "missing proof". A later sweep opens the case
  if the period ends without reports.
- Human decisions are sticky: a re-check never reopens a case a person resolved, waived or dismissed unless the findings change.
  Automatic (rule) closures release the fingerprint, so a recurring problem opens a new case.
- Approval is blocked when the accepted maintenance frequency contradicts the single preventive obligation's schedule; obligations
  can now be edited in a draft.
- Verification: 79 backend tests OK on PostgreSQL (incl. `assurance/tests/test_reevaluation.py`); frontend typecheck clean; Docker
  rebuilt (migrate exit 0). On the lavish-121 workspace the two stale invoice cases closed on the next sweep.

## Flow audit: dead ends and wrong results found by walking the product as a new customer (2 December 2026)

Found and fixed (each has an automated regression test in `assurance/tests/test_reevaluation.py`, `test_flows.py`, `documents/tests/`):
- **Mid-term upload flooded the customer with false alarms** (12 "no reports" issues for months never monitored). Approval now
  has "Start checking visits from" (`ContractVersion.monitoring_from`, default today); earlier visits are not generated.
- **Amendments duplicated visits** that already had reports (false "missing" issues). Amendments now keep visits with proof,
  never re-create a visit scheduled by an earlier version, and all versions of a contract are evaluated together.
  Late reports can still be matched to visits from superseded versions.
- **Duplicate and never-closing renewal issues** (one per contract version). Now one per contract; closes when the terms change.
- **Uploading a service report did not re-check issues** until the next minute. Now immediate.
- **Dead ends without a UI**: breakdown tickets (new Breakdowns page with response-time result), approved extras / POs
  (Invoices → Approved extras; re-checks bills at once), manual evidence linking, linking an invoice to one of several contracts
  (never guessed; one match auto-links), attaching a credit note as proof of recovered money, Excel annexures (.xlsx),
  owner-without-Finance-role guidance, unverified-contact guidance, no-vendors / no-equipment guidance, session-expiry redirect.
- **Wording**: "Cases" → "Issues" everywhere (UI, URLs, search, vendor emails, Ask); internal test IDs, "(s)" plurals, OCR and
  rule jargon removed; CSV report headers in plain words; invoice currency defaults to the workspace currency.
- **Tests never touch a live AI provider** (settings blank all AI variables when running `manage.py test`).
- Verification: 91 backend tests OK on PostgreSQL; frontend typecheck clean; Docker rebuilt, migrate exit 0 (`contracts.0004`);
  Playwright against the Docker stack at 1440/768/390 px.
Known limitation: each service-report upload runs a full workspace check synchronously (fast for pilot sizes; move to a queued
job before large workspaces).

## Work orders initial delivery

- Work orders replaces Breakdowns in the sidebar. The old route redirects to the new list.
  Search by reference, description or equipment, filter by site, and open a shareable detail page
  with the response deadline, vendor milestones, related issues and recent changes.
- Create and update are separate. Updates check the saved work order's site and revision.
  Duplicate vendor references return a conflict. Existing IDs, references and timestamps are retained.
- The list, detail and monitor share contract response evaluation (MON-03, T09).
  Overlapping contracts require review. Missing times remain unknown. Approved amendments apply
  from approval at the earliest, subject to contract and coverage dates.
- The save transaction records an audit event and rechecks only the affected order when monitoring
  is enabled. The periodic sweep reconciles changes over time. This increment needs no migration.

### Work orders: status, priority and verification (slice 2)
- Status (open, in progress, awaiting verification, verified, cancelled) follows the recorded times; verifying and
  cancelling are explicit actions with audit events. Verifying needs `evidence.confirm` at the site and never changes a
  recorded response result. Cancelling closes the order's automatic response issues; reopening restores them.
- Priority (low, normal, high, critical) is separate from the contract result.
- List: Needs attention / Open / All tabs with counts, search and site, vendor, status and priority filters kept in the
  URL. Detail: next step first, contract response, timeline with time taken against the limit, linked service reports
  (matched on vendor and work-order reference), issues and updates.
- Migration `assurance` 0004 adds the fields and backfills existing orders (restoration recorded: awaiting
  verification; any response recorded: in progress). Times, IDs and references are unchanged.
- Not yet: reviewed CSV import, "on hold",
  a connector. Priority does not yet change the contract deadline.

Verification: 100 Django tests on PostgreSQL, typecheck, and Chromium at 1440, 768 and 390 px (list, filters, detail,
verify and reopen, back navigation keeping filters, no horizontal overflow or console errors); 6/6 E2E.


### Invoice lines linked to work orders (slice 3)
- An invoice line may carry the vendor's work-order number (typed, or suggested by "Read invoice"). It links to a
  work order only on an exact vendor and reference match (case and spacing ignored, never a guess between several).
  A work order logged later picks up earlier lines. Migration `assurance` 0005 adds the two fields; existing
  lines and invoice duplicate-detection hashes are unchanged (a blank reference is excluded from the hash).
- The invoice line panel shows the work order's status, the vendor's response against the contract and whether the work
  was verified; a cancelled work order warns that the charge may not be valid. The work order lists its invoice lines.
  A work order at a site the viewer cannot see is never exposed (only the typed reference is shown).
- No new finding rules and no effect on payment decisions: this is evidence for the reviewer, not an automatic verdict.

### Overview: work orders (slice 4)
- Overview has a Work orders card: open, late-response and awaiting-verification counts (each links to the matching
  filtered list) and the four work orders that most need a person, with their next step. Counts and items are limited
  to the viewer's sites. Vendor performance counts work orders and ignores cancelled ones.
- Backend: `work_orders` block in `GET /workspaces/{id}/overview`; no migration.

- Remaining work includes contract selection for ambiguous matches, explicit verification states,
  evidence and invoice links, reviewed CSV import and a pilot-selected connector.
  See [work-order plan](OpsSentinel_Work_Order_Plan.md) and [API contract](api/work-orders.yaml).

Verification: all 97 Django tests passed on PostgreSQL. Django detected no migration drift,
OpenAPI type generation succeeded, and the frontend production build passed its TypeScript check.
Chromium at 1440, 768 and 390 px verified the legacy redirect, search, detail page, issue link,
edit form and page width with a synthetic ticket.
