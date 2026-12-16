"""Test hub for Administration: data in a temporary disk, five apps in the registry and per-role sessions."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import pytest
from argon2 import PasswordHasher
from auth_helper import client_for
from fastapi.testclient import TestClient

from hub.app import create_app
from hub.gateway.proxy import Gateway, GwOptions
from hub.gateway.registry import AppEntry, Registry

HDR = {"origin": "http://testserver", "sec-fetch-site": "same-origin"}
APPS = ("inventory", "collector", "suppliers", "servicedesk")
_PH = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1, hash_len=32, salt_len=16)
PASSWORD = "senha-forte-123"


def registry() -> Registry:
    return Registry(
        [
            AppEntry(
                id=a,
                name=f"App {a.title()}",
                upstream="http://upstream",
                display={
                    "short": a.title(),
                    "color": "#e0f2f1",
                    "ink": "#0f766e",
                    "icon": "box",
                    "description": a,
                },
            )
            for a in APPS
        ]
    )


def make_hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, handler: Any = None) -> TestClient:
    monkeypatch.setenv("HUB_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("HUB_STORAGE_ALLOW_HOSTS", "objstore")
    for k in (
        "HUB_APP_ENV_FILE",
        "HUB_BROKER_ADDR",
        "HUB_S3_ADMIN_URL",
        "HUB_GRAPH_URL",
        "HUB_GRAPH_LOGIN_URL",
    ):
        monkeypatch.delenv(k, raising=False)
    transport = httpx.MockTransport(handler or (lambda r: httpx.Response(404)))
    client = client_for(
        create_app(gateway=Gateway(registry(), GwOptions(user_sig_key=b"k" * 32), transport=transport))
    )
    client.headers.update(HDR)
    return client


def add_user(
    client: TestClient, user_id: str, roles: list[str], *, active: bool = True, sso: bool = False
) -> TestClient:
    """Creates a user with its own session and returns an HTTP client authenticated as that user.
    `sso`: an Entra ID account (linked, no local password, session opened by SSO)."""
    auth = client.app.state.auth  # type: ignore[attr-defined]
    doc = json.loads(auth.path.read_text(encoding="utf-8"))
    now = time.time_ns() // 1_000_000
    doc["users"].append(
        {
            "id": user_id,
            "email": f"{user_id}@demo.local",
            "name": user_id.title(),
            "roles": roles,
            "active": active,
            "password_hash": None if sso else _PH.hash(PASSWORD),
            "must_change_password": False,
            "created_at": now,
            "updated_at": now,
            "last_login": None,
            "failed_attempts": 0,
            "locked_until": None,
        }
        | (
            {"sso_issuer": "https://login.example.test/t/v2.0", "sso_subject": f"sub-{user_id}"}
            if sso
            else {}
        )
    )
    cookie = f"cookie-{user_id}"
    doc["sessions"].append(
        {
            "id_hash": hashlib.sha256(cookie.encode()).hexdigest(),
            "user_id": user_id,
            "created_at": now,
            "last_seen": now,
            "method": "entra" if sso else "password",
        }
    )
    auth.path.write_text(json.dumps(doc), encoding="utf-8")
    other = TestClient(client.app, follow_redirects=False)
    other.headers.update(HDR)
    other.headers["cookie"] = f"hub_session={cookie}"
    return other


PRODUCT_OWNER = (1, 0, 0, 1, 0, 1)  # legacy default role: apps, audit and approvals; no settings or variables


def add_role(client: TestClient, name: str, perms: tuple[int, ...]) -> None:
    """Creates a role through the Administration API (the defaults only have Administrador, Power User and User)."""
    r = client.post("/api/admin/roles", json={"name": name, "level": "Alto", "description": name})
    assert r.status_code == 201, r.text
    for i, on in enumerate(perms):
        if on:
            r = client.put(f"/api/admin/roles/{quote(name)}/permissions/{i}", json={"granted": True})
            assert r.status_code == 200, r.text


def deployed_in(client: TestClient, app_id: str, env: str = "Staging") -> None:
    """Records a `Implantado` deployment of `app_id` in `env` (ops.json): the app exists there for the env mode."""
    data_dir = client.app.state.gw_ctx.data_dir  # type: ignore[attr-defined]
    f = data_dir / "ops.json"
    raw = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    deps = raw.setdefault("deployments", [])
    deps.append(
        {"id": len(deps) + 9000, "app": app_id, "env": env, "status": "Implantado", "version": "9.9.9"}
    )
    f.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
