"""Probes, front-end assets (theme layer, i18n catalog, files, service worker), PWA manifest and offline page."""

from __future__ import annotations

import asyncio
import gzip
import hashlib
import json
import mimetypes
import os
import time
from functools import cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from hub import __version__, devmode
from hub.ux.look import brand_path, look_fields, sniff
from hub.ux.texts import default_lang, js_catalog, resolve, t
from hub.ux.theme_css import theme_css as make_theme_css
from hub.webctx import ENV_BADGE_CSS, THEME, WebCtx, find_asset, web

router = APIRouter()

_ICONS = [
    {"purpose": "any", "sizes": "192x192", "src": "/assets/icon-192.png", "type": "image/png"},
    {"purpose": "any", "sizes": "512x512", "src": "/assets/icon-512.png", "type": "image/png"},
    {"purpose": "maskable", "sizes": "512x512", "src": "/assets/icon-maskable-512.png", "type": "image/png"},
]


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/readyz")
async def readyz(w: WebCtx = Depends(web)) -> Response:
    """Ready to receive traffic: the state database responds and `/data` is readable (the edge and the
    `hub-update` only send traffic to a ready copy)."""
    problems = []
    if (db := w.auth_store.db) is not None:
        try:
            await asyncio.wait_for(db.pool.fetchval("SELECT 1"), 3)
        except Exception:
            problems.append("banco de estado")
    if not os.access(w.data_dir, os.R_OK | os.X_OK):
        problems.append("dados")
    if problems:
        return JSONResponse({"status": "not-ready", "problems": problems, "version": __version__}, 503)
    return JSONResponse({"status": "ready", "version": __version__})


@router.get("/assets/theme.css")
async def theme_css(w: WebCtx = Depends(web)) -> Response:
    """Installation theme layer (white label, Settings › Appearance); values checked by `look_of`."""
    out = (
        "/* Tema da instalação (Plataforma › Configurações). */\n" + ENV_BADGE_CSS + make_theme_css(w.look())
    )
    return Response(out, media_type="text/css", headers={"cache-control": "no-cache"})


@router.get("/assets/look.json")
async def look_json(w: WebCtx = Depends(web)) -> JSONResponse:
    """The same look as data, for `hub dev` (public like theme.css: the login page already shows all of it)."""
    out = {"version": __version__, **look_fields(w.look())}
    return JSONResponse(out, headers={"cache-control": "no-cache"})


# An uploaded SVG opened directly must not run script: sandboxed, no sniffing.
_BRAND_HEADERS = {"x-content-type-options": "nosniff", "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"}  # fmt: skip


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


@router.get("/assets/brand/{kind}")
async def brand_file(request: Request, kind: str, w: WebCtx = Depends(web)) -> Response:
    """Logo, favicon or font uploaded in Settings › Appearance (public: the login page shows them)."""
    lk = w.look()
    digest = {"logo": lk.logo, "favicon": lk.favicon, "font": lk.font_file}.get(kind)
    data = await asyncio.to_thread(_read, brand_path(w.data_dir, kind)) if digest else None
    if data is None:
        raise HTTPException(404)
    cache = YEAR if request.query_params.get("v") == digest else "no-cache"
    headers = _BRAND_HEADERS | {"cache-control": cache, "etag": f'"{digest}"'}
    return Response(data, media_type=sniff(data) or "application/octet-stream", headers=headers)


@cache
def i18n_bytes(lang: str) -> tuple[bytes, bytes, str]:
    """The browser catalog (≈166 KB, fetched by every hub screen): serialized once, gzipped, with an ETag."""
    raw = json.dumps(js_catalog(lang), ensure_ascii=False, separators=(",", ":")).encode()
    return raw, gzip.compress(raw, 6), f'"{hashlib.md5(raw, usedforsecurity=False).hexdigest()}"'


@router.get("/assets/i18n/{file}")
async def i18n_catalog(request: Request, file: str) -> Response:
    if file != "en.json":
        raise HTTPException(404)
    raw, zipped, etag = i18n_bytes(file[:-5])
    headers = {"cache-control": "no-cache", "etag": etag}
    if etag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return _maybe_gzip(request, raw, zipped, "application/json", headers)


def _maybe_gzip(
    request: Request, raw: bytes, zipped: bytes | None, mt: str, headers: dict[str, str]
) -> Response:
    """Compressed body when the browser accepts gzip (only static assets: no secrets, so no BREACH concern)."""
    headers = {**headers, "vary": "accept-encoding"} if zipped is not None else headers
    if zipped is not None and "gzip" in request.headers.get("accept-encoding", ""):
        return Response(zipped, media_type=mt, headers={**headers, "content-encoding": "gzip"})
    return Response(raw, media_type=mt, headers=headers)


_TEXT = ("text/", "application/javascript", "application/json", "image/svg+xml")


