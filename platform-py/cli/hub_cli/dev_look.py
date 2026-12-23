"""`hub dev` with the look of the connected hub (Settings › Appearance): colors, font, logo, favicon, name.

Read from the hub's public `/assets/look.json` (no token is sent) and saved as the local hub's own settings, which
are therefore the last copy when the hub is out of reach. Nothing here ever stops `hub dev`.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import httpx

from . import auth, net
from .errors import CliError

_SOURCE = "look-source"  # in the data folder: the hub the saved look came from
_DEFAULT = "usando a aparência padrão"


def sync(data_dir: Path) -> list[str]:
    """Copies the look into the local hub's data folder; the lines to show under the banner."""
    source = data_dir / _SOURCE
    before = source.read_text(encoding="utf-8") if source.is_file() else ""
    hub = str(os.environ.get("HUB_URL") or auth.load_login().get("hub") or "").rstrip("/")
    if not hub:
        _forget(data_dir, before)
        return ["Aparência:   padrão (para ver a do seu hub: `hub login --hub URL`)"]
    try:
        auth.check_hub_url(hub)
        version = _copy(hub, data_dir)
    except (CliError, httpx.HTTPError, OSError, ValueError) as e:
        why = net.why(e) if isinstance(e, httpx.HTTPError) else str(e)
        if before == hub:
            return [f"Aparência:   última cópia de {hub} ({why})"]
        _forget(data_dir, before)
        return [f"Aparência:   {_DEFAULT}; não foi possível ler a de {hub} ({why})"]
    source.write_text(hub, encoding="utf-8")
    return [f"Aparência:   de {hub}", *_version_warning(version)]


def _version_warning(theirs: str) -> list[str]:
    from hub import __version__

    if theirs == __version__:
        return []
    return [f"Aviso:       CLI do hub {__version__}, hub conectado {theirs or '?'}: a tela pode diferir; "
            "reinstale o CLI a partir do hub"]  # fmt: skip


def _copy(hub: str, data_dir: Path) -> str:
    """Everything is read and checked before the first write: a failure never leaves half a look."""
    from hub.ux.look import look_fields, look_of

    with net.client(timeout=5) as c:
        r = c.get(f"{hub}/assets/look.json")
        if r.status_code == 404:
            raise CliError("o hub precisa ser 0.44.0 ou mais novo")
        raw = _json(r)
        fields = look_fields(look_of(raw))
        files = {k: _file(c, hub, data_dir, k, digest) for k, digest in fields["brand_assets"].items()}
    fields["platform_name"] = fields["platform_name"][:60]
    _save(data_dir, fields)
    for kind, body in files.items():
        _put(data_dir / "brand" / kind, body)
    return str(raw.get("version") or "")[:40]


def _json(r: httpx.Response) -> dict[str, Any]:
    if r.status_code != 200:
        raise CliError(f"HTTP {r.status_code}")
    try:
        got = r.json()
    except ValueError:
        got = None
    if not isinstance(got, dict):
        raise CliError("a resposta não é a de um Application Hub")
    return got


def _file(c: httpx.Client, hub: str, data_dir: Path, kind: str, digest: str) -> bytes | None:
    """Body of a brand file (the local copy when it is the same one); None = the hub uses the default."""
    from hub.ux.look import brand_path, check_asset

    if not digest:
        return None
    local = brand_path(data_dir, kind)
    if local.is_file() and _digest(body := local.read_bytes()) == digest:
        return body
    r = c.get(f"{hub}/assets/brand/{kind}", params={"v": digest})
    if r.status_code != 200 or _digest(r.content) != digest:
        raise CliError(f"arquivo de marca {kind} não confere (HTTP {r.status_code})")
    check_asset(kind, r.content)
    return r.content


def _digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()[:12]


def _put(path: Path, body: bytes | None) -> None:
    if body is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)


def _save(data_dir: Path, fields: dict[str, Any], drop: bool = False) -> None:
    """Only the look's own keys change in the local `admin.json`."""
    path = data_dir / "admin.json"
    d = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    kept = {k: v for k, v in (d.get("settings") or {}).items() if k not in fields}
    d["settings"] = kept if drop else kept | fields
    data_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".look.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _forget(data_dir: Path, before: str) -> None:
    """Drops a look copied from a hub that is no longer the connected one (never settings made by hand)."""
    from hub.ux.look import ASSETS, Look, brand_path, look_fields

    if not before:
        return
    _save(data_dir, look_fields(Look()), drop=True)
    for kind in ASSETS:
        _put(brand_path(data_dir, kind), None)
    (data_dir / _SOURCE).unlink(missing_ok=True)
