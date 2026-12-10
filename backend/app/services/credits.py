"""Credit ledger.

Balances are never stored — they are always `sum(delta)` over an
append-only table (see migrations/0001). The atomicity that stops a user
spending the same credit twice lives in the `spend_credits` SQL function,
not here; this module is a typed wrapper over it plus the pricing rules.

Rules worth keeping in mind when extending this:
  * Never UPDATE or DELETE a ledger row. Correct mistakes by appending a
    compensating entry so the history stays auditable.
  * Every debit that can be retried needs an idempotency key.
  * A refund is tied to a project and can only ever happen once.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from math import ceil

import asyncpg

from app.schemas.project import ProjectConfig, ProjectSource, VideoLength, VisualMode

logger = logging.getLogger(__name__)

# Postgres SQLSTATEs raised deliberately by spend_credits().
_INSUFFICIENT = "42501"  # insufficient_privilege, reused for "not enough credits"


class InsufficientCredits(Exception):
    """Raised when a user's balance cannot cover a render."""

    def __init__(self, balance: int, required: int) -> None:
        super().__init__(f"insufficient credits: balance {balance} < required {required}")
        self.balance = balance
        self.required = required


# ---------------------------------------------------------------------
# Pricing
#
# Cost is driven by what actually consumes machine time. Measured on this
# hardware (see any project's timings.json): image generation is ~84% of a
# fast_hybrid render, while stock_media skips that stage entirely and costs
# roughly a sixth as much wall clock. Longer presets mean more scenes,
# which scales close to linearly.
#
# Every price was doubled on 2026-10-07, when the signup grant went from 5
# to 50: at one credit a video the grant would have been fifty free
# renders, and a pack bought twice what it buys now. The ratios between
# them — what actually tracks machine time — did not change.
# ---------------------------------------------------------------------
_MODE_COST = {
    VisualMode.STOCK_MEDIA: 2,
    VisualMode.FAST_HYBRID: 6,
    # Animated: every scene's still is turned into a six-second clip by
    # Hailuo 2.3 Fast, about $0.19 a scene — some $2 a short video with the
    # stills, voice and script. 40 keeps the biggest pack on sale (6.3
    # cents a credit) above that; it was 12 on Wan 2.2 at $0.05 a scene.
    VisualMode.AI_VIDEO: 40,
}

_LENGTH_MULTIPLIER = {
    VideoLength.SHORT: 1,
    VideoLength.MEDIUM: 2,
    VideoLength.LONG: 3,
}


# Captioning an upload skips script, voice and visuals entirely — the only
# real cost is one Whisper pass and one ffmpeg pass. It isn't free, because
# transcription is genuinely CPU-bound (a few seconds per minute of video),
# but it is the cheapest thing the product does.
AUTOCAPTION_COST = 2

# A dub is the autocaption pass plus a translation call and one synthesis
# per sentence — more work than captions, and still nothing beside a
# generated render, which pays for images. Two rather than one because the
# syntheses are the slowest part of the whole upload path, and one credit
# would price a five-minute job the same as a thirty-second one.
DUB_COST = 4


# Pulling clips out of a long upload.
#
# Priced by the stretch that gets read, not by the number of clips that
# come out of it. The transcription is the dominant cost and it scales
# with what is transcribed; the cuts themselves are short re-encodes.
#
# This was per clip, for a reason that was precise and is no longer
# true: source length "cannot be quoted before the file is uploaded".
# Now it can. The browser knows how long the file is the moment it is
# chosen, the uploader picks the stretch to read, and the price is on
# screen before a byte is sent.
#
# It also closes a real unfairness. Asking for five clips and getting
# two still cost five credits, because the transcript decides how many
# moments are actually in there. Paying for what was processed removes
# that: the work is the reading, and the reading is what is charged.
#
# A minute to the credit, rounded up, never less than one — so the
# shortest legal window costs something and a part-minute is not free.
CLIP_SECONDS_PER_CREDIT = 60

