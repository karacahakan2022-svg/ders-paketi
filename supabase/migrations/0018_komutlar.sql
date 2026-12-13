-- Hazır komutlar: önizleme (eski ve yeni metin yan yana), hocanın onayı ya da reddi.
create table if not exists public.command_runs (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    command text not null,
    week integer check (week between 1 and 16),
    exam text check (exam in ('V', 'F')),
    slide integer,                 -- sayfa kapsamlı hafta komutunda seçilen sayfanın sırası (0'dan)
    question integer,              -- soru kapsamlı sınav komutunda sorunun sırası (0'dan)
    status text not null default 'kuyrukta'
        check (status in ('kuyrukta', 'onizleme', 'degisiklik_yok', 'rapor', 'uygulandi', 'reddedildi', 'hata')),
    result jsonb not null default '{}'::jsonb,
    job_id uuid references public.jobs(id) on delete set null,
    applied_job_id uuid references public.jobs(id) on delete set null,
    created_at timestamptz not null default now(),
    finished_at timestamptz,
    decided_at timestamptz
);
create index if not exists command_runs_course_idx on public.command_runs(course_id, created_at desc);
alter table public.command_runs enable row level security;
