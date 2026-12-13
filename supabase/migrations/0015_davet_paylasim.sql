-- Davet kredisi: davet edilen hoca ilk haftasını hazırlayınca ikisine de 2 kredi.
alter table public.app_users add column if not exists invite_code text unique;
create table if not exists public.referrals (
    invitee_id uuid primary key references public.app_users(id) on delete cascade,
    inviter_id uuid not null references public.app_users(id) on delete cascade,
    created_at timestamptz not null default now(),
    rewarded_at timestamptz
);
create index if not exists referrals_inviter_idx on public.referrals(inviter_id);
alter table public.referrals enable row level security;

-- Salt okunur örnek hafta paylaşımı: bağlantıyı alan herkes haftanın sayfalarını görür, PDF'i indirir.
create table if not exists public.week_shares (
    token text primary key,
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    week integer not null check (week between 1 and 16),
    draft_id uuid not null references public.week_drafts(id) on delete cascade,
    views integer not null default 0,
    created_at timestamptz not null default now(),
    revoked_at timestamptz
);
create index if not exists week_shares_course_idx on public.week_shares(course_id, week);
alter table public.week_shares enable row level security;
