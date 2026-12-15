-- Ortak kural havuzu: hocaların açık rızasıyla, adsız ve kategorilere ayrılmış kurallar.
-- Rıza hesap düzeyindedir; geri alınınca hocanın katkıları silinir (KVKK 6698, m. 5/1 ve m. 7).

alter table public.app_users add column if not exists rule_share_consent_at timestamptz;   -- null: rıza yok
alter table public.app_users add column if not exists rule_share_consent_version text;

create table if not exists public.rule_pool (
    id uuid primary key default gen_random_uuid(),
    text text not null,                         -- havuzda gösterilen metin (kişisel ve kurumsal bilgi taşımaz)
    norm text not null unique,                  -- eşleme için sadeleştirilmiş biçim
    area text not null default 'genel'
        check (area in ('genel', 'sunum', 'anlatim', 'sinav', 'quiz', 'odev')),
    theme text not null default 'diger',
    status text not null default 'inceleniyor'
        check (status in ('inceleniyor', 'onayli', 'ayiklandi', 'gizli')),
    reasons text[] not null default '{}',      -- ayıklanma gerekçeleri: kisisel, kurum, k001, bicim, model
    source text not null default 'hoca' check (source in ('hoca', 'derleme')),
    adopted integer not null default 0,         -- havuzdan "Ekle" ile alınma sayısı (kimlik tutulmaz)
    created_at timestamptz not null default now(),
    reviewed_at timestamptz
);
create index if not exists rule_pool_status_idx on public.rule_pool(status, theme);
alter table public.rule_pool enable row level security;

-- Katkı: hangi kuralı kaç ayrı hocanın yazdığını saymak ve rıza geri alınınca silmek için.
-- Başka hocalara hiçbir zaman gösterilmez; yalnız sayısı kullanılır.
create table if not exists public.rule_pool_contrib (
    rule_id uuid not null references public.rule_pool(id) on delete cascade,
    user_id uuid not null references public.app_users(id) on delete cascade,
    field text not null default 'diger',        -- dersin geniş alanı (muhendislik, saglik ...), kurum değil
    created_at timestamptz not null default now(),
    primary key (rule_id, user_id)
);
create index if not exists rule_pool_contrib_user_idx on public.rule_pool_contrib(user_id);
alter table public.rule_pool_contrib enable row level security;
