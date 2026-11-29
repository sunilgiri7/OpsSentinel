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
