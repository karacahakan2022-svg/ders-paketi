-- Haftanın kaynak planı: haftaya uyan kaynaklar varsayılan olarak seçili ve yüzdesi otomatik gelir;
-- hoca kaynak kaldırır ya da yüzdeyi değiştirir. Kayıt yoksa plan otomatiktir.
create table if not exists public.week_source_plan (
    course_id uuid not null references public.courses(id) on delete cascade,
    week integer not null check (week between 1 and 16),
    source_id uuid not null references public.sources(id) on delete cascade,
    included boolean not null default true,
    share integer not null default 0 check (share between 0 and 100),
    locked boolean not null default false,          -- hocanın elle verdiği oran; kalan pay kilitsizlere dağılır
    updated_at timestamptz not null default now(),
    primary key (course_id, week, source_id)
);
alter table public.week_source_plan enable row level security;

-- Üretimde kaynakların gerçek kullanım payı: [{source_id, filename, kind, planned, used}]
alter table public.week_drafts add column if not exists source_mix jsonb not null default '[]'::jsonb;
