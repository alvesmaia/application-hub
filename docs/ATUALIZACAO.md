# Version update (Python hub)

Applies to installations made by `platform-py/scripts/install.sh` or by the checklist in `docs/IMPLANTACAO.md`.
Read the [`CHANGELOG.md`](../CHANGELOG.md) of the new version first (section "Attention" when there is a manual step).
Commands are run from `platform-py/`; abbreviate compose like this:

```bash
dc() { docker compose --env-file .prod.env -f docker-compose.yml -f docker-compose.apps.yml -f docker-compose.prod.yml "$@"; }
curl -s http://127.0.0.1:${HUB_PORT:-8090}/healthz     # {"status":"ok","version":"<current>"}
```

## Moving to the single Postgres (installs from before it)

Before, the hub's database had its own server (`<project>-db`). `install.sh`, `hub-start.sh`, `dev.sh` and
`hub_update.py` stop while that container exists, because the new compose would open an empty `hub` database. Once,
with a short stop of the hub:

```bash
git pull                                              # this version
bash scripts/install.sh --config-only --yes           # nothing changes but the new secrets (see below); or add them by hand
dc build                                              # images of this version (the roles job runs the new hub image)
dc up -d --no-deps app-hub-app-db                     # the apps' server with the new settings (reserved connections)
bash scripts/db-merge.sh --project "$P"               # stops the hub, moves `hub` over, compares the rows
dc up -d                                              # the hub on the single server + the app-hub-db-roles job
```

- `db-merge.sh` keeps a dump in `.secrets/db-merge/`, never overwrites a `hub` database that already has tables, and
  leaves the old server stopped as `<project>-db-merged-<date>` (rollback: `docker rename` it back, `docker start` it and
  go back to the previous version). Remove it, and its volume `<project>-db-data`, once the hub runs well.
