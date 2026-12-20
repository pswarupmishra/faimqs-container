# FAIQMS clean first installation: WSL2 and RHEL

Updated 20 December 2026. Source: https://github.com/pswarupmishra/faimqs-container, branch `main`.

This runbook installs a new, empty deployment. It does not erase an existing deployment. Use a new host/project directory; do not delete volumes to make an existing installation “clean.” Four services run under Docker Compose: PostgreSQL 16 (`db`), FastAPI (`backend`), React/Nginx (`frontend`), and native Apache Superset (`superset`). Host Python, Node and PostgreSQL installations are unnecessary.

## 1. Windows with WSL2

1. In administrator PowerShell run:

   ```powershell
   wsl --install -d Ubuntu
   ```

2. Restart when prompted, open Ubuntu and create the Linux user/password. Back in PowerShell:

   ```powershell
   wsl --update
   wsl -l -v
   ```

   Confirm Ubuntu uses version 2. If necessary use `wsl --set-version Ubuntu 2`.
3. Install the organization-approved Docker Desktop for Windows. Start it, select Linux containers, enable **Use the WSL 2 based engine**, and enable Ubuntu under **Resources → WSL Integration**. Do not install another Docker Engine inside Ubuntu when using this integration.
4. In Ubuntu install tools and verify Docker:

   ```sh
   sudo apt update
   sudo apt install -y git openssl ca-certificates
   docker version
   docker compose version
   docker info --format '{{.OSType}}'
   ```

   The last command must return `linux`. Use a recent Compose plugin supporting `up --wait`.
5. Continue with section 3 in Ubuntu. Keep the checkout under `~/`, rather than `/mnt/c/`, for Linux filesystem behavior. Docker Desktop and WSL must remain running.

## 2. RHEL server

Use a maintained RHEL 8/9/10 host supported by the selected Docker packages and approved by your organization. Allow network access to GitHub, base-image registries, npm and PyPI, or configure enterprise mirrors, proxies and CA certificates. Size RAM/disk for your data and Superset; monitor actual use after loading data. There is no measured production sizing guarantee in this release.

1. Have IT review conflicts with existing Podman/Docker packages and approve the runtime installation. Do not remove an existing runtime with workloads without a migration plan. This application targets real Docker Engine + Compose, not a Podman `docker` compatibility wrapper.
2. On a new approved host, an administrator installs the official Docker repository and packages:

   ```sh
   sudo dnf install -y git openssl ca-certificates dnf-plugins-core
   sudo dnf config-manager --add-repo https://download.docker.com/linux/rhel/docker-ce.repo
   sudo dnf install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
   sudo systemctl enable --now docker
   sudo docker run --rm hello-world
   sudo docker compose version
   ```

   Verify the signing-key fingerprint against Docker's current official instructions before accepting the key. Enterprise repositories may replace these commands.
3. Use an authorized deployment account. Either IT grants approved Docker access, or prefix **all** Docker/deploy commands below with `sudo` consistently (for example `sudo ./deploy.sh`). Docker daemon access is effectively administrative access; group membership is an IT decision. Keep SELinux enabled. This stack uses Docker-managed named volumes.
4. Run `docker version`, `docker compose version` and `docker info` successfully under that account, then continue below. Do not open the database port to the network.

## 3. Clone main and create deployment configuration

Authenticate Git using your approved Git/SSH credential if required; never embed tokens in the clone URL.

```sh
cd ~
git clone --branch main https://github.com/pswarupmishra/faimqs-container.git
cd faimqs-container
git log -1 --oneline
umask 077
cp .env.example .env
printf '\nPOSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 32)" >> .env
chmod 600 .env
```

This generates a new PostgreSQL password for this fresh installation. Keep it with the deployment backup. Do not reuse this step on existing volumes: editing an environment variable does not rotate an existing PostgreSQL role's password.

Edit the root `.env` using an editor. For a local installation retain:

