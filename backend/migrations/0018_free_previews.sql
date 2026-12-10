-- One free animated preview per account (routes/projects, config.preview):
-- the first take of a planned story, ~10 s at 480p, about $0.75 to make.
-- A row per account that has had one, kept when the project is deleted so
-- deleting it does not buy another; created_at also caps how many are made
-- across all accounts in a day.

create table if not exists free_previews (
    user_id     uuid primary key references app_users(id) on delete cascade,
    project_id  uuid references projects(id) on delete set null,
    created_at  timestamptz not null default now()
);

create index if not exists free_previews_created_idx on free_previews (created_at desc);

alter table free_previews enable row level security;
