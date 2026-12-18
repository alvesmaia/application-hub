"""Settings › Appearance: validation of the appearance fields of `/api/admin/settings` and the brand files
(`/api/admin/brand/{logo|favicon|font}`, JSON with base64). Files live in `<data>/brand/<kind>`; their content
hash goes to `settings.brand_assets` (audited) and versions the public URL `/assets/brand/<kind>?v=<hash>`."""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from hub.admin.adminctx import AdminCtx, actor_of, ctx
from hub.admin.config import AdminError
from hub.ux.look import ASSETS, COLOR, TOGGLE_ICONS, brand_path, check_asset, font_families, look_of

api = APIRouter()


class AppearanceIn(BaseModel):
    """Only the fields sent change (an API client that does not know them keeps the saved look)."""

    model_config = ConfigDict(extra="ignore")
    brand_subtitle: str | None = None  # None = the default text; "" = hidden
    chrome_color: str = ""
    sidebar_color: str = ""
    sidebar_accent: str = ""
    toggle_color: str = ""
    toggle_icon: str = "chevron"
    font: str = ""

    @field_validator("chrome_color", "sidebar_color", "sidebar_accent", "toggle_color")
    @classmethod
    def _color(cls, v: str) -> str:
        v = v.strip().lower()
        if v and not COLOR.match(v):
            raise ValueError(f"Cor inválida: {v[:20]} (use #rrggbb).")
        return v

    @field_validator("toggle_icon")
    @classmethod
    def _icon(cls, v: str) -> str:
        if v not in TOGGLE_ICONS:
            raise ValueError(f"Ícone inválido: {v[:20]} (use chevron, arrow, menu ou panel).")
        return v

    @field_validator("font")
    @classmethod
    def _font(cls, v: str) -> str:
        return ", ".join(font_families(v))

    @field_validator("brand_subtitle")
    @classmethod
    def _subtitle(cls, v: str | None) -> str | None:
        if v is not None and (len(v.strip()) > 30 or any(ord(ch) < 32 for ch in v)):
            raise ValueError("Subtítulo inválido (até 30 caracteres).")
        return None if v is None else v.strip()


def _first_error(e: ValidationError) -> str:
    err = e.errors()[0]
    cause = (err.get("ctx") or {}).get("error")
    return str(cause) if cause else "Dados inválidos: verifique os campos enviados."


def appearance_in(body: Any) -> dict[str, Any]:
    """The appearance fields present in the body, validated; AdminError with the offending value otherwise."""
    try:
        v = AppearanceIn.model_validate(body)
    except ValidationError as e:
        raise AdminError(_first_error(e)) from None
    return v.model_dump(include=v.model_fields_set)


def appearance_view(s: dict[str, Any]) -> dict[str, Any]:
    """The appearance part of GET /settings (from the checked look: never a value the CSS would refuse)."""
    lk = look_of(s)
    return {
        "brand_subtitle": lk.subtitle,
        "chrome_color": lk.chrome,
        "sidebar_color": lk.sidebar,
        "sidebar_accent": lk.selected,
        "toggle_color": lk.toggle,
        "toggle_icon": lk.toggle_icon,
        "font": ", ".join(lk.fonts),
        "brand_assets": {"logo": lk.logo, "favicon": lk.favicon, "font": lk.font_file},
    }


# ---- brand files ---------------------------------------------------------------------------------------
class BrandFileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    data: str = Field(max_length=1_500_000)  # base64 of at most 1 MB


def _kind(kind: str) -> str:
    if kind not in ASSETS:
        raise AdminError(f"Arquivo de marca desconhecido: {kind[:20]} (use logo, favicon ou font).", 404)
    return kind


def _decode(body: Any) -> bytes:
    try:
        return base64.b64decode(BrandFileIn.model_validate(body).data, validate=True)
    except (ValidationError, binascii.Error, ValueError):
        raise AdminError('Arquivo inválido: envie {"data": "<base64>"}.') from None


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


async def _record(request: Request, c: AdminCtx, kind: str, digest: str, what: str) -> dict[str, str]:
    def fn(d: dict[str, Any]) -> tuple[Any, str, str, str, str]:
        s = d.setdefault("settings", {})
        s["brand_assets"] = {k: v for k, v in {**(s.get("brand_assets") or {}), kind: digest}.items() if v}
        return {"kind": kind, "hash": digest}, what, kind, "settings", "platform"

    return dict(await c.store.cfg.mutate(actor_of(request), fn))


@api.put("/brand/{kind}")
async def upload_brand_file(kind: str, request: Request, c: AdminCtx = Depends(ctx)) -> dict[str, str]:
    data = _decode(await request.json())
    try:
        check_asset(_kind(kind), data)
    except ValueError as e:
        raise AdminError(str(e)) from None
    await asyncio.to_thread(_write, brand_path(c.app.state.data_dir, kind), data)
    digest = hashlib.sha256(data).hexdigest()[:12]
    return await _record(request, c, kind, digest, "Arquivo de marca atualizado")


@api.delete("/brand/{kind}")
async def reset_brand_file(kind: str, request: Request, c: AdminCtx = Depends(ctx)) -> dict[str, str]:
    await asyncio.to_thread(brand_path(c.app.state.data_dir, _kind(kind)).unlink, missing_ok=True)
    return await _record(request, c, kind, "", "Arquivo de marca removido")
