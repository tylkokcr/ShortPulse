"""The site's own visit counter (services/analytics) and the page that
reads it back to the people running the site."""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import db_pool, require_user_id
from app.core.config import get_settings
from app.services import analytics

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["analytics"])


class Hit(BaseModel):
    """A page seen (`k` = "v") or a step taken (`k` = "e", named `n`)."""

    k: Literal["v", "e"] = "v"
    p: str = Field(default="/", max_length=300)
    r: str | None = Field(default=None, max_length=500)
    s: str | None = Field(default=None, max_length=100)
    n: str | None = Field(default=None, max_length=40)
    l: str | None = Field(default=None, max_length=12)  # noqa: E741


@router.post("/t", status_code=204)
async def hit(body: Hit, request: Request) -> Response:
    """Count one visit or step. Always 204: a counter that errored would
    only ever show up as noise in a visitor's console."""
    pool = db_pool(request)
    settings = get_settings()
    user_agent = request.headers.get("user-agent", "")
    if pool is None or not settings.media_url_secret or analytics.is_bot(user_agent):
        return Response(status_code=204)
    address = request.client.host if request.client else ""
    who = analytics.visitor(settings.media_url_secret, address, user_agent)
    try:
        if body.k == "e":
            await analytics.record_event(pool, name=body.n or "", path=body.p, visitor_id=who)
        else:
            await analytics.record_view(
                pool,
                path=body.p,
                visitor_id=who,
                referrer=analytics.referrer_host(body.r, request.headers.get("host")),
                source=body.s,
                device_kind=analytics.device(user_agent),
                locale=body.l,
            )
    except Exception:  # noqa: BLE001 - see the docstring
        logger.warning("Could not count a visit", exc_info=True)
    return Response(status_code=204)


def _admins() -> list[str]:
    return [e.strip().lower() for e in get_settings().admin_emails.split(",") if e.strip()]


async def _require_admin(request: Request, user_id: str):
    """The pool, for an account in ADMIN_EMAILS; 404 for anyone else, so the
    admin routes look like they do not exist."""
    pool = db_pool(request)
    admins = _admins()
    if pool is None or not admins:
        raise HTTPException(status_code=404, detail="Not found")
    email = await pool.fetchval("select lower(email) from app_users where id = $1", user_id)
    if email not in admins:
        raise HTTPException(status_code=404, detail="Not found")
    return pool


@router.get("/admin/stats")
async def stats(request: Request, days: int = 14, user_id: str = Depends(require_user_id)) -> dict:
    """The numbers, for the emails in ADMIN_EMAILS only."""
    pool = await _require_admin(request, user_id)
    return await analytics.summary(pool, days, _admins())


class AdminMedia(BaseModel):
    url: str
    poster_url: str


@router.get("/admin/projects/{project_id}/media", response_model=AdminMedia)
async def admin_media(
    project_id: str, request: Request, user_id: str = Depends(require_user_id)
) -> AdminMedia:
    """A short-lived link to any finished video, for the admin page's
    "watch" button. The operator looks; nothing is copied or shared."""
    pool = await _require_admin(request, user_id)
    done = await pool.fetchval(
        "select output_path is not null from projects where id::text = $1", project_id
    )
    if not done:
        raise HTTPException(status_code=404, detail="No finished video")
    token, _ = request.app.state.media_signer.sign(project_id)
    return AdminMedia(
        url=f"/api/projects/{project_id}/download?token={token}",
        poster_url=f"/api/projects/{project_id}/poster?token={token}",
    )
