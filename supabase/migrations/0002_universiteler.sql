-- Ders Paketi bütün üniversitelere açık.
-- Kurum listesi ve fakülte/bölüm ağacı YÖK Atlas'tan, format profilleri kurum format araştırmasından gelir
-- (server/app/data/*.json; sunucu açılışta seed.py ile yükler).
-- Format profili katmanları: varsayılan (YÖK/AKTS) -> üniversite -> fakülte -> bölüm.

create table if not exists public.institutions (
    id uuid primary key default gen_random_uuid(),
    yok_id integer unique,                  -- YÖK Atlas üniversite numarası; elle eklenen kurumda boş
    name text not null,                     -- "Örnek Üniversitesi"
    name_en text not null default '',
    short_name text not null default '',
    city text not null default '',
    kind text check (kind in ('devlet', 'vakif')),
    urap_rank integer,
    email_domains text[] not null default '{}',   -- ör. {ku.edu.tr}; hocanın kurumu buradan tanınır
    info_package_url text,
    software_family text,                   -- UBYS, OİBS, kuruma özel EBS, syllabus sistemi
    created_by uuid references public.app_users(id) on delete set null,   -- listede olmayan kurumu ekleyen hoca
    created_at timestamptz not null default now()
);
create index if not exists institutions_domains_idx on public.institutions using gin (email_domains);
alter table public.institutions enable row level security;

create table if not exists public.units (
    id uuid primary key default gen_random_uuid(),
    institution_id uuid not null references public.institutions(id) on delete cascade,
    parent_id uuid references public.units(id) on delete cascade,
    kind text not null check (kind in ('fakulte', 'bolum')),   -- fakülte, yüksekokul, enstitü 'fakulte' düzeyindedir
    name text not null,
    source text not null default 'yokatlas',                    -- yokatlas | hoca
    unique (institution_id, parent_id, name)
);
create unique index if not exists units_top_name_idx on public.units(institution_id, name) where parent_id is null;
create index if not exists units_parent_idx on public.units(parent_id);
alter table public.units enable row level security;

-- Bir katmanın bir belge türü için farkı. institution_id ve unit_id boşsa varsayılan katmandır.
create table if not exists public.format_profiles (
    id uuid primary key default gen_random_uuid(),
    institution_id uuid references public.institutions(id) on delete cascade,
    unit_id uuid references public.units(id) on delete cascade,
    doc_type text not null check (doc_type in ('bilgi_paketi', 'syllabus', 'sinav', 'sunum', 'anlatim_notu')),
    settings jsonb not null default '{}'::jsonb,
    status text not null default 'bulundu' check (status in ('bulundu', 'dogrulandi', 'bulunamadi', 'kurum_onayladi')),
    updated_at timestamptz not null default now()
);
create unique index if not exists format_profiles_layer_idx
    on public.format_profiles (coalesce(institution_id, '00000000-0000-0000-0000-000000000000'::uuid),
                               coalesce(unit_id, '00000000-0000-0000-0000-000000000000'::uuid), doc_type);
alter table public.format_profiles enable row level security;

-- Her ayarın hangi belgeden geldiği.
create table if not exists public.format_sources (
    id uuid primary key default gen_random_uuid(),
    institution_id uuid not null references public.institutions(id) on delete cascade,
    unit_id uuid references public.units(id) on delete cascade,
    doc_type text not null check (doc_type in ('bilgi_paketi', 'syllabus', 'sinav', 'sunum', 'anlatim_notu', 'kimlik')),
    title text not null default '',
    url text,
    file_type text,
    checked_at date,
    status text not null check (status in ('bulundu', 'dogrulandi', 'bulunamadi', 'kurum_onayladi'))
);
create index if not exists format_sources_inst_idx on public.format_sources(institution_id);
alter table public.format_sources enable row level security;

-- Hocanın kendi yüklediği logo ve şablonlar. Yalnız sahibi kullanır.
create table if not exists public.user_assets (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null references public.app_users(id) on delete cascade,
    kind text not null check (kind in ('logo', 'sunum', 'syllabus', 'bilgi_paketi', 'sinav', 'anlatim_notu')),
    filename text not null,
    mime text not null,
    size_bytes integer not null,
    storage_path text not null,
    created_at timestamptz not null default now()
);
create index if not exists user_assets_owner_idx on public.user_assets(owner_id);
alter table public.user_assets enable row level security;

create table if not exists public.seed_state (
    name text primary key,
    digest text not null,
    applied_at timestamptz not null default now()
);
alter table public.seed_state enable row level security;

alter table public.app_users add column if not exists institution_id uuid references public.institutions(id);
alter table public.app_users add column if not exists faculty_id uuid references public.units(id) on delete set null;
alter table public.app_users add column if not exists department_id uuid references public.units(id) on delete set null;
alter table public.app_users add column if not exists faculty text not null default '';
alter table public.app_users add column if not exists department text not null default '';
create index if not exists app_users_institution_idx on public.app_users(institution_id);
