# FAIQM setup: Windows WSL2 and enterprise RHEL

Repository: https://github.com/pswarupmishra/faimqs-container (feature branch: `feature/self-service-reporting`).

The stack uses Linux images: Nginx/React, Python/FastAPI, application PostgreSQL 16, Apache Superset and its separate PostgreSQL metadata database. Run the same Docker Compose deployment on WSL2 with Docker Desktop or a RHEL server with an approved Docker Engine and Compose plugin. No Python, Node.js or separate PostgreSQL installation is required on the host. The deployment script checks the daemon, Linux container mode, Compose availability and health-check support before starting.

## Windows / WSL2

1. Install WSL with Ubuntu from an administrator PowerShell using `wsl --install`, restart as requested and complete Ubuntu user setup. Use `wsl -l -v` to confirm the distribution uses version 2.
2. Install and start your organization's approved Docker Desktop. Enable its WSL2 backend, Linux containers and integration for the Ubuntu distribution. Do not install a second Docker Engine inside that integrated distribution.
3. In the **Ubuntu WSL terminal**, install Git if missing: `sudo apt update && sudo apt install -y git`.
4. Keep the checkout in the Linux home directory, such as `~/faimqs-container`, and run the common deployment command below there. The repository enforces LF endings for shell scripts and configuration.
5. Open http://localhost:8080 in the Windows browser. Docker Desktop and WSL must remain running for the application to be available.