- New secrets: `APP_HUB_APP_DB_PASSWORD_<APP>` (the sample apps' own roles). A rerun of `install.sh` with the existing
  `.prod.env` generates only what is missing; `APP_HUB_DB_PASSWORD` is no longer used.
- At boot the hub moves the seeded `DATABASE_URL_<APP>` variables off the superuser to each sample app's role.

## Sample apps' databases as `app_<id>` (0.8.0, automatic)

Before 0.8 the sample apps' databases and roles were the bare ids (`inventory`, `suppliers`…). From 0.8 they are
`app_<id>`, like any app. Nothing to run: on the update the `app-hub-db-roles` job renames each database, its role and
its read group (`hub_read_<id>` → `hub_read_app_<id>`), and points the read accounts at the new names; the data stays.
`hub_update.py` runs that job before recreating the apps, and the hub rewrites the stored `DATABASE_URL_<APP>`
connections at boot. Read accounts keep their passwords; in a SQL client, change the database to `app_<id>`.

## Sample apps in English (0.4.0, once)

0.4.0 renames the sample apps: `ativos`→`inventory`, `fornecedores`→`suppliers`, `servicos`→`servicedesk`,
`coletor`→`collector`, `automacoes`→`automations` (URLs, containers, databases, roles, secrets, buckets, job kinds and
the hub's data). Once, coming from 0.3.x (the hub and the sample apps stop for about two minutes):

```bash
git fetch --tags && git checkout v0.4.0
bash scripts/install.sh --config-only --yes          # new secret names, if missing
dc build                                              # hub + sample app images of this version
bash scripts/rename-sample-apps.sh --yes              # backups in .secrets/rename-apps/, then renames everything
dc up -d                                              # the stack under the new ids
```

- The script dumps the apps' Postgres, copies `.prod.env` and the hub's `/data` stores to `.secrets/rename-apps/`
  (0600) before changing anything; it renames each database and role (passwords kept), the job kinds inside them,
  copies the buckets (the old ones stay), renames the `.prod.env` keys keeping their values, reseals the hub's
  secrets under the new variable names (it needs the same master key as the hub) and removes the old containers and
  networks. Every step skips what is already done.
- Rollback: `bash scripts/rename-sample-apps.sh --yes --reverse`, then `git checkout v0.3.2 && dc build && dc up -d`.
- Staging of a sample app is deployed again from Implantações. Old bookmarks to `/apps/<old-id>` answer 404.
- Measured on a test install with the sample apps and their seed data: ~1 min 40 s without the hub and the apps.

## Zero downtime (recommended)

The hub's port belongs to the edge (`<project>-edge`, Caddy), which only sends traffic to whoever answers `/healthz`. The
command below makes the backup, starts a copy with the new version, replaces the hub while the copy serves traffic, watches for
5 min and, if the new version fails, **goes back automatically** to the previous one:

```bash
git fetch --tags && git checkout v<version>      # or: git pull on main
python scripts/hub_update.py --build             # builds from the current code
python scripts/hub_update.py --build --config    # also when only .prod.env changed (same image): the hub reads the new values
python scripts/hub_update.py --image <image>    # or: ready-made image (GHCR)
python scripts/hub_update.py --rollback          # roll back later, by hand
```

Once the new hub is healthy, it applies the rest of the compose without touching the hub (`up -d --no-deps` of the
apps, the edge and the databases): only what the new version changed is recreated (new limits, a new app), so no
`dc up -d` afterwards. Options: `--project` (HUB_PROJECT, default `app-hub`), `--watch <s>` (observation, default
300), `--hub-only` (swap only the hub), `--no-backup`, `--backup-dir` (default `~/backup-hub/<date-time>`), `--keep` (after a successful update only the 2
newest of those backups stay, a few GB each; `0` keeps them all; other folders in the directory are left alone). Open connections (SSE, WebSocket) drop during the switch and reconnect
on their own. The automatic rollback undoes the code, not the data: if the new version changed the data format, restore the
backup (§5). That is why the hub's migrations are additive only (the previous version keeps reading the data).

**First time with the edge** (installations prior to 0.3.0): the `dc up -d` in §3 creates the edge, which takes over the
`HUB_PORT` of the hub (a ~10 s stop, this time only). After that, use `hub_update.py`.

New version notice in Administração › Saúde (Administration › Health): `HUB_UPDATE_CHECK=1` in `.prod.env`.

The steps below are the manual path (with a short stop).

## 1. Backup (always)

```bash
P=$(grep -E '^HUB_PROJECT=' .prod.env | cut -d= -f2); P=${P:-app-hub}
mkdir -p ~/backup-hub && cd ~/backup-hub
docker exec "$P-app-db" pg_dumpall -U hub > app-db.sql   # the one Postgres: the hub's database and the apps'
docker run --rm -v "$P-data:/d:ro" -v "$PWD:/b" alpine tar czf /b/hub-data.tgz -C /d .
docker run --rm -v "$P-objstore-data:/d:ro" -v "$PWD:/b" alpine tar czf /b/objstore.tgz -C /d .
cd -
```

Also keep the vault master key (`/data/master.key` or `.secrets/master.key`) and `.prod.env` - without the
key, the encrypted secrets cannot be opened.

## 2. New code

```bash
git fetch --tags
git checkout v<version>          # or: git pull on main
diff <(grep -oE '^[A-Z_]+' prod.env.example | sort -u) <(grep -oE '^[A-Z_]+' .prod.env | sort -u)   # new variables?
```

## 3. Rebuild and start

```bash
dc build                        # hub and apps from source (or: -f docker-compose.ghcr.yml pull, HUB_VERSION=<version>)
dc up -d                        # recreates only what changed
curl -s http://127.0.0.1:${HUB_PORT:-8090}/healthz     # check the new version
```

Only the hub changed? `dc build app-hub-web && dc up -d --no-deps app-hub-web` (the apps stay up).

## 4. Migrations

- **Hub state database** (`hub`, in `app-hub-app-db`): the hub creates/updates its own tables at boot (no manual step).
- **File data** (`/data`: users, vault, administration): the format is migrated at boot; old versions are
  read and rewritten in the new format.
- **App databases** (`app-hub-app-db`): each app applies its own migrations when it starts (`hub_sdk`).
- Manual steps, when they exist, are in the version's CHANGELOG.

## 5. Check and roll back

Check login, `/apps/<id>`, Administração › Saúde (Administration › Health) and the logs (`docker logs <project>-web`). If something goes wrong:

```bash
git checkout v<previous-version> && dc build && dc up -d
# incompatible data? restore the step 1 backup (stop the stack, restore volumes and dumps, start again)
```
