#!/usr/bin/env python3
"""Updates the hub without downtime and rolls back automatically if the new version fails (docs/ATUALIZACAO.md).

    python platform-py/scripts/hub_update.py --build            # rebuilds from the current code and swaps
    python platform-py/scripts/hub_update.py --image <image>   # uses a ready image (e.g. from GHCR)
    python platform-py/scripts/hub_update.py --rollback         # goes back to the previous version
    python platform-py/scripts/hub_update.py --build --config   # also when only .prod.env changed (same image)

How it works (the `<proj>-edge` edge only sends traffic to whoever answers /healthz):
  1. backup (databases + data volume) and the current image becomes `<proj>-web:rollback`;
  2. starts `<proj>-web-next` with the new image and the same hub configuration (env, volumes, networks, aliases);
  3. once the copy is ready (/readyz), recreates `<proj>-web` with the new image - the edge serves through the copy;
  4. watches the hub for `--watch` seconds; on failure, swaps back to the previous image;
  5. removes the copy and applies the rest of the compose (apps, edge, databases) without touching the hub: only
     services whose configuration changed are recreated (`--hub-only` skips this step);
  6. keeps only the `--keep` newest update backups (default 2; nothing reads them, each one is a few GB).
Only the standard library and the machine's `docker`. Does not print environment variables (they contain secrets).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

# the edge port speaks http or, with install.sh --tls-cert, https (own certificate: not checked from inside)
EDGE_PROBE = "wget -qO- http://127.0.0.1:8090/healthz || wget -qO- --no-check-certificate https://127.0.0.1:8090/healthz"
READY = "import urllib.request as u,sys; sys.stdout.write(u.urlopen('http://127.0.0.1:8090/readyz', timeout=3).read().decode())"


def say(msg: str) -> None:
    print(f"hub-update: {msg}", flush=True)


def run(
    *args: str, check: bool = True, quiet: bool = False, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, env=env)  # noqa: S603  # fmt: skip
    if check and p.returncode != 0:
        raise SystemExit(
            f"hub-update: falhou: {' '.join(args[:4])}…\n{(p.stderr or p.stdout).strip()[-800:]}"
        )
    if not quiet and p.returncode != 0:
        say((p.stderr or p.stdout).strip()[-300:])
    return p


def inspect(name: str) -> dict[str, Any] | None:
    p = run(
        "docker", "inspect", "--type", "container", name, check=False, quiet=True
    )  # never a same-named volume or image
    return json.loads(p.stdout)[0] if p.returncode == 0 else None


def compose_cmd(main: dict[str, Any], root: Path | None = None) -> list[str]:
    """The same `docker compose` that created the hub (files, folder and .env come from the container labels).
    With ``root``, the same files are taken from that checkout instead (the build uses the code next to this script)."""
    lb = main["Config"]["Labels"]
    wd = lb["com.docker.compose.project.working_dir"]

    def at(f: str) -> str:
        return str(root / f[len(wd) :].lstrip(r"\/")) if root and f.startswith(wd) else f

    cmd = ["docker", "compose", "-p", lb["com.docker.compose.project"]]
    cmd += ["--project-directory", str(root) if root else wd]
    for f in lb["com.docker.compose.project.config_files"].split(","):
        cmd += ["-f", at(f)]
    if env := lb.get("com.docker.compose.project.environment_file"):
        for f in env.split(","):
            cmd += ["--env-file", at(f)]
    return cmd


def _env_file_values(path: Path) -> dict[str, str]:
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return dict(ln.split("=", 1) for ln in lines if "=" in ln and not ln.lstrip().startswith("#"))


def build_env(env_files: list[str]) -> dict[str, str]:
    """Build args of the corporate network written by install.sh (proxy, CA, mirrors); never the other values."""
    conf: dict[str, str] = {}
    for f in env_files:
        conf |= _env_file_values(Path(f))
    out: dict[str, str] = {}
    if proxy := conf.get("HUB_PROXY"):
        np = ",".join(["localhost", "127.0.0.1", *filter(None, [conf.get("HUB_NO_PROXY")])])
        for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            out[k] = proxy
        out |= {"NO_PROXY": np, "no_proxy": np}
    if ca := conf.get("HUB_CA_FILE"):
        out["EXTRA_CA_PEM"] = (Path(env_files[-1]).parent / ca).read_text(encoding="utf-8")
    if index := conf.get("HUB_PYPI_INDEX"):
        out |= {"PIP_INDEX_URL": index, "UV_DEFAULT_INDEX": index}
    for key, arg in (
        ("HUB_IMAGE_PREFIX", "IMAGE_PREFIX"),
        ("HUB_APK_MIRROR", "APK_MIRROR"),
        ("HUB_GOPROXY", "GOPROXY"),
    ):
        if conf.get(key):
            out[arg] = conf[key]
    return out


def ready(name: str) -> dict[str, Any] | None:
    p = run("docker", "exec", name, "python", "-c", READY, check=False, quiet=True)
    try:
        d = json.loads(p.stdout) if p.returncode == 0 else None
    except ValueError:
        return None
    return d if isinstance(d, dict) and d.get("status") == "ready" else None


def wait_ready(name: str, timeout: float) -> dict[str, Any]:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if (d := ready(name)) is not None:
            return d
        st = inspect(name)
        if st is None or st["State"]["Status"] in ("exited", "dead"):
            raise RuntimeError(f"{name} parou ao subir (veja: docker logs {name})")
        time.sleep(2)
    raise RuntimeError(f"{name} não ficou pronto em {int(timeout)} s (veja: docker logs {name})")


def backup(proj: str, image: str, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for db, out in ((f"{proj}-app-db", "app-db.sql"),):  # the one Postgres: the hub's database and the apps'
        if inspect(db):
            with (dest / out).open("w", encoding="utf-8") as fh:
                p = subprocess.run(["docker", "exec", db, "pg_dumpall", "-U", "hub"], stdout=fh, check=False)  # noqa: S603, S607
            if p.returncode != 0:
                raise SystemExit(f"hub-update: backup de {db} falhou; nada foi trocado")
    # The hub keeps writing to /data: tar exits with 1 if a file changed while being read (warning); 2 = error.
    # --volumes-from: /data may be a volume or a host folder (install.sh --data-dir)
    p = run("docker", "run", "--rm", "--entrypoint", "tar", "--volumes-from", f"{proj}-web:ro", "-v", f"{dest.resolve()}:/b",
        image, "czf", "/b/hub-data.tgz", "--warning=no-file-changed", "-C", "/data", ".", check=False, quiet=True)  # fmt: skip
    if p.returncode > 1:
        raise SystemExit(
            f"hub-update: backup de {proj}-data falhou; nada foi trocado: {p.stderr.strip()[-300:]}"
        )
    say(f"backup em {dest}")


BACKUP_NAME = re.compile(r"\d{8}-\d{6}")  # the folders `backup` creates; anything else in the dir is not ours


def prune_backups(root: Path, keep: int) -> list[Path]:
    """Deletes all but the `keep` newest update backups in `root` (0 = keep all); returns what it removed."""
    if keep <= 0 or not root.is_dir():
        return []
    ours = sorted(p for p in root.iterdir() if p.is_dir() and BACKUP_NAME.fullmatch(p.name))
    old = ours[:-keep]
    for p in old:
        shutil.rmtree(p)
    if old:
        say(f"backups antigos removidos: {', '.join(p.name for p in old)} (mantidos os {keep} mais recentes)")
    return old


def _copied_flags(main: dict[str, Any]) -> list[str]:
    """`docker run` flags that reproduce the running container's environment, mounts and limits."""
    cfg, host = main["Config"], main["HostConfig"]
    base = set((inspect(main["Image"]) or {}).get("Config", {}).get("Env") or [])
    # only what compose defined: the image environment (PATH, versions) comes from the new image
    args = [f for e in cfg.get("Env") or [] if e not in base for f in ("-e", e)]
    args += [f for b in host.get("Binds") or [] for f in ("-v", b)]
    for m in host.get("Mounts") or []:
        spec = f"type={m['Type']},target={m['Target']}" + (
            f",source={m['Source']}" if m.get("Source") else ""
        )
        args += ["--mount", spec + (",readonly" if m.get("ReadOnly") else "")]
    args += [f for g in host.get("GroupAdd") or [] for f in ("--group-add", g)]
    args += [f for h in host.get("ExtraHosts") or [] for f in ("--add-host", h)]
    if host.get("Memory"):
        args += ["--memory", str(host["Memory"])]
    if cfg.get("User"):
        args += ["--user", cfg["User"]]
    return args


