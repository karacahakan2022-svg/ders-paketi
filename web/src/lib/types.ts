export type InstitutionRef = { id: string; name: string; short_name: string; from_email: boolean }
export type Me = {
  id: string
  email: string
  full_name: string | null
  title: string | null
  is_admin: boolean
  institution: InstitutionRef | null
  faculty_id: string | null
  department_id: string | null
  faculty: string
  department: string
  rule_share?: { consent: boolean; at: string | null }
}
export type RuleSuggestion = { id: string; text: string; area: string; area_label: string; users: number; popular: boolean; same_field: boolean }
export type RuleSuggestions = {
  field: string
  field_label: string
  consent: boolean
  groups: { theme: string; label: string; rules: RuleSuggestion[] }[]
}
export type MeUpdate = {
  full_name: string
  title: string
  institution_id: string | null
  new_institution_name?: string
  faculty_id: string | null
  department_id: string | null
  faculty: string
  department: string
}
export type InstitutionItem = { id: string; name: string; short_name: string; city: string; kind: string | null; urap_rank: number | null; has_format: boolean }
export type Unit = { id: string; name: string; departments: { id: string; name: string }[] }
export type DocType = 'bilgi_paketi' | 'syllabus' | 'sinav' | 'sunum' | 'anlatim_notu'
export type FormatSource = { doc_type: string; title: string; url: string | null; file_type: string | null; checked_at: string | null; status: string }
export type EffectiveFormat = Record<DocType, {
  label: string
  settings: Record<string, unknown>
  status: 'yok' | 'kaynak_var' | 'bulundu' | 'dogrulandi' | 'kurum_onayladi'
  has_institution_format: boolean
  layers: string[]
  sources: FormatSource[]
}>
export type AssetKind = 'logo' | DocType
export type Asset = { id: string; kind: AssetKind; filename: string; mime: string; size_bytes: number; created_at: string }

export type LearningOutcome = { tr: string; en: string }
export type WeekPlan = { week: number; topic_tr: string; topic_en: string; note: string }
export type AssessmentKind = 'vize' | 'final' | 'proje' | 'odev' | 'sunum' | 'quiz' | 'katilim' | 'diger'
export type Assessment = { kind: AssessmentKind; label: string; date: string; weight: number; weeks: number[]; questions: number | null }
export type Term = { tr: string; en: string; note: string }

export type Profile = {
  faculty_tr: string
  faculty_en: string
  dept_tr: string
  dept_en: string
  instructor: string
  credits: number | null
  ects: number | null
  hours_theory: number | null
  hours_practice: number | null
  level: string
  course_type: string
  language_layout: 'oto' | 'TR' | 'EN' | 'TR-EN'
  exam_language: 'tr' | 'en'
  term_start: string
  class_day: string
  catalog_url: string
  description_tr: string
  description_en: string
  objectives_tr: string
  objectives_en: string
  learning_outcomes: LearningOutcome[]
  weeks: WeekPlan[]
  assessments: Assessment[]
  student_profile: string
  glossary: Term[]
  scope_label: string
  textbook: string
  references: string
  style_notes: string
  rules?: string[]
  narration?: 'oto' | 'sade' | 'standart' | 'akademik'
  treatment?: 'oto' | 'ozet' | 'dengeli' | 'derin'
  density?: 'oto' | 'az' | 'orta' | 'cok'
  slides_per_week?: 'oto' | number
  refs_placement?: 'oto' | 'gizli' | 'sayfa_alti' | 'son_sayfa'
  ai_statement?: boolean
  institution_id?: string | null
  faculty_id?: string | null
  department_id?: string | null
  formats?: Partial<Record<DocType, string>>
  logo_asset_id?: string | null
  theme?: string
}