# And each clip on top, at the price of a caption job — because that is
# what each one is: a cut that goes back on the queue and is transcribed
# and burned in like any upload. Reading alone was the whole price until
# 2026-10-08, and five clips cost the machine five jobs for the price of
# one read.
#
# Charged for the clips asked for, before the run, so the quote is the
# charge; a run that finds fewer gives the difference back afterwards
# (render_manager._extract_clips). Paying for clips not delivered was the
# unfairness the per-read price fixed, and this keeps it fixed.
CLIP_EACH_COST = AUTOCAPTION_COST


# Re-rolling one scene's visual on a finished video.
#
# Not derived from the render's price, because the work isn't a fraction
# of a render. It is one hosted image generation — a fraction of a cent —
# plus a full re-encode of the whole video, since finalize_render burns
# captions and mixes music over the entire timeline whatever changed. The
# re-encode dominates and it costs the same on a stock scene as on a
# generated one, which is why this is a flat price rather than a per-mode
# one.
REGENERATE_SCENE_COST = 2


def clip_cost(from_s: float, to_s: float | None) -> int:
    """What reading this stretch of a source costs.

    Pure arithmetic on the window, so the panel can run the same sum on
    a file the user has only chosen and arrive at the number the server
    will charge. The upload route resolves `to_s` against the probe
    before anything is stored, which is what makes that agreement hold:
    the only way the two can differ is if the browser's duration is
    wrong, and then the quote is the one that was wrong.

    `None` is a project stored before windows existed. One credit,
    because that is what it cost when it was made.
    """
    if to_s is None:
        return AUTOCAPTION_COST
    span = max(to_s - from_s, 0)
    return max(1, ceil(span / CLIP_SECONDS_PER_CREDIT))


def extraction_cost(config: ProjectConfig) -> int:
    """The read, plus every clip asked for (see CLIP_EACH_COST). A project
    stored before windows existed keeps the one price it was made at."""
    if config.clip_to_s is None:
        return AUTOCAPTION_COST
    return clip_cost(config.clip_from_s, config.clip_to_s) + CLIP_EACH_COST * (
        config.clip_count or 0
    )


# A beat edit is ffmpeg over the user's own clips: no model, no stock
# search, no transcription — but every clip is profiled frame by frame and
# every cut re-encoded, on up to two gigabytes of footage, and the time
# that takes grows with the edit's length. So priced by length, by the
# lengths the panel offers: up to 15 seconds, up to 30, up to 60.
BEAT_EDIT_COSTS: tuple[tuple[float, int], ...] = ((15.0, 3), (30.0, 5), (60.0, 8))


def beat_edit_cost(duration_s: float) -> int:
    for longest, cost in BEAT_EDIT_COSTS:
        if duration_s <= longest + 0.01:
            return cost
    return BEAT_EDIT_COSTS[-1][1]


def cost_for(config: ProjectConfig) -> int:
    """Credits a render of this shape costs. Deterministic: the caller is
    quoted this before the render starts and charged exactly this."""
    if config.preview:
        return 0  # the account's one free preview (PREVIEW_BEATS below)
    if config.source == ProjectSource.BEAT_EDIT:
        # A project stored without its spec is one from before edits had
        # lengths to choose: 15 seconds, the length they all were.
        return beat_edit_cost(config.beat_edit.duration_s if config.beat_edit else 15.0)
    if config.source == ProjectSource.UPLOAD:
        if config.clip_count:
            return extraction_cost(config)
        return DUB_COST if config.dub_language else AUTOCAPTION_COST
    mode = VisualMode(config.visual_mode)
    length = VideoLength(config.video_length)
    if str(config.script_format) == "story":
        if config.puppet:
            return _PUPPET_COST[length]
        return _STORY_COST[mode][length]
    if config.structured_story and mode in _PLANNED_COST:
        return _PLANNED_COST[mode][length]
    return _MODE_COST[mode] * _LENGTH_MULTIPLIER[length]


