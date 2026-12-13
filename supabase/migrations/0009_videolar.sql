-- Sunumlara video: hoca kendi bağlantısını ekler ya da haftanın konusuna göre önerilen
-- hazır videolardan seçer. Video dosyası saklanmaz; slayta küçük resim + bağlantı girer.

create table if not exists public.week_videos (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    week integer not null check (week between 1 and 16),
    provider text not null,                 -- youtube, vimeo, baglanti
    video_id text not null default '',
    url text not null,
    title text not null default '',
    channel text not null default '',
    duration text not null default '',      -- "12:34"
    thumbnail_url text not null default '',
    license text not null default '',       -- youtube, creativeCommon, ''
    origin text not null default 'hoca',    -- hoca (kendi bağlantısı), oneri (önerilerden seçildi)
    ord integer not null default 0,
    created_at timestamptz not null default now()
);
create index if not exists week_videos_course_week_idx on public.week_videos(course_id, week, ord);
alter table public.week_videos enable row level security;

-- Öneri önbelleği: YouTube Data API günlük kotası sınırlı (arama başına 100 birim),
-- aynı hafta için aynı sorgu 7 gün yeniden sorulmaz.
create table if not exists public.video_suggestions (
    course_id uuid not null references public.courses(id) on delete cascade,
    week integer not null,
    query text not null,
    items jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now(),
    primary key (course_id, week, query)
);
alter table public.video_suggestions enable row level security;

-- Hoca sistemin eklediği videoyu kaldırdıysa o hafta yeniden otomatik video eklenmez.
create table if not exists public.video_optout (
    course_id uuid not null references public.courses(id) on delete cascade,
    week integer not null,
    created_at timestamptz not null default now(),
    primary key (course_id, week)
);
alter table public.video_optout enable row level security;
