"""Governance › Versions: what changed in each version of the hub (shipped `versions.json`) and, with the update
check on, the newer releases. Opens for whoever opens Settings (`/admin/<segment>` default rule)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from hub import __version__
from hub.insight.insightctx import InsightCtx, ctx
from hub.insight.versions_view import timeline
from hub.ops import updates
from hub.ops.changelog import load_versions

pages = APIRouter()
router = APIRouter()  # no JSON API


@pages.get("/admin/versions", response_class=HTMLResponse)
async def versions_page(request: Request, c: InsightCtx = Depends(ctx)) -> Response:
    rows = timeline(load_versions(), __version__, updates.available(request.app.state), updates.repo_name())
    return c.render(request, "admin_versions.html", "Governance", "Versions",
                    "O que mudou em cada versão da plataforma.", installed=__version__, **rows)  # fmt: skip
