"""Shared state of the shell routes (settings, templates, stores, SSO) and the page context every screen renders with."""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, TypedDict, cast
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.templating import Jinja2Templates

from hub import __version__
from hub.auth import ABSOLUTE_MS, COOKIE, AuthStore, entra
from hub.config import Settings
from hub.gateway.env_path import env_of
from hub.gateway.envmode import env_mode
from hub.gateway.identity import STAGING_PERMISSION
from hub.gateway.proxy import Gateway
from hub.insight.runtime import Insight
from hub.ux.inbox_routes import bell_of
from hub.ux.look import TOGGLE_ICONS, Look, look_of
from hub.ux.shell import can_open, i18n_for, nav_for, tabs_for, theme_of, visible_nav
from hub.ux.texts import t, tn, tr

THEME = "#0a2848"
# Environment badge in the header (staging): the environment stays in sight on every screen, apps included.
ENV_BADGE_CSS = (
    ".hub-env-badge{display:inline-flex;align-items:center;margin-left:8px;padding:2px 8px;border-radius:999px;"
    "font-size:11px;font-weight:700;letter-spacing:.06em;white-space:nowrap;background:var(--color-warning-soft);"
    "color:var(--color-warning);border:1px solid var(--color-warning-shape)}"
    "\n"
)
# hub-ux.js and the files split from it, in load order.
UX_SCRIPTS = (
    "hub-edge.js",
    "hub-ux.js",
    "hub-ux-tour.js",
    "hub-ux-rail.js",
    "hub-ux-colfilter.js",
    "hub-ux-pages.js",
)
WEB_SCRIPTS = (
    "hub-i18n.js",
    "logshare.js",
    "admin.js",
    "admin-env.js",
    "ops.js",
    "ops-drawer.js",
    "ops-remove.js",
    "insights.js",
    "ux.js",
    "hub-approval.js",
)
SCRIPTS = (*UX_SCRIPTS, *WEB_SCRIPTS, "devdocs.js")


@lru_cache(maxsize=4)  # keyed by mtime/size: one read per save
def _settings_at(path: Path, _mtime: int, _size: int) -> dict[str, Any] | None:
    try:
        return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")).get("settings", {}))
    except (OSError, ValueError, AttributeError):
        return None


def initials(name: str) -> str:
    words = name.split()
    if not words:
        return "?"
    return words[0][:2].upper() if len(words) == 1 else (words[0][0] + words[-1][0]).upper()


def find_asset(settings: Settings, rel: str) -> Path | None:
    for base in settings.asset_dirs:
        p = (base / rel).resolve()
        if p.is_file() and p.is_relative_to(base.resolve()):
            return p
    return None


class WebCtx:
    """One per app (`app.state.web`); route handlers get it with `Depends(web)`."""

    def __init__(
        self,
        app: FastAPI,
        settings: Settings,
        templates: Jinja2Templates,
        gateway: Gateway,
        auth_store: AuthStore,
        insight: Insight,
        data_dir: Path,
    ) -> None:
        self.app, self.settings, self.templates, self.gateway = app, settings, templates, gateway
        self.auth_store, self.insight, self.data_dir = auth_store, insight, data_dir
        self.asset_cache: dict[
            str, tuple[float, int, int, bytes, str, str]
        ] = {}  # path → (checked, mtime_ns, size, body, type, etag)
        self.sso: entra.EntraConfig | None = None
        self.local_mode = "on"

    def load_sso(self, config: dict[str, Any] | None, vault: Any) -> None:
        try:
            self.sso, self.app.state.sso_reason = entra.load(config, vault), ""
        except entra.SsoError as e:
            self.sso, self.app.state.sso_reason = None, str(e)
            print(f"[hub] {e}", flush=True)
        self.local_mode = entra.local_login_mode(config) if self.sso else "on"
        self.app.state.sso, self.app.state.sso_local = self.sso, self.local_mode

    def _admin_settings(self) -> dict[str, Any] | None:
        """`settings` of admin.json, read again only when the file changes (every page reads the look)."""
        try:
            st = (self.data_dir / "admin.json").stat()
        except OSError:
            return None
        return _settings_at(self.data_dir / "admin.json", st.st_mtime_ns, st.st_size)

    def public_status(self) -> set[str] | None:
        """Apps of the public status page (`None` = public page turned off in Settings)."""
        cfg = self._admin_settings()
        if cfg is None:
            return None
        return set(cfg.get("status_public_apps", [])) if cfg.get("status_public") else None

    def look(self) -> Look:
        """Settings › Appearance, checked (theme.css, brand files and the page headers)."""
        return look_of(self._admin_settings() or {})

    def look_view(self) -> dict[str, Any]:
        """What the templates' header needs (`look()` in Jinja): logo/favicon URLs, name, subtitle, toggle icon."""
        lk = self.look()
        return {
            "logo": f"/assets/brand/logo?v={lk.logo}" if lk.logo else "/assets/logo.svg",
            "favicon": f"/assets/brand/favicon?v={lk.favicon}" if lk.favicon else "",
            "name": lk.name,
            "subtitle": lk.subtitle,
            "toggle_icon": lk.toggle_icon,
            "toggle_d": TOGGLE_ICONS[lk.toggle_icon],
        }

    def page_ctx(self, request: Request, body_class: str = "rail-expanded") -> dict[str, Any]:
        principal = getattr(request.state, "user", {"name": "Visitante"})
        lang = getattr(request.state, "lang", "pt-BR")
        theme, color_scheme = theme_of(getattr(request.state, "theme", ""))
        user = {"name": principal["name"], "initials": initials(principal["name"])}
        unread, bell = bell_of(request) if hasattr(request.state, "user") else (0, [])
        rail_ctx, body_class, mode = _rail(request, body_class)
        perms = getattr(request.state, "permissions", [])
        return {
            "body_class": body_class,
            "rail_ctx": rail_ctx,
            "staging": page_env(request, perms) == "staging",
            "env_menu": env_menu(request, perms),
            "brand": self.settings.brand,
            # signed in only: no version fingerprint for anonymous visitors
            "hub_version": __version__ if hasattr(request.state, "user") else "",
            "source_url": self.settings.source_url,
            "user": user,
            "perms": " ".join(perms),
            "nav": visible_nav(nav_for(lang), perms),
            "dev_menu": can_open("/developers", perms),  # user menu; same rule the rail item had
            "path": request.url.path,
            "tabs": tabs_for(request.url.path, request.query_params.get("tab", ""), perms),
            "manifest_href": _manifest_href(request.url.path),
            "i18n": i18n_for(lang),
            "scripts": SCRIPTS,
            "theme_color": THEME,
            "lang": lang,
            "theme": theme,
            "color_scheme": color_scheme,
            "t": lambda k: t(k, lang),
            "tn": lambda k, n: tn(k, n, lang),
            "tr": lambda s: tr(s, lang),
            "tour": request.app.state.ux.prefs(request.state.user["id"]).tour
            if hasattr(request.state, "user")
            else "done",
            "unread": unread,
            "bell": bell,
            "rail_label": f"{t('js.rail_menu', lang)}: {t(f'js.rail_{mode}', lang)}",
        }

    def app_page_ctx(self, request: Request) -> dict[str, Any]:
        return self.page_ctx(request, "rail-hidden in-app") | {"scripts": UX_SCRIPTS}

    def login_page(
        self, request: Request, next_url: str, error: str = "", email: str = "", status: int = 200
    ) -> Response:
        return self.templates.TemplateResponse(
            request,
            "login.html",
            {
                "brand": self.settings.brand,
                "next": next_url,
                "error": error,
                "email": email,
                "sso": self.sso is not None,
                "local": self.local_mode != "off",
                "lang": request.state.lang,
                "tr": lambda s: tr(s, request.state.lang),
            },
            status_code=status,
        )

    def password_page(
        self, request: Request, error: str = "", next_url: str = "/", status: int = 200
    ) -> Response:
        lang = request.state.lang
        ctx = {
            "brand": self.settings.brand,
            "error": error,
            "next": next_url,
            "lang": lang,
            "tr": lambda s: tr(s, lang),
        }
        return self.templates.TemplateResponse(
            request,
            "password.html",
            ctx | {"cancel": not request.state.user["must_change_password"]},
            status_code=status,
        )


