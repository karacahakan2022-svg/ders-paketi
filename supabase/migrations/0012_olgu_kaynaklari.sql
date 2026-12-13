-- Olgu düzeyinde kaynak gösterme: haftanın sayfalarındaki her rakam, tarih, eşik ve özel ad
-- için kaynak dosya, sayfa aralığı ve kaynaktan kısa alıntı. Hoca tek tıkla onaylar ya da işaretler.
create table if not exists public.week_facts (
    id uuid primary key default gen_random_uuid(),
    draft_id uuid not null references public.week_drafts(id) on delete cascade,
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    week integer not null check (week between 1 and 16),
    ord integer not null default 0,
    slide text not null default '',          -- "1.3" ya da sayfa başlığı
    claim text not null,                     -- sayfadaki cümle
    source_name text not null default '',    -- kaynak dosya adı; boşsa kaynaksız
    pages text not null default '',          -- "s. 12-13"
    quote text not null default '',          -- kaynaktan aynen alıntı (kısa)
    quote_found boolean not null default false,  -- alıntı kaynak metninde bulundu mu
    status text not null default 'bekliyor' check (status in ('bekliyor', 'onaylandi', 'isaretli')),
    decided_at timestamptz,
    created_at timestamptz not null default now()
);
create index if not exists week_facts_draft_idx on public.week_facts(draft_id, ord);
alter table public.week_facts enable row level security;
