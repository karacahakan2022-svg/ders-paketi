import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import type { AssignmentFile, AssignmentKind, AssignmentSettings, AssignmentSlot, AssignmentsInfo } from '../lib/types'
import { useCourse } from './CourseLayout'
import { Stepper } from '../components/Stepper'

const NAME: Record<AssignmentKind, string> = { proje: 'Proje', odev: 'Ödev' }
const DOC: Record<AssignmentFile['doc'], string> = { odev: 'Öğrenciye verilecek metin', odev_degerlendirme: 'Rubrik ve sözlü savunma soruları' }
const fmtDate = (s: string) => new Date(s).toLocaleString('tr-TR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
const dayTxt = (s?: string) => (s ? new Date(s + 'T12:00:00').toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' }) : '')
const active = (s: AssignmentSlot) => s.job && (s.job.status === 'kuyrukta' || s.job.status === 'calisiyor')

export function Assignments() {
  const { course } = useCourse()
  const [info, setInfo] = useState<AssignmentsInfo | null>(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState<AssignmentKind | null>(null)
  const load = useCallback(() => api.assignments(course.id).then(setInfo).catch((e) => setError(e.message)), [course.id])
  useEffect(() => { load() }, [load])
  const running = info ? active(info.proje) || active(info.odev) : false
  useEffect(() => {
    if (!running) return
    const t = window.setInterval(load, 4000)
    return () => window.clearInterval(t)
  }, [running, load])
  const none = info && info.drafted_weeks.length === 0
  return (
    <div className="weeks-page">
      <p className="hint">
        Proje ve ödevler öğrencinin kendi topladığı yerel veriye dayanır, ara teslimlerle ilerler ve öğrencinin kendi verisi üzerine
        beş soruluk sözlü savunmayla biter. Öğrenci yapay zekâyı nerede kullandığını beyan eder. Rubrik ve sözlü savunma soruları
        ayrı bir belgede yalnız size verilir.
      </p>
      {none && <p className="missing">Henüz hazırlanmış hafta yok. Önce <Link to="../haftalar">haftaların sunumlarını</Link> hazırlayın.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {!info && !error && <p className="muted">Yükleniyor…</p>}
      {info && (
        <ol className="week-list">
          {(['proje', 'odev'] as const).map((k) => (
            <Item key={k} kind={k} slot={info[k]} courseId={course.id} drafted={info.drafted_weeks} open={open === k}
              disabled={!!none} onToggle={() => setOpen(open === k ? null : k)} onStarted={() => { setOpen(null); load() }} />
          ))}
        </ol>
      )}
    </div>
  )
}

function Item({ kind, slot, courseId, drafted, open, disabled, onToggle, onStarted }: {
  kind: AssignmentKind; slot: AssignmentSlot; courseId: string; drafted: number[]; open: boolean; disabled: boolean; onToggle: () => void; onStarted: () => void
}) {
  const busy = active(slot)
  const d = slot.draft
  const failed = slot.job?.status === 'hata' && (!d || new Date(slot.job.created_at) > new Date(d.created_at))
  const [err, setErr] = useState('')
  async function get(f: AssignmentFile) {
    try { window.location.assign((await api.downloadOutput(f.id)).url) } catch (e) { setErr((e as Error).message) }
  }
  return (
    <li className={busy ? 'week-item busy' : 'week-item'}>
      <div className="week-line">
        <span className="wk exam-mark">{kind === 'proje' ? 'P' : 'Ö'}</span>
        <div className="wk-topic">
          <strong>{d ? d.content.title : NAME[kind]}</strong>
          {d && <span className="fine">{NAME[kind]} · {d.settings.team > 1 ? `${d.settings.team} kişilik grup` : 'bireysel'} · {d.settings.duration} hafta · haftalar {d.settings.weeks.join(', ')}</span>}
          <span className="wk-state">
            {busy && <span className="running" role="status">{slot.job!.status === 'kuyrukta' ? 'Sırada' : `Hazırlanıyor: ${slot.job!.step || 'başladı'}`}</span>}
            {!busy && failed && <span className="error">Hazırlanamadı: {slot.job!.error}</span>}
            {!busy && !failed && d && <span className="ok">Sürüm {d.version} hazır, {fmtDate(d.created_at)}</span>}
            {!busy && !failed && !d && <span className="muted">Henüz hazırlanmadı</span>}
          </span>
        </div>
        <div className="wk-actions">
          <button className={d || open ? 'quiet' : 'primary'} disabled={disabled || !!busy} onClick={onToggle} aria-expanded={open}>
            {open ? 'Vazgeç' : d ? 'Yeniden hazırla' : 'Hazırla'}
          </button>
        </div>
      </div>
      {d && !busy && (
        <div className="exam-files">
          <ul className="exam-dl">
            {(['odev', 'odev_degerlendirme'] as const).map((doc) => (
              <li key={doc}>
                <span>{DOC[doc]}</span>
                <span className="dl">{d.outputs.filter((o) => o.doc === doc).map((f) => <button key={f.id} className="dl-btn" onClick={() => get(f)} title={f.filename}>{f.fmt.toUpperCase()}</button>)}</span>
              </li>
            ))}
          </ul>
          {err && <p className="error">{err}</p>}
          <details className="review">
            <summary>Ödevin özeti: {d.content.milestones.length} ara teslim, sözlü savunma, {d.content.rubric.length} ölçütlü rubrik</summary>
            <p><strong>Yerel veri:</strong> {d.content.local_data.what}{d.content.local_data.minimum && ` (en az: ${d.content.local_data.minimum})`}</p>
            <ol className="results">
              {d.content.milestones.map((m, i) => <li key={i}>{m.title}: {m.deliverable} · {m.date ? dayTxt(m.date) : `${m.week_offset}. hafta`} · {m.points} puan</li>)}
              <li>Son teslim: {d.content.final.deliverable} · {d.content.final.date ? dayTxt(d.content.final.date) : `${d.settings.duration}. hafta`} · {d.content.final.points} puan</li>
              <li>Sözlü savunma: 5 soru · {d.content.oral_points} puan</li>
            </ol>
          </details>
        </div>
      )}
      {open && <Panel kind={kind} courseId={courseId} drafted={drafted} last={d?.settings} onStarted={onStarted} />}
    </li>
  )
}

function Panel({ kind, courseId, drafted, last, onStarted }: {
  kind: AssignmentKind; courseId: string; drafted: number[]; last?: AssignmentSettings; onStarted: () => void
}) {
  const [weeks, setWeeks] = useState<number[]>(last?.weeks.filter((w) => drafted.includes(w)) ?? drafted)
  const [team, setTeam] = useState(last?.team ?? (kind === 'proje' ? 3 : 1))
  const [duration, setDuration] = useState(last?.duration ?? (kind === 'proje' ? 8 : 3))
  const [start, setStart] = useState(last?.start ?? '')
  const [local, setLocal] = useState(last?.local ?? '')
  const [instruction, setInstruction] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const toggle = (w: number) => setWeeks((s) => (s.includes(w) ? s.filter((x) => x !== w) : [...s, w].sort((a, b) => a - b)))
  async function go() {
    setBusy(true); setErr('')
    try {
      await api.produceAssignment(courseId, kind, { weeks, team, duration, start: start || null, local, instruction })
      onStarted()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="produce">
      <fieldset className="chips">
        <legend>Dayanacağı haftalar</legend>
        {drafted.map((w) => (
          <label key={w} className={weeks.includes(w) ? 'chip on' : 'chip'}>
            <input type="checkbox" checked={weeks.includes(w)} onChange={() => toggle(w)} />{w}
          </label>
        ))}
      </fieldset>
      <div className="produce-grid">
        <div className="slide-field"><span>Kişi sayısı</span><Stepper label="Kişi sayısı" min={1} max={6} value={team} onChange={setTeam} /></div>
        <div className="slide-field"><span>Süre (hafta)</span><Stepper label="Süre" min={2} max={14} value={duration} onChange={setDuration} /></div>
        <label>Veriliş tarihi (isteğe bağlı)<input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
      </div>
      <label className="produce-note">Yerel bağlam (isteğe bağlı)
        <input value={local} maxLength={300} onChange={(e) => setLocal(e.target.value)} placeholder="Örneğin: İstanbul Anadolu yakasındaki marinalar, öğrencilerin staj yaptığı limanlar" />
      </label>
      <label className="produce-note">Notunuz (isteğe bağlı)
        <textarea rows={2} value={instruction} maxLength={2000} onChange={(e) => setInstruction(e.target.value)} />
      </label>
      <p className="fine">Tarih verirseniz ara teslim ve son teslim tarihleri ondan hesaplanır. Kredi düşmez.</p>
      {err && <p className="error">{err}</p>}
      <button className="primary" disabled={busy || weeks.length === 0} onClick={go}>{busy ? 'Kuyruğa alınıyor…' : `${NAME[kind]} hazırla`}</button>
    </div>
  )
}
