import { supabase } from './supabase'
import type { Asset, Course, Usage, CourseInput, Decision, EffectiveFormat, ExamCode, ExamInput, ExamsInfo, InstitutionItem, Job, Me, MeUpdate, ProduceInput, Source, Unit, WeekDraft, WeekJob, WeekRow, WeekVideo, WeekVideos, VideoSuggestion, FactStatus, WeekFacts, QuizInfo, AssignmentsInfo, AssignmentKind, AssignmentInput, InviteStats, WeekShare, PublicShare, SuggestJob, PlanChange, SourcePlan, SyllabusInfo, SyllabusPlan, SyllabusVersion, CommandInfo, CommandRun, SlideRef, Theme, WeekPhotos, WeekPhoto, RuleSuggestions } from './types'

const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { data } = await supabase.auth.getSession()
  const token = data.session?.access_token
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, { ...init, headers })
  } catch {
    throw new ApiError(0, 'Sunucuya ulaşılamadı. Bağlantınızı denetleyip yeniden deneyin; sunucu uykudan uyanıyorsa bu bir dakika sürebilir.')
  }
  if (res.status === 204) return undefined as T
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = typeof body.detail === 'string' ? body.detail : 'İstek tamamlanamadı.'
    if (Array.isArray(body.detail)) {
      throw new ApiError(res.status, 'Formda geçersiz bir değer var: ' + body.detail.map((d: { loc?: unknown[] }) => (d.loc ?? []).slice(-1).join('')).join(', '))
    }
    throw new ApiError(res.status, detail)
  }
  return body as T
}

