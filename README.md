# OpsSentinel

Always-on contract assurance for facility maintenance: approved contract obligations, continuous evidence reconciliation,
invoice checks against approved terms, explainable cases and human-approved vendor follow-ups.

- Product baseline: [`docs/OpsSentinel_MVP_Specification.md`](docs/OpsSentinel_MVP_Specification.md)
- Vision, current state and roadmap: [`docs/ROADMAP.md`](docs/ROADMAP.md) · decisions: [`docs/adr/`](docs/adr/)
- Build status and test evidence: [`docs/implementation-status.md`](docs/implementation-status.md)

## Local bootstrap

With Docker and Compose v2.24+ running, start the entire stack from the repository root:

```sh
docker compose up --build -d
```

Open http://localhost:3000. Compose starts PostgreSQL, Redis, Django, Next.js, a Celery worker and one scheduler. The migration container exits successfully before Django and Celery start. Rebuild after code or dependency changes.

```sh
docker compose ps -a
docker compose logs -f backend worker beat
docker compose exec backend python manage.py seed_demo    # optional synthetic accounts and records
docker compose down                                      # retains the database and uploads
```

Defaults work without an env file. To customize settings, copy `.env.example` to `.env` before startup. Django listens on localhost:8000, PostgreSQL on localhost:55432 (override with `POSTGRES_HOST_PORT`), and Redis on localhost:6379. An existing database volume requires its original credentials. Uploads use the host directory `var/private`; set `PRIVATE_STORAGE_ROOT_HOST` to an absolute directory for an existing custom upload location.

### Running the app directly on the host

Requirements: Python 3.12, Node 22+, Docker.

```sh
cp .env.example .env                                  # placeholders only; never commit secrets
docker compose up -d postgres redis      # PostgreSQL 16 + pgvector on 127.0.0.1:55432, Redis on 6379
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo                  # optional labelled synthetic workspace
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

In a second terminal:

```sh
cd frontend && npm install && npm run dev             # http://localhost:3000 (proxies /api/v1 to Django)
```

Sign in as `demo` / `demo-synthetic-only` (owner + finance, all sites) or `verifier` / `demo-synthetic-only`
(site verifier, Tower A only) to see role and site scoping. Every seeded record is marked synthetic.

### Always-on monitoring

The deterministic monitor is idempotent and can run three ways:

```sh
.venv/bin/python manage.py run_monitor                          # once, all workspaces
.venv/bin/celery -A opssentinel worker -l info                  # worker
.venv/bin/celery -A opssentinel beat -l info                    # schedules a sweep every 60 s
```

The UI also offers **Run check now** to owners/admins. Sweeps are recorded as durable `JobRun` rows (Agent activity page).

### AI service (configured by the OpsSentinel team in `.env`)

AI is included in the service; customers never configure it and there is no AI setting in the app. Example for Azure OpenAI:

```sh
OPSSENTINEL_LLM_MODEL=azure/<deployment-name>
OPSSENTINEL_LLM_API_KEY=<azure-openai-key>
OPSSENTINEL_LLM_API_BASE=https://<resource-name>.openai.azure.com
```

Other routes work the same way (`anthropic/claude-sonnet-5-5`, `openai/gpt-5`, `gemini/gemini-2.5-pro`, `azure_ai/<model>`,
`ollama/llama3.1`). With Docker, apply environment changes using `docker compose up -d` and verify with
`docker compose exec backend python manage.py check_ai --test`. For host development, restart the API and run `.venv/bin/python manage.py check_ai --test`: it prints the active configuration
with the key masked, explains any problem, and makes one test call. Without AI, everything else keeps working.

### Customer team administration

Each customer's owners and administrators manage their own people on the **Team** page: add a person with one or more roles
and site access (a temporary password is shown once and must be changed at first sign-in), edit access, reset passwords and
remove people. Administrators cannot create or change owners or edit their own access; passwords can be reset only for
accounts that customer created and that belong to no other customer; the last owner cannot be removed.

Outbound email is **sandbox only**: approved sends are recorded locally and never delivered.

## Tests

```sh
.venv/bin/python manage.py test foundation contracts assurance ai_gateway                 # PostgreSQL (triggers, locking)
.venv/bin/python manage.py test foundation contracts assurance ai_gateway --settings=opssentinel.test_settings   # portable SQLite
cd frontend && npm run typecheck && npm run build
npx playwright test                                      # starts both servers; set E2E_DEMO=1 after seed_demo for the golden journey
```

The E2E suite needs a synthetic account: `manage.py shell -c "from django.contrib.auth import get_user_model; get_user_model().objects.create_user('foundation-e2e', password='synthetic-ci-only')"`.
If the host lacks Chromium system libraries, run Playwright in `mcr.microsoft.com/playwright:v<version>-noble` with
`E2E_BASE_URL=http://host.docker.internal:3000` and `DJANGO_CSRF_TRUSTED_ORIGINS=http://host.docker.internal:3000`.

## Layout

```
foundation/   tenancy, roles, capabilities, registry, imports (milestone A)
documents/    secure intake, hashing, page text
contracts/    contracts, versions, obligations, occurrences, recurrence engine, extraction
assurance/    evidence, cases, rules, monitor, finance, actions, insights, API
activity/     append-only events, job runs, agent kill switches
ai_gateway/   LiteLLM gateway and validated AI capabilities
frontend/     Next.js command center (Tailwind v4, Radix, TanStack Query)
infra/        local Docker Compose
```
