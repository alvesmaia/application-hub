"""Per-user preferences (theme, steps, Home layout, favorites, recents) and per-role layouts."""

from __future__ import annotations

import os
from contextlib import suppress
from pathlib import Path

from pydantic import BaseModel, Field

from hub.filelock import file_lock

WIDGETS = ("onboarding", "favorites", "recents", "status")
# (key, required permission, link): "Getting started".
STEPS: tuple[tuple[str, str | None, str], ...] = (
    ("open_app", None, "/applications"),
    ("theme", None, "#theme"),
    ("notifications", None, "/account#prefs"),
    ("variable", "gerenciar_variaveis", "/admin/env"),
    ("package", "editar_configuracoes", "/admin/sdk"),
    ("backup", "editar_configuracoes", "/admin/backups"),
)
KINDS = ("alert", "notification", "approval")
RECENTS_CAP, FAVORITES_CAP = 8, 24


class Recent(BaseModel):
    path: str
    label: str
    at: int


class Channel(BaseModel):
    in_app: bool = True
    # E-mail (only approvals send it). A new name on purpose: the old `email` placeholder (never sent) was saved
    # as false for everyone who saved preferences; ignored on load, so the e-mail starts on for all.
    mail: bool = True
    teams: bool = False


class Prefs(BaseModel):
    theme: str = ""
    lang: str = ""
    tour: str = ""
    steps: list[str] = Field(default_factory=list)
    layout: list[str] | None = None
    favorites: list[str] = Field(default_factory=list)
    recents: list[Recent] = Field(default_factory=list)
    channels: dict[str, Channel] = Field(default_factory=dict)
    analytics_opt_out: bool = False

    def channel(self, kind: str) -> Channel:
        return self.channels.get(kind) or Channel()


class UxData(BaseModel):
    users: dict[str, Prefs] = Field(default_factory=dict)
    role_layouts: dict[str, list[str]] = Field(default_factory=dict)


class UxStore:
    """Single JSON file (`ux.json`); writing is atomic and only happens when something changes. Replicas on the same
    volume: each write rereads the file under the lock (`hub.filelock`) and a read rereads it when the file changed."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.data = UxData()
        self._mtime = 0
        self._reload()

    def _reload(self) -> None:
        try:
            mtime = self.path.stat().st_mtime_ns
        except OSError:
            return
        if mtime != self._mtime:
            with suppress(OSError, ValueError):
                self.data = UxData.model_validate_json(self.path.read_text(encoding="utf-8"))
                self._mtime = mtime

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(f".json.{os.getpid()}.tmp")
        tmp.write_text(self.data.model_dump_json(), encoding="utf-8")
        os.replace(tmp, self.path)
        with suppress(OSError):
            self._mtime = self.path.stat().st_mtime_ns

    def prefs(self, user: str) -> Prefs:
        self._reload()
        return self.data.users.get(user, Prefs()).model_copy(deep=True)

    def update(self, user: str, **fields: object) -> Prefs:
        with file_lock(self.path):
            self._reload()
            cur = self.data.users.setdefault(user, Prefs())
            for k, v in fields.items():
                setattr(cur, k, v)
            self._save()
            return cur.model_copy(deep=True)

    def step(self, user: str, key: str) -> None:
        if user and key not in self.prefs(user).steps:
            self.update(user, steps=[*self.prefs(user).steps, key])

    def visit(self, user: str, path: str, label: str, now: int) -> None:
        if not user:
            return
        cur = self.prefs(user).recents
        if cur and cur[0].path == path:
            return
        rest = [r for r in cur if r.path != path]
        self.update(user, recents=[Recent(path=path, label=label[:80], at=now), *rest][:RECENTS_CAP])

    def toggle_favorite(self, user: str, app: str, on: bool) -> list[str]:
        favs = [a for a in self.prefs(user).favorites if a != app]
        if on:
            favs = [*favs, app][:FAVORITES_CAP]
        return self.update(user, favorites=favs).favorites

    def forget_app(self, app: str) -> None:
        """Removed app: out of everyone's favorites and recent pages."""
        with file_lock(self.path):
            self._reload()
            for p in self.data.users.values():
                p.favorites = [a for a in p.favorites if a != app]
                p.recents = [r for r in p.recents if not under_app(r.path, app)]
            self._save()

    def set_role_layout(self, role: str, widgets: list[str] | None) -> None:
        with file_lock(self.path):
            self._reload()
            if widgets is None:
                self.data.role_layouts.pop(role, None)
            else:
                self.data.role_layouts[role] = widgets
            self._save()

    def layout_for(self, user: str, roles: list[str]) -> tuple[list[str], str]:
        """User's layout, else the default of the first role that has one, else the global one."""
        self._reload()
        own = self.data.users.get(user)
        if own and own.layout is not None:
            return known(own.layout), "user"
        for r in roles:
            if r in self.data.role_layouts:
                return known(self.data.role_layouts[r]), "role"
        return list(WIDGETS), "default"


def under_app(path: str, app: str) -> bool:
    """A page of the app (`/apps/<id>`, its subpages or query)."""
    base = f"/apps/{app}"
    return path == base or path.startswith((base + "/", base + "?"))


def known(widgets: list[str]) -> list[str]:
    """A layout saved before a widget was removed (inbox and shortcuts left the Home) still loads and saves."""
    return [w for w in widgets if w in WIDGETS]


def valid_layout(widgets: list[str]) -> list[str]:
    out: list[str] = []
    for w in widgets[:20]:
        if w not in WIDGETS:
            raise ValueError(f"Widget desconhecido: {w}")
        if w not in out:
            out.append(w)
    return out
