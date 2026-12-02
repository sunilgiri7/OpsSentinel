# ADR-0003: OpenAPI coverage for assurance endpoints

**Status:** Proposed · **Date:** 2026-11-30

`docs/api/workspaces.json` covers the foundation endpoints only. The assurance endpoints added in this slice use hand-written
TypeScript types in `frontend/lib/types.ts`. Before pilot, generate a complete OpenAPI document (either hand-maintained with a
contract test, or via DRF + drf-spectacular per ADR-0001) and replace `lib/types.ts` with generated types. Until then
`lib/types.ts` is the single place server response shapes are declared, and the golden API tests pin the behaviour.
