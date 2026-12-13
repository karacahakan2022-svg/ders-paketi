-- Ders Paketi bütün üniversitelere açılıyor.
-- Kurum, öğretim elemanının e-posta alan adından bulunur (ör. hoca@iibf.ornek.edu.tr -> ornek.edu.tr).
-- Kurumun adını o alan adından gelen ilk öğretim elemanı yazar; sonra gelenler aynı kaydı görür.

create table if not exists public.institutions (
    id uuid primary key default gen_random_uuid(),
    email_domain text not null unique,    -- ör. "ornek.edu.tr"
    name text not null default '',        -- ör. "Örnek Üniversitesi"
    name_en text not null default '',
    created_by uuid references public.app_users(id) on delete set null,
    created_at timestamptz not null default now()
);
alter table public.institutions enable row level security;

alter table public.app_users add column if not exists institution_id uuid references public.institutions(id);
alter table public.app_users add column if not exists faculty text not null default '';
alter table public.app_users add column if not exists department text not null default '';
create index if not exists app_users_institution_idx on public.app_users(institution_id);
