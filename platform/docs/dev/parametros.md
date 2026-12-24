# Parameters

Every environment variable read by the hub, the SDK (what each app receives) and the CLI. The hub's are set in
`platform-py/.prod.env` (template: `platform-py/prod.env.example`) or in the compose files; an app's own variables
are set in Applications › App settings. Values marked "secret - never commit" belong only in `.prod.env` or the vault.

## Hub: address and access

| Parameter | Default | What it does |
|---|---|---|
| `HUB_PUBLIC_URL` | (empty) | HTTPS origin seen by the browser; enables Secure cookies, the OAuth/MCP issuer and absolute links. |
| `HUB_PUBLIC_DOCS` | `1` | `1` = developer docs public without login; `0` = login required. |
| `HUB_COOKIE_SECURE` | `1` in prod | `1` = Secure session cookie; `auto` = Secure only on HTTPS requests. |
| `HUB_BRAND` | `Application Hub` | Product name in the header and titles (also `brand` in `HUB_CONFIG_FILE`). |
| `HUB_SOURCE_URL` | GitHub repository | Source-code link in the header; empty hides it; only `https://` is shown. |
| `HUB_CONFIG_FILE` | (none) | Path of the `hub.toml` with `[api]`, `[mcp]`, `[sso]` and brand settings. |
| `HUB_ADMIN_ALLOWED_CIDRS` | (empty = all) | CIDRs allowed to reach the control plane (`/api`, `/admin`). |
| `HUB_TRUSTED_PROXIES` | (empty) | CIDRs of reverse proxies whose `X-Forwarded-For` is trusted. |
| `HUB_TRUST_PROXY_HEADERS` | (off) | `1` = trust `X-Forwarded-Proto` to detect HTTPS. |
| `HUB_EDGE_CIDR` | `<HUB_SUBNET>.250.0/24` | Network of the edge container (`app-hub-edge`), always trusted as a proxy. |
| `HUB_USER_SIG_KEY` | random per process | Key (>= 32 chars) that signs `x-hub-user` sent to the apps; secret - never commit. |
| `HUB_UPDATE_CHECK` | (off) | `1` = daily check for a new release, shown in Health. |
| `HUB_UPDATE_REPO` | `alvesmaia/application-hub` | GitHub repository checked by `HUB_UPDATE_CHECK`. |
| `HUB_PROXY` | (none) | HTTP(S) proxy for the hub's external calls (falls back to `HTTPS_PROXY`/`HTTP_PROXY`). |
| `HUB_NO_PROXY` | (none) | Destinations that skip the proxy (domains, CIDRs, `*`; also `NO_PROXY`). |
| `HUB_EXTRA_CA_FILE` | `/config/ca/ca.pem` | Extra CA bundle trusted by the hub's HTTP clients and passed to app builds. |

## Hub: sign-in and sessions

