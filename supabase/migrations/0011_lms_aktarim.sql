-- LMS soru aktarımı: Moodle XML (.xml) ve IMS QTI 2.1 paketi (.zip).
alter table public.outputs drop constraint if exists outputs_fmt_check;
alter table public.outputs add constraint outputs_fmt_check
    check (fmt in ('pptx', 'docx', 'pdf', 'xml', 'zip'));
