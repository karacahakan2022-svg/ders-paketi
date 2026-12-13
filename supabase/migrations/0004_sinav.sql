-- Ders Paketi: 3. aşama, A/B sınav kitapçıkları ve cevap anahtarı.
-- Her üretim bir sınav sürümüdür: öğeler (sorular), kör çözüm sonucu, ayarlar.

create table if not exists public.exam_drafts (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    exam text not null check (exam in ('V', 'F')),        -- vize, final
    version integer not null,
    settings jsonb not null default '{}'::jsonb,           -- haftalar, soru sayısı, tarih, süre, diller
    instruction text not null default '',
    items jsonb not null default '[]'::jsonb,              -- doğru seçenek ilk sırada
    blind jsonb not null default '{}'::jsonb,              -- kör çözüm: doğru sayısı, işaretlenen sorular
    findings jsonb not null default '[]'::jsonb,
    usage jsonb not null default '{}'::jsonb,
    job_id uuid references public.jobs(id) on delete set null,
    created_at timestamptz not null default now(),
    unique (course_id, exam, version)
);
create index if not exists exam_drafts_course_idx on public.exam_drafts(course_id, exam, version desc);

alter table public.outputs add column if not exists exam_draft_id uuid references public.exam_drafts(id) on delete cascade;
alter table public.outputs add column if not exists variant text not null default '';   -- ör. A, B, A-cevapli
alter table public.jobs add column if not exists exam text;

alter table public.exam_drafts enable row level security;
