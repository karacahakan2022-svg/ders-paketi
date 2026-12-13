import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { QuizFile, QuizInfo } from '../lib/types'

const ROWS: { label: string; doc: QuizFile['doc'] }[] = [
  { label: 'Quiz', doc: 'quiz' },
  { label: 'Cevap anahtarı', doc: 'quiz_anahtari' },
  { label: 'LMS', doc: 'soru_aktarimi' },
]

// Haftalık quiz: 5-8 soru; ikisi önceki haftalardan (bir, üç, yedi hafta önce), quizin içine dağıtılır.
export function WeekQuiz({ courseId, week, hasDraft, busy }: { courseId: string; week: number; hasDraft: boolean; busy: boolean }) {
  const [info, setInfo] = useState<QuizInfo | null>(null)
  const [n, setN] = useState(6)
  const [err, setErr] = useState('')
  const load = () => api.quiz(courseId, week).then(setInfo).catch((e) => setErr(e.message))
  useEffect(() => { if (hasDraft) load() }, [courseId, week, hasDraft, busy]) // eslint-disable-line react-hooks/exhaustive-deps
  const running = info?.job && (info.job.status === 'kuyrukta' || info.job.status === 'calisiyor')
  useEffect(() => {
    if (!running) return
    const t = window.setTimeout(load, 3000)
    return () => window.clearTimeout(t)
  }, [running, info]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!hasDraft || busy || !info) return null
  const d = info.draft
  const failed = info.job?.status === 'hata' && (!d || new Date(info.job.created_at) > new Date(d.created_at))

  async function start() {
    setErr('')
    try { await api.produceQuiz(courseId, week, n); await load() } catch (e) { setErr((e as Error).message) }
  }
  async function get(f: QuizFile) {
    try { window.location.assign((await api.downloadOutput(f.id)).url) } catch (e) { setErr((e as Error).message) }
  }
  const review = d?.items.filter((i) => i.review).length ?? 0
  return (
    <div className="wq">
      <div className="wq-line">
        {running && <span className="running" role="status">Quiz hazırlanıyor: {info.job!.step || 'sırada'}</span>}
        {!running && failed && <span className="error">Quiz hazırlanamadı: {info.job!.error}</span>}
        {!running && d && (
          <span>
            Quiz: {d.items.length} soru{review > 0 && `, ${review} tekrar sorusu (${d.review_weeks.join(', ')}. hafta)`}
          </span>
        )}
        {!running && !d && !failed && <span className="muted">Quiz yok</span>}
        {!running && d && (
          <span className="dl">
            {ROWS.map((r) => {
              const fs = d.outputs.filter((o) => o.doc === r.doc)
              return fs.length ? (
                <span key={r.doc} className="dl-group">
                  <span className="dl-label">{r.label}</span>
                  {fs.map((f) => <button key={f.id} className="dl-btn" onClick={() => get(f)} title={f.filename}>{f.fmt.toUpperCase()}</button>)}
                </span>
              ) : null
            })}
          </span>
        )}
        {!running && (
          <span className="wq-make">
            <select aria-label="Quiz soru sayısı" value={n} onChange={(e) => setN(Number(e.target.value))}>
              {[5, 6, 7, 8].map((k) => <option key={k} value={k}>{k} soru</option>)}
            </select>
            <button className="link small" onClick={start}>{d ? 'Yeni quiz hazırla' : 'Quiz hazırla'}</button>
          </span>
        )}
      </div>
      {!running && !d && !failed && week > 1 && <p className="fine">İki soru önceki haftalardan gelir ve quizin içine dağıtılır; cevap anahtarında her sorunun tek cümlelik açıklaması vardır. Kredi düşmez.</p>}
      {err && <p className="error">{err}</p>}
    </div>
  )
}