def start_next(main: dict[str, Any], image: str, name: str) -> None:
    """Copy of the hub with the same configuration as the running container (includes all compose overrides)."""
    run("docker", "rm", "-f", name, check=False, quiet=True)
    cfg = main["Config"]
    args = ["docker", "run", "-d", "--name", name, "--label", "hub.update=next", "--restart", "no"]
    args += _copied_flags(main)
    nets = list(main["NetworkSettings"]["Networks"])
    edge = [n for n in nets if n.endswith("-edge")]
    others = [n for n in nets if n not in edge]
    alias = lambda n: "app-hub-web-next" if n in edge else "app-hub-web"  # noqa: E731 - the edge and the apps
    first = (edge or others)[0]
    args += ["--network", first, "--network-alias", alias(first), image, *(cfg.get("Cmd") or [])]
    run(*args)
    for n in nets:
        if n != first:
            run("docker", "network", "connect", "--alias", alias(n), n, name)


def swap(main_name: str, next_name: str, image: str, timeout: float) -> str:
    """Swaps the hub for `image` without downtime; returns the version left running."""
    main = inspect(main_name)
    if main is None:
        raise RuntimeError(f"{main_name} sumiu durante a troca")
    say(f"subindo a cópia {next_name}")
    start_next(main, image, next_name)
    v = wait_ready(next_name, timeout).get("version", "?")
    say(f"cópia pronta (versão {v}); recriando {main_name}")
    time.sleep(3)  # the edge probes every 1 s: the copy is already in the list when the hub leaves
    service = main["Config"]["Labels"]["com.docker.compose.service"]
    run(*compose_cmd(main), "up", "-d", "--no-deps", service)
    v = wait_ready(main_name, timeout).get("version", "?")
    say(f"{main_name} pronto (versão {v})")
    return str(v)


