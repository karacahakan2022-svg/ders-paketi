-- Syllabus sürümleri: ders profilinden ve akademik takvimden üretilir (model çağrısı yok, kredi düşmez).
create table if not exists public.syllabus_versions (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    version integer not null,
    lang text not null default 'TR',
    data jsonb not null default '{}'::jsonb,
    warnings jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now(),
    unique (course_id, version)
);
alter table public.syllabus_versions enable row level security;
alter table public.outputs add column if not exists syllabus_id uuid references public.syllabus_versions(id) on delete cascade;
