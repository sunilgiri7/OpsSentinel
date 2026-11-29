# OpsSentinel — Coding agent instructions

The canonical product specification is `docs/OpsSentinel_MVP_Specification.md` (v1.0, 29 November 2026). Read it before making architecture or implementation decisions. If it is missing, ask for it. This file supplements, not replaces, that specification.

## Product goal

Build a buyer-side, always-on HVAC maintenance contract assurance SaaS. Turn approved contract terms into obligations; continuously reconcile service evidence and bills; create actionable cases; coordinate human-approved follow-ups; verify resolutions. Do not build a generic chatbot, full CMMS, autonomous payment system or predictive maintenance platform.

## Required implementation discipline

- Work in vertical slices, using the requirement IDs and acceptance tests in the specification. Start with the foundations (section 14), then contract-to-obligation, evidence-to-case, invoice-to-resolution, controlled follow-up, pilot hardening. Do not jump straight to autonomous agents or integrations.
- Before changing code, inspect the repository and existing tests. State the requirement IDs in scope, acceptance criteria, proposed files/migrations, permission model and any material decision needed. Preserve existing behavior unless explicitly changing it.
- Default stack: Django/DRF, PostgreSQL/pgvector, Redis/Celery, Next.js/TypeScript, private object storage. Pin compatible supported versions. Use a modular monolith, typed boundaries and generated API client. Do not introduce an extra orchestration framework or microservice unless justified by an ADR approved by the founder.
- Implement one end-to-end slice at a time: database constraints and migrations → domain services → API → frontend states → unit/integration/E2E tests → docs. Never mark incomplete or mocked paths as production-ready.
- Tenant/site/role authorization must be checked server-side for every API, object, job, export, search and event. Scope every query and cache key. Never hard-code tenant IDs. Test guessed IDs and cross-tenant queries.
- Approved contract versions are immutable. Store source references for extracted facts. Unknown is not zero or false. Do not treat a submitted report as physical proof; use the approved evidence policy. Use deterministic Decimal arithmetic, recurrence and SLA rules; the LLM interprets documents and proposes actions only.
- Use durable job records, transactional outbox, idempotency keys, retry leases, bounded backoff and reconciliation. A restart or duplicate webhook must not duplicate a case, occurrence or send. Never blindly retry uncertain external delivery.
- Treat all documents, emails and integration payloads as untrusted. The LLM has no direct credentials, arbitrary network access, write access or payment capability. External communication requires exact-content human approval by default, and policy validation immediately before sending. Never send real email during development/testing.
- Use real data paths with clearly labeled synthetic fixtures. Manual upload, inbound email and CSV are baseline connectors; native adapters need verified official API access, sandbox and consent. No scraping or invented API behavior. Keep the connector catalog honest.
- Build an accessible, responsive command-center UI with real API data, source-linked explanations, loading/empty/error/degraded/permission states and keyboard support. See section 7. Do not make chat the main navigation or introduce decorative dashboards unrelated to the next action.

## First task

Read sections 1–5, 7, 10–11, 13–15 and the founder decision register. Inspect any existing code. Then propose a small, executable foundation slice with repository setup, documented local bootstrap, tenant-scoped roles, site/vendor/asset registry, migrations, test fixtures, CI and accessible app shell. Include acceptance coverage for ORG-01, ORG-02, REG-01 and T01. Implement only that approved slice, run the tests and report actual results and limitations.

## Definition of done for each change

- Requirement IDs satisfied and explicit test assertions recorded.
- Migration and rollback/backfill impacts reviewed; no unresolved data-integrity or permission gaps.
- Relevant lint/typecheck/unit/integration/E2E tests run and results honestly reported.
- OpenAPI, docs, fixtures and UI states updated; screenshots for material UI changes.
- No secrets in code, no real customer data in development, no unauthorized external action.
- Unresolved blockers, assumptions and proposed ADRs recorded. Ask the founder about irreversible decisions: live data/model provider, hosting region, external send permissions, paid integrations, business/legal commitments and scope expansion.

Keep the canonical specification under `docs/` and this file at the repository root. Do not silently rewrite accepted requirements.
