-- Ders Paketi: 2. aşama, haftalık sunum ve anlatım notu üretimi.
-- Her üretim bir taslak sürümüdür: kaynak metin (TR/EN), kullanılan ayarlar, denetim bulguları.
-- Taslaktan çıkan dosyalar (pptx, docx, pdf) outputs tablosundadır.

create table if not exists public.week_drafts (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    week integer not null check (week between 1 and 16),
    version integer not null,
    language_layout text not null check (language_layout in ('TR', 'EN', 'TR-EN')),
    settings jsonb not null default '{}'::jsonb,       -- çözülmüş üretim ayarları
    instruction text not null default '',               -- hocanın bu üretime eklediği not
    md_tr text,
    md_en text,
    findings jsonb not null default '[]'::jsonb,        -- son denetimde kalan bulgular
    to_verify jsonb not null default '[]'::jsonb,       -- doğrulanması gereken olgular
    usage jsonb not null default '{}'::jsonb,           -- model, token sayıları
    job_id uuid references public.jobs(id) on delete set null,
    created_at timestamptz not null default now(),
    unique (course_id, week, version)
);
create index if not exists week_drafts_course_idx on public.week_drafts(course_id, week, version desc);

create table if not exists public.outputs (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    draft_id uuid references public.week_drafts(id) on delete cascade,
    week integer,
    doc text not null check (doc in ('sunum', 'anlatim_notu', 'sinav', 'cevap_anahtari', 'syllabus', 'ozet')),
    fmt text not null check (fmt in ('pptx', 'docx', 'pdf')),
    filename text not null,
    storage_path text not null,
    size_bytes bigint not null default 0,
    created_at timestamptz not null default now()
);
create index if not exists outputs_course_idx on public.outputs(course_id, week, created_at desc);

-- Aynı hafta için aynı anda iki üretim başlamasın diye işin haftası ayrı sütunda.
alter table public.jobs add column if not exists week integer;
create index if not exists jobs_course_week_idx on public.jobs(course_id, week, created_at desc);

alter table public.week_drafts enable row level security;
alter table public.outputs enable row level security;
