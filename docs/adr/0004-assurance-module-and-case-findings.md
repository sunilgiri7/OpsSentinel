# ADR-0004: One `assurance` app; the latest finding lives on the case

**Status:** Proposed · **Date:** 2026-11-30

The blueprint suggests separate apps for evidence, cases, finance and actions. They reference each other cyclically
(cases ↔ invoices ↔ exposure ↔ drafts), which would force awkward migration ordering. They are implemented as separate
modules inside one Django app (`assurance/evidence.py`, `cases.py`, `finance.py`, `actions.py`, `rules.py`, `monitor.py`)
with the pure rule library isolated from the ORM. Instead of a separate `Finding` table, the case stores the latest rule
evaluation (`rule`, `outcome`, `reasons`, `facts`, digest) and the append-only `CaseEvent` timeline records every change;
`DomainEvent` provides the workspace-wide audit trail. If per-evaluation history becomes necessary for analytics, add a
`Finding` table fed from the same `cases.upsert` call.
