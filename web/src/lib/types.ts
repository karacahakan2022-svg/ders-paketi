export type Institution = { id: string; domain: string; name: string; name_en: string; can_rename: boolean }
export type Me = {
  id: string
  email: string
  full_name: string | null
  title: string | null
  is_admin: boolean
  faculty: string
  department: string
  institution: Institution | null
}
export type MeUpdate = {
  full_name: string
  title: string
  faculty: string
  department: string
  institution_name: string
  institution_name_en: string
}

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
  narration?: 'oto' | 'sade' | 'standart' | 'akademik'
  treatment?: 'oto' | 'ozet' | 'dengeli' | 'derin'
  density?: 'oto' | 'az' | 'orta' | 'cok'
  slides_per_week?: 'oto' | 6 | 10 | 12 | 20 | 24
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
  settings?: { language_layout: 'TR' | 'EN' | 'TR-EN'; narration: string; treatment: string; density: string; slides_per_week: number }
  source_count?: number
  created_at: string
  updated_at: string
}

export type CourseInput = { code: string; name_tr: string; name_en: string; term: string; profile?: Profile }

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
  created_at: string
}

export type Decision = { id: number; at: string; instruction: string; summary: string; files: unknown[]; actor: string | null }

export type Job = {
  id: string
  kind: string
  status: 'kuyrukta' | 'calisiyor' | 'bitti' | 'hata'
  step: string
  result: Record<string, unknown>
  error: string | null
  created_at: string
}