| Parameter | Default | What it does |
|---|---|---|
| `HUB_BOOTSTRAP_ADMIN_EMAIL` | `admin@hub.local` | E-mail of the first administrator created at boot. |
| `HUB_BOOTSTRAP_ADMIN_PASSWORD` | random | Password of the first administrator (must meet the policy); secret - never commit. |
| `HUB_SESSION_IDLE_MIN` | `1440` | Minutes of inactivity before a session expires. |
| `HUB_SESSION_RENEW_MIN` | `60` | Minutes between session renewals. |
| `HUB_SESSION_ABSOLUTE_HOURS` | `72` | Maximum session lifetime in hours. |
| `HUB_MAX_SESSIONS_PER_USER` | `10` | Concurrent sessions per user (oldest dropped). |
| `HUB_LOGIN_RATE_ACCOUNT` | `5` | Login attempts allowed per account per window. |
| `HUB_LOGIN_RATE_IP` | `30` | Login attempts allowed per IP per window. |
| `HUB_LOCAL_LOGIN` | `1` | E-mail/password sign-in: `1` everyone, `admins` administrators only, `0` off. |
| `HUB_SSO_PROVIDER` | (none) | `entra` turns on "Sign in with Microsoft" (with the `HUB_ENTRA_*` below). |
| `HUB_ENTRA_TENANT_ID` | (none) | Entra tenant id, or `organizations`/`common`. |
| `HUB_ENTRA_CLIENT_ID` | (none) | Application (client) id of the app registration. |
| `HUB_ENTRA_CLIENT_SECRET` | (none) | Client secret (prefer the vault or the `_FILE` form); secret - never commit. |
| `HUB_ENTRA_CLIENT_SECRET_FILE` | (none) | File holding the client secret. |
| `HUB_ENTRA_ALLOWED_TENANTS` | (none) | Accepted tenant ids; required with `organizations`/`common`. |
| `HUB_ENTRA_ALLOWED_DOMAINS` | (none) | Accepted e-mail domains. |
| `HUB_ENTRA_ROLE_MAP` | (none) | Group/app-role id → hub role (JSON or `id=Role,…`). |
| `HUB_ENTRA_DEFAULT_ROLE` | `User` | Role for first sign-ins with no mapped group (`User` or `Power User`). |
| `HUB_ENTRA_AUTHORITY` | `https://login.microsoftonline.com` | Entra authority URL (sovereign clouds, tests). |
| `HUB_ENTRA_BACKCHANNEL_URL` | = authority | Server-side URL for token calls (tests/simulator). |

## Hub: API and MCP

| Parameter | Default | What it does |
|---|---|---|
| `HUB_API_ENABLED` | `true` | Turns `/api/v1` on/off. |
| `HUB_API_DOCS_ENABLED` | `true` | Publishes the OpenAPI docs. |
| `HUB_API_RATE_PER_MIN` | `600` | API calls per minute per token. |
| `HUB_MCP_ENABLED` | `true` | Turns the hub's MCP server on/off (in an app: `0` turns off the app's `/_hub/mcp`). |
| `HUB_MCP_TRANSPORTS` | `http,stdio` | Enabled MCP transports. |
| `HUB_MCP_PATH` | `/mcp` | MCP endpoint path (`/mcp` or `/mcp/<name>`); the CLI uses it too. |
| `HUB_MCP_DESTRUCTIVE_ACTIONS` | `confirm` | Policy for destructive MCP tools. |
| `HUB_MCP_EXPOSE_APP_TOOLS` | `true` | Aggregates the apps' MCP tools. |
| `HUB_MCP_PUBLIC_NETWORK` | `false` | Allows MCP from outside private networks. |
| `HUB_MCP_CALLS_PER_MIN` | `120` | MCP calls per minute. |
| `HUB_MCP_TOOL_TIMEOUT_S` | `30` | Timeout of one MCP tool call. |
| `HUB_MCP_MAX_RESULT_KB` | `256` | Maximum size of an MCP tool result. |
| `HUB_MCP_CONFIRM_TTL_S` | `300` | Lifetime of a destructive-action confirmation. |
| `HUB_MCP_ALLOWED_ORIGINS` | (none) | Extra browser origins allowed on MCP/OAuth (comma separated). |
| `HUB_MCP_OAUTH_ENABLED` | `true` | MCP OAuth 2.1 authorization server. |
| `HUB_MCP_OAUTH_DYNAMIC_REGISTRATION` | `true` | Dynamic client registration. |
| `HUB_MCP_OAUTH_CLIENT_METADATA_DOCUMENTS` | `true` | Client ID metadata documents (CIMD). |
| `HUB_MCP_OAUTH_ALLOWED_REDIRECT_HOSTS` | (none) | Extra redirect hosts accepted for OAuth clients. |
| `HUB_MCP_OAUTH_ACCESS_TOKEN_TTL_S` | `3600` | OAuth access token lifetime. |
| `HUB_OAUTH_CIMD_ALLOW_PRIVATE` | (off) | `1` = fetch CIMD from private addresses (tests only; do not use in production). |
| `HUB_LOG_MCP_REQUESTS` | (off) | `1` = logs a summary of MCP/OAuth requests (debugging clients). |

