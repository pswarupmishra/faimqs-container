# Self Service Reporting — native Apache Superset

Open **Report → Self Service Reporting**. FAIQM opens a native Superset workbook in a separate tab. Allow popups for the application if the browser blocks the new tab. The launch uses a single-use 45-second handoff and the current FAIQM session; no separate Superset password is issued. Every workbook page/API request rechecks the live application account and Report permission. App logout, expired sessions, disabled users and removed permissions revoke workbook access.

## Authoring

1. Select a visualization in native Explore.
2. Choose dimensions, metrics, filters and date ranges, then create/update the chart.
3. Save the chart and optionally add it to a new or existing dashboard.
4. Use the native Charts and Dashboards pages to reopen and edit owned reports.

The role permits chart/dashboard authoring while retaining native ownership checks. FAIQM administrators receive the same restricted Superset author role as other report users; no Superset Admin/Alpha role is granted. Scheduled/email reports and SQL Lab are not enabled.

## Dataset and grain

The only allowed dataset is `faiqm_reporting.sample_results`. It contains the complete sample history in the active FAIQM PostgreSQL database, including initial samples, resamples, final flags, supplier/material/receipt identity, locked specification limits, entered results, statuses, disposition and available lifecycle audit timestamps. Samples without results remain included. There is no underlying receipt/sample row cap or approval filter.

**Grain: one sample × specification attribute.** Use the built-in **Distinct samples** metric (`COUNT(DISTINCT sample_id)`) for sample counts; COUNT(*) counts sample/attribute rows. Native query/display limits still apply to large result sets; aggregations query the complete view. `receipt_tat_hours` measures the current receipt sequence, not an entire resampling chain. Missing original audit timestamps remain NULL.

Users cannot add/edit/delete datasets, add connections, upload data, import datasets or use SQL Lab. A dedicated nonprivileged PostgreSQL login is granted only CONNECT, schema USAGE and SELECT on the curated view. It has no source-table SELECT or write permission. For sample data, Superset receives only that reader connection, never the application owner's credentials. A second nonprivileged role owns only the `faiqm_superset` metadata schema in the same database. Data queries also run with default_transaction_read_only and a statement timeout. Superset is not treated as the database security boundary; PostgreSQL ACLs enforce source isolation.

## Docker deployment and persistence

`./deploy.sh` builds/starts Superset 6.1.0 in addition to the existing application stack. The default native workbook address is `http://localhost:8088` and the FAIQM UI remains on port 8080. Both bind to localhost by default. A separate, restricted metadata role owns the `faiqm_superset` schema in the active application database. Its generated password stays in the private reporting configuration.

- `postgres_data`: application records.
- `bootstrap_data`: application bootstrap credential, database selection, private reporting role password and shared SSO secrets.
- `faiqm_superset` schema: Superset users, roles, dataset metadata, saved charts and dashboards within the configured application database. No additional database or runtime SQLite metadata store is used.

Keep both named volumes, the root `.env`, and their backups. Changing or losing the persistent Superset secret prevents decryption of stored connection credentials. `docker compose down` preserves volumes; do not use `down -v` to update an installation.

For WSL2, Docker Desktop must run Linux containers; the same default 8088 address is used from the browser. For a remote RHEL host, forward both ports: `ssh -L 8080:127.0.0.1:8080 -L 8088:127.0.0.1:8088 user@server`. Enterprise HTTPS deployments should publish Superset at a dedicated root URL, set `SUPERSET_PUBLIC_URL=https://reports.example.com` and `SUPERSET_COOKIE_SECURE=1`, and route it through the approved proxy. The public URL is a dedicated root host, not a path prefix. App and Superset origins must be reachable by the user's browser. TLS/proxy/certificate policy remains deployment-specific.

## Following local or external PostgreSQL

