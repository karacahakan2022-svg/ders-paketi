-- Kaynak indeksi (RAG, 1. adım): yüklenen her kaynak parçalara bölünür ve
-- Türkçe + İngilizce tam metin indeksine girer. İndeksleme yüklemede değil,
-- işçide arka planda ve kaynak başına bir kez yapılır (artımlı).
-- Anlamsal arama (pgvector + gömme) sonraki adımda bu tabloya sütun olarak eklenir.

alter table public.sources
    add column if not exists index_status text not null default 'bekliyor',  -- bekliyor, isleniyor, hazir, hata
    add column if not exists chunk_count integer not null default 0,
    add column if not exists indexed_at timestamptz;

create index if not exists sources_index_queue_idx on public.sources(index_status, created_at);

create table if not exists public.source_chunks (
    id bigserial primary key,
    source_id uuid not null references public.sources(id) on delete cascade,
    course_id uuid not null references public.courses(id) on delete cascade,
    owner_id uuid not null references public.app_users(id) on delete cascade,
    ord integer not null,
    page_from integer,
    page_to integer,
    body text not null,
    tsv tsvector generated always as (
        to_tsvector('turkish', body) || to_tsvector('english', body)
    ) stored,
    unique (source_id, ord)
);
create index if not exists source_chunks_course_idx on public.source_chunks(course_id);
create index if not exists source_chunks_tsv_idx on public.source_chunks using gin(tsv);

alter table public.source_chunks enable row level security;
-- Ön yüz bu tabloyu doğrudan okumaz; erişim yalnız API (service rolü) üzerinden.

-- İşçinin yaşam belirtisi: /api/health kurulumun eksiklerini bununla söyler.
create table if not exists public.worker_heartbeat (
    id integer primary key default 1 check (id = 1),
    seen_at timestamptz not null default now(),
    info jsonb not null default '{}'::jsonb
);
alter table public.worker_heartbeat enable row level security;
