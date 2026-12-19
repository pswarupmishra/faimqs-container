# Deployment topology

Open **Configuration → Docker Deployment**. The initial view loads the last successful snapshot and its refresh timestamp from the backend runtime volume. **Refresh topology** recreates and atomically saves the map. A failed refresh leaves the saved snapshot intact. Discovery is restricted to users with Configuration permission.

The diagram supports full screen, pan/zoom, device tooltips, and selectable device or connection details. Network attachments are dashed; data paths are solid; SSO/control paths are dotted. The active PostgreSQL server is shown, including an external server when selected. Superset metadata and the curated reporting dataset use the same active database. A saved database selection awaiting restart is identified separately.

When the backend can execute the Docker CLI, discovery uses read-only `docker ps`, `docker inspect`, and `docker network inspect`, filtered to the Compose project (`COMPOSE_PROJECT_NAME`, default `faimqs`). Details include inspected container image, state/health, start time, published ports, network addresses, subnets, gateways and volume destinations. Environment variables, credentials, container commands and logs are excluded. Other projects are not enumerated.

This feature does not automatically mount the Docker socket or change daemon permissions. Without Docker inspection access, the map explicitly identifies configured services, and native development uses bounded TCP probes of the known local endpoints. It does not fabricate container health or bridge IP addresses. A packaged backend uses the four-service deployment model when the root Compose manifest is unavailable. External endpoints are derived from the active database connection and configured Superset public URL; this is not a network scanner.

Snapshots default to `deployment-topology.json` beside the persisted database configuration. `FAIMQS_TOPOLOGY_FILE` can override that path. Local development ports default to frontend 5173, API 8000 and Superset 8088; `FAIMQS_FRONTEND_PORT`, `FAIMQS_BACKEND_PORT` and `SUPERSET_PUBLIC_PORT` override them.