```dotenv
APP_PORT=8080
BIND_ADDRESS=127.0.0.1
SUPERSET_PORT=8088
SUPERSET_COOKIE_SECURE=0
FAIMQS_SUPERSET_INTERNAL_URL=http://superset:8088
```

Leave `DATABASE_URL` unset for the built-in `db` service. Leave `FAIMQS_ADMIN_PASSWORD` unset to generate the initial administrator password automatically; alternatively set a unique strong value **before the first start of an empty database**.

The separately emailed `.env` is the latest **native-local backend reference**, with explanatory comments and local credentials. It is not a production configuration template. Do not copy its local `DATABASE_URL` or `127.0.0.1` Superset service URL into root `.env`: localhost inside a container means that container. Compose supplies the internal service addresses. Keep that attachment private; use newly generated production credentials. Native `backend/.env` is ignored by Git and is not the Compose root environment file.

For production HTTPS, configure dedicated public origins for the application and Superset through your approved reverse proxy (Superset must be at its own root origin, not a subpath). Set `SUPERSET_PUBLIC_URL=https://reports.your-domain` and `SUPERSET_COOKIE_SECURE=1` only when the browser actually uses HTTPS. Keep bind address loopback if the reverse proxy runs on the host. A proxy in a separate container needs network connectivity to the services; localhost refers to that proxy container. IT must supply valid certificates, proxy forwarding headers, DNS and firewall policy. Avoid directly exposing an unauthenticated development port to the internet.

## 4. Bootstrap all services

```sh
./deploy.sh
docker compose ps
docker compose logs --tail=100 backend superset
```

The script validates Docker/Compose, builds images, starts all four services, and waits up to 900 seconds for health checks. First image downloads and Superset migrations can take time. It preserves existing volumes. It only generates its own root `.env` automatically when no file and no PostgreSQL volume exist; because section 3 creates `.env`, its configured password is used.

Startup creates the application tables, first admin, default configurations and the managed Superset reporting schema/view, reader role, metadata schema/role, encryption key and SSO secret. Superset metadata uses the **same selected PostgreSQL database**, in separate schemas; no separate database server/database or manual `superset fab create-admin` is required. The bundled PostgreSQL service has the bootstrap role privileges needed for this provisioning.

## 5. Retrieve first login and open the application

```sh
docker compose exec backend cat /run/faimqs/bootstrap-password
```

Username: `admin`. Use the printed generated password unless you explicitly set `FAIMQS_ADMIN_PASSWORD` on first startup. Existing accounts retain their passwords; the bootstrap file does not reset them. Change the initial password in User Management and create named user accounts/groups.

On WSL2 browse http://localhost:8080 from Windows. On a loopback-bound RHEL deployment create a workstation tunnel:

```sh
ssh -L 8080:127.0.0.1:8080 -L 8088:127.0.0.1:8088 deployment-user@server
```

Keep it running and browse http://localhost:8080. Both ports are needed for local Superset access. Production users should use the approved HTTPS origins instead.

## 6. First-use checks and optional demo content

1. Confirm all four services are healthy using `docker compose ps`.
2. Sign in; verify Configuration → Database Configuration shows the intended active server.
3. Create/verify Plant → SMS → Store, suppliers, materials, attributes, approved specification and users before operational receipts. Historical specifications remain locked to existing receipts.
4. For reporting users, assign Report page access in FAIQMS. Open Report → Self Service Reporting and allow the popup. A linked restricted Superset account is created automatically; there is no separate Superset password login.
5. On an **empty training deployment only**, Data Management can load demo transactions. Create Superset Demo builds 20 charts and four dashboards. The demo reset replaces Superset content; do not run it against production reports you need to keep.
6. Documentation → PDF Working Guide displays the operator guide and downloads the PDF. These files are packaged inside the frontend image.
7. Documentation → Data Model → Refresh model & statistics captures the connection identity, schema and row/storage counts. Configuration → Docker Deployment → Refresh topology captures the deployment map. Their saved snapshots and timestamps remain until refreshed.
8. Verify one approved workflow through receipt, sample creation, laboratory approval, quality disposition and final marking using the working guide. Final marking and release are separate operations. Do not use demo resets to validate a live production database.