Sources: [Microsoft WSL installation](https://learn.microsoft.com/en-us/windows/wsl/install), [Docker WSL2 integration](https://docs.docker.com/desktop/features/wsl/).

## Enterprise RHEL server

1. The documented RHEL baseline is a maintained RHEL 8, 9 or 10 x86_64 host. Ask the server administrator to provision an organization-approved Docker Engine with Buildx and the Docker Compose plugin, following [Docker's RHEL installation guide](https://docs.docker.com/engine/install/rhel/). Use an OS/version/architecture supported by that guide and your enterprise policy. This guide targets Docker Compose; a Podman `docker` compatibility wrapper is not a validated substitute.
2. Have the administrator enable/start Docker with `sudo systemctl enable --now docker` and provide authorized Docker access to the deployment account. Install Git through the approved RHEL repositories if missing.
3. Confirm `docker version`, `docker compose version` and `docker info` work under the same account. If the site uses sudo for Docker, run the deployment consistently with sudo and keep the checkout/credential ownership consistent.
4. Clone and deploy with the common command below. Docker-managed named volumes avoid host bind-mount SELinux labeling requirements; keep SELinux enabled.
5. By default, use an SSH tunnel from your workstation: `ssh -L 8080:127.0.0.1:8080 -L 8088:127.0.0.1:8088 user@server`, then browse http://localhost:8080. For a shared enterprise URL, have IT configure HTTPS/reverse proxy, the approved bind address, firewall and access controls. PostgreSQL port 5432 is not published to the host.

Builds require approved access to GitHub, the base-image registries, PyPI and npm (or enterprise mirrors/proxies). Configure enterprise certificates/proxies through IT if required.

## Common first deployment

Authenticate Git with an account that can read the repository. Do not put a GitHub token in the clone URL.

```sh
git clone --branch feature/self-service-reporting --single-branch https://github.com/pswarupmishra/faimqs-container.git && cd faimqs-container && ./deploy.sh
```

For an existing checkout:

```sh
git pull --ff-only && ./deploy.sh
```

The script builds the images, starts all five services and waits for health checks. The default URL is http://localhost:8080. Use `docker compose ps` to check status and `docker compose logs --tail=100` to diagnose startup problems.

## App login and passwords

- App username: **admin**.
- A fresh database generates its own initial admin password. Retrieve it on the deployment host:

```sh
docker compose exec backend cat /run/faimqs/bootstrap-password
```

- If `FAIMQS_ADMIN_PASSWORD` was explicitly set before first startup, use that value instead. Existing admin accounts retain their current passwords; the bootstrap file is not a reset mechanism.
- Change the initial admin password in **User Management** after first login. There is no universal fixed Docker admin password.
- There is no separate interactive login for starting the application containers. Docker access and GitHub access use your own authorized host/Git credentials.

## PostgreSQL container credentials

| Setting | Default |
| --- | --- |
| Compose service / internal hostname | `db` |
| Database | `faimqs` |
| Database user | `faimqs` |
| Internal port | `5432` (not published) |
| Password | Unique value generated into root `.env` by `./deploy.sh` for a fresh deployment |

To view the generated database credential locally:

```sh
grep '^POSTGRES_PASSWORD=' .env
```

Keep `.env` private and backed up; it is excluded from Git. If your deployment supplies credentials through environment overrides, use those configured values instead. Changing `.env` does not change the password of an existing PostgreSQL role. For an administrative SQL session inside the container:

```sh
docker compose exec db psql -U faimqs -d faimqs
```

If someone bypassed `./deploy.sh` and used bare Compose without an explicit database password, the Compose development fallback is `local-faimqs-dev-only`; that is not the password generated by the deployment script. Configure/rotate that role appropriately before shared use.

## Persistence, restart and backups

- `faimqs_postgres_data`: database records.
- `faimqs_bootstrap_data`: initial app credential, saved external database configuration, reporting reader credential and persistent Superset encryption/SSO secrets.
- `faimqs_superset_metadata`: saved charts, dashboards and Superset metadata.
- `.env` in the checkout: deployment environment and generated application and Superset metadata database passwords.
- `docker compose stop` / `start` stops/starts the stack without removing volumes.
- `docker compose down` removes containers but retains named volumes; redeploy with `./deploy.sh`.
- **Do not use `docker compose down -v`** unless intentionally deleting deployment data and configuration.

Back up the database:

```sh
docker compose exec -T db pg_dump -U faimqs -d faimqs -Fc > faimqs-backup.dump
```

Protect `.env`, the dump and the configuration volume; store backups outside the container host according to enterprise policy. Application records are PostgreSQL-only. SQLite exists only in disposable tests and the optional read-only legacy importer.

## External PostgreSQL

Open **Configuration → Database Configuration**, select External PostgreSQL, provide host/port/database/user/password/TLS mode, test and save. The database must already exist, be reachable from the backend, and allow the application role to create/update its schema. Apply with:

```sh
docker compose restart backend
```

This switches connections; it does not migrate records or users. Empty targets receive a fresh application schema and initial administrator. Back up and validate migrations separately. A saved target persists in the configuration volume. See the README recovery command if an unavailable target prevents startup.

## Validation scope

The GitHub Actions pipeline builds the Linux Docker stack, waits for healthy services, recreates the containers, and checks that PostgreSQL records and saved configuration persist. Backend tests and the frontend build also run. WSL2 and RHEL host prerequisites above follow vendor documentation; no direct WSL2/RHEL host acceptance run has been performed in this chat. Validate on the intended enterprise host before production use.

## Superset bootstrap and access

No separate Superset username/password is needed. Sign in to FAIQM and select **Report → Self Service Reporting**. Allow the workbook popup; port 8088 must be reachable by the browser. Native chart/dashboard authoring uses the one managed read-only sample dataset. Database/dataset creation and SQL Lab are disabled.

`./deploy.sh` generates `SUPERSET_DB_PASSWORD` in root `.env` for Superset's metadata PostgreSQL service (`superset-db`, database/user `superset`). It also persists the internal reporting reader password and SSO/encryption secrets in `bootstrap_data`. These are service credentials, not end-user logins. Retrieve the metadata credential locally only if required:

```sh
grep '^SUPERSET_DB_PASSWORD=' .env
```

Retain these credentials and all three named volumes across upgrades. Back up Superset metadata as well:

```sh
docker compose exec -T superset-db pg_dump -U superset -d superset -Fc > superset-backup.dump
```

For external PostgreSQL, reporting follows the application's active database after backend restart. A DBA may need to provision the dedicated read-only reporting login and view permissions. See [the detailed reporting guide](SELF-SERVICE-REPORTING.md) before configuring an external server.