async function requestBlobUrl(path: string): Promise<string> {
  const { data } = await supabase.auth.getSession()
  const token = data.session?.access_token
  const res = await fetch(`${BASE}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
  if (!res.ok) throw new ApiError(res.status, 'Görsel yüklenemedi.')
  return URL.createObjectURL(await res.blob())
}

const json = (b: unknown) => JSON.stringify(b)

export const api = {
  me: () => request<Me>('/api/me'),
  usage: () => request<Usage>('/api/me/usage'),
  setRuleShare: (consent: boolean) => request<{ consent: boolean }>('/api/me/rule-share', { method: 'PUT', body: json({ consent }) }),
  ruleSuggestions: (cid: string) => request<RuleSuggestions>(`/api/courses/${cid}/rule-suggestions`),
  ruleAdopted: (id: string) => request<void>(`/api/rule-pool/${id}/adopted`, { method: 'POST' }),
  feedback: (b: { kind: 'hafta' | 'sinav'; draft_id: string; minutes_manual: number; minutes_review: number; quality: number | null; note: string }) =>
    request<unknown>('/api/feedback', { method: 'POST', body: json(b) }),
  videos: (cid: string, w: number) => request<WeekVideos>(`/api/courses/${cid}/weeks/${w}/videos`),
  suggestVideos: (cid: string, w: number, refresh = false) =>
    request<{ available: boolean; items: VideoSuggestion[]; query: string }>(`/api/courses/${cid}/weeks/${w}/videos/suggest${refresh ? '?refresh=1' : ''}`),
  addVideo: (cid: string, w: number, url: string) => request<WeekVideo>(`/api/courses/${cid}/weeks/${w}/videos`, { method: 'POST', body: json({ url }) }),
  deleteVideo: (cid: string, w: number, id: string) => request<void>(`/api/courses/${cid}/weeks/${w}/videos/${id}`, { method: 'DELETE' }),
  commands: () => request<CommandInfo[]>('/api/commands'),
  weekSlides: (cid: string, w: number) => request<SlideRef[]>(`/api/courses/${cid}/weeks/${w}/slides`),
  runWeekCommand: (cid: string, w: number, command: string, slide?: number, text?: string) =>
    request<CommandRun>(`/api/courses/${cid}/weeks/${w}/commands`, { method: 'POST', body: json({ command, slide, text }) }),
  runExamCommand: (cid: string, exam: string, command: string, question?: number) =>
    request<CommandRun>(`/api/courses/${cid}/exams/${exam}/commands`, { method: 'POST', body: json({ command, question }) }),
  commandRun: (id: string) => request<CommandRun>(`/api/commands/${id}`),
  applyCommand: (id: string, choice?: number) => request<CommandRun>(`/api/commands/${id}/apply`, { method: 'POST', body: json(choice === undefined ? {} : { choice }) }),
  rejectCommand: (id: string) => request<CommandRun>(`/api/commands/${id}/reject`, { method: 'POST' }),
  syllabus: (cid: string) => request<SyllabusInfo>(`/api/courses/${cid}/syllabus`),
  makeSyllabus: (cid: string) => request<SyllabusVersion & { plan: SyllabusPlan }>(`/api/courses/${cid}/syllabus`, { method: 'POST' }),
  sourcePlan: (cid: string, w: number) => request<SourcePlan>(`/api/courses/${cid}/weeks/${w}/sources`),
  saveSourcePlan: (cid: string, w: number, items: PlanChange[]) =>
    request<SourcePlan>(`/api/courses/${cid}/weeks/${w}/sources`, { method: 'PUT', body: json({ items }) }),
  resetSourcePlan: (cid: string, w: number) => request<SourcePlan>(`/api/courses/${cid}/weeks/${w}/sources`, { method: 'DELETE' }),
  facts: (cid: string, w: number) => request<WeekFacts>(`/api/courses/${cid}/weeks/${w}/facts`),
  approveFacts: (cid: string, w: number, ids?: string[]) =>
    request<WeekFacts>(`/api/courses/${cid}/weeks/${w}/facts/approve`, { method: 'POST', body: json(ids ? { ids } : {}) }),
  setFact: (id: string, status: FactStatus) => request<{ id: string; status: FactStatus }>(`/api/facts/${id}`, { method: 'PATCH', body: json({ status }) }),
  quiz: (cid: string, w: number) => request<QuizInfo>(`/api/courses/${cid}/weeks/${w}/quiz`),
  produceQuiz: (cid: string, w: number, questions: number) =>
    request<unknown>(`/api/courses/${cid}/weeks/${w}/quiz`, { method: 'POST', body: json({ questions }) }),
  assignments: (cid: string) => request<AssignmentsInfo>(`/api/courses/${cid}/assignments`),
  produceAssignment: (cid: string, kind: AssignmentKind, body: AssignmentInput) =>
    request<unknown>(`/api/courses/${cid}/assignments/${kind}`, { method: 'POST', body: json(body) }),
  invite: () => request<InviteStats>('/api/me/invite'),
  claimInvite: (code: string) => request<{ status: string; message: string }>('/api/me/invite/claim', { method: 'POST', body: json({ code }) }),
  share: (cid: string, w: number) => request<{ share: WeekShare | null }>(`/api/courses/${cid}/weeks/${w}/share`),
  createShare: (cid: string, w: number) => request<{ share: WeekShare }>(`/api/courses/${cid}/weeks/${w}/share`, { method: 'POST' }),
  revokeShare: (token: string) => request<void>(`/api/shares/${token}`, { method: 'DELETE' }),
  publicShare: (token: string) => request<PublicShare>(`/api/public/share/${token}`),
  profileSuggestion: (cid: string) => request<{ job: SuggestJob }>(`/api/courses/${cid}/profile/suggest`),
  suggestProfile: (cid: string) => request<unknown>(`/api/courses/${cid}/profile/suggest`, { method: 'POST' }),
  applyVideos: (cid: string, w: number) => request<unknown>(`/api/courses/${cid}/weeks/${w}/videos/apply`, { method: 'POST' }),
  archiveCourse: (id: string) => request<Course>(`/api/courses/${id}/archive`, { method: 'POST' }),
  unarchiveCourse: (id: string) => request<Course>(`/api/courses/${id}/unarchive`, { method: 'POST' }),
  updateMe: (b: MeUpdate) => request<Me>('/api/me', { method: 'PUT', body: json(b) }),
  institutions: () => request<InstitutionItem[]>('/api/institutions'),
  units: (iid: string) => request<Unit[]>(`/api/institutions/${iid}/units`),
  effectiveFormat: (q: { institution_id?: string | null; faculty_id?: string | null; department_id?: string | null }) =>
    request<EffectiveFormat>('/api/formats/effective?' + new URLSearchParams(Object.entries(q).filter(([, v]) => v) as [string, string][]).toString()),
  themes: () => request<Theme[]>('/api/themes'),
  photos: (cid: string, w: number) => request<WeekPhotos>(`/api/courses/${cid}/weeks/${w}/photos`),
  addPhoto: (cid: string, w: number, fd: FormData) => request<WeekPhoto>(`/api/courses/${cid}/weeks/${w}/photos`, { method: 'POST', body: fd }),
  deletePhoto: (id: string) => request<void>(`/api/photos/${id}`, { method: 'DELETE' }),
  applyPhotos: (cid: string, w: number) => request<Job>(`/api/courses/${cid}/weeks/${w}/photos/apply`, { method: 'POST' }),
  photoThumb: (id: string) => requestBlobUrl(`/api/photos/${id}/thumb`),
  partnerClick: (partner: string, course_id: string, week: number) =>
    request<void>('/api/partner-clicks', { method: 'POST', body: json({ partner, course_id, week }), keepalive: true }),
  assets: () => request<Asset[]>('/api/assets'),
  uploadAsset: (fd: FormData) => request<Asset>('/api/assets', { method: 'POST', body: fd }),
  deleteAsset: (id: string) => request<void>(`/api/assets/${id}`, { method: 'DELETE' }),
  courses: () => request<Course[]>('/api/courses'),
  course: (id: string) => request<Course>(`/api/courses/${id}`),
  createCourse: (b: CourseInput) => request<Course>('/api/courses', { method: 'POST', body: json(b) }),
  updateCourse: (id: string, b: CourseInput) => request<Course>(`/api/courses/${id}`, { method: 'PUT', body: json(b) }),
  deleteCourse: (id: string) => request<void>(`/api/courses/${id}`, { method: 'DELETE' }),
  sources: (id: string) => request<Source[]>(`/api/courses/${id}/sources`),
  uploadSource: (id: string, fd: FormData) => request<Source>(`/api/courses/${id}/sources`, { method: 'POST', body: fd }),
  patchSource: (sid: string, b: { weeks?: string; kind?: string; note?: string }) =>
    request<Source>(`/api/sources/${sid}`, { method: 'PATCH', body: json(b) }),
  deleteSource: (sid: string) => request<void>(`/api/sources/${sid}`, { method: 'DELETE' }),
  downloadSource: (sid: string) => request<{ url: string }>(`/api/sources/${sid}/download`),
  decisions: (id: string) => request<Decision[]>(`/api/courses/${id}/decisions`),
  jobs: (id: string) => request<Job[]>(`/api/courses/${id}/jobs`),
  job: (jid: string) => request<Job>(`/api/jobs/${jid}`),
  weeks: (id: string) => request<WeekRow[]>(`/api/courses/${id}/weeks`),
  weekDrafts: (id: string, w: number) => request<WeekDraft[]>(`/api/courses/${id}/weeks/${w}/drafts`),
  produceWeek: (id: string, w: number, b: ProduceInput) => request<WeekJob>(`/api/courses/${id}/weeks/${w}/produce`, { method: 'POST', body: json(b) }),
  exams: (id: string) => request<ExamsInfo>(`/api/courses/${id}/exams`),
  produceExam: (id: string, ex: ExamCode, b: ExamInput) => request<WeekJob>(`/api/courses/${id}/exams/${ex}/produce`, { method: 'POST', body: json(b) }),
  downloadOutput: (oid: string) => request<{ url: string; filename: string }>(`/api/outputs/${oid}/download`),
  testJob: (id: string) => request<Job>(`/api/courses/${id}/jobs/deneme`, { method: 'POST' }),
}
