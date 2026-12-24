# FA-IQM — Ferro Alloy Incoming Quality Management

Functional starter application based on the FA-IQM functional specification.

## Quick start — Docker Compose (Linux, WSL2 or Docker Desktop)

Install Git and Docker Engine/Desktop with the Docker Compose v2 plugin. Authenticate Git to the private GitHub repository using your own authorized Git credential/SSH key.

```bash
git clone https://github.com/pswarupmishra/faimqs-container.git && cd faimqs-container && ./deploy.sh
```

Open **http://localhost:8080**. The default host bind is localhost only. API health is at `/api/v1/health`, Swagger UI at `/docs`.

For a fresh database, the username is `admin`; obtain the generated initial password:

```bash
docker compose exec backend cat /run/faimqs/bootstrap-password
```

Change the initial password in User Management. The file is only the initial credential, not a password-reset mechanism. If you specified `FAIMQS_ADMIN_PASSWORD` in .env, use that instead. Existing administrators are not overwritten.

For subsequent updates:

```bash
git pull --ff-only && ./deploy.sh
```

Stop with `docker compose down`; data remains in the named PostgreSQL volume. Do **not** use `down -v` unless you intentionally want to delete the database and bootstrap volume. Use `docker compose logs -f` for diagnosis.

### Deployment configuration

- Four services: Nginx + React, FastAPI, application PostgreSQL 16, and native Superset. Superset metadata uses the active application database in its isolated `faiqm_superset` schema. The UI (8080) and Superset workbook (8088) bind to localhost; database ports are not published. App API calls are proxied on the same origin.
- No Python or Node installation is needed on the host, but the first build requires access to the image and package registries.
- Fresh local deployment creates the schema and default SQI rules; it does not import existing quality records or populate demo receipts. Load demo data only in a disposable database using the application's Configuration tools.
- Copy `.env.example` to `.env` to override the host port, bind address, or bootstrap password. The example DB password is only for local development. Never commit credentials. Changing POSTGRES_PASSWORD after database initialization does not change an existing PostgreSQL role.
- In **Configuration → Database Configuration**, administrators can test and save an external PostgreSQL connection. Settings are stored with mode 0600 in `/run/faimqs/database.json` on `bootstrap_data`. Save validates connectivity; `docker compose restart backend` applies the selection. The current server remains active until restart. Database records and users are **not copied** when switching servers. Empty targets receive a fresh schema and initial admin; existing schemas need migration/validation. Use server backups and a separately validated migration for existing data. To recover an unreachable saved target, remove only the selection file with `docker compose run --rm --no-deps backend python -c "from pathlib import Path; Path('/run/faimqs/database.json').unlink(missing_ok=True)"`, then restart the backend. This restores the deployment DATABASE_URL without deleting either database.
- `./deploy.sh` generates a unique PostgreSQL password in a local mode-0600 `.env` for fresh default deployments. Existing volumes retain their existing credentials.
- To configure an external server before the first start, set DATABASE_URL in the root .env (use a dedicated database; URL-encode password characters). The Compose stack still starts its bundled database, but the backend uses the configured external one. Existing schema upgrades require backup/validation; automatic create_all is not a migration system.
- For a shared plant deployment, use a unique database and admin password, restrict network access, put HTTPS in front of the application, validate authorization and migrations, and review the production checklist below.

## Stack

- React + TypeScript + Vite
- FastAPI
- SQLAlchemy
- PostgreSQL (psycopg 3)

## Implemented MVP flow

1. Incoming ferro alloy receipt
2. Effective specification resolution
3. Batch-managed receipt
4. Submit for sampling
5. Create sample
6. Collect sample
7. Send to laboratory
8. Receive/start testing
9. Record chemistry results
10. Automatic PASS/FAIL against configured limits
11. Submit laboratory results
12. Approve results
13. Quality review
14. Accept or reject batch
15. RELEASED/BLOCKED/REJECTED state
16. Dashboard and receipt register

The seed chemistry limits are **DEMO / ILLUSTRATIVE only**.

## Run backend (PostgreSQL)

Use Python 3.12 on Windows (the original dependencies are pinned). Create a dedicated empty PostgreSQL database and a login role with ownership of that database. For example, in pgAdmin or DBeaver, as a PostgreSQL administrator connected to `postgres`, execute separately with auto-commit enabled:

```sql
CREATE ROLE faimqs_user WITH LOGIN PASSWORD 'replace_with_your_password';
CREATE DATABASE faimqs OWNER faimqs_user;
```