export type Course = {
  id: string
  code: string
  name_tr: string
  name_en: string
  term: string
  profile: Profile
  missing: string[]
  suggested?: string[]
  settings?: { language_layout: 'TR' | 'EN' | 'TR-EN'; narration: string; treatment: string; density: string; slides_per_week: number; refs_placement: string }
  source_count?: number
  archived?: boolean
  code_status?: 'bekliyor' | 'dogrulandi'
  code_verified_by?: string | null
  outside_dept_confirmed?: boolean
  created_at: string
  updated_at: string
}

export type CourseInput = { code: string; name_tr: string; name_en: string; term: string; profile?: Profile; outside_dept_ok?: boolean }

export type Usage = {
  plan: string
  plan_name: string
  plan_until: string | null
  course_limit: number | null
  slots_used: number
  credits: number
  included: { week_versions: number; exam_versions: number; storage_mb: number; unverified_weeks: number }
  prices: { hafta_ek_surum: number; sinav_ek_surum: number; buyuk_yukleme: number }
  month: { weeks: number; exams: number; credits_spent: number }
  ledger: { delta: number; reason: string; reason_tr: string; ref: string; created_at: string; code: string | null }[]
  time: { feedback_count: number; reported_saved_min: number; review_min: number; avg_quality: number | null; drafts: { weeks: number; exams: number }; estimated_manual_min: number }
}

export type Source = {
  id: string
  filename: string
  mime: string
  size_bytes: number
  page_count: number | null
  weeks: number[]
  kind: string
  note: string
  status: string
  error: string | null
  index_status: 'bekliyor' | 'isleniyor' | 'hazir' | 'hata'
  chunk_count: number
  created_at: string
}

export type Decision = { id: number; at: string; instruction: string; summary: string; files: unknown[]; actor: string | null }

export type Job = {
  id: string
  kind: string
  status: 'kuyrukta' | 'calisiyor' | 'bekliyor' | 'bitti' | 'hata'
  step: string
  result: Record<string, unknown>
  error: string | null
  created_at: string
}

export type Settings = { language_layout: 'TR' | 'EN' | 'TR-EN'; narration: string; treatment: string; density: string; slides_per_week: number; refs_placement: string }

export type OutputFile = { id: string; doc: 'sunum' | 'anlatim_notu'; fmt: 'pptx' | 'docx' | 'pdf'; filename: string; size_bytes: number; created_at?: string }

export type WeekDraft = {
  id: string
  week: number
  version: number
  language_layout: 'TR' | 'EN' | 'TR-EN'
  settings: Settings
  instruction?: string
  findings: string[]
  to_verify: string[]
  created_at: string
  outputs: OutputFile[]
  facts?: FactCounts | null
  source_mix?: SourceMix[]
}

export type SourceMix = { source_id: string; filename: string; kind: string; planned: number; used: number }
export type PlanItem = {
  source_id: string; filename: string; kind: string; kind_label: string; note: string; pages: number | null
  tagged: boolean; matches: number; included: boolean; locked: boolean; share: number; auto_share: number
}
export type SourcePlan = { auto: boolean; items: PlanItem[] }
export type PlanChange = { source_id: string; included?: boolean; share?: number; locked?: boolean }

export type FactCounts = { total: number; sourced: number; unverified: number; unsourced: number; approved: number; flagged: number }
export type FactStatus = 'bekliyor' | 'onaylandi' | 'isaretli'
export type WeekFact = { id: string; ord: number; slide: string; claim: string; source_name: string; pages: string; quote: string; quote_found: boolean; status: FactStatus; decided_at: string | null }
export type WeekFacts = { draft_id: string; version: number; facts: WeekFact[]; counts: FactCounts }

export type WeekJob = { id: string; week: number; status: Job['status']; step: string; error: string | null; created_at: string; finished_at: string | null }

export type WeekRow = { week: number; topic_tr: string; topic_en: string; note: string; draft: WeekDraft | null; job: WeekJob | null }

export type ProduceInput = { settings: Partial<Record<keyof Settings, string | number>>; instruction: string; batch?: boolean }

export type ExamCode = 'V' | 'F'

