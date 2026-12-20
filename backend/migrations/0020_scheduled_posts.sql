-- Posts planned for later: the planner (2026-12-20).
--
-- The user asked for what Buffer does, inside ShortPulse: pick the video,
-- the accounts, the words and a time, and have it go out then. The publish
-- pipeline already existed; what it lacked was a post that waits.
--
-- 'scheduled' is a status of its own rather than 'queued' with a time on
-- it, because the two are released by different things. A queued post is
-- in a worker's in-memory queue and reloaded at startup; a scheduled one
-- must not be. The scheduler moves a post from 'scheduled' to 'queued'
-- when its time comes, and the existing worker path does the rest.

alter table social_posts add column if not exists scheduled_at timestamptz;

-- Widened rather than dropped and re-added on every boot. Migrations run
-- at each start, and re-adding a check revalidates the whole table.
do $$
begin
    if not exists (
        select 1 from pg_constraint
         where conname = 'social_posts_status_check'
           and pg_get_constraintdef(oid) like '%scheduled%'
    ) then
        alter table social_posts drop constraint if exists social_posts_status_check;
        alter table social_posts add constraint social_posts_status_check
            check (status in ('scheduled', 'awaiting_review', 'queued', 'uploading',
                              'published', 'failed'));
    end if;
end $$;

-- What the scheduler asks every half minute: what is due.
create index if not exists social_posts_due_idx
    on social_posts (scheduled_at) where status = 'scheduled';