If your DBA already provisioned a database and login, use those values instead. The login must be able to create tables and indexes in the target schema. Use a dedicated database with the default `public` schema.

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` with your actual PostgreSQL connection string:

```dotenv
DATABASE_URL=postgresql+psycopg://faimqs_user:YOUR_PASSWORD@localhost:5432/faimqs
```

URL-encode reserved password characters (for example `@` becomes `%40`). Environment variables take precedence over `.env`. No SQLite runtime fallback is used.

### Preserve existing data — run once before the first backend startup

Stop the old backend and keep a backup of its `fa_iqm.db`. The full archive includes the original database as `backend/fa_iqm.db` for migration only and preserves the separate supplied `backend/fa_iqm.zip` backup. In the code-only archive, copy your original `fa_iqm.db` into `backend` first. Use a **fresh, empty** PostgreSQL database; running the backend first will insert the default administrator and make the target nonempty.

```powershell
python migrate_sqlite_to_postgres.py .\fa_iqm.db --check-only
python migrate_sqlite_to_postgres.py .\fa_iqm.db
```

The script reads SQLite in read-only mode, validates integrity and foreign keys, creates the PostgreSQL schema, copies all 22 tables in dependency order, retains IDs, timestamps, user password hashes and historical specifications, and verifies row counts before a single commit. On failure it rolls back the destination transaction; it refuses to overwrite a nonempty target. The supplied database contains 400,905 rows in total. Do not run the migration again against a populated target. For a fresh installation with no old data, skip migration.

Start the same backend on the same port:

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

Open API docs at `http://localhost:8000/docs`. Tables are created automatically at application startup; existing migrated specifications are not renumbered or rewritten by startup. The existing default administrator creation behavior is retained for empty installations; change its default password before any shared deployment. Store the SQLite backup securely outside the running application after migration.

The existing business-logic tests use isolated in-memory SQLite databases as test fixtures only (`python -m unittest discover -s tests -v` from `backend`). They never connect to your configured production database.

## Run frontend

Open another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Demo path

Create a receipt using **FA000123 / Ferro Silicon**, choose any demo supplier, submit for sampling, create the sample, collect it, send it to the lab, receive it, start testing, open the Laboratory Workbench, enter results, save, submit, approve, and finally accept/reject the batch.

For a passing FA000123 example, enter values inside the displayed DEMO limits.

## Important before production

This starter is intentionally an MVP. Before plant deployment add:

- AD/OIDC authentication
- role-based authorization
- immutable audit trail
- specification administration/approval UI
- supplier-material approval mapping
- configurable sampling plans
- retest/resampling workflow
- conditional acceptance and hold/release authorization
- attachment/COA storage
- QR/sample label printing
- Alembic migrations
- concurrency/version controls
- comprehensive automated tests
- SAP/ERP interfaces as required

Quality release rules must remain server-side.

## Configuration masters and dated specification control

The application now includes a **Configuration** workspace with:

- Ferro alloy material master (material code, description, base UOM)
- Supplier master
- Reusable quality attribute master
- Material quality specification master with optional supplier-specific scope
- Mandatory **Valid From** and **Valid To** dates
- Overlap prevention for approved specifications in the same material/supplier scope

At incoming receipt creation, FA-IQM resolves the approved specification using the **Receipt / Transaction Date**. The resolved specification ID is stored on the receipt. All sample requirements and laboratory PASS/FAIL evaluation then use that locked specification, preserving the quality rule that applied when the batch was received even if a newer specification becomes effective later.

### Persistent storage and SQLite

`postgres_data` holds PostgreSQL records. `bootstrap_data` holds the initial admin password and saved database connection settings. `docker compose down` preserves both; avoid `down -v` unless intentionally deleting all deployment state. Back up PostgreSQL with `pg_dump` and protect the configuration volume as it contains credentials. Environment overrides are stored outside source control.

The runtime rejects SQLite URLs: there is no SQLite application database in a deployed container. In-memory SQLite is limited to disposable unit tests. The optional legacy SQLite importer reads an existing file without modifying it; keep that source file on persistent host storage (or a mounted volume) and retain its backup.

Docker must be installed and its daemon running. The deployment command builds and starts the three services, waits for health checks, and preserves data on updates. A failed external database selection can prevent startup; use the recovery command above.

### WSL2 and enterprise RHEL setup

See [the WSL2/RHEL deployment guide](docs/DEPLOYMENT-WSL-RHEL.md) for platform prerequisites, first startup, application and PostgreSQL credentials, persistence, backups and external PostgreSQL selection. The same `./deploy.sh` command uses a Linux Docker Engine on both platforms; the guide distinguishes Docker validation from host acceptance testing.

### Native self-service reporting

**Report → Self Service Reporting** opens Apache Superset with one read-only, complete sample-history dataset. Users create and edit owned charts/dashboards using native Superset. Dataset/database creation, uploads and SQL Lab are disabled; a dedicated PostgreSQL reader enforces source isolation. `./deploy.sh` also starts Superset on localhost:8088 using the active application database for metadata. See [self-service reporting setup and external PostgreSQL requirements](docs/SELF-SERVICE-REPORTING.md).

## Lab Performance Report

Open **Reports → Performance Summary → Lab Performance Report** for independent
receipt/final-marking date bases, selected-day backlog aging, quality disposition
outcomes, supplier/material breakdowns, element deviations and full lifecycle
turnaround. Switch between executive dashboard and tabular view; Print / Export
Report generates PDF, editable PowerPoint and printable Excel on the server.
See [metric definitions and API documentation](docs/LAB-PERFORMANCE.md).