export type ExamOutput = { id: string; doc: 'sinav' | 'cevap_anahtari' | 'kapsam_tablosu' | 'soru_aktarimi'; fmt: 'docx' | 'pdf' | 'xml' | 'zip'; filename: string; size_bytes: number; variant: string }

export type ExamDefaults = { weeks: number[]; questions: number; open_questions: number; date: string; minutes: number; weight: number; difficulty?: string }

export type ExamDraft = {
  id: string
  exam: ExamCode
  version: number
  settings: ExamDefaults & { langs: string[]; student_lang: string }
  blind: { first: Record<string, string>; remaining: Record<string, string>; checked: number }
  findings: string[]
  open_items: { points: number; basis: string }[]
  created_at: string
  outputs: ExamOutput[]
  coverage?: Coverage
}

export type ExamRow = { exam: ExamCode; defaults: ExamDefaults; draft: ExamDraft | null; job: WeekJob | null }

export type ExamsInfo = { drafted_weeks: number[]; langs: string[]; student_lang: string; exams: ExamRow[] }

export type ExamInput = { weeks: number[]; questions: number; open_questions: number; date: string; minutes: number; difficulty?: string; instruction: string }

export type WeekVideo = {
  id: string
  week: number
  video_id: string
  url: string
  title: string
  channel: string
  duration: string
  thumbnail_url: string
  license: string
  origin: 'sistem' | 'oneri' | 'hoca'
}

export type VideoSuggestion = Omit<WeekVideo, 'id' | 'week' | 'origin'> & { description: string }

export type WeekVideos = {
  items: WeekVideo[]
  job: { id: string; status: string; step: string; error: string | null; created_at: string } | null
  suggest_available: boolean
  max: number
}

export type BloomKey = 'hatirlama' | 'anlama' | 'uygulama' | 'analiz' | 'degerlendirme' | 'yaratma'

export type Coverage = {
  rows: { oc: string; text: string; cells: Record<BloomKey, string[]>; total: number }[]
  weeks: Record<string, string[]>
  bloom_totals: Record<BloomKey, number>
  total: number
  warnings: string[]
  questions: { no: string; kind: 'mc' | 'open'; week: string; oc: string; bloom: BloomKey; difficulty: string; cold?: boolean }[]
  difficulty?: { mix: string; totals: Record<DiffKey, number>; target: Record<DiffKey, number>; cold: string[] }
}

export type DiffKey = 'kolay' | 'orta' | 'zor'

export type QuizFile = { id: string; doc: 'quiz' | 'quiz_anahtari' | 'soru_aktarimi'; fmt: 'docx' | 'pdf' | 'xml' | 'zip'; filename: string; size_bytes: number }
export type QuizInfo = {
  draft: { id: string; week: number; version: number; lang: string; review_weeks: number[]; created_at: string;
    items: { week: string; review: boolean; difficulty: string; stem: string }[]; outputs: QuizFile[] } | null
  job: { id: string; status: Job['status']; step: string; error: string | null; created_at: string } | null
}

export type AssignmentKind = 'proje' | 'odev'
export type AssignmentFile = { id: string; doc: 'odev' | 'odev_degerlendirme'; fmt: 'docx' | 'pdf'; filename: string; size_bytes: number }
export type AssignmentContent = {
  title: string; summary: string; outcomes: string[]
  local_data: { what: string; where: string; how: string; minimum: string }
  tasks: string[]
  milestones: { week_offset: number; title: string; deliverable: string; points: number; date?: string }[]
  final: { deliverable: string; format: string; length: string; points: number; date?: string }
  oral_defense: { q: string; looks_for: string }[]
  rubric: { criterion: string; weight: number; levels: Record<string, string> }[]
  ai_policy: string; oral_points: number
}
export type AssignmentSettings = { weeks: number[]; team: number; duration: number; start: string; local: string }
export type AssignmentSlot = {
  draft: { id: string; kind: AssignmentKind; version: number; lang: string; settings: AssignmentSettings; content: AssignmentContent; created_at: string; outputs: AssignmentFile[] } | null
  job: { id: string; status: Job['status']; step: string; error: string | null; created_at: string } | null
}
export type AssignmentsInfo = { proje: AssignmentSlot; odev: AssignmentSlot; drafted_weeks: number[] }
export type AssignmentInput = { weeks: number[]; team: number; duration: number; start: string | null; local: string; instruction: string }