## Hub: data, storage and vault

| Parameter | Default | What it does |
|---|---|---|
| `HUB_DATA_DIR` | `/data` | Hub data folder (stores, vault key, backups). |
| `HUB_PLATFORM_DIR` | `<repo>/platform` | Folder with `config/`, `assets/` and `docs/`. |
| `HUB_ASSET_DIRS` | shell + web assets | Asset folders served by the hub (path-separator list). |
| `HUB_APPS_FILE` | `<platform>/config/apps.json` | App registry file. |
| `HUB_MASTER_KEY_FILE` | `/data/master.key` | Vault master key; back it up separately; secret - never commit. |
| `HUB_STATE_DB_URL` | (compose) | Postgres URL of the hub's state database; contains a password. |
| `HUB_STATE_DB_SCHEMA` | `hub` | Schema of the hub's state tables. |
| `HUB_STATE_DB_POOL` | `12` | Connection pool size of the state database. |
| `HUB_REPLICA_ID` | `HOSTNAME` | Replica name used for leadership and jobs. |
| `HOSTNAME` | (system) | Fallback for `HUB_REPLICA_ID`. |
| `HUB_LEADER_TTL_S` | `15` | Leadership lease of the replica that runs singleton work. |
| `HUB_APPDB_ADMIN_URL` | (compose) | Superuser URL of the apps' Postgres (sample-app roles); contains a password. |
| `HUB_DB_HOST` | `app-hub-app-db:5432` | Host:port of the apps' Postgres in provisioned URLs. |
| `HUB_DB_ADMIN_USER` | `hub` | Postgres superuser used by backups/provisioning. |
| `HUB_APP_DB_STATEMENT_TIMEOUT` | `5min` | `statement_timeout` of each app's role. |
| `HUB_APP_DB_IDLE_TX_TIMEOUT` | `5min` | `idle_in_transaction_session_timeout` of each app's role. |
| `HUB_APP_DB_TEMP_FILE_LIMIT` | `5GB` | `temp_file_limit` of each app's role (`-1` = none). |
| `HUB_DB_PUBLIC` | `0` | `1` = read access to the database from other machines (TLS). |
| `HUB_DB_PUBLIC_HOST` | host of `HUB_PUBLIC_URL` | Name/IP shown to people connecting. |
| `HUB_DB_PUBLIC_PORT` | `5432` | Published database port. |
| `HUB_DB_ALLOWED_CIDRS` | (empty = any) | Networks allowed on the published port. |
| `HUB_DB_TLS_CERT_FILE` | (generated) | TLS certificate of the published database. |
| `HUB_DB_TLS_KEY_FILE` | (generated) | TLS key of the published database; secret - never commit. |
| `HUB_S3_ADMIN_URL` | (compose) | MinIO admin URL (`http://user:pass@host:9000`); contains a password. |
| `HUB_MC_BIN` | `mc` on PATH | MinIO client binary used to provision buckets. |
| `HUB_STORAGE_ALLOW_HOSTS` | (none) | S3 hosts allowed even if private (SSRF guard exception). |
| `HUB_GRAPH_URL` | `https://graph.microsoft.com/v1.0` | Graph API base (SharePoint connections; simulator in tests). |
| `HUB_GRAPH_LOGIN_URL` | `https://login.microsoftonline.com` | Token endpoint base for Graph. |
| `HUB_AUDIT_HEAD_FILE` | (none) | JSONL file outside the data volume receiving the audit's signed head. |
| `HUB_AUDIT_HEAD_URL` | (none) | Webhook receiving the signed audit head on each event. |
| `HUB_AUDIT_HEAD_TOKEN` | (none) | Bearer token for `HUB_AUDIT_HEAD_URL`; secret - never commit. |

## Hub: apps, gateway and broker