def watch(main_name: str, edge: str, secs: int) -> bool:
    say(f"observando por {secs} s")
    fails = 0
    end = time.monotonic() + secs
    while time.monotonic() < end:
        ok = (
            ready(main_name) is not None
            and run("docker", "exec", edge, "sh", "-c", EDGE_PROBE, check=False, quiet=True).returncode == 0
        )
        fails = 0 if ok else fails + 1
        if fails >= 3:
            return False
        time.sleep(5)
    return True


def drop(name: str) -> None:
    run("docker", "stop", "-t", "30", name, check=False, quiet=True)
    run("docker", "rm", "-f", name, check=False, quiet=True)


def rest_services(configured: list[str], running: list[str], hub: str) -> list[str]:
    """Services of the compose (active profiles) plus the ones running from another profile (e.g. the sample apps,
    named explicitly so compose enables their profile), never the hub: it was already swapped without downtime."""
    return sorted((set(configured) | set(running)) - {hub, ""})


JOBS_FIRST = (
    "app-hub-db-roles",
)  # one-shot jobs the apps depend on (compose's ordering is lost with --no-deps)


def jobs_first(rest: list[str]) -> list[str]:
    """The jobs among `rest` that must finish before the apps are recreated (e.g. the sample apps' database renames)."""
    return [j for j in JOBS_FIRST if j in rest]


def build(main_c: dict[str, Any], *services: str) -> None:
    """`compose build` with the code next to this script and the corporate network build args of `.prod.env`."""
    cmd = compose_cmd(main_c, Path(__file__).resolve().parents[1])
    net = build_env([cmd[i + 1] for i, x in enumerate(cmd) if x == "--env-file"])
    # no provenance attestation: it carries the build time, so the image id would change on every (cached) build
    # and compose would recreate every app
    run(*cmd, "build", *services, env=os.environ | net | {"BUILDX_NO_DEFAULT_ATTESTATIONS": "1"})


