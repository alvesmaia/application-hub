#!/usr/bin/env bash
# ISOLATED hub instance for the full validation (E2E with restore/import, blue/green, OAuth): empty state,
# the one Postgres (hub + apps databases), object store and the 4 OWN apps on their own network. The containers use
# the `app-hub-iso-*` prefix and join the network with the stack's aliases (`app-hub-app-db`,
# `app-hub-objstore`, `app-hub-app-<id>`, `app-hub-web`), so `apps.json`/`app-env.json` apply unchanged - nothing
# talks to production. Dev passwords (hubpy-*), demo users, the E2E hostile route enabled, HUB_PUBLIC_URL = this port.
#   bash scripts/iso-instance.sh up      # http://127.0.0.1:8093 (demo password in .iso-instance.env)
#   bash scripts/iso-instance.sh down    # removes containers, network, volumes and app-hub-iso-* images
set -euo pipefail
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"  # absolute: "$0" stops resolving after the cd below
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
P=app-hub-iso
NET=$P-net
PORT=${ISO_HUB_PORT:-8093}
ENVF=.iso-instance.env
IMG=$P-web
APPS=(inventory suppliers servicedesk collector automations)
tok() { grep -A3 "\"HUB_INTERNAL_TOKEN_$(echo "$1" | tr a-z A-Z)\"" app-env.json | sed -n 's/.*"value": "\(.*\)".*/\1/p'; }

