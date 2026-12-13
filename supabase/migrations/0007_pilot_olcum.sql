-- 2026-12-13: pilot ölçümü. Hoca her hafta ve sınav sürümü için "elle ne kadar sürerdi" ve
-- "bu sürümü düzeltmek ne kadar sürdü" bildirir; kazanılan süre = fark.
create table if not exists public.time_feedback (
    id bigserial primary key,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    course_id uuid not null references public.courses(id) on delete cascade,
    kind text not null,                  -- hafta | sinav
    draft_id uuid not null,              -- week_drafts.id ya da exam_drafts.id
    minutes_manual integer not null check (minutes_manual between 0 and 6000),
    minutes_review integer not null check (minutes_review between 0 and 6000),
    quality smallint check (quality between 1 and 5),
    note text not null default '',
    created_at timestamptz not null default now(),
    unique (owner_id, draft_id)
);
alter table public.time_feedback enable row level security;
