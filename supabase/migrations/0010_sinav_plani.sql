-- Sınav planı (kapsam tablosu) ve LMS soru aktarımı çıktıları.
alter table public.outputs drop constraint if exists outputs_doc_check;
alter table public.outputs add constraint outputs_doc_check
    check (doc in ('sunum', 'anlatim_notu', 'sinav', 'cevap_anahtari', 'syllabus', 'ozet', 'kapsam_tablosu', 'soru_aktarimi'));