def apply_rest(proj: str, main_name: str, rebuild: bool) -> None:
    """`up -d --no-deps` of everything but the hub (after building the apps, with `--build`): compose recreates only
    what changed (new code, new limits, a new app)."""
    main = inspect(main_name)
    if main is None:
        return
    cmd = compose_cmd(main)
    hub = main["Config"]["Labels"]["com.docker.compose.service"]
    configured = run(*cmd, "config", "--services", check=False, quiet=True).stdout.split()
    fmt = '{{.Label "com.docker.compose.service"}}'
    running = run("docker", "ps", "--filter", f"label=com.docker.compose.project={proj}", "--format", fmt,
                  check=False, quiet=True).stdout.split()  # fmt: skip
    if not (rest := rest_services(configured, running, hub)):
        return
    if rebuild:  # services without a build section are skipped by compose
        say("construindo os apps")
        build(main, *rest)
    for job in jobs_first(rest):
        say(f"rodando {job} antes dos apps")
        run(*cmd, "up", "--no-deps", "--exit-code-from", job, job)
    say("aplicando o compose ao resto da pilha (só o que mudou é recriado)")
    run(*cmd, "up", "-d", "--no-deps", *rest)


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Atualiza o hub sem parada (com volta automática).")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument(
        "--build", action="store_true", help="reconstrói a imagem do hub a partir do código atual"
    )
    src.add_argument("--image", help="imagem pronta da versão nova")
    src.add_argument(
        "--rollback", action="store_true", help="volta para a imagem anterior (<proj>-web:rollback)"
    )
    ap.add_argument("--project", default="app-hub", help="HUB_PROJECT da instalação (padrão: app-hub)")
    ap.add_argument(
        "--watch", type=int, default=300, help="segundos de observação depois da troca (padrão 300)"
    )
    ap.add_argument("--timeout", type=int, default=180, help="espera máxima para cada cópia ficar pronta")
    ap.add_argument("--backup-dir", default=str(Path.home() / "backup-hub"), help="pasta dos backups")
    ap.add_argument("--no-backup", action="store_true", help="pula o backup (não recomendado)")
    ap.add_argument(
        "--keep",
        type=int,
        default=2,
        help="backups de atualização mantidos após o sucesso (padrão 2; 0 = todos)",
    )
    ap.add_argument(
        "--config",
        action="store_true",
        help="com a mesma imagem, troca o hub mesmo assim (aplica o .prod.env alterado; usado pelo deploy.sh)",
    )
    ap.add_argument(
        "--hub-only", action="store_true", help="troca só o hub; não aplica o compose aos apps e à borda"
    )
    return ap.parse_args()


def _no_old_db(proj: str) -> None:
    """The copy keeps the hub's environment: a hub still on its own old server must move to the single Postgres first."""
    if inspect(f"{proj}-db") is not None:
        raise SystemExit(
            f"hub-update: o banco do hub ainda está em {proj}-db (dois servidores); mova-o antes com "
            f"bash platform-py/scripts/db-merge.sh --project {proj}"
        )


def _preflight(main_name: str, edge: str) -> dict[str, Any]:
    main_c, edge_c = inspect(main_name), inspect(edge)
    if main_c is None:
        raise SystemExit(f"hub-update: {main_name} não existe")
    if edge_c is None or edge_c["State"]["Status"] != "running":
        raise SystemExit(
            f"hub-update: a borda {edge} não está no ar. Na primeira vez, suba a pilha com o compose atual "
            "(`up -d`): a borda assume a porta (~10 s de parada, uma vez só)."
        )
    return main_c


def _image_id(ref: str) -> str:
    return run("docker", "image", "inspect", "-f", "{{.Id}}", ref).stdout.strip()