# A story episode is shots, not scenes: two minutes is about 45 of them —
# a picture and an acted voice each, against 8-10 for any other video of
# that length — so it is priced by its own table. Stills at MEDIUM: ~45 x
# (~$0.04 Seedream picture from its place and cast + an ElevenLabs line)
# plus the script and the sheets, ~$2.5, at 40 credits (above cost on the
# biggest pack's sale price, 6.3 cents a credit). Animated: plus ~45
# four-second Seedance Lite clips (~$0.07), ~$5.5, at 120.
# A puppet story draws its people once (a portrait and five face edits
# each, ~$0.25 a person) and its rooms once; every shot after that is
# composited here — except the shots with nobody in them (a door, two tea
# glasses, the empty side of a bed), which are drawn from their prompt over
# the room, ~$0.04 each and about a third of an episode, plus a night
# version of a room once. ~$1.7 an episode with its voices, at 30.
_PUPPET_COST = {VideoLength.SHORT: 18, VideoLength.MEDIUM: 30, VideoLength.LONG: 42}

# A free or "what if?" topic planned as a story (engines/story_plan): 10-13
# shots at SHORT, each a Seedream picture from its sheets and plate,
# checked and redrawn up to three times ($0.04-0.12), plus the sheets and
# plates once (~$0.15) and an acted ElevenLabs narrator — ~$0.7-1.8 a
# short video in stills, at 14. Animated (engines/animation) is real
# animation: Seedance 2.0 Fast takes of several shots at 720p, $0.15 a
# second of video (Replicate's bill for the first live one: six takes,
# 53 s, $7.95). A short is ~$8.4 with the plan, references and voices; at
# 150 it is ~EUR 9.5 on the biggest pack's sale price, covering the card
# fee. Medium ~70 s (~$11) at 220, long ~90 s (~$14) at 290. 130 was set
# before the bill and sold a short below cost.
_PLANNED_COST = {
    VisualMode.FAST_HYBRID: {VideoLength.SHORT: 14, VideoLength.MEDIUM: 22, VideoLength.LONG: 28},
    VisualMode.AI_VIDEO: {VideoLength.SHORT: 150, VideoLength.MEDIUM: 220, VideoLength.LONG: 290},
}

_STORY_COST = {
    VisualMode.STOCK_MEDIA: {VideoLength.SHORT: 6, VideoLength.MEDIUM: 12, VideoLength.LONG: 18},
    VisualMode.FAST_HYBRID: {VideoLength.SHORT: 20, VideoLength.MEDIUM: 40, VideoLength.LONG: 60},
    VisualMode.AI_VIDEO: {VideoLength.SHORT: 60, VideoLength.MEDIUM: 120, VideoLength.LONG: 180},
}


# ---------------------------------------------------------------------
# What the signup grant buys
#
# The grant exists so someone can judge the output before paying, which
# stock_media does: its marginal cost to us is a Pexels search and an
# OpenAI call worth a fraction of a cent. fast_hybrid bills Replicate per
# scene — a signup's worth of it is real money leaving the account with
# nothing coming back — and ai_video wants a GPU we don't rent. So both
# sit behind a purchase rather than behind the grant.
#
# A pricing rule, deliberately here and not in visual_engine: that module
# answers what this machine *can* render, this answers what an account has
# *paid* to render. Keeping them apart is what lets an unavailable mode
# still report the operator-facing reason instead of an upsell.
# ---------------------------------------------------------------------
FREE_TIER_MODES: frozenset[VisualMode] = frozenset({VisualMode.STOCK_MEDIA})

# One finished video in a paid mode, on the house.
#
# The grant covering only stock footage was right about cost and wrong
# about first impressions: a side-by-side of the same topic had the stock
# cut matching a caregiving clip to a line about attraction while the
# generated one held its subject across every scene. Someone trying this
# for the first time was being shown the weaker half and judging the
# product by it.
#
# One is enough to see the difference and cheap enough not to think about:
# about a quarter of a dollar of hosted generation (FLUX stills, since
# 2026-11-04; two cents on SDXL before), against an impression that
# decides whether they come back. The signup grant caps the rest by
# itself, and the paid modes stay behind a purchase whatever it holds.
FREE_TRIAL_GENERATED_VIDEOS = 1
# The paid modes the free video may be made in. Not ai_video: animating
# every scene costs about $2 a short, eight times the stills trial, and
# the trial exists to show generated pictures, which stills already do.
TRIAL_MODES: frozenset[VisualMode] = frozenset({VisualMode.FAST_HYBRID})

# Read by a customer in a disabled tile's tooltip, so it says what to do
# rather than what went wrong.
PURCHASE_REQUIRED_REASON = (
    "unlocked by any credit pack — your free AI-stills video has been made, "
    "and the signup credits cover stock-footage renders after that"
)