| Parameter | Default | What it does |
|---|---|---|
| `HUB_INTERNAL_TOKEN_<APP>` | (none) | Hub → app internal token (>= 16 chars), one per app; secret - never commit. |
| `HUB_INTERNAL_TOKEN` | (none) | Fallback internal token when no per-app one exists; secret - never commit. |
| `HUB_APP_ENV_FILE` | (none) | JSON with initial app variables imported at boot (only missing ones). |
| `HUB_UPSTREAM_TIMEOUT_SECS` | `30` | Gateway response timeout towards an app. |
| `HUB_UPSTREAM_IDLE_SECS` | `60` | Idle timeout of upstream connections. |
| `HUB_WS_MAX_PER_USER` | `8` | WebSockets per user. |
| `HUB_WS_MAX_MESSAGE_KB` | `256` | Maximum WebSocket message size. |
| `HUB_WS_IDLE_SECS` | `60` | Closes a WebSocket with no message in either direction for this long (liveness: protocol ping every 20 s). |
| `HUB_WS_MAX_SECS` | `900` | Maximum WebSocket lifetime. |
| `HUB_BROKER_ADDR` | (empty = off) | Listen address of the storage broker (e.g. `0.0.0.0:8081`); `off` disables it. |
| `HUB_BROKER_PUBLIC_URL` | `http://hub-web:8081` | Broker URL given to the apps (`HUB_STORAGE_URL`). |
| `HUB_BROKER_APP_CIDRS` | (compose) | `app=CIDR,…`: network each app must call the broker from. |
| `HUB_BROKER_PER_APP` | `8` | Simultaneous broker operations per app. |
| `HUB_OUTBOX_POLL_S` | `5` | Interval of the outbox delivery loop. |
| `HUB_INBOX_APP_RATE` | `120` | Inbox items per app per minute; the excess is discarded with a WARN. |
| `HUB_INBOX_RCPT_RATE` | `30` | Inbox items per app and recipient (user or role) per minute. |

## Hub: operations and deployments

