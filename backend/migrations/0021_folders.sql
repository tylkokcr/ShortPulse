-- Folders for the library and the series (2026-12-28).
--
-- The user asked for a way to file videos: make a folder, name it, give it
-- a colour, put videos in it. One video sits in at most one folder, so a
-- column on projects rather than a join table. Deleting a folder sets its
-- videos' folder back to none; it never deletes a video.

create table if not exists folders (
    id          uuid primary key default gen_random_uuid(),
    user_id     uuid not null references app_users(id) on delete cascade,
    name        text not null check (char_length(name) between 1 and 40),
    color       text not null default 'slate',
    created_at  timestamptz not null default now()
);

create index if not exists folders_user_idx on folders (user_id, created_at);

alter table projects
    add column if not exists folder_id uuid references folders(id) on delete set null;

create index if not exists projects_folder_idx on projects (folder_id) where folder_id is not null;