# The same wall, reached from the other side. Re-rolling is not part of
# the trial: the trial is one video, and needing a credit pack to fix a
# scene arrives exactly when someone has decided they want the scene
# fixed — which is a better moment to ask than any other.
REROLL_PURCHASE_REQUIRED_REASON = (
    "re-drawing a scene needs a credit pack — the free video is one render, "
    "not an editing session"
)


async def generated_videos_delivered(
    conn: asyncpg.Connection | asyncpg.Pool, user_id: str
) -> int:
    """Finished videos this account has in a mode the grant doesn't cover.

    Counts what was *delivered*, not what was attempted. A render that
    failed cost the user nothing — it was refunded — so consuming their
    one free trial on it would charge them for our outage in the only
    currency they had. Retrying until it works is the correct behaviour,
    and each attempt still spends grant credits, which is what bounds it.

    Reaches inside `config`, which migration 0001 introduced on the
    understanding that nothing would. Nothing indexes it either — the
    filter that matters is user_id, which projects_user_created_idx
    covers, and the JSON test only runs over one account's own rows.
    """
    return await conn.fetchval(
        """
        select count(*) from projects
        where user_id = $1 and status = 'complete'
          and coalesce(config->>'visual_mode', '') <> all($2::text[])
        """,
        user_id,
        [str(m) for m in FREE_TIER_MODES],
    )


async def may_render_paid_mode(
    conn: asyncpg.Connection | asyncpg.Pool, user_id: str, mode: VisualMode | None = None
) -> bool:
    """Whether this account can start a render in a paid visual mode.

    Two ways through: having bought credits, or not having spent the free
    trial yet. Kept in one function so the availability endpoint, the
    render gate and anything added later cannot disagree about who is
    allowed what — the same reason visual_engine.unavailable_reason is one
    function.
    """
    if await has_purchased(conn, user_id):
        return True
    if mode is not None and mode not in TRIAL_MODES:
        return False
    return await generated_videos_delivered(conn, user_id) < FREE_TRIAL_GENERATED_VIDEOS


async def has_purchased(conn: asyncpg.Connection | asyncpg.Pool, user_id: str) -> bool:
    """Whether this account has ever bought credits.

    Ever, not currently. Someone who bought a pack and spent all of it
    keeps the modes it unlocked — they paid once and the ledger is
    append-only, so the row proving it cannot be spent away. Anything
    tied to the *balance* instead would re-lock a paying customer the
    moment they ran out, which is the worst possible moment to do it.
    """
    return await conn.fetchval(
        "select exists (select 1 from credit_entries where user_id = $1 and reason = 'purchase')",
        user_id,
    )


@dataclass(frozen=True)
class CreditPack:
    """A one-off purchase of credits.

    Deliberately not a subscription: the pitch against the $20-50/month
    incumbents is that you pay for renders you actually run, so nothing
    here renews and nothing expires. Prices are in minor units (cents) to
    keep them integers all the way to the payment processor.
    """

    id: str
    credits: int
    price_cents: int  # the regular price
    popular: bool = False
    # The price while SALE runs, if this pack is in it.
    sale_price_cents: int | None = None

    @property
    def price_usd(self) -> float:
        return self.price_cents / 100

    def on_sale(self, now: datetime | None = None) -> bool:
        return self.sale_price_cents is not None and SALE.running(now)

    def price_now(self, now: datetime | None = None) -> int:
        """What a checkout started now charges — the only price the
        checkout and the price list may use."""
        if self.on_sale(now) and self.sale_price_cents is not None:
            return self.sale_price_cents
        return self.price_cents


@dataclass(frozen=True)
class Sale:
    starts: datetime
    ends: datetime

    def running(self, now: datetime | None = None) -> bool:
        now = now or datetime.now(UTC)
        return self.starts <= now < self.ends


