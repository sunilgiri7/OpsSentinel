# OpsSentinel

## Run the development directory

From the OpsSentinel project directory, use the existing local PostgreSQL settings in the ignored `.env` file. Django expects DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, and DB_PORT.

```sh
env/bin/python -m pip install -r requirements.txt
env/bin/python manage.py migrate
env/bin/python manage.py runserver 127.0.0.1:8000
```

In a second terminal, start the browser application.

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 and sign in with a local Django account. If you need an initial local account, use `env/bin/python manage.py createsuperuser`. Workspace permissions come from membership. Create a workspace, enter its currency and time zone, register a site and vendor, and choose the site when creating an asset.

Directory edits use the record version returned by the API. Archive active children before archiving a site or vendor. CSV and XLSX imports accept an external ID per row, optional column mapping, and an explicit create/skip/update policy. Parent references use the site or vendor UUID shown under Details. Review row errors before committing a preview. History is visible to the actor who prepared the import.

## Test

All foundation Django tests live in `foundation/tests/`. Run `env/bin/python manage.py test foundation` against PostgreSQL with a role allowed to create a disposable test database. For portable application tests, run `env/bin/python manage.py test foundation --settings=opssentinel.test_settings`. The SQLite suite skips PostgreSQL constraints and concurrency checks.

The GitHub workflow builds the frontend and runs Playwright against a synthetic account in an isolated PostgreSQL service. Screenshots from desktop, tablet, and mobile runs are stored in the workflow artifact.
