-- Haftalık quiz: 5-8 çoktan seçmeli soru; ikisi önceki haftalardan (aralıklı ve karışık tekrar),
-- her sorunun tek cümlelik açıklaması cevap anahtarında.
create table if not exists public.quiz_drafts (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    week integer not null check (week between 1 and 16),
    version integer not null default 1,
    lang text not null default 'tr',
    items jsonb not null default '[]'::jsonb,
    review_weeks integer[] not null default '{}',
    instruction text not null default '',
    usage jsonb not null default '{}'::jsonb,
    job_id uuid references public.jobs(id) on delete set null,
    created_at timestamptz not null default now(),
    unique (course_id, week, version)
);
alter table public.quiz_drafts enable row level security;

alter table public.outputs add column if not exists quiz_draft_id uuid references public.quiz_drafts(id) on delete cascade;
alter table public.outputs drop constraint if exists outputs_doc_check;
alter table public.outputs add constraint outputs_doc_check
    check (doc in ('sunum', 'anlatim_notu', 'sinav', 'cevap_anahtari', 'syllabus', 'ozet', 'kapsam_tablosu', 'soru_aktarimi',
                   'quiz', 'quiz_anahtari'));