def asset(w: WebCtx, path: str) -> tuple[bytes, str, str] | None:
    """Body, type and ETag; the assets folder is often on a slow bind mount (Windows/Docker) -
    keeps them in memory and only rechecks the file every 2 s (dev mode: always)."""
    now = time.monotonic()
    hit = w.asset_cache.get(path)
    if hit and not devmode.enabled() and now - hit[0] < 2:
        return hit[3], hit[4], hit[5]
    f = find_asset(w.settings, path)
    if f is None:
        return None
    st = f.stat()
    if hit and hit[1] == st.st_mtime_ns and hit[2] == st.st_size:
        w.asset_cache[path] = (now, *hit[1:])
        return hit[3], hit[4], hit[5]
    body = f.read_bytes()
    mt = (
        "font/woff2"
        if f.suffix == ".woff2"
        else (mimetypes.guess_type(f.name)[0] or "application/octet-stream")
    )
    etag = f'"{hashlib.md5(body, usedforsecurity=False).hexdigest()}"'
    w.asset_cache[path] = (now, st.st_mtime_ns, st.st_size, body, mt, etag)
    if mt.startswith(_TEXT) and len(body) > 1024:
        w.asset_cache[f"gz:{path}"] = (now, st.st_mtime_ns, st.st_size, gzip.compress(body, 6), mt, etag)
    return body, mt, etag


YEAR = "public, max-age=31536000, immutable"


def asset_url(w: WebCtx, path: str) -> str:
    """`/assets/<path>?v=<8 hex of its ETag>`: the URL changes when the file does, so it can be cached for a year."""
    got = None if devmode.enabled() else asset(w, path)
    return f"/assets/{path}?v={got[2][1:9]}" if got else f"/assets/{path}"


def _cache_of(path: str) -> str:
    """Fonts 7 days, vendor 1 day, the rest revalidates (ETag → 304); dev mode: no cache."""
    if devmode.enabled():
        return "no-store"
    if path.startswith("fonts/"):
        return "public, max-age=604800"
    return "public, max-age=86400" if path.startswith("vendor/") else "no-cache"


@router.get("/assets/{path:path}")
async def assets(request: Request, path: str, w: WebCtx = Depends(web)) -> Response:
    got = await asyncio.to_thread(asset, w, path)
    if got is None:
        raise HTTPException(404)
    body, mt, etag = got
    cache = YEAR if request.query_params.get("v") == etag[1:9] and not devmode.enabled() else _cache_of(path)
    headers = {"cache-control": cache, "etag": etag}
    if cache == "no-cache":  # CDN (e.g. Cloudflare) must not cache: else old CSS/JS after a deploy
        headers["cdn-cache-control"] = "no-store"
    if cache == "no-cache" and etag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    gz = w.asset_cache.get(f"gz:{path}")
    zipped = gz[3] if gz and gz[5] == etag else None
    return _maybe_gzip(request, body, zipped, mt, headers)


@router.get("/hub-sw.js")
async def service_worker(w: WebCtx = Depends(web)) -> Response:
    f = find_asset(w.settings, "hub-sw.js")
    if f is None:
        raise HTTPException(404)
    headers = {"cache-control": "no-cache", "service-worker-allowed": "/"}
    return FileResponse(f, media_type="text/javascript", headers=headers)


@router.get("/manifest.webmanifest")
async def manifest(request: Request, start: str = "", w: WebCtx = Depends(web)) -> JSONResponse:
    lang = resolve(default_lang(request.app.state.data_dir), request.headers.get("accept-language"))
    ents = sorted(w.gateway.registry.entries(), key=lambda e: (e.id != "collector", e.id))
    s = start.strip()
    sid = s.removeprefix("/apps/") if s.startswith("/apps/") else s.removeprefix("/")
    brand = w.settings.brand
    data = {
        "id": "/",
        "name": brand,
        "short_name": brand.split()[-1] if brand.split() else "Hub",
        "lang": lang,
        "description": t("pwa.description", lang),
        "start_url": f"/apps/{sid}" if any(e.id == sid for e in ents) else "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "any",
        "background_color": THEME,
        "theme_color": THEME,
        "icons": _ICONS,
        "shortcuts": [
            {
                "name": e.name,
                "short_name": e.display.get("short", e.name),
                "url": f"/apps/{e.id}",
                "icons": [{"src": "/assets/icon-192.png", "sizes": "192x192", "type": "image/png"}],
            }
            for e in ents[:4]
        ],
    }
    return JSONResponse(data, media_type="application/manifest+json", headers={"cache-control": "no-cache"})


@router.get("/offline", response_class=HTMLResponse)
async def offline(request: Request, w: WebCtx = Depends(web)) -> Response:
    lang = resolve(default_lang(request.app.state.data_dir), request.headers.get("accept-language"))
    return w.templates.TemplateResponse(
        request,
        "offline.html",
        {
            "brand": w.settings.brand,
            "lang": lang,
            "title": t("pwa.offline_title", lang),
            "copy": t("pwa.offline_copy", lang),
            "retry": t("pwa.offline_retry", lang),
        },
        headers={"cache-control": "no-cache"},
    )
