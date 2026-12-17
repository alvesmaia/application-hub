"""Internal variables of the Variables page: the ones the platform injects into every container (`HUB_APP_ID`,
`PORT`, see `ops/rollout.py`) and the hub-kept ones (`managed`). Read-only in the UI, with a built-in description.
`HUB_SCRATCH_DIR`/`TMPDIR` are only reserved names (the app image sets `TMPDIR`), so they are not listed."""

from __future__ import annotations

from typing import Any

from hub.admin.config import APP_ENVS
from hub.ux.texts import t

# value None = differs per app (the app's id)
_INJECTED: tuple[tuple[str, str | None], ...] = (("HUB_APP_ID", None), ("PORT", "8080"))

_EXACT = {
    "HUB_APP_ID": "admin.env_desc_hub_app_id",
    "PORT": "admin.env_desc_port",
    "HUB_STORAGE_URL": "admin.env_desc_storage_url",
}
_PREFIX = (
    ("HUB_INTERNAL_TOKEN_", "admin.env_desc_internal_token"),
    ("DATABASE_URL_", "admin.env_desc_database_url"),
    ("HUB_CONNECTIONS_", "admin.env_desc_connections"),
    ("HUB_STORAGE_TOKEN_", "admin.env_desc_storage_token"),
)


def internal_rows(app_ids: list[str]) -> list[dict[str, Any]]:
    """The platform-injected variables, shaped like stored ones (bound to every app in both environments)."""
    bindings = [{"app": a, "env": e} for a in app_ids for e, _ in APP_ENVS]
    return [
        {
            "name": n,
            "kind": "publica",
            "value": v or "",
            "per_app": v is None,
            "bindings": bindings,
            "platform": True,
        }
        for n, v in _INJECTED
    ]


def builtin_description(name: str, lang: str) -> str:
    key = _EXACT.get(name) or next((k for p, k in _PREFIX if name.startswith(p)), "admin.env_desc_managed")
    return t(key, lang)