def _rollback_image(repo: str, current: str) -> str | None:
    """Id of the previous image, or None when it is already the one running."""
    if inspect(f"{repo}:rollback") is None:
        raise SystemExit("hub-update: não há imagem anterior (<proj>-web:rollback)")
    new = _image_id(f"{repo}:rollback")
    if new == current:
        say("a versão anterior é a que já está no ar; nada a fazer")
        return None
    return new


def _new_image(
    a: argparse.Namespace, main_c: dict[str, Any], repo: str, current: str, prev: str
) -> str | None:
    """Builds or fetches the new image and backs up; None when it is already the one running."""
    if a.build:
        say("construindo a imagem nova")
        build(main_c, main_c["Config"]["Labels"]["com.docker.compose.service"])
    else:
        if inspect(a.image) is None:  # only pulls what does not exist here
            run("docker", "pull", a.image)
        run("docker", "tag", a.image, f"{repo}:latest")
    new = _image_id(f"{repo}:latest")
    if new == current and a.config:  # only .prod.env changed: same image, no data migration, so no backup
        say("mesma imagem: trocando o hub para aplicar o .prod.env")
        return new
    if new == current:
        say("a imagem nova é a que já está no ar; nada a fazer")
        return None
    if not a.no_backup:
        backup(a.project, prev, Path(a.backup_dir) / dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
    run("docker", "tag", prev, f"{repo}:rollback")
    return new


def _swap_and_watch(a: argparse.Namespace, new: str, current: str, prev: str) -> tuple[str, bool] | None:
    """(version, healthy) after the swap; None when it failed before the hub was even swapped (already undone)."""
    main_name, next_name, edge = f"{a.project}-web", f"{a.project}-web-next", f"{a.project}-edge"
    try:
        version = swap(main_name, next_name, new, a.timeout)
        return version, watch(main_name, edge, a.watch)
    except RuntimeError as e:
        say(str(e))
        if (m := inspect(main_name)) is not None and m["Image"] == current:  # the hub was not even swapped
            drop(next_name)
            run("docker", "tag", prev, f"{a.project}-web:latest")
            say("nada foi trocado; o hub segue na versão anterior")
            return None
    return "", False


def _roll_out(a: argparse.Namespace, new: str, current: str, prev: str) -> int:
    main_name, next_name = f"{a.project}-web", f"{a.project}-web-next"
    repo = f"{a.project}-web"
    result = _swap_and_watch(a, new, current, prev)
    if result is None:
        return 1
    version, healthy = result
    if healthy:
        drop(next_name)
        if not (a.hub_only or a.rollback):
            apply_rest(a.project, main_name, a.build)
        if not (a.no_backup or a.rollback):
            prune_backups(Path(a.backup_dir), a.keep)
        say(f"concluído: versão {version} no ar, sem parada. Volta: hub_update.py --rollback")
        return 0
    say("a versão nova falhou: voltando para a anterior")
    run("docker", "tag", prev, f"{repo}:latest")
    try:
        swap(main_name, next_name, prev, a.timeout)
    finally:
        drop(next_name)
    say(
        "voltou para a versão anterior. Dados alterados pela nova? Restaure o backup (docs/ATUALIZACAO.md §5)"
    )
    return 1


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # accents in the Windows console
        getattr(stream, "reconfigure", lambda **_: None)(encoding="utf-8", errors="replace")
    a = _parse_args()
    repo = f"{a.project}-web"
    _no_old_db(a.project)
    main_c = _preflight(f"{a.project}-web", f"{a.project}-edge")
    current = main_c["Image"]
    # Tag now: under containerd, an image that loses `latest` disappears by ID (backup, rollback and return would fail).
    prev = f"{repo}:pre-update"
    if run("docker", "tag", current, prev, check=False, quiet=True).returncode != 0 and inspect(prev) is None:
        raise SystemExit(
            f"hub-update: a imagem em execução não tem referência; crie {prev} com a versão atual"
        )
    new = _rollback_image(repo, current) if a.rollback else _new_image(a, main_c, repo, current, prev)
    if new is None:
        return 0
    run("docker", "tag", new, f"{repo}:latest")  # compose uses <proj>-web(:latest)
    return _roll_out(a, new, current, prev)


if __name__ == "__main__":
    sys.exit(main())
