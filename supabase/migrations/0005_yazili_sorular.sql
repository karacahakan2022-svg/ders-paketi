-- 2026-12-13: sınavda yazılı (açık uçlu) sorular: kök, örnek cevap, rubrik, puan
alter table public.exam_drafts add column if not exists open_items jsonb not null default '[]'::jsonb;