## 7. External PostgreSQL instead of bundled PostgreSQL

Have the DBA create the target database first. Both backend and Superset must reach its host/port. The application role needs permission to maintain application objects, CREATE on the database, and CREATEROLE / appropriate role-grant permissions for automatic reporting provisioning. Restricted managed PostgreSQL may require DBA-assisted dedicated-role provisioning. Configure verified TLS and mount the required CA/client files into both containers through an approved Compose override.

In Configuration → Database Configuration choose External PostgreSQL, enter the target and credentials, test, and save. Then:

```sh
docker compose restart backend
docker compose logs --tail=100 backend superset
docker compose ps
```

The backend applies the saved selection and publishes reporting configuration. Superset detects the change and initializes its schema, roles and managed dataset against the same database. Reopen reporting after initialization. No application users/data/charts are copied by switching. An empty target gets a fresh schema/admin; migrate `public`, reporting and `faiqm_superset` schemas with roles, ownership and preserved secrets separately if continuity is needed. Backend `.env` is not a backup of the saved active selection.

If a saved unreachable target prevents startup, the README documents removal of **only** `/run/faimqs/database.json` to fall back to deployment defaults. This does not migrate or delete either database; coordinate recovery with your DBA.

## 8. Persistence, backups and routine upgrades

- `faimqs_postgres_data`: bundled PostgreSQL records, including Superset metadata.
- `faimqs_bootstrap_data`: database selection, bootstrap password, reporting/encryption/SSO secrets, topology and data-model snapshots. Preserve it across upgrades.
- Root `.env`: deployment credentials and public URL settings, excluded from Git.
- PDF and reader page images: included in the frontend image; no runtime volume required. Do not overlay `/usr/share/nginx/html` with an empty bind mount.

Stop/start without deletion:

```sh
docker compose stop
docker compose start
```

Before an upgrade, back up the active database and configuration/secrets. For the bundled database:

```sh
umask 077
docker compose exec -T db pg_dump -U faimqs -d faimqs -Fc > faimqs-backup.dump
```

For an external database use its DBA-approved backup/restore process. Back up root `.env` and the bootstrap volume securely together with the database; test restoration in an isolated environment. The Superset encryption secret is needed to read its stored credentials. Database-only backups are insufficient for complete recovery.

Upgrade an existing checkout after reviewing changes:

```sh
git pull --ff-only
./deploy.sh
docker compose ps
```

`docker compose down` preserves named volumes; **do not run `docker compose down -v`** for an upgrade or routine restart. A production reset is not part of this guide.

## 9. Troubleshooting and validation limits

- Cannot reach Docker: start Desktop/daemon and verify account permissions and WSL integration.
- Address already in use: choose free `APP_PORT`/`SUPERSET_PORT` values and recreate with `./deploy.sh`.
- Health check fails: inspect `docker compose logs --tail=150 db backend superset frontend`; check database reachability/privileges and reporting readiness. Avoid sharing logs that contain credentials.
- Superset opens incorrectly: check both browser-accessible origins, tunnel ports, popup permission, HTTPS cookie setting and live Report permission. Reopen from FAIQMS.
- Empty data model: press Refresh; opening the page intentionally loads only its saved snapshot.
- Startup password mismatch after copying `.env`: restore the deployment's original credential or perform a DBA-controlled role rotation; do not delete volumes.

Local backend regression tests and frontend compilation passed before this publication. Docker is unavailable on the development Mac, so this release was not accepted on a live WSL2 or RHEL host in this session. Run the above smoke checks on the target before production traffic.

Official prerequisites verified on 20 December 2026: [Microsoft WSL installation](https://learn.microsoft.com/en-us/windows/wsl/install), [Docker Desktop WSL integration](https://docs.docker.com/desktop/features/wsl/), [Docker Engine RHEL installation](https://docs.docker.com/engine/install/rhel/).
