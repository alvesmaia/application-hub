"""`hub dev` shows the appearance of the connected hub: a real in-process hub answers as the company's one."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from hub import __version__, devapp

from hub_cli import dev_look, net

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64
HUB = "https://hub.example"
LOOK = {"platform_name": "Acme", "brand_color": "#aa0011", "chrome_color": "#ffcc00", "brand_subtitle": "Portal",
        "toggle_icon": "panel", "font": "Verdana",
        "brand_assets": {"logo": hashlib.sha256(PNG).hexdigest()[:12]}}  # fmt: skip


def hub_with(data: Path, settings: dict[str, Any], app_dir: Path, mp: pytest.MonkeyPatch) -> TestClient:
    """A hub whose data folder is `data`; `settings` are saved first (None of them = as it is)."""
    if settings:
        (data / "brand").mkdir(parents=True, exist_ok=True)
        (data / "admin.json").write_text(json.dumps({"settings": settings}), encoding="utf-8")
        (data / "brand" / "logo").write_bytes(PNG)
    mp.setenv("HUB_DATA_DIR", str(data))
    app_dir.mkdir(exist_ok=True)
    (app_dir / "manifest.json").write_text(json.dumps({"id": "xx", "name": "X", "version": "1.0.0"}))
    return TestClient(devapp.dev_asgi(app_dir, "http://127.0.0.1:9")[0], base_url=HUB)


def connect(mp: pytest.MonkeyPatch, make: Callable[[], httpx.Client], hub: str = HUB) -> None:
    mp.setenv("HUB_URL", hub)
    mp.setattr(net, "client", lambda **_kw: make())


def answering(status: int, body: bytes = b"") -> Callable[[], httpx.Client]:
    return lambda: httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(status, content=body))
    )


def offline() -> httpx.Client:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede", request=request)

    return httpx.Client(transport=httpx.MockTransport(refuse))


@pytest.fixture
def local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The local hub's data folder after one `hub dev` connected to the styled hub."""
    company = hub_with(tmp_path / "company", LOOK, tmp_path / "app", monkeypatch)
    connect(monkeypatch, lambda: company)
    assert dev_look.sync(tmp_path / "local") == [f"Aparência:   de {HUB}"]
    return tmp_path / "local"


def saved(data: Path) -> dict[str, Any]:
    return json.loads((data / "admin.json").read_text(encoding="utf-8"))["settings"]


def test_local_hub_renders_the_company_look(
    local: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = hub_with(local, {}, tmp_path / "app", monkeypatch)
    css = c.get("/assets/theme.css").text
    assert "#ffcc00" in css and "Verdana" in css
    page = c.get("/").text
    assert "Acme" in page and "Portal" in page and 'data-hub-toggle-icon="panel"' in page
    assert c.get("/assets/brand/logo").content == PNG


def test_offline_keeps_the_last_copy(local: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    connect(monkeypatch, offline)
    (line,) = dev_look.sync(local)
    assert "última cópia" in line and "sem rede" in line
    assert saved(local)["chrome_color"] == "#ffcc00"


def test_another_hub_unreachable_never_shows_the_previous_one(
    local: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connect(monkeypatch, offline, "https://other.example")
    assert "padrão" in dev_look.sync(local)[0]
    assert "chrome_color" not in saved(local) and not (local / "brand" / "logo").exists()


def test_signed_out_goes_back_to_the_default(local: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HUB_URL")
    assert "hub login" in dev_look.sync(local)[0]
    assert "platform_name" not in saved(local)


def test_never_connected_leaves_the_local_settings_alone(tmp_path: Path) -> None:
    (tmp_path / "admin.json").write_text('{"settings": {"chrome_color": "#123456"}}', encoding="utf-8")
    dev_look.sync(tmp_path)
    assert saved(tmp_path) == {"chrome_color": "#123456"}


def test_other_local_settings_survive_the_copy(local: Path) -> None:
    d = json.loads((local / "admin.json").read_text(encoding="utf-8"))
    d["roles"], d["settings"]["language"] = [{"name": "R"}], "en"
    (local / "admin.json").write_text(json.dumps(d), encoding="utf-8")
    dev_look.sync(local)
    after = json.loads((local / "admin.json").read_text(encoding="utf-8"))
    assert after["roles"] == [{"name": "R"}] and after["settings"]["language"] == "en"


def test_a_file_reset_on_the_hub_leaves_the_copy(local: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    connect(monkeypatch, answering(200, json.dumps({"version": __version__}).encode()))
    dev_look.sync(local)
    assert not (local / "brand" / "logo").exists() and saved(local)["platform_name"] == ""


def test_older_hub_or_not_a_hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    connect(monkeypatch, answering(404))
    assert "0.44.0" in dev_look.sync(tmp_path)[0]
    connect(monkeypatch, answering(200, b"<html>login do proxy</html>"))
    assert "padrão" in dev_look.sync(tmp_path)[0]
    connect(monkeypatch, answering(200, b"[]"))
    assert "padrão" in dev_look.sync(tmp_path)[0]
    assert not (tmp_path / "admin.json").exists()


def test_plain_http_hub_is_refused_without_stopping(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    connect(monkeypatch, answering(200, b"{}"), "http://hub.example")
    assert "https" in dev_look.sync(tmp_path)[0]


def test_tampered_or_wrong_file_is_not_copied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    look = json.dumps({"version": __version__, "brand_assets": {"logo": "0" * 12}}).encode()

    def answer(r: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=look if r.url.path.endswith("look.json") else PNG)

    connect(monkeypatch, lambda: httpx.Client(transport=httpx.MockTransport(answer)))
    assert "padrão" in dev_look.sync(tmp_path)[0]
    assert not (tmp_path / "brand" / "logo").exists()


def test_different_versions_warn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    connect(monkeypatch, answering(200, b'{"version": "9.9.9"}'))
    lines = dev_look.sync(tmp_path)
    assert len(lines) == 2 and "9.9.9" in lines[1] and __version__ in lines[1]
