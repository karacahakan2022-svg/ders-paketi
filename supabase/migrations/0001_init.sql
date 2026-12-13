-- Ders Paketi: ilk şema.
-- Veriye yalnız arka uç (API ve işçi) doğrudan veritabanı bağlantısıyla erişir.
-- Tarayıcı veritabanına hiç bağlanmaz; RLS açık ve politika yok, yani anon/authenticated rolleri hiçbir satırı göremez.

create extension if not exists pgcrypto;

create table if not exists public.app_users (
    id uuid primary key,                 -- auth.users.id
    email text not null,
    full_name text,                      -- dosya özelliklerine yazılacak öğretim elemanı adı
    title text,                          -- ör. "Dr. Öğr. Üyesi"
    is_admin boolean not null default false,
    created_at timestamptz not null default now()
);

create table if not exists public.courses (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null references public.app_users(id) on delete cascade,
    code text not null,
    name_tr text not null default '',
    name_en text not null default '',
    term text not null default '',       -- ör. "2027 Bahar"
    profile jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index if not exists courses_owner_idx on public.courses(owner_id);

create table if not exists public.sources (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    filename text not null,
    mime text not null,
    size_bytes bigint not null,
    storage_path text not null,
    text_path text,                      -- işçinin çıkardığı düz metin
    page_count integer,
    weeks integer[] not null default '{}',
    kind text not null default 'diger',  -- kitap, mevzuat, rapor, makale, eski_sunum, eski_syllabus, diger
    note text not null default '',
    status text not null default 'yuklendi',  -- yuklendi, isleniyor, hazir, hata
    error text,
    created_at timestamptz not null default now()
);
create index if not exists sources_course_idx on public.sources(course_id);

create table if not exists public.jobs (
    id uuid primary key default gen_random_uuid(),
    course_id uuid references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    kind text not null,
    status text not null default 'kuyrukta',  -- kuyrukta, calisiyor, bitti, hata
    step text not null default '',
    payload jsonb not null default '{}'::jsonb,
    result jsonb not null default '{}'::jsonb,
    error text,
    attempts integer not null default 0,
    created_at timestamptz not null default now(),
    started_at timestamptz,
    finished_at timestamptz
);
create index if not exists jobs_queue_idx on public.jobs(status, created_at);
create index if not exists jobs_course_idx on public.jobs(course_id);

-- Karar günlüğü: her üretim ve komut bir satır.
create table if not exists public.decisions (
    id bigserial primary key,
    course_id uuid not null references public.courses(id) on delete cascade,
    actor_id uuid references public.app_users(id) on delete set null,
    at timestamptz not null default now(),
    instruction text not null,           -- hocanın talimatı, kendi sözleriyle
    summary text not null default '',    -- ne değişti
    files jsonb not null default '[]'::jsonb,
    job_id uuid references public.jobs(id) on delete set null
);
create index if not exists decisions_course_idx on public.decisions(course_id, at desc);

alter table public.app_users enable row level security;
alter table public.courses enable row level security;
alter table public.sources enable row level security;
alter table public.jobs enable row level security;
alter table public.decisions enable row level security;
