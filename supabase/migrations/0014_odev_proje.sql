-- Yapay zekâya dayanıklı proje ve ödev: yerel veri, ara teslimler, 5 soruluk sözlü savunma,
-- yapay zekâ kullanım beyanı ve rubrik.
create table if not exists public.assignment_drafts (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    kind text not null check (kind in ('proje', 'odev')),
    version integer not null default 1,
    lang text not null default 'tr',
    settings jsonb not null default '{}'::jsonb,
    content jsonb not null default '{}'::jsonb,
    instruction text not null default '',
    usage jsonb not null default '{}'::jsonb,
    job_id uuid references public.jobs(id) on delete set null,
    created_at timestamptz not null default now(),
    unique (course_id, kind, version)
);
alter table public.assignment_drafts enable row level security;

alter table public.outputs add column if not exists assignment_draft_id uuid references public.assignment_drafts(id) on delete cascade;
alter table public.outputs drop constraint if exists outputs_doc_check;
alter table public.outputs add constraint outputs_doc_check
    check (doc in ('sunum', 'anlatim_notu', 'sinav', 'cevap_anahtari', 'syllabus', 'ozet', 'kapsam_tablosu', 'soru_aktarimi',
                   'quiz', 'quiz_anahtari', 'odev', 'odev_degerlendirme'));