def _rail(request: Request, body_class: str) -> tuple[str, str, str]:
    """(rail context, body classes, mode): outside apps the rail mode is stored in the `hub_rail_hub` cookie
    (written by hub-ux-rail.js), so the server already renders the page in the right mode."""
    if "in-app" in body_class:  # inside an app only its own sidebar shows: no hub rail
        return (
            "app",
            " ".join(["rail-hidden", *[c for c in body_class.split() if not c.startswith("rail-")]]),
            "hidden",
        )
    chosen = request.cookies.get("hub_rail_hub", "")
    # two modes since the round button; "hidden" (older versions) reads as collapsed
    mode = "collapsed" if chosen in ("collapsed", "hidden") else "expanded"
    rail_ctx = "hub"
    body_class = " ".join([f"rail-{mode}", *[c for c in body_class.split() if not c.startswith("rail-")]])
    return rail_ctx, body_class, mode


def _manifest_href(path: str) -> str:
    m = re.match(r"^/apps/([a-z0-9-]+)(?:/|$)", path)
    return "/manifest.webmanifest" + (f"?start=/apps/{m[1]}" if m else "")


def set_session_cookie(request: Request, resp: Response, cookie: str) -> None:
    setting = os.getenv("HUB_COOKIE_SECURE", "").strip().lower()
    secure = (
        setting in ("1", "true", "yes", "sim", "on")
        if setting and setting != "auto"
        else request.url.scheme == "https"
        or (
            os.getenv("HUB_TRUST_PROXY_HEADERS") == "1"
            and request.headers.get("x-forwarded-proto") == "https"
        )
        or (not os.getenv("HUB_DEMO_USERS") and os.getenv("HUB_PUBLIC_URL", "").startswith("https://"))
    )
    resp.set_cookie(
        COOKIE,
        cookie,
        max_age=ABSOLUTE_MS // 1000,
        path="/",
        httponly=True,
        samesite="lax",
        secure=secure,
    )


def public_base(request: Request) -> str:
    return os.getenv("HUB_PUBLIC_URL", "").strip().rstrip("/") or str(request.base_url).rstrip("/")


def sso_redirect_uri(request: Request) -> str:
    return f"{public_base(request)}/auth/entra/callback"


def web(request: Request) -> WebCtx:
    """FastAPI dependency: the shell state that `create_app` stored on the app."""
    return cast(WebCtx, request.app.state.web)


def page_env(request: Request, perms: list[str]) -> str:
    """Inside an app the URL decides the environment; on the hub's screens, the user's mode."""
    if request.url.path.startswith("/apps/"):
        return env_of(request.scope)
    return env_mode(request.cookies, perms)


class EnvMenu(TypedDict):
    current: str
    next: str  # the page /hub-env goes back to


def env_menu(request: Request, perms: list[str]) -> EnvMenu | None:
    """User-menu environment dropdown, only for whoever may see staging."""
    if STAGING_PERMISSION not in perms:
        return None
    return EnvMenu(current=page_env(request, perms), next=quote(request.url.path, safe="/"))
