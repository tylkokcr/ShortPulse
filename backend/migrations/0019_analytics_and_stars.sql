-- Visits counted by the site itself (services/analytics.py): no cookies,
-- no third party, no IP kept. A visitor is a hash of the day, the address
-- and the browser, salted with a server secret, so the same person is one
-- visitor within a day and cannot be followed from one day to the next.

create table if not exists page_views (
    id          bigserial primary key,
    created_at  timestamptz not null default now(),
    path        text not null,
    referrer    text,
    source      text,
    visitor     text not null,
    device      text,
    locale      text
);

create index if not exists page_views_created_idx on page_views (created_at desc);

-- Steps worth counting between a visit and a purchase (analytics.EVENTS).
create table if not exists site_events (
    id          bigserial primary key,
    created_at  timestamptz not null default now(),
    name        text not null,
    path        text,
    visitor     text not null
);

create index if not exists site_events_created_idx on site_events (created_at desc);

alter table page_views enable row level security;
alter table site_events enable row level security;

-- A finished video's rating, 1-5, with the comment in `note`. `rating`
-- stays up/down (4-5 up) so the old queries keep counting.
alter table feedback add column if not exists stars smallint check (stars between 1 and 5);