export type InviteStats = { code: string; invited: number; rewarded: number; credits_earned: number; reward: number; max_rewarded: number }
export type WeekShare = { token: string; path: string; views: number; created_at: string; version: number }
export type PublicSlide = { title: string; type: string; num: string; subtitle: string; lead: string[]; blocks: { title: string; items: string[]; figure?: boolean }[] }
export type PublicShare = {
  course: { code: string; name: string; name_en: string }; instructor: string; institution: string; week: number; title: string
  language_layout: string; slides: PublicSlide[]; pdf_url: string | null; invite_code: string
}

export type ProfileSuggestion = Partial<Pick<Profile, 'objectives_tr' | 'objectives_en' | 'description_tr' | 'description_en' | 'learning_outcomes' | 'weeks' | 'assessments' | 'textbook' | 'references' | 'credits' | 'ects' | 'hours_theory' | 'hours_practice' | 'course_type' | 'level'>> & { name_en?: string }
export type SuggestJob = { id: string; status: Job['status']; step: string; error: string | null; created_at: string; result: { suggestion?: ProfileSuggestion; sources?: string[] } } | null

export type SyllabusWeek = { week: number; date_tr: string; date_en: string; topic_tr: string; topic_en: string; note: string; note_en: string }
export type SyllabusAssessment = { kind: string; label_tr: string; label_en: string; date_tr: string; date_en: string; weight: number }
export type SyllabusPlan = { weeks: SyllabusWeek[]; assessments: SyllabusAssessment[]; total: number; warnings: string[] }
export type SyllabusVersion = { id: string; version: number; lang: string; warnings: string[]; created_at: string; outputs: { id: string; fmt: 'docx' | 'pdf'; filename: string; size_bytes: number }[] }
export type SyllabusInfo = { preview: SyllabusPlan; latest: SyllabusVersion | null }

export type CommandInfo = { key: string; label: string; target: 'hafta' | 'sinav'; scope: 'sayfa' | 'hafta' | 'soru' | 'sinav'; syncs: string; text_label?: string }
export type SlideRef = { index: number; title: string; type: string }
export type SlideChange = { index: number | null; title: string; old: string; new: string }
export type ItemChange = { index: number; problem: string; old: Record<string, unknown>; new: Record<string, unknown> }
export type JobLite = { status: string; step: string; error: string | null } | null
export type CommandRun = {
  id: string; command: string; label: string; scope: string; week: number | null; exam: string | null; slide: number | null; question: number | null
  status: 'kuyrukta' | 'onizleme' | 'degisiklik_yok' | 'rapor' | 'uygulandi' | 'reddedildi' | 'hata'
  result: { changes?: Record<string, SlideChange[]> | ItemChange[]; report?: { index: number; basis: string; problem: string }[]; solved?: number; total?: number
    pattern?: string; other_weeks?: { week: number; count: number; slides: string[] }[] }
  created_at: string; job: JobLite; applied_job: JobLite
}

export type Theme = { key: string; name: string; accent: string; font_head: string; font_body: string; style: 'cizgi' | 'serit'; about: string; preview: string }

export type WeekPhoto = { id: string; week: number; filename: string; width: number; height: number; caption_tr: string; caption_en: string; source_note: string; after_title: string; created_at: string }
export type PartnerLink = { key: string; name: string; paid: boolean; url: string; affiliate: boolean }
export type WeekPhotos = { items: WeekPhoto[]; max: number; partners: PartnerLink[]; job: { id: string; kind: string; status: string; step: string | null; error: string | null; created_at: string } | null }