# A price reduction, under the EU's Omnibus rule (in Poland, art. 4 ust. 2
# of the price-information act): the struck-through price shown beside a
# reduced one must be the lowest price charged in the 30 days before the
# reduction. So the regular prices above went up on 2026-10-07 and the
# sale starts more than 30 days later, from a price that was really
# charged the whole time — and the page states that price as the 30-day
# lowest. Two things would make the sale unlawful to show, and neither
# may happen while this is set:
#   - lowering a regular price in the 30 days before `starts`;
#   - running it open-ended: a reduction that never ends is the new price,
#     and striking out the old one beside it is then misleading.
SALE = Sale(
    starts=datetime(2026, 11, 8, tzinfo=UTC),
    ends=datetime(2026, 12, 7, tzinfo=UTC),
)


# The ledger has no expiry column and none of the code prunes it, so
# "credits never expire" below is a property of the schema, not a promise
# the UI is making on its own.
CREDIT_PACKS: tuple[CreditPack, ...] = (
    # Raised from 900 / 2900 / 7900 on 2026-10-07; see SALE.
    CreditPack(id="starter", credits=100, price_cents=1190, sale_price_cents=949),
    CreditPack(id="creator", credits=400, price_cents=3490, popular=True, sale_price_cents=2790),
    CreditPack(id="studio", credits=1200, price_cents=9490, sale_price_cents=7590),
)


def pack_by_id(pack_id: str) -> CreditPack | None:
    return next((pack for pack in CREDIT_PACKS if pack.id == pack_id), None)


@dataclass(frozen=True)
class LedgerEntry:
    id: int
    delta: int
    reason: str
    project_id: str | None
    note: str | None
    created_at: object


async def balance(conn: asyncpg.Connection | asyncpg.Pool, user_id: str) -> int:
    return await conn.fetchval("select credit_balance($1)", user_id)


async def grant(
    conn: asyncpg.Connection | asyncpg.Pool,
    user_id: str,
    amount: int,
    *,
    reason: str = "grant",
    idempotency_key: str | None = None,
    note: str | None = None,
) -> int:
    """Add credits (signup bonus, purchase, manual adjustment).

    Returns the balance afterwards. With an idempotency key, replaying the
    same grant is a no-op — which is what makes a Stripe webhook safe to
    deliver more than once.
    """
    if amount <= 0:
        raise ValueError(f"grant amount must be positive, got {amount}")

    await conn.execute(
        """
        insert into credit_entries (user_id, delta, reason, idempotency_key, note)
        values ($1, $2, $3, $4, $5)
        on conflict (user_id, idempotency_key) where idempotency_key is not null
        do nothing
        """,
        user_id,
        amount,
        reason,
        idempotency_key,
        note,
    )
    return await balance(conn, user_id)


async def spend(
    conn: asyncpg.Connection | asyncpg.Pool,
    user_id: str,
    amount: int,
    *,
    project_id: str | None = None,
    idempotency_key: str | None = None,
    note: str | None = None,
    reason: str = "render",
) -> int:
    """Debit credits atomically. Returns the balance afterwards.

    Raises InsufficientCredits rather than letting the balance go negative.
    Concurrent debits for the same user serialize inside the SQL function;
    different users are unaffected.

    `reason` decides what a later refund gives back, not just how the row
    reads: refund_project pays back every `render` row for a project, so a
    charge filed under that name is part of the render's price. Anything
    bought separately after the render — a scene re-roll — must say so or
    a refund hands it back too. See migrations/0005.
    """
    try:
        return await conn.fetchval(
            "select spend_credits($1, $2, $3, $4, $5, $6)",
            user_id,
            amount,
            project_id,
            idempotency_key,
            note,
            reason,
        )
    except asyncpg.PostgresError as exc:
        if getattr(exc, "sqlstate", None) == _INSUFFICIENT:
            raise InsufficientCredits(await balance(conn, user_id), amount) from exc
        raise


async def refund_project(
    conn: asyncpg.Connection | asyncpg.Pool,
    project_id: str,
    *,
    note: str | None = None,
) -> int:
    """Return whatever a project was charged, at most once.

    Idempotent by design so the render-failure path and any reconciler can
    both call it without coordinating. Returns credits actually refunded
    (0 if the project was never charged, or was already refunded).
    """
    refunded = await conn.fetchval("select refund_project($1, $2)", project_id, note)
    if refunded:
        logger.info("Refunded %d credits for project %s", refunded, project_id)
    return refunded or 0