| Parameter | Default | What it does |
|---|---|---|
| `HUB_CONTAINER_SOCKET` | `/var/run/docker.sock` | Container engine socket inside the hub. |
| `HUB_CONTAINER_SOCKET_HOST` | (none) | Same socket as seen on the host (shown in Health; rootless Podman). |
| `HUB_CONTAINER_PREFIX` | `app-hub-app-` | Prefix of the app containers the hub manages. |
| `HUB_APP_NETWORK` | `app-hub_default` | Docker network the app containers join. |
| `HUB_RUNTIME_UPSTREAM` | `http://{name}:8080` | URL template to reach an app container. |
| `HUB_RUNTIME_TTL_S` | `8` | Cache of the engine state. |
| `HUB_SUPERVISOR_S` | `15` | Interval of the supervisor that restarts failed apps. |
| `HUB_BUILD_CPUS` | `2` | CPUs per image build. |
| `HUB_BUILD_MEMORY` | `1Gi` | Memory per image build. |
| `HUB_BUILD_TIMEOUT_S` | `900` | Image build timeout. |
| `HUB_KEEP_IMAGES` | `3` | Previous images pinned per app/environment for rollback. |
| `HUB_IMAGE_PREFIX` | (none) | Registry mirror prefix for base images (e.g. `docker.io/library/`). |
| `HUB_PYPI_INDEX` | (none) | PyPI mirror used in app builds. |
| `HUB_ROLLOUT_TIMEOUT_S` | `90` | Readiness wait for a new version (blue/green). |
| `HUB_ROLLOUT_NAME_TIMEOUT_S` | `15` | Readiness wait after the final rename. |
| `HUB_ROLLOUT_DRAIN_S` | `5` | Drain time before the old version stops. |
| `HUB_ROLLOUT_INTERVAL_S` | `1` | Probe interval during a rollout. |
| `HUB_ALLOW_WITHOUT_API` | (off) | `1` = deployment pipeline accepts apps without an API. |
| `HUB_SCRIPTS_ALLOW_SELF_APPROVAL` | (off) | `1` = the author may approve their own deploy scripts (single-admin installs). |
| `HUB_AM_ORIGINATOR` | (off) | Actionable Messages provider id (Developer Dashboard): with the two below, the pending approval e-mails of the apps that ask for it (manifest `"approvals": {"outlook_card": true}`) carry an Outlook card (refresh and Approve/Reject in the e-mail). |
| `HUB_AM_AUDIENCE` | (off) | Application ID URI of the Entra app registered for Actionable Messages (the token's `aud`). |
| `HUB_AM_TENANT` | (off) | Tenant id (GUID) whose Entra tokens the hub accepts for the cards. |
| `HUB_APPROVALS_ALLOW_SELF` | (off) | `1` = the requester may decide their own approval request (testing a flow with one account); marked in the audit trail. Access requests stay locked. |
| `HUB_HOST_CPU` | detected | Host vCPUs used for capacity planning. |
| `HUB_HOST_MEMORY_GIB` | detected / `16` | Host memory used for capacity planning. |
| `HUB_RESERVE_SYSTEM_CPU` | `0.5` | vCPU reserved for the OS. |
| `HUB_RESERVE_SYSTEM_MEMORY_GIB` | `1` | Memory reserved for the OS. |
| `HUB_RESERVE_PLATFORM_CPU` | `1` | vCPU reserved for the platform containers. |
| `HUB_RESERVE_PLATFORM_MEMORY_GIB` | `2` | Memory reserved for the platform containers. |
| `HUB_CLI_DIST` | (repo build) | Folder with the CLI wheels offered for download. |

## Hub: backups

| Parameter | Default | What it does |
|---|---|---|
| `HUB_BACKUP_SCHEDULER` | on | `0` = scheduled backups off. |
| `HUB_BACKUP_TICK_S` | `15` | Scheduler tick. |
| `HUB_BACKUP_MISSED_GRACE_S` | `300` | How late a missed backup may still run. |
| `HUB_BACKUP_TZ` | `America/Sao_Paulo` | Time zone of backup schedules. |
| `HUB_BACKUP_DB_CONTAINER` | `app-hub-app-db` | Postgres container used for dumps. |
| `HUB_BACKUP_OFFSITE_URL` | (none) | Off-site copy (`https://key:secret@host/bucket/prefix` or `sharepoint://…`); secret - never commit. |
| `HUB_RESTORE_SAFETY_SNAPSHOT` | `1` | `0` = no "pre-restore" backup before a restore. |

## Hub: observability

| Parameter | Default | What it does |
|---|---|---|
| `HUB_TELEMETRY` | on | `0` = metrics and traces off. |
| `HUB_TELEMETRY_POLL_MS` | `2000` | Interval for pulling the apps' telemetry. |
| `HUB_ANALYTICS` | on | `0` = usage analytics off. |
| `HUB_ANALYTICS_RETENTION_DAYS` | `90` | Analytics retention. |
| `HUB_USAGE` | on | `0` = monthly active users (MAU) counting off. |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | (none) | OTLP/HTTP collector that receives traces and metrics. |
| `OTEL_SERVICE_NAME` | `hub` | Service name in exported telemetry. |
| `HUB_OTLP_TRACES_S` | `5` | Interval of the OTLP trace export. |

## Hub: development and tests

Do not use in production: the hub refuses dev mode alongside production settings.

| Parameter | Default | What it does |
|---|---|---|
| `HUB_DEV_MODE` | (off) | `1` = dev mode (no-store assets, `--reload`). |
| `HUB_DEV_RELOAD` | (off) | `1` = live reload over SSE (`/_dev/reload`). |
| `HUB_DEV_WATCH` | (none) | `path[@delay_ms],…` watched for live reload. |
| `HUB_DEPLOYMENT` | (none) | `production` marks a production install (dev mode refused). |
| `HUB_SSO_ENABLED` | (none) | Production marker only: dev mode is refused when set. |
| `HUB_DEMO_USERS` | (off) | `1` = demo accounts. |
| `HUB_DEMO_PASSWORD` | (dev value) | Shared password of the demo accounts; secret - never commit. |
| `HUB_DEMO_E2E_HOSTILE` | `0` | `1` = hostile test routes in the sample apps (E2E only). |

## Apps (SDK)

Injected by the platform into each app container (or by `hub dev`); read by `hub_sdk`.

| Parameter | Default | What it does |
|---|---|---|
| `HUB_APP_ID` | (empty) | The app's id. |
| `PORT` | `8080` | HTTP port the app listens on. |
| `HOST` | `127.0.0.1` | Bind address in the CLI app template. |
| `HUB_DB_URL` | (none) | The app's Postgres URL (`HUB_DB_URL_<APP>` takes precedence); contains a password. |
| `DATABASE_URL` | (none) | Database URL preferred by the SQLAlchemy helper (`sqlite:///…` in `hub dev`). |
| `DATABASE_URL_<APP>` | (managed) | Hub-managed variable holding the provisioned URL (`_STAGING` for staging); secret. |
| `HUB_INTERNAL_TOKEN` | (none) | Token the hub uses on `/_hub/*`; secret - never commit. |
| `HUB_PUBLIC_URL` | (none) | Public origin of the hub (absolute links in e-mails/approvals). |
| `HUB_STORAGE_URL` | (none) | Broker URL for storage, mail, SQL and approvals. |
| `HUB_STORAGE_TOKEN` | (none) | Broker token of this app × environment (from `HUB_STORAGE_TOKEN_<APP>_<ENV>`); secret - never commit. |
| `HUB_CONNECTIONS` | (none) | Bound connections, `name=type,…` (`HUB_CONNECTIONS_<APP>_<ENV>` managed by the hub). |
| `HUB_STORAGE_LOCAL_DIR` | (none) | Local folder replacing the broker in `hub dev`. |
| `HUB_SQL_LOCAL_FILE` | (none) | `.hub/connections.toml` with SQL connections in `hub dev`. |
| `HUB_S3_ENDPOINT` | (none) | App's own S3 endpoint (`_<APP>` suffix accepted). |
| `HUB_S3_BUCKET` | (none) | App's own bucket. |
| `HUB_S3_ACCESS_KEY` | (none) | S3 access key. |
| `HUB_S3_SECRET_KEY` | (none) | S3 secret key; secret - never commit. |
| `HUB_S3_REGION` | `us-east-1` | S3 region. |
| `HUB_SCRATCH_DIR` | `/scratch` | Writable work folder (the root is read-only). |
| `TMPDIR` | `/scratch` | Fallback for `HUB_SCRATCH_DIR`. |
| `HUB_JOBS_MODE` | `inline` | `process` = jobs run in a separate process (container image). |
| `HUB_JOBS_KILLED_PID` | (internal) | Set by the SDK supervisor for the restarted jobs process; do not set. |
| `HUB_JOB_LEASE_S` | `30` | Job lease (compose: 15). |
| `HUB_HEAVY_MAX` | `2` | Simultaneous heavy operations per process (429 beyond). |
| `HUB_MAX_BODY_MB` | `64` | Body cap for requests with `Idempotency-Key` (413 beyond). |
| `HUB_DB_POOL` | `12` | Handlers' connection pool (divided by `UVICORN_WORKERS`). |
| `HUB_IDEM_POOL` | `12` | Idempotency connection pool. |
| `HUB_JOBS_POOL` | `5` | Jobs connection pool. |
| `HUB_WORKER_DB_POOL` | `4` | Pool of the jobs process. |
| `UVICORN_WORKERS` | `1` | Web processes; pools and heavy slots are per process. |
| `HUB_APP_VERSION_MARKER` | `dev` | Build marker returned in `x-app-version`. |
| `HUB_TZ` | `America/Sao_Paulo` | Display time zone. |
| `HUB_MCP_ENABLED` | `1` | `0` = the app's MCP endpoint answers 404. |

## CLI

| Parameter | Default | What it does |
|---|---|---|
| `HUB_URL` | saved login | Hub address for `hub login`, `deploy`, `mcp` and the appearance shown by `hub dev`. |
| `HUB_TOKEN` | (none) | Personal token (CI); secret - never commit. |
| `HUB_TOKEN_FILE` | (none) | File with the personal token (`hub mcp`). |
| `HUB_MCP_PATH` | `/mcp` | MCP path for `hub mcp`. |
| `HUB_COMPARE_USER` | (none) | Login user for `hub compare --login`. |
| `HUB_COMPARE_PASSWORD` | (none) | Login password for `hub compare --login`; secret - never commit. |
| `APPDATA` | (system) | Windows: base folder of `hub-cli/credentials.json` and `hub-cli/update.json`. |
| `XDG_CONFIG_HOME` | `~/.config` | Linux/macOS: base folder of `hub-cli/credentials.json` and `hub-cli/update.json`. |
| `LOCALAPPDATA` | (system) | Windows: base folder of `hub-cli/versions/`, the versions the CLI installs when it follows the hub. |
| `XDG_DATA_HOME` | `~/.local/share` | Linux/macOS: base folder of `hub-cli/versions/`. |
| `CI` | (none) | Any value turns the automatic update of the CLI off. |

`hub dev` and `hub check` set `HUB_DATA_DIR`, `HUB_ASSET_DIRS` and `HUB_INTERNAL_TOKEN_<APP>` for the local hub and
the SDK variables above for the app.

## Installation

Read by `platform-py/scripts/install.sh` and the compose files (written to `.prod.env`).

| Parameter | Default | What it does |
|---|---|---|
| `HUB_PROJECT` | `app-hub` | Compose project and container prefix (must start with `app-hub`). |
| `HUB_PORT` | `8090` | Hub port on the host. |
| `HUB_BIND` | `127.0.0.1` | Host address the port binds to. |
| `HUB_BIND6` | `[::1]` | IPv6 bind (= `HUB_BIND` outside loopback). |
| `HUB_SUBNET` | `10.231` | App network range `A.B.<n>.0/24` (several instances per host). |
| `COMPOSE_PROFILES` | (none) | `demo-apps` starts the sample apps. |
| `HUB_APPS_JSON` | `./apps.json` | App registry mounted in the hub (`./apps.empty.json` = none). |
| `APP_HUB_APP_DB_PASSWORD` | (dev value) | Postgres password (hub and apps' databases); secret - never commit. |
| `APP_HUB_OBJSTORE_PASSWORD` | (dev value) | MinIO password; secret - never commit. |
| `APP_HUB_APP_DB_PASSWORD_<APP>` | (dev value) | Database role password of a sample app; secret - never commit. |
| `APP_HUB_APP_TOKEN` | `local` | Seed of the dev internal tokens when `HUB_INTERNAL_TOKEN_<APP>` is unset. |
| `HUB_AUDIT_HEAD_DIR` | (required in prod) | Host folder outside the data volume for the audit head. |
| `HUB_OBJSTORE_DIR` | Docker volume | Host folder for MinIO data. |
| `HUB_APPDB_DIR` | Docker volume | Host folder for the Postgres data. |
| `HUB_DATA_HOST_DIR` | Docker volume | Host folder for the hub `/data`. |
| `HUB_BIND_OPTS` | (none) | Extra bind-mount options (`:Z` under SELinux). |
| `HUB_APPDB_PORT` | `15433` | Debug port of the apps' Postgres on 127.0.0.1. |
| `HUB_APP_PORT_<APP>` | `91xx` | Debug port of an app on 127.0.0.1. |
| `HUB_DB_PUBLIC_BIND` | `0.0.0.0` | Address the published database port binds to. |
| `HUB_CA_FILE` | (none) | Corporate CA on the host, used in builds. |
| `HUB_CA_DIR` | (none) | Folder mounted at `/config/ca` in the hub. |
| `HUB_APK_MIRROR` | (none) | Alpine mirror for the MinIO build. |
| `HUB_GOPROXY` | (none) | Go module mirror for the MinIO build. |
| `HUB_TLS_DIR` | (none) | Folder with the edge TLS certificate and key. |
| `HUB_EDGE_TLS` | `plain.caddy` | Edge config: `tls.caddy` = HTTPS. |
| `HUB_EDGE_IMAGE` | `caddy:2.10.0-alpine` | Edge image. |
| `HUB_MINIO_IMAGE` | `app-hub-minio:<version>` | MinIO image. |
| `HUB_MC_IMAGE` | `app-hub-mc:<version>` | MinIO client image. |
| `HUB_REGISTRY` | `ghcr.io/alvesmaia` | Registry of the prebuilt images (`docker-compose.ghcr.yml`). |
| `HUB_VERSION` | (required) | Image tag with `docker-compose.ghcr.yml`. |
| `HUB_NO_SYSTEMD` | (off) | `1` = rootless Podman without systemd (own socket, `@reboot` start). |
| `HUB_ENGINE_STORE` | (none) | Podman storage folder when running without systemd. |
| `HUB_DEV_PUBLIC_URL` | `http://localhost:8090` | `HUB_PUBLIC_URL` in dev mode. |
| `APP_HUB_OTLP_ENDPOINT` | (none) | Sets `OTEL_EXPORTER_OTLP_ENDPOINT` in the observability profile. |

## Sample apps

| Parameter | Default | What it does |
|---|---|---|
| `INVENTORY_HOST` / `SUPPLIERS_HOST` / `SERVICEDESK_HOST` / `COLLECTOR_HOST` / `AUTOMATIONS_HOST` | `127.0.0.1` | Bind address of each sample app. |
| `<APP>_SHARED_ASSETS` | (none) | Folder with shared assets in local runs. |
| `INVENTORY_SEED_ROWS` / `SERVICEDESK_SEED_ROWS` | (scaled) | Exact number of seeded rows. |
| `HUB_SEED_SCALE` | `1` | Multiplier of the seeded rows. |
| `HUB_IMPORT_MAX_ROWS` | `300000` | Inventory: maximum rows per import. |
| `HUB_IMPORT_MAX_MB` | `50` | Inventory: maximum import file size. |
| `INVENTORY_IMPORT_MAX_SHEET_MB` | `300` | Inventory: maximum uncompressed XLSX sheet. |
| `INVENTORY_IMPORT_PARALLEL` | `1` | Inventory: simultaneous imports. |
| `HUB_EXPORT_MAX_ROWS` | `1000000` | Inventory: maximum rows per export. |
| `HUB_DEMO_SAGA_FAULTS` | (off) | Inventory: `1` = injectable saga faults (tests only). |
| `HUB_ATTACH_MAX_MB` | `20` | Suppliers: attachment size cap (`_SUPPLIERS` suffix accepted). |
| `HUB_EXTAPI_URL` | (none) | Suppliers: external lookup API. |
| `HUB_EXTAPI_TIMEOUT_MS` | `1500` | Suppliers: lookup timeout. |
| `HUB_SERVICEDESK_APPROVER_ROLES` | `Administrador` | Service desk: roles that approve. |
| `HUB_SERVICEDESK_FINAL_APPROVERS` | demo reader | Service desk: e-mails of the final approvers. |
| `HUB_SESSION_CAPACITY` | `2000` | Service desk: in-memory session capacity. |
| `HUB_SESSION_REPORTS` | `3` | Service desk: reports per session. |
| `COLLECTOR_PUBLIC_URL` | (none) | Collector: public base for shared links. |
| `COLLECTOR_SHUFFLE_SEED` | (random) | Collector: fixed shuffle seed (tests). |
| `AUTOMATIONS_ADMIN_ROLES` | `Administrador,Power User` | Automations: roles that manage automations. |
| `AUTOMATIONS_VIACEP_URL` | `https://viacep.com.br` | Automations: postal-code sample API. |
| `AUTOMATIONS_BRASILAPI_URL` | `https://brasilapi.com.br` | Automations: holidays sample API. |
