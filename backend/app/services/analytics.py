"""Counting visits on the site itself.

No cookies, no third-party script, no IP address kept. A visitor is an
HMAC of the day, the address and the browser string under a server
secret: the same person counts once within a day, and nobody — us
included — can follow them from one day to the next or turn the hash
back into an address. The method Plausible uses; here it costs nothing
and the rows stay in our own database.

What it answers is where people come from, where they stop, and how many
of them reach each step towards a purchase (EVENTS) — the sign-ups,
videos and purchases themselves are read from the tables that already
hold them.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

import asyncpg

# The steps counted between a visit and a purchase. Anything else sent is
# dropped, so the table only ever holds names someone chose to count.
EVENTS = (
    "signin_click",
    "signup_done",
    "plan_requested",
    "render_started",
    "checkout_start",
    "rating_sent",
)

_BOTS = re.compile(
    r"bot|crawl|spider|slurp|headless|lighthouse|facebookexternalhit|preview|curl|wget|python|"
    r"httpx|go-http|java/|okhttp|monitor|uptime",
    re.I,
)
_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def is_bot(user_agent: str) -> bool:
    return not user_agent or bool(_BOTS.search(user_agent))


def visitor(secret: str, address: str, user_agent: str, day: str | None = None) -> str:
    """Today's anonymous visitor id for this address and browser."""
    day = day or datetime.now(UTC).date().isoformat()
    message = f"{day}|{address}|{user_agent}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()[:16]


def device(user_agent: str) -> str:
    ua = user_agent.lower()
    if "ipad" in ua or "tablet" in ua:
        return "tablet"
    return "mobile" if ("mobi" in ua or "android" in ua or "iphone" in ua) else "desktop"


def clean_path(path: str) -> str:
    """The page, without its query and with ids collapsed: /tr/project/:id
    is one page however many projects there are, and no id is kept."""
    path = (path or "/").split("?")[0].split("#")[0][:200] or "/"
    return _ID.sub(":id", path)


def referrer_host(referrer: str | None, own_host: str | None) -> str | None:
    """Where a visitor came from, as a host only — never the full address,
    which can carry somebody else's query string."""
    if not referrer:
        return None
    host = (urlparse(referrer).hostname or "").removeprefix("www.").lower()
    if not host or (own_host and host == own_host.removeprefix("www.").lower()):
        return None
    return host[:100]


async def record_view(
    conn: asyncpg.Connection | asyncpg.Pool,
    *,
    path: str,
    visitor_id: str,
    referrer: str | None,
    source: str | None,
    device_kind: str,
    locale: str | None,
) -> None:
    await conn.execute(
        "insert into page_views (path, referrer, source, visitor, device, locale) "
        "values ($1, $2, $3, $4, $5, $6)",
        clean_path(path), referrer, (source or None) and source[:60], visitor_id,
        device_kind, (locale or None) and locale[:8],
    )


async def record_event(
    conn: asyncpg.Connection | asyncpg.Pool, *, name: str, path: str, visitor_id: str
) -> bool:
    if name not in EVENTS:
        return False
    await conn.execute(
        "insert into site_events (name, path, visitor) values ($1, $2, $3)",
        name, clean_path(path), visitor_id,
    )
    return True


def mask_email(email: str | None) -> str:
    """Enough to tell two accounts apart and see the provider, no more:
    ab•••@gmail.com. The page is for one admin, but nothing on it needs
    the whole address."""
    if not email or "@" not in email:
        return "?"
    local, domain = email.split("@", 1)
    return f"{local[:2]}•••@{domain}"