async def correct_charge(
    conn: asyncpg.Connection | asyncpg.Pool,
    project_id: str,
    amount: int,
    *,
    note: str | None = None,
) -> int:
    """Lower what a render is charged, after the fact.

    For a render that quietly delivered less than was bought — the paid-for
    visual mode failed and the pipeline fell back to stock footage. The
    video is real, so this is a price correction, not a refund.

    Written as a positive entry under reason 'render' rather than a
    'refund', and that distinction is load-bearing twice over:

      * `refund_project` sums the *render* entries to decide what a failed
        render owes back. A correction under this reason nets against the
        original charge, so a later failure returns what is actually still
        held rather than the full original price.
      * At most one 'refund' row per project exists by unique index. Taking
        that slot here would make a genuine failure refund silently return
        nothing.

    Idempotent per project, so a retried pipeline cannot pay it twice.
    """
    if amount <= 0:
        raise ValueError(f"correction must be positive, got {amount}")

    user_id = await conn.fetchval("select user_id from projects where id = $1", project_id)
    if user_id is None:
        return 0

    await conn.execute(
        """
        insert into credit_entries
            (user_id, delta, reason, project_id, idempotency_key, note)
        values ($1, $2, 'render', $3, $4, $5)
        on conflict (user_id, idempotency_key) where idempotency_key is not null
        do nothing
        """,
        user_id,
        amount,
        project_id,
        f"correction:{project_id}",
        note,
    )
    logger.info("Corrected the charge for project %s by +%d credits", project_id, amount)
    return amount


async def history(
    conn: asyncpg.Connection | asyncpg.Pool, user_id: str, limit: int = 50
) -> list[LedgerEntry]:
    rows = await conn.fetch(
        """
        select id, delta, reason, project_id, note, created_at
        from credit_entries
        where user_id = $1
        order by created_at desc, id desc
        limit $2
        """,
        user_id,
        limit,
    )
    return [
        LedgerEntry(
            id=r["id"],
            delta=r["delta"],
            reason=r["reason"],
            project_id=str(r["project_id"]) if r["project_id"] else None,
            note=r["note"],
            created_at=r["created_at"],
        )
        for r in rows
    ]


# ---------------------------------------------------------------------
# The free animated preview
#
# An animated story costs 150 credits, more than a new account is given,
# so nobody could see one before paying. Each account may have one
# preview free: the first take of its approved plan (PREVIEW_BEATS beats,
# ~10 s) at 480p on Seedance 2.0 Fast, ~$0.07 a second, ~$0.75 with its
# voices. PREVIEW_DAILY_CAP across every account bounds a bad day at about
# $15, whatever signs up.

PREVIEW_BEATS = 3
PREVIEW_DAILY_CAP = 20
PREVIEW_RESOLUTION = "480p"


async def preview_available(conn: asyncpg.Connection | asyncpg.Pool, user_id: str) -> bool:
    """Whether this account has its free preview left, today."""
    used = await conn.fetchval("select exists (select 1 from free_previews where user_id = $1)", user_id)
    if used:
        return False
    today = await conn.fetchval(
        "select count(*) from free_previews where created_at > now() - interval '1 day'"
    )
    return today < PREVIEW_DAILY_CAP


async def take_preview(conn: asyncpg.Connection | asyncpg.Pool, user_id: str, project_id: str) -> bool:
    """Claim the account's free preview for this project. False when it is
    already spent or the day's are gone; atomic on the primary key, so two
    requests at once get one preview between them."""
    today = await conn.fetchval(
        "select count(*) from free_previews where created_at > now() - interval '1 day'"
    )
    if today >= PREVIEW_DAILY_CAP:
        return False
    row = await conn.fetchval(
        """
        insert into free_previews (user_id, project_id) values ($1, $2)
        on conflict (user_id) do nothing
        returning user_id
        """,
        user_id,
        project_id,
    )
    return row is not None


async def release_preview(conn: asyncpg.Connection | asyncpg.Pool, project_id: str) -> bool:
    """Give an account its free preview back when the preview's render
    failed: a preview that never played must not spend the only one."""
    gone = await conn.fetchval(
        "delete from free_previews where project_id = $1 returning user_id", project_id
    )
    return gone is not None