case "${1:-}" in
up)
  bash "$SELF" down >/dev/null 2>&1 || true
  docker build -q -f Dockerfile -t "$IMG" .. >/dev/null
  # images of this checkout's apps (app-hub-iso-<id>): never retags the production app-hub-<id> images
  for a in "${APPS[@]}"; do
    df=demo-apps-py/$a/Dockerfile
    [ "$a" = collector ] && df=Dockerfile.collector
    docker build -q -f "../platform/$df" -t "$P-$a" ../platform >/dev/null
  done
  docker network create --label hub.py=1 "$NET" >/dev/null
  for v in data appdb obj; do docker volume create --label hub.py=1 "$P-$v" >/dev/null; done
  PW=$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 20)A1
  (umask 077; printf 'HUB_DEMO_PASSWORD=%s\nHUB=http://127.0.0.1:%s\nHUB_PUBLIC_URL=http://127.0.0.1:%s\n' "$PW" "$PORT" "$PORT" > "$ENVF")
  run() { docker run -d --label hub.py=1 --network "$NET" "$@" >/dev/null; }
  # read access from other machines (HUB_DB_PUBLIC=1 HUB_DB_ALLOWED_CIDRS=... in the caller): the database on PORT+3
  dbpub=() dbport=()
  if [ "${HUB_DB_PUBLIC:-}" = 1 ]; then
    dbpub=(-e HUB_DB_PUBLIC=1 -e "HUB_DB_ALLOWED_CIDRS=${HUB_DB_ALLOWED_CIDRS:-}" -e "HUB_DB_PUBLIC_PORT=$((PORT + 3))")
    dbport=(-p "127.0.0.1:$((PORT + 3)):5432")
  fi
  run --name $P-appdb --network-alias app-hub-app-db "${dbport[@]}" -v $P-appdb:/var/lib/postgresql/data -m 1g \
    -e POSTGRES_USER=hub -e POSTGRES_PASSWORD=hubpy-app-dev -e POSTGRES_DB=hub postgres:16-alpine
  run --name $P-objstore --network-alias app-hub-objstore -v $P-obj:/data -e MINIO_ROOT_USER=hubadmin \
    -e MINIO_ROOT_PASSWORD=hubpy-objstore-dev -e MINIO_BROWSER=off app-hub-minio:0.10.0 server /data
  # one database per app (= infra/app-db-init.sh, without mounting the file: CRLF in a Windows checkout breaks the shebang)
  until docker exec $P-appdb psql -U hub -c 'select 1' >/dev/null 2>&1; do sleep 1; done
  for a in "${APPS[@]}"; do docker exec $P-appdb createdb -U hub "app_$a"; done
  # each app's own role (= the app-hub-db-roles job): the hub deploys with the app-env.json values (role, not `hub`)
  roles=(-e HUB_APPDB_ADMIN_URL=postgresql://hub:hubpy-app-dev@app-hub-app-db:5432/postgres)
  for a in "${APPS[@]}"; do roles+=(-e "APP_HUB_APP_DB_PASSWORD_$(echo "$a" | tr a-z A-Z)=hubpy-$a-dev"); done
  docker run --rm --network "$NET" "${roles[@]}" "$IMG" python -m hub.admin demo-db-roles >/dev/null
  # bucket for the attachments of suppliers (in production it already exists in the objstore volume)
  for _ in $(seq 30); do
    docker run --rm --network "$NET" -e HTTP_PROXY= -e HTTPS_PROXY= -e http_proxy= -e https_proxy= \
      --entrypoint sh app-hub-mc:0.10.0 -c \
      'mc alias set r http://app-hub-objstore:9000 hubadmin hubpy-objstore-dev >/dev/null && mc mb -p r/suppliers >/dev/null' && break
    sleep 1
  done
  hubtok=()
  for a in "${APPS[@]}"; do
    t=$(tok "$a")
    hubtok+=(-e "HUB_INTERNAL_TOKEN_$(echo "$a" | tr a-z A-Z)=$t")
    extra=()
    [ "$a" = suppliers ] && extra=(-e HUB_S3_ENDPOINT_SUPPLIERS=http://app-hub-objstore:9000
      -e HUB_S3_BUCKET_SUPPLIERS=suppliers -e HUB_S3_ACCESS_KEY_SUPPLIERS=hubadmin
      -e HUB_S3_SECRET_KEY_SUPPLIERS=hubpy-objstore-dev)
    [ "$a" = collector ] && extra=(-e COLLECTOR_HUB_URL=http://app-hub-web:8090)
    run --name $P-app-$a --network-alias app-hub-app-$a -m 1g --restart unless-stopped \
      -e HUB_DB_URL=postgresql://app_$a:hubpy-$a-dev@app-hub-app-db:5432/app_$a -e HUB_DEMO_E2E_HOSTILE=1 -e "HUB_APPROVALS_ALLOW_SELF=${HUB_APPROVALS_ALLOW_SELF:-}" \
      -e HUB_INTERNAL_TOKEN="$t" "${extra[@]}" $P-$a
  done
  run --name $P-web --network-alias app-hub-web -p "127.0.0.1:$PORT:8090" -m 1g \
    -v $P-data:/data -v "$PWD/apps.json":/config/apps.json:ro -v "$PWD/app-env.json":/config/app-env.json:ro \
    -v /var/run/docker.sock:/var/run/docker.sock --group-add 0 \
    -e HUB_PLATFORM_DIR=/platform -e HUB_APPS_FILE=/config/apps.json -e HUB_DATA_DIR=/data \
    -e HUB_APP_ENV_FILE=/config/app-env.json \
    -e HUB_DB_URL=postgresql://hub:hubpy-app-dev@app-hub-app-db:5432/hub -e HUB_STATE_DB_URL=postgresql://hub:hubpy-app-dev@app-hub-app-db:5432/hub \
    -e HUB_CONTAINER_SOCKET=/var/run/docker.sock -e HUB_CONTAINER_PREFIX=$P-app- -e HUB_APP_NETWORK="$NET" \
    -e HUB_BACKUP_DB_CONTAINER=$P-appdb -e HUB_DB_HOST=app-hub-app-db:5432 -e HUB_BACKUP_SCHEDULER=0 \
    -e HUB_S3_ADMIN_URL=http://hubadmin:hubpy-objstore-dev@app-hub-objstore:9000 \
    -e HUB_BROKER_ADDR=0.0.0.0:8081 -e HUB_BROKER_PUBLIC_URL=http://app-hub-web:8081 \
    -e HUB_PUBLIC_URL="http://127.0.0.1:$PORT" -e HUB_ADMIN_ALLOWED_CIDRS=0.0.0.0/0,::/0 \
    -e HUB_DEMO_USERS=1 -e HUB_DEMO_PASSWORD="$PW" -e "HUB_APPROVALS_ALLOW_SELF=${HUB_APPROVALS_ALLOW_SELF:-}" \
    -e "HUB_GRAPH_URL=${HUB_GRAPH_URL:-}" -e "HUB_GRAPH_LOGIN_URL=${HUB_GRAPH_LOGIN_URL:-}" "${hubtok[@]}" "${dbpub[@]}" \
    "$IMG" uvicorn hub.main:app --host 0.0.0.0 --port 8090
  for _ in $(seq 120); do curl -sf "http://127.0.0.1:$PORT/healthz" >/dev/null && break; sleep 1; done
  curl -sf "http://127.0.0.1:$PORT/healthz" >/dev/null || { docker logs --tail 30 $P-web; exit 1; }
  echo "instância isolada em http://127.0.0.1:$PORT (senha demo em $ENVF)"
  ;;
down)
  for c in $(docker ps -aq --filter "name=^$P-"); do docker rm -f "$c" >/dev/null; done
  docker network rm "$NET" >/dev/null 2>&1 || true
  for v in data db appdb obj; do docker volume rm "$P-$v" >/dev/null 2>&1 || true; done
  for v in $(docker volume ls -q --filter "name=^$P-"); do docker volume rm "$v" >/dev/null 2>&1 || true; done
  for i in $(docker images --format '{{.Repository}}:{{.Tag}}' | grep "^$P-app-"); do docker rmi "$i" >/dev/null 2>&1 || true; done
  rm -f "$ENVF"
  echo "instância isolada removida"
  ;;
run) # bash scripts/iso-instance.sh run npx playwright test …  (in platform/tests-e2e, with the instance environment)
  shift
  set -a
  . "./$ENVF"
  E2E_APPROVALS_ALLOW_SELF=${HUB_APPROVALS_ALLOW_SELF:-} E2E_CONTAINER_PREFIX=$P- E2E_DATA_NETWORK=$NET E2E_OBJSTORE_PASS=hubpy-objstore-dev E2E_INVENTORY_STACK=python E2E_APP_DB=$P-appdb
  ZD_IMAGE_NAME=$P-inventory HUB_URL=$HUB HUB_PASSWORD=$HUB_DEMO_PASSWORD   # py-resilience.mjs and mcp-client
  HUB_BIN=${HUB_BIN:-$(command -v hub)} HUB_MC_IMAGE=${HUB_MC_IMAGE:-app-hub-mc:0.10.0}
  command -v cygpath >/dev/null && HUB_BIN=$(cygpath -m "$HUB_BIN")
  for a in "${APPS[@]}"; do
    eval "E2E_IMAGE_$(echo "$a" | tr a-z A-Z)=$P-$a@$(docker image inspect -f '{{.Id}}' "$P-$a")"
  done
  set +a
  cd ../platform/tests-e2e
  "$@"
  ;;
*) echo "uso: $0 up|down|run <comando>" >&2; exit 2 ;;
esac
