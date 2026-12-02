# ADR-0001: Keep the existing JSON endpoint layer instead of adding DRF now

**Status:** Proposed (needs founder approval) · **Date:** 2026-11-30

## Context
The specification's default stack names Django REST Framework. Milestone A shipped without DRF (it was unavailable in the
earlier environment) using a small `foundation.session_api.endpoint` decorator that already provides the canonical error
envelope, CSRF/session auth, 401/403/404/409 mapping, throttling and cursor pagination. All new domain endpoints
(contracts, evidence, cases, invoices, actions, AI) follow the same pattern.

## Decision
Keep one consistent endpoint layer for the MVP. Do not mix DRF and the decorator. Revisit when we generate the full OpenAPI
document (ADR-0003): adopting DRF + drf-spectacular then is a mechanical change because services own all business logic and
views are thin.

## Consequences
+ One error/auth behaviour everywhere; no dual stack. − No automatic OpenAPI schema; serializers are hand-written dicts.
