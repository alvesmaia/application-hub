#!/usr/bin/env bash
# Deployment from a GitHub repository (docs/IMPLANTACAO.md "Deploy from a GitHub repository"): applies THIS checkout
# of the hub and the deployment repo's configuration. Idempotent - run it on every push and on demand.
#
#   HUB_VARS_JSON=... HUB_SECRETS_JSON=... bash platform-py/scripts/deploy.sh --base environments/production.env \
#     -- --project app-hub --port 8090 --public-url https://hub.empresa.com --admin-email voce@empresa.com
#
#   1. first time (no .prod.env): install.sh --config-only --yes <install options> generates it with new secrets;
#   2. deploy_env.py applies the repo file + GitHub variables/secrets to .prod.env (refuses unsafe changes);
#   3. stack not running: install.sh --yes <install options>; running and the code or .prod.env changed since the
#      last deploy: hub_update.py --build (no downtime, automatic rollback); otherwise nothing.
# The install options only matter on the first install (a rerun of install.sh keeps the existing .prod.env).
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
BASE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --base) BASE=$2; shift 2 ;;
    --) shift; break ;;
    *) echo "deploy: opção desconhecida $1 (uso: deploy.sh [--base ARQUIVO] -- <opções do install.sh>)" >&2; exit 2 ;;
  esac
done
ENVF=.prod.env
STATE=.secrets/deployed-state
PY=$(command -v python3 || command -v python)

if [ ! -f "$ENVF" ]; then
  echo "deploy: primeira implantação: gerando $ENVF"
  bash scripts/install.sh --config-only --yes "$@"
fi
env_args=(--env-file "$ENVF")
[ -n "$BASE" ] && env_args+=(--base "$BASE")
[ -s .secrets/master.key ] && env_args+=(--installed)
"$PY" scripts/deploy_env.py "${env_args[@]}"

P=$(sed -n 's/^HUB_PROJECT=//p' "$ENVF" | tail -1)
P=${P:-app-hub}
# what was applied: the hub's commit and the .prod.env content (its hash; the file holds secrets)
want="$(git rev-parse HEAD 2>/dev/null || echo sem-git) $("$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$ENVF")"
if ! docker inspect "$P-web" >/dev/null 2>&1; then
  echo "deploy: $P não está no ar: instalando"
  bash scripts/install.sh --yes "$@"
elif [ "$(cat "$STATE" 2>/dev/null)" = "$want" ]; then
  echo "deploy: nada mudou (versão do hub e .prod.env iguais aos da última implantação)"
  exit 0
else
  echo "deploy: atualizando $P sem parada"
  "$PY" scripts/hub_update.py --build --config --project "$P"
fi
mkdir -p .secrets
(umask 077; printf '%s\n' "$want" > "$STATE")
echo "deploy: concluído"