Reporting follows the **active** application connection, including an external database selected under Database Configuration. A saved selection becomes active when the backend restarts. On each authorized workbook request, Superset reconciles its one managed connection to the backend's active read-only reporting connection. The dataset ID remains stable so existing charts can be reused when the new source exposes the same columns. Query data caching is disabled to prevent results from the previous source being reused. Switching databases does not copy sample records or users. The Superset runtime watches the atomically published, verified connection. After the backend restart it stops its old workers, migrates/initializes metadata tables in `faiqm_superset`, reconciles its managed dataset, and starts workers against the new database automatically. Reports pause during this switch; reopen reporting from FAIQM afterward. Missing or failed configuration fails closed and initialization retries. Rebuild the Superset image once when installing this runtime; use one supervisor per metadata schema to avoid concurrent migrations. Superset metadata belongs to that selected database; changing databases does not automatically copy saved charts. Migrate the schema first when existing charts must follow the selection.

The backend creates the reporting schema/view and, when permitted, a uniquely named reader login. An external database administrator may need to provision that login; application database ownership does not automatically grant CREATE ROLE. The source database must contain the FAIQM schema before reporting can initialize.

For a preprovisioned reader, set `FAIMQS_REPORTING_DB_USER` and `FAIMQS_REPORTING_DB_PASSWORD` in root `.env` before deployment/restart. The account must be LOGIN, NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOINHERIT, NOBYPASSRLS, have no role memberships, no schema CREATE privilege, no callable custom SECURITY DEFINER functions, and no unrelated application table privileges (including grants inherited through PUBLIC). Provision the dedicated database/schema owner with permission to create the `faiqm_reporting` schema, its view/indexes and grant CONNECT/USAGE/SELECT. Do not reuse the application owner's login for reporting. Overprivileged reader accounts cause reporting setup to fail closed while the rest of the app remains available.

The implementation uses explicit source schema qualification (`public`) consistent with the application's current database schema. If an enterprise target uses a different schema or certificate requirements, configure/validate that deployment before enabling report access.

## Validation

Backend tests cover single-use handoff, expiration, live permission/user checks, service-key protection and logout revocation. The Docker smoke test exercises native chart/dashboard create/edit APIs, exactly-one-dataset access, rejection of database/dataset creation and SQL Lab, source-table read/write denial and persistence after container recreation. Local native Explore has also been exercised with the existing sample history.

### Metadata schema permissions

The backend provisions `faiqm_superset_<connection fingerprint>` as a restricted LOGIN role and creates its owned `faiqm_superset` schema in the configured database. Superset migrations use that role and a schema-only search path. The role has no application table permissions. The active database administrator must permit role/schema provisioning; metadata credentials are generated in the private reporting file and shared only with the Superset runtime. No `superset-db` service or `SUPERSET_DB_PASSWORD` setting is required.

Production prerequisites and the database-switch procedure are listed as comments in `.env.example` and the local backend `.env`. Both containers need database network/TLS access. The backend provisioning role needs database/schema creation and role management privileges; restricted managed servers require DBA setup. Preserve bootstrap secrets and migrate metadata explicitly if saved charts must move.

## Superset demonstration gallery

Configuration → Masters → Data Management → **Create Superset demo** asks for confirmation, then replaces all Superset dashboards/charts, saved SQL queries, report schedules and associated reporting history. Application records and authentication/security configuration stay intact. Imported sources are removed; the managed read-only sample-history dataset remains. The operation uses one metadata transaction and an advisory lock, so a failed creation rolls back the previous gallery and its refresh timestamp. The last successful refresh and initiating administrator are stored in the active database's Superset metadata schema.

The gallery contains four published dashboards with five charts each: Operations overview, Supplier performance, Laboratory turnaround, and Quality and release insights. Examples include KPI totals, line/area trends, grouped/stacked bars, donut/pie charts, a location treemap and detailed tables. Counts use distinct MR, sample or result identifiers to account for the dataset's sample × specification-attribute grain. Null timestamps/dispositions reflect pending work; charts use live data with no date restriction. Dispositions show the latest decision per receipt, not its historical state at the chart's date. TAT uses the longest recorded testing-to-approval interval per material. The refresh date records creation of definitions, not the newest transaction timestamp.

Enable reporting and deploy the updated backend and Superset images. The backend calls `FAIMQS_SUPERSET_INTERNAL_URL` (default `http://superset:8088`) with the shared reporting service key; native installations should use their internal Superset address. The endpoint requires configuration access plus an explicit replacement confirmation. A first deployment will show “Never created”; examples are created only when an administrator clicks the button. Open Report → Self Service Reporting and navigate to Dashboards to view the gallery.
