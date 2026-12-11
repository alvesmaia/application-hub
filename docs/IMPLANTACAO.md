# Deployment - Python hub (platform-py): new server

Short checklist. From `platform-py/`, Docker Compose >= 2.24.

**Shortcut:** `bash scripts/install.sh` in a terminal asks for each option (admin, port, bind, public URL, project,
network range, sample apps), shows a summary and asks for confirmation. With options it skips the questions but
still shows what it will do and asks `Continuar? (s/N)` (default no); `--yes` counts as that consent (required
without a terminal): `bash scripts/install.sh --yes --admin-email voce@empresa.com --public-url https://hub.empresa.com` does the
steps below (new secrets, images built from source, master key, first administrator, start-up). Then follow from the
item "Tunnel/TLS proxy" onwards. Managed from git (GitHub Environments): [below](#deploy-from-a-github-repository-recommended). Updates: [`ATUALIZACAO.md`](ATUALIZACAO.md). Behind a corporate proxy, with an
inspecting CA, internal mirrors or without a systemd user session: [`REDE-CORPORATIVA.md`](REDE-CORPORATIVA.md)
(start with `install.sh --doctor`).

**Stack options** (in `.prod.env`; defaults = original installation): `HUB_PROJECT` (project prefix, containers,
volumes, networks and images; `app-hub`), `HUB_PORT` (8090), `HUB_BIND` (127.0.0.1), `HUB_SUBNET` (10.231 → networks
`10.231.<n>.0/24` for the apps), debug ports `HUB_APPDB_PORT`/`HUB_APP_PORT_<APP>`, `HUB_MINIO_IMAGE`/`HUB_MC_IMAGE`.
**Sample apps** (ativos, fornecedores, servicos, coletor) only start with `COMPOSE_PROFILES=demo-apps`; without them use
`HUB_APPS_JSON=./apps.empty.json` (empty catalog). The apps' database (`app-hub-app-db`) always starts.

## Deploy from a GitHub repository (recommended)

The server's configuration (`platform-py/.prod.env`) and the hub version live in a **private deployment repository**
of the company; nobody edits the server by hand. It is not a fork: this repository stays the upstream.

1. Create the repository from `platform-py/deploy-template/` (copy its content, `.github/` included):
   `hub-version` (the pinned release, e.g. `v0.28.0`), `environments/<environment>.env` (plain settings only),
   `.github/workflows/deploy-hub.yml` and `.github/CODEOWNERS` (set your team).
2. In the repository settings: one **Environment** per server (`production`, `staging`), with required reviewers on
   `production`; secrets (passwords, tokens) as **Environment secrets** with the `.prod.env` name
   (e.g. `HUB_AUDIT_HEAD_TOKEN`); protect `main` (pull request + review).
3. On each server, a **self-hosted runner** with the label `app-hub-<environment>`, run by the user that owns the
   engine (Docker/rootless Podman), with `git` and `python3`.
4. Repository variables (optional): `DEPLOY_ENVIRONMENTS` (default `["production"]`, e.g. `["staging","production"]`:
   deployed in that order, a failure stops the next), `DEPLOY_HUB_DIR` (hub checkout on the server, default
   `~/application-hub`), `DEPLOY_HUB_REPO` (internal mirror of this repository), `DEPLOY_INSTALL_ARGS` (`install.sh`
   options for the first install, e.g. `--project app-hub --port 8090 --public-url https://hub.empresa.com
   --admin-email voce@empresa.com`).

**When it runs:** a push to `main` that touches `hub-version` or `environments/` deploys at once. GitHub fires no event
when an Environment secret or variable changes: after changing one, run the workflow by hand (Actions › Deploy hub ›
Run workflow). Each run checks out the pinned version and runs `platform-py/scripts/deploy.sh`:

- `.prod.env` = what is on the server < `environments/<environment>.env` < Environment variables < Environment secrets.
  Keys the repository does not mention keep their value (the secrets `install.sh` generated stay on the server).
  Only `HUB_*`, `APP_HUB_*`, `OTEL_*`, `COMPOSE_PROFILES` and `DOCKER_GID` are taken (`.prod.env` is the hub
  container's environment; organization secrets never reach it). The log shows key names, never values.
- First run on an empty server: `install.sh --config-only` + the repository's values + `install.sh --yes`. The first
  administrator's password stays in `platform-py/.secrets/primeiro-acesso.txt` on the server.
- Later runs: when the version or `.prod.env` changed, `hub_update.py --build` (no downtime, automatic rollback,
  [`ATUALIZACAO.md`](ATUALIZACAO.md)); otherwise nothing.

**Refused (nothing is applied):** a key with a secret-looking name (`PASSWORD`, `TOKEN`, `SECRET`, `*_KEY`) in the
repository file; a value with spaces, quotes, `$`, `` ` ``, `;`, `&`, `|`, `<`, `>`, `\`, parentheses or a leading
`~` (URL-encode it, `%xx`); and, after the first install, a new value for `APP_HUB_APP_DB_PASSWORD*`,
`APP_HUB_OBJSTORE_PASSWORD`, `HUB_INTERNAL_TOKEN_*`, `HUB_PROJECT` or `HUB_SUBNET` - the database, MinIO and the
apps keep the old one, so changing only the file breaks the stack. Rotate those on the server first (procedure in
`prod.env.example`), then store the new value in GitHub. The vault master key (`/data/master.key`) never goes to
GitHub.

## Postgres: one server

The hub and the apps share one Postgres (`app-hub-app-db`): the hub's `hub` database next to one database per app, one
superuser password (`APP_HUB_APP_DB_PASSWORD`). What isolates the apps there:
- **Data:** each app has its own role and database (`app_<id>`, created by «Provisionar banco»; the sample apps get
  theirs, with the same `app_<id>` names, from the `app-hub-db-roles` job on every `up`): no superuser, `REVOKE ALL … FROM PUBLIC`, `CONNECTION LIMIT 40`.
  The hub closes its own database to `PUBLIC` at boot, and backups/restores never touch the `hub` database.
- **Runaway queries:** per-role limits, applied when provisioning (and refreshed on an already provisioned app):
  `HUB_APP_DB_STATEMENT_TIMEOUT` (5min), `HUB_APP_DB_IDLE_TX_TIMEOUT` (5min, a forgotten open transaction),
  `HUB_APP_DB_TEMP_FILE_LIMIT` (5GB; `-1` = none).
- **Connections:** `max_connections=200` with 30 reserved for superusers, so the hub still connects when the apps use
  every normal slot.
- **Not isolated:** total CPU, I/O and disk space (Postgres has no per-database quota); watch them in Administração › Saúde.

An app can still use another Postgres by hand: point its `DATABASE_URL_<APP>` variable (Administração › Variáveis) at
it. The hub's backup, restore, staging clone and password rotation only act on the platform's server.

**Installs from before the single Postgres** had the hub's database in its own server (`<project>-db`); see
[`ATUALIZACAO.md`](ATUALIZACAO.md) («Moving to the single Postgres»).

**MinIO/mc:** there is no usable public image; `infra/minio/Dockerfile` builds from the official source code (pinned tags;
AGPL-3.0, a separate program used only over the network - see `NOTICE`). `install.sh` generates `<project>-mc` and `<project>-minio`;
manually: `docker build --target mc -t app-hub-mc:0.10.0 infra/minio` before `up --build` (the hub copies the `mc`).

**Ready-made images (GHCR):** the workflow `.github/workflows/images.yml` is **manual** (Actions › images › Run workflow,
input `version`) and publishes `ghcr.io/<owner>/app-hub-{web,minio,mc,ativos,fornecedores,servicos,coletor}:<version>`
(+ `latest`). To use: `HUB_VERSION=<version> docker compose --env-file .prod.env -f docker-compose.yml
-f docker-compose.apps.yml -f docker-compose.prod.yml -f docker-compose.ghcr.yml pull` and then `… up -d`
(`HUB_REGISTRY` changes the registry). GHCR packages start private: make them public in the package settings.

- [ ] `cp prod.env.example .prod.env && chmod 600 .prod.env`; fill in **all** required variables with new values per server (`openssl rand -hex 24`): `HUB_PUBLIC_URL` (https),
      `APP_HUB_APP_DB_PASSWORD`, `APP_HUB_OBJSTORE_PASSWORD`, `APP_HUB_APP_DB_PASSWORD_<APP>` and `HUB_INTERNAL_TOKEN_<APP>`
      (4 each). Optional: CIDRs
      (`HUB_ADMIN_ALLOWED_CIDRS`, `HUB_TRUSTED_PROXIES`, `HUB_BROKER_APP_CIDRS`), `HUB_USER_SIG_KEY`, telemetry,
      `HUB_SOURCE_URL` (GitHub link in the header; default the project repo, empty = hidden, only `https://`).
      **Do not** set `HUB_DEMO_USERS`/`HUB_DEMO_PASSWORD`.
- [ ] Start: `docker compose --env-file .prod.env -f docker-compose.yml -f docker-compose.apps.yml -f docker-compose.prod.yml up -d --build`
      (refuses to start if a variable is missing; Secure cookies; app test routes disabled). Sample apps: `COMPOSE_PROFILES=demo-apps` in `.prod.env`.
- [ ] Vault master key: created at `/data/master.key` on the first boot - copy it off the server (without it the encrypted secrets cannot be opened).
- [ ] First administrator (nothing secret in the log): `docker compose ... run --rm --no-deps app-hub-web python -m hub.admin create-admin --email voce@empresa.com --out /data/primeiro-acesso.txt`;
      read the temporary password from the file (`docker cp`), delete it from the volume; changing the password is mandatory on the first login.
- [ ] Tunnel/TLS proxy to `127.0.0.1:8090`; check `/healthz`, login, `/apps/<id>` and `/.well-known/oauth-authorization-server`.
- [ ] Backup before any change: volume `app-hub-data` + `pg_dumpall` of `app-hub-app-db`.
- [ ] E2E/ui-sweep only on a temporary instance (`scripts/tmp-instance.sh`), never with demo accounts in production.

## Read access to the database from other machines (dashboards, SQL clients)

Off by default: the apps' Postgres is published only on `127.0.0.1` (debug port). To let dashboards (Power BI,
Metabase, Grafana) and SQL clients read the data by host and port:

```bash
bash platform-py/scripts/install.sh --db-public-port 5432 [--db-allowed-cidrs 10.0.0.0/8] [--db-public-host db.empresa.com]
```

The interactive installer asks it under the advanced options, and a rerun on an existing install asks it once (or
takes the flags above); the rerun recreates the database container with the port. `--no-db-public` turns it off.

- **Who gets in:** only the read accounts made in **Administração › Usuários › Acesso ao banco** (members of
  `hub_readers`), always over TLS (`sslmode=require`), from `HUB_DB_ALLOWED_CIDRS` when given; without it, from any origin that reaches the port (for a server reachable only from the corporate network or VPN: the network limits it). The hub's and the apps'
  service roles stay reachable only from the Docker networks. The hub writes `pg_hba.conf` and turns TLS on.
- **Certificate:** self-signed, made once (its SHA-256 fingerprint is on the page). To use the company's, mount the
  files in the hub container and set `HUB_DB_TLS_CERT_FILE`/`HUB_DB_TLS_KEY_FILE`.
- **Accounts:** made by whoever manages users, each with a responsible person, the databases it reads (production
  and/or staging; the hub's own database only through its separate "Banco do hub" option: sessions and tokens
  there are hashes, the vault, users and audit live in files, and its tables may change between versions), a validity (1–365 days, enforced by Postgres) and read only (`default_transaction_read_only`,
  60 s per query, 5 connections). The password is shown once; "Nova senha" makes another. Deactivating the responsible
  person, or "Revogar todos os acessos", suspends their accounts and ends their open sessions.
- **Source address:** the allowed networks are checked against the client's real address. Rootful Docker on Linux and
  rootless Podman with `pasta` keep it; an engine that rewrites it (the connection shows up as a Docker gateway) is
  refused: fail closed. With the option on, the `127.0.0.1` debug port also stops accepting the service roles.

## Sizing (simultaneous users)

Measured with `platform/loadtest/py-load.mjs` on an isolated stack (`install.sh --project app-hub-load`), on 13/10/2026,
version 0.2.0. Script of a real person (Home, catalog, opening the ativos app, browsing, searching, Inbox) with ~2 s
pause between clicks; criteria p95 < 300 ms and errors < 0.1%.

| Simultaneous users | req/s | p50 | p95 | p99 | Errors |
|---|---|---|---|---|---|
| 25 | 11.8 | 12 ms | 87 ms | 112 ms | 0% |
| 50 | 23.4 | 13 ms | 83 ms | 112 ms | 0% |
| 100 | 46.9 | 18 ms | 120 ms | 218 ms | 0% |
| 200 | 84.4 | 129 ms | 1020 ms | 1361 ms | 0% (slow) |

**One instance serves ~100 to 200 simultaneous users** (on the order of 1,000 registered users with normal use
throughout the day). The limit is the hub running in a single process (one CPU core); memory stays at ~110 to 140 MiB.

Re-measured on 13/10/2026 (same machine, script and criteria; version with the replica fixes):

| Hub | Supports | Next step |
|---|---|---|
| 1 container | 200 users (p95 185 ms) | 300: p95 885 ms |
| 2 containers behind the edge (`round_robin`) | 300 users (p95 212 ms, 139 req/s) | 400: p95 671 ms |

More processes in the same container (`uvicorn --workers`) do **not** work: each process tries to open the internal broker
port (8081) and fails. To scale = more hub containers behind the edge, splitting the state database
(`HUB_STATE_DB_URL`) and the data volume. The compose file does not yet ship this mode ready (see `docs/PENDENCIAS.md`).
Repeat the measurement after changes to the gateway, the session or the database:

```bash
HUB=http://127.0.0.1:<port> HUB_DEMO_PASSWORD=… node platform/loadtest/py-load.mjs --steps 25,50,100,200
```

Re-measured on 27/11/2026 on the isolated test instance (`app-hub-iso`, 5 sample apps plus 2 deployed, same
machine, `--app inventory`), before and after the navigation performance work (lock-free state reads, `ops.json`
snapshot and pruning, compressed and versioned assets):

| 100 users | p50 | p95 | p99 | Errors |
|---|---|---|---|---|
| v0.13.0 | 75 ms | 414 ms | 568 ms | 0% |
| v0.14.0 | 43 ms | 331 ms | 479 ms | 0% |

The busier instance explains the gap to the 13/10 numbers; compare new measurements with this table, on the same
kind of instance.


## Podman rootless (RHEL, Rocky, Fedora)

Tested on Rocky 9 with Podman 5.8, user without root/sudo (`docs/TESTE-IMPLANTACAO-RHEL-ROOTLESS.md`).

Ask IT (root, once):
- `dnf install podman podman-docker git` and `loginctl enable-linger <user>` (without linger the hub goes down on logout);
- delegate CPU to the user - RHEL 9 delegates only `memory pids`; without this the apps' CPU limits stay off:
  `/etc/systemd/system/user@.service.d/delegate.conf` with `[Service]` and `Delegate=cpu cpuset io memory pids`,
  then `systemctl daemon-reload` and a new login of the user.

As the user:
- `systemctl --user enable --now podman.socket`;
- compose without root: `install.sh` offers to download it (or run with `--get-compose`) - official binary at a fixed version,
  sha256 checked, in `~/.local/bin/docker-compose`; the `docker compose` from `podman-docker` uses it;
- `bash platform-py/scripts/install.sh …` detects rootless Podman and writes to `.prod.env`
  `HUB_CONTAINER_SOCKET_HOST=$XDG_RUNTIME_DIR/podman/podman.sock` and `DOCKER_GID=0`. With `--bind` outside loopback
  it also writes `HUB_BIND6` (Podman already occupies IPv6).

The hub detects Podman through the API: the apps' tmpfs with `U` (Podman does not accept `uid=`) and, without the `cpu`
controller delegated, builds and creates the containers without a CPU limit (memory and pids stay limited).

## Remove an application

**Aplicações › Containers** (Applications › Containers), the app's production row › details › **Remover aplicação**
(Remove application). Works for any app: one deployed through the hub (`apps.dynamic.json`) or a sample app of the
read-only registry file. The modal asks for the app's name (display name or id, any case), no password (Entra users have none in the hub); two
options: **Fazer backup do banco antes de apagar** (back up the database first; on by default) and **Manter os dados**
(keep the database, storage and backups; only take the app out of the hub). API/MCP: `POST /api/v1/apps/{app}/remove`
(`apps_remove`, destructive: MCP asks for the `confirm_token`).

It runs as a job (`GET /api/ops/jobs/{id}`), one log line per step (Logs, source `ops`), and one audit entry
"Aplicação removida" (scope = the app) lists the steps; the audit trail itself is never deleted. Order:

1. Refused while a deployment, blue/green switch, backup or restore runs for the app, or while it is in maintenance.
2. Optional backup "Pré-remoção" of production (database, bucket, volumes). If it fails, nothing is removed.
3. Out of the catalog and the gateway (`<data>/apps.removed.json` keeps it out on every boot; `apps.dynamic.json`
   loses it), so the supervisor no longer heals or revives it.
4. Containers `app-hub-app-<id>`, `…__staging`, `…__new` and every tag of the image `app-hub-app-<id>`
   (`keep-*`, `keep-stg-*`, `baseline-*`).
5. Connections lose the app's bindings; the provisioned bucket, its MinIO user and its connection are deleted.
6. Databases `app_<id>` and `app_<id>_staging`, only when marked by the hub (`hub-managed:app=<id>`, or
   `hub-managed:demo=<id>` for a sample app; anything else is kept and reported), with the roles `hub_read_<db>` and
   `hub_bkp_<db>`; read accounts (`ro_*`) stop listing the database.
7. Variables bound only to the app (internal token, `DATABASE_URL_<APP>`, broker variables, the app's own) are
   deleted, shared ones lose the binding; roles, Settings lists, flags, SLOs and the monitored service lose the app.
8. Deployments, policies, schedules, limits and approvals in `ops.json`; packages, the outbox cursor, the volumes
   `<data>/apps/<id>[__staging]` and old backups (the "Pré-remoção" one stays in `<data>/backups/<id>/`).
9. Personal tokens lose the app (one left with no app is revoked: an empty list would mean every app); favorites,
   recent pages and Inbox access grants too. Incidents, metrics, analytics and usage stay as history.

With **Manter os dados**, steps 5 to 8 keep the database, the bucket (unbound), the volumes and the backups; deploying
the same id again reuses them. Other replicas keep the app in memory until they restart (same as a new app).

**Sample apps** are removed one by one, like any app (no bulk removal). While the compose profile `demo-apps` is on, their containers and databases come back on the next
`docker compose up`; the hub keeps hiding them (`apps.removed.json`). To stop them for good: `install.sh --no-demo-apps`
on a new install, or remove `COMPOSE_PROFILES=demo-apps` (and set `HUB_APPS_JSON=./apps.empty.json`) in `.env`/`.prod.env`.

## Register the app in Entra ID

Sign-in with Microsoft (OIDC authorization code + PKCE, v2 endpoints). Optional: without configuration the hub shows only local login.

1. Azure portal › **Microsoft Entra ID › App registrations › New registration**. Name: the hub's name. Account types: "this directory only" (one tenant) or "any organizational directory" (multi-tenant).
2. **Redirect URI**, platform **Web**: `<HUB_PUBLIC_URL>/auth/entra/callback` (e.g. `https://hub.empresa.com.br/auth/entra/callback`). Also add `<HUB_PUBLIC_URL>/login` (return from single logout). They must match `HUB_PUBLIC_URL` exactly.
3. Copy **Application (client) ID** → `HUB_ENTRA_CLIENT_ID` and **Directory (tenant) ID** → `HUB_ENTRA_TENANT_ID` (multi-tenant: `organizations` + `HUB_ENTRA_ALLOWED_TENANTS`).
4. **Certificates & secrets › New client secret**: store the value in the hub's vault (recommended; with `app-hub-web` stopped:
   `docker compose ... run --rm --no-deps -T app-hub-web python -m hub.admin set-entra-secret < arquivo`, then delete the
   file) or in a file outside git (`chmod 600`) pointed to by `HUB_ENTRA_CLIENT_SECRET_FILE`. Note the expiry date and renew before it expires.
5. **API permissions**: `openid`, `profile`, `email` (Microsoft Graph, delegated) - already included by default.
6. Optional, roles by group: **Token configuration › Add groups claim** (security group IDs) or create **App roles** and assign them in *Enterprise applications*. Map them in `HUB_ENTRA_ROLE_MAP` (`{"<group objectId or app role value>":"Administrador"}`). With a mapping, the user's roles are synced on every login; with no mapped group, whoever signs in for the first time gets `HUB_ENTRA_DEFAULT_ROLE` (default `User`; the default roles are `Administrador`, `Power User` and `User`). A default role that manages users (e.g. `Administrador`) is ignored and `User` is used: admin comes only from a mapped group or from an administrator. The installer's account (`Administrador`) takes the person's name on the first Entra sign-in with the same e-mail.
7. Set `HUB_SSO_PROVIDER=entra` and restart `app-hub-web`. Check it in **Administração › Configurações › Login único (SSO)** (Administration › Settings › Single sign-on (SSO)).

Rules: the id_token is validated (signature by the cached JWKS, issuer, audience, nonce, validity, tenant); `HUB_ENTRA_ALLOWED_DOMAINS` restricts e-mail domains; a user deactivated in the hub cannot sign in; the first sign-in creates the user (origin "Entra ID" in Usuários - Users) or links to a local user with the same e-mail. SSO sign-ins and refusals go to the audit trail. Local login stays on (`HUB_LOCAL_LOGIN=1`) so the administrator can sign in even if Entra fails; `HUB_LOCAL_LOGIN=admins` leaves e-mail/password only for administrators.

## Connect AI clients (MCP) with single sign-on

The hub is the OAuth 2.1 server for `/mcp` itself: the client registers on its own, opens the browser, the user signs in
(e-mail/password or "Microsoft SSO", if Entra is configured), approves the consent and the client receives
a **hub** token, valid only at `/mcp`. No extra scope in Entra: only `openid`, `profile`, `email`. The Entra
token stays in the hub; the client never calls Graph. Do not register the clients' `localhost` URIs in Entra.

Requirements: `HUB_PUBLIC_URL` on `https://` (it is the token issuer) and `[mcp.oauth] enabled = true` in the hub
configuration (default). In all clients the URL is `<HUB_PUBLIC_URL>/mcp`, **without** an `Authorization` header: without a token,
the client receives the 401 with the discovery and starts the sign-in in the browser.

- **Claude Code:** `claude mcp add --transport http application-hub https://hub.empresa.com.br/mcp`; then, in the session, `/mcp` › `application-hub` › *Authenticate*.
- **GitHub Copilot CLI:** in the session, `/mcp add` › type *HTTP* › URL `https://hub.empresa.com.br/mcp` (no headers) › save (Ctrl+S); on the first call the browser opens for sign-in. Via file
  (`~/.copilot/mcp-config.json`): `{"mcpServers": {"application-hub": {"type": "http", "url": "https://hub.empresa.com.br/mcp", "tools": ["*"]}}}`.
  In GitHub organizations, MCP use may need to be enabled by the organization's administrator.
- **Copilot in VS Code / desktop app:** *MCP: Add Server* › *HTTP* › the same URL; via file, `.vscode/mcp.json`
  with `{"servers": {"application-hub": {"type": "http", "url": "https://hub.empresa.com.br/mcp"}}}`. The client
  asks to authenticate and opens the browser.

The user sees and revokes the connections in **Conta › Acessos › Apps autorizados** (Account › Access › Authorized apps); the administrator cuts every access of a person (sessions, tokens, authorized apps) with **Revogar todos os acessos** in Users, and deactivating the account ends them too. The CLI signs in with `hub login` (device code approved in the browser; 30 days unused, 90 days at most). Client without OAuth support: personal token (`hubt_…`) in the
`Authorization: Bearer` header. Scenario covered by `platform-py/tests/test_oauth_entra.py`.
