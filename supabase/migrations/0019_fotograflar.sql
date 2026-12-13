-- Haftanın fotoğraf sayfaları ve fotoğraf/tasarım ortaklık bağlantılarının tıklanma kaydı.
-- Fotoğrafın kaynağı ve lisansı yalnız burada tutulur; sunum sayfasına yazılmaz.
create table if not exists public.week_photos (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    week integer not null check (week between 1 and 16),
    storage_path text not null,
    filename text not null,
    width integer not null,
    height integer not null,
    caption_tr text not null default '',
    caption_en text not null default '',
    source_note text not null default '',      -- site, fotoğrafçı, lisans; sayfada görünmez
    after_title text not null default '',      -- hangi içerik sayfasından sonra (sayfa başlığı)
    rights_confirmed boolean not null default false,
    created_at timestamptz not null default now()
);
create index if not exists week_photos_idx on public.week_photos(course_id, week, created_at);
alter table public.week_photos enable row level security;

create table if not exists public.partner_clicks (
    id bigint generated always as identity primary key,
    owner_id uuid references public.app_users(id) on delete set null,
    course_id uuid references public.courses(id) on delete set null,
    week integer,
    partner text not null,
    created_at timestamptz not null default now()
);
create index if not exists partner_clicks_idx on public.partner_clicks(partner, created_at);
alter table public.partner_clicks enable row level security;