async def summary(conn: asyncpg.Connection | asyncpg.Pool, days: int, admins: list[str]) -> dict[str, Any]:
    """The site's numbers over the last `days`: visits by day, where they
    came from, what they looked at, the steps towards a purchase, and what
    people said about their videos. The admins' own accounts are left out
    of everything read from accounts."""
    since = timedelta(days=max(1, min(days, 365)))
    interval = "now() - $1::interval"

    async def rows(sql: str, *args: Any) -> list[dict[str, Any]]:
        return [dict(r) for r in await conn.fetch(sql, since, *args)]

    async def one(sql: str, *args: Any) -> Any:
        return await conn.fetchval(sql, since, *args)

    users = (
        f"select id from app_users where created_at > {interval} "
        "and coalesce(email, '') <> all($2::text[])"
    )
    return {
        "days": days,
        "daily": await rows(
            f"""select to_char(date(v.created_at), 'YYYY-MM-DD') as day,
                       count(distinct v.visitor) as visitors, count(*) as views
                from page_views v where v.created_at > {interval} group by 1 order by 1"""
        ),
        "visitors": await one(
            f"select count(distinct visitor) from page_views where created_at > {interval}"
        ),
        "views": await one(f"select count(*) from page_views where created_at > {interval}"),
        # Every "sign in" link leads here, so its visitors are the people
        # who meant to try it.
        "login_visitors": await one(
            f"""select count(distinct visitor) from page_views
                where created_at > {interval} and path ~ '^(/[a-z]{{2}})?/login$'"""
        ),
        "pages": await rows(
            f"""select path, count(*) as views, count(distinct visitor) as visitors from page_views
                where created_at > {interval} group by 1 order by 2 desc limit 15"""
        ),
        "referrers": await rows(
            f"""select coalesce(referrer, '(direct)') as host, count(distinct visitor) as visitors
                from page_views where created_at > {interval} group by 1 order by 2 desc limit 12"""
        ),
        "sources": await rows(
            f"""select source, count(distinct visitor) as visitors from page_views
                where created_at > {interval} and source is not null group by 1 order by 2 desc limit 10"""
        ),
        "devices": await rows(
            f"""select device, count(distinct visitor) as visitors from page_views
                where created_at > {interval} group by 1 order by 2 desc"""
        ),
        "locales": await rows(
            f"""select locale, count(distinct visitor) as visitors from page_views
                where created_at > {interval} group by 1 order by 2 desc limit 8"""
        ),
        "events": await rows(
            f"""select name, count(*) as count, count(distinct visitor) as visitors from site_events
                where created_at > {interval} group by 1 order by 2 desc"""
        ),
        "funnel": dict(
            await conn.fetchrow(
                f"""with u as ({users})
                select
                  (select count(*) from u) as signups,
                  (select count(distinct p.user_id) from projects p
                     join u on u.id = p.user_id) as made_a_project,
                  (select count(distinct p.user_id) from projects p join u on u.id = p.user_id
                     where p.status = 'complete') as got_a_video,
                  (select count(distinct c.user_id) from credit_entries c join app_users a on a.id = c.user_id
                     where c.reason = 'purchase' and c.created_at > {interval}
                       and coalesce(a.email, '') <> all($2::text[])) as bought""",
                since, admins,
            )
            or {}
        ),
        "ratings": dict(
            await conn.fetchrow(
                f"""select count(*) as count, round(avg(f.stars)::numeric, 2) as average
                    from feedback f join app_users a on a.id = f.user_id
                    where f.stars is not null and f.created_at > {interval}
                      and coalesce(a.email, '') <> all($2::text[])""",
                since, admins,
            )
            or {}
        ),
        # One row per new account: what they got to and where it stopped.
        # The question this answers is "the funnel says 6 signed up and 1
        # made a project — what happened to the other 5".
        "people": [
            {
                **dict(r),
                "email": mask_email(r["email"]),
                "created_at": r["created_at"].isoformat(),
                "last_at": r["last_at"].isoformat() if r["last_at"] else None,
                "recent": json.loads(r["recent"]) if isinstance(r["recent"], str) else r["recent"],
            }
            for r in await conn.fetch(
                f"""with u as (
                      select id, email, created_at from app_users
                      where created_at > {interval} and coalesce(email, '') <> all($2::text[])
                    )
                    select u.email, u.created_at,
                      (select count(*) from projects p where p.user_id = u.id) as projects,
                      (select count(*) from projects p where p.user_id = u.id
                         and p.status = 'complete') as videos,
                      (select count(*) from projects p where p.user_id = u.id
                         and p.status = 'failed') as failed,
                      last.topic, last.status as last_status, last.error as last_error,
                      last.created_at as last_at,
                      (select coalesce(sum(delta), 0) from credit_entries c
                         where c.user_id = u.id) as credits,
                      (select coalesce(-sum(delta), 0) from credit_entries c
                         where c.user_id = u.id and c.delta < 0) as spent,
                      exists(select 1 from free_previews f where f.user_id = u.id) as preview,
                      exists(select 1 from credit_entries c where c.user_id = u.id
                         and c.reason = 'purchase') as bought,
                      (select coalesce(json_agg(x order by x.created_at desc), '[]'::json) from (
                         select p.id::text as id, coalesce(p.config->>'topic', '') as topic,
                                p.status, p.created_at
                         from projects p where p.user_id = u.id
                         order by p.created_at desc limit 5) x) as recent
                    from u
                    left join lateral (
                      select coalesce(p.config->>'topic', '') as topic, p.status,
                             left(p.error, 200) as error, p.created_at
                      from projects p where p.user_id = u.id
                      order by p.created_at desc limit 1
                    ) last on true
                    order by u.created_at desc limit 50""",
                since, admins,
            )
        ],
        "comments": [
            {**dict(r), "created_at": r["created_at"].isoformat()}
            for r in await conn.fetch(
                f"""select f.stars, f.note, f.visual_mode, p.config->>'script_format' as format,
                           f.created_at
                    from feedback f join app_users a on a.id = f.user_id
                    left join projects p on p.id = f.project_id
                    where f.scene_index is null and f.created_at > {interval}
                      and (f.stars is not null or f.note is not null)
                      and coalesce(a.email, '') <> all($2::text[])
                    order by f.created_at desc limit 30""",
                since, admins,
            )
        ],
    }
