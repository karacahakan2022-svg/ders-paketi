-- 2026-12-13: plan kotası (aktif ders), kredi defteri, ders kodu doğrulama, bölüm dışı ders onayı.
-- Ödeme altyapısı yok: plan ve kredi şimdilik yönetici tarafından verilir.

alter table public.app_users add column if not exists plan text;                 -- tek | uc | kurum; boşsa varsayılan (DEFAULT_PLAN)
alter table public.app_users add column if not exists plan_until date;                     -- boşsa süresiz (pilot)

alter table public.courses add column if not exists archived_at timestamptz;              -- arşivlenen ders kotadan düşer
alter table public.courses add column if not exists code_status text not null default 'bekliyor';  -- bekliyor | dogrulandi
alter table public.courses add column if not exists code_verified_by text;                -- bilgi_paketi | kurum_listesi | yonetici
alter table public.courses add column if not exists outside_dept_confirmed boolean not null default false;

-- Kurumun ders listesi (ders kodu doğrulaması için); kurum lisansında yönetici yükler
create table if not exists public.course_catalog (
    institution_id uuid not null references public.institutions(id) on delete cascade,
    code text not null,                  -- boşluksuz, büyük harf: "LOJ400"
    name_tr text not null default '',
    department_id uuid references public.units(id) on delete set null,
    primary key (institution_id, code)
);

-- Kredi defteri: bakiye = delta toplamı. Artı: yönetici yüklemesi ya da paket; eksi: kota aşımı.
create table if not exists public.credit_ledger (
    id bigserial primary key,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    course_id uuid references public.courses(id) on delete set null,
    delta integer not null,
    reason text not null,                -- yukleme | hafta_ek_surum | sinav_ek_surum | buyuk_yukleme
    ref text not null default '',
    created_at timestamptz not null default now()
);
create index if not exists credit_ledger_owner_idx on public.credit_ledger(owner_id, created_at);

alter table public.course_catalog enable row level security;
alter table public.credit_ledger enable row level security;
