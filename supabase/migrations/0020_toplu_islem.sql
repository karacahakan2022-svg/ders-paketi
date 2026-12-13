-- Toplu işlem (Message Batches, yarı fiyat): iş "bekliyor" durumunda run_after zamanına kadar park eder.
-- llm_results: isteğin özeti (model, efor, sistem ve kullanıcı metni) -> toplu işlem kimliği ve sonucu.
-- İş yeniden oynatıldığında biten çağrılar buradan okunur; aynı çağrı iki kez ücretlendirilmez.
alter table public.jobs add column if not exists run_after timestamptz;
create index if not exists jobs_waiting_idx on public.jobs(status, run_after) where status = 'bekliyor';

create table if not exists public.llm_results (
    key text primary key,
    batch_id text,
    model text not null,
    status text not null default 'bekliyor' check (status in ('bekliyor', 'bitti', 'hata')),
    text text,
    usage jsonb not null default '{}'::jsonb,
    error text,
    created_at timestamptz not null default now(),
    finished_at timestamptz
);
alter table public.llm_results enable row level security;
