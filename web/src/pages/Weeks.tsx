import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { LABEL, LANGS, SETTINGS, SLIDE_MAX, SLIDE_MIN, SLIDES } from '../lib/settings'
import { Stepper } from '../components/Stepper'
import { TimeFeedback } from '../components/TimeFeedback'
import { WeekVideos } from '../components/WeekVideos'
import { WeekPhotos } from '../components/WeekPhotos'
import { WeekFacts } from '../components/WeekFacts'
import { WeekQuiz } from '../components/WeekQuiz'
import { WeekShare } from '../components/WeekShare'
import { SourceMixLine, WeekSources } from '../components/WeekSources'
import { Commands } from '../components/Commands'
import type { OutputFile, Settings, WeekDraft, WeekRow } from '../lib/types'
import { useCourse } from './CourseLayout'

const DOC: Record<string, string> = { sunum: 'Sunum', anlatim_notu: 'Anlatım notu' }
const fmtDate = (s: string) => new Date(s).toLocaleString('tr-TR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
const active = (r: WeekRow) => r.job && (r.job.status === 'kuyrukta' || r.job.status === 'calisiyor' || r.job.status === 'bekliyor')

export function Weeks() {
  const { course } = useCourse()
  const [rows, setRows] = useState<WeekRow[] | null>(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState<number | null>(null)

  const load = useCallback(() => api.weeks(course.id).then(setRows).catch((e) => setError(e.message)), [course.id])
  useEffect(() => { load() }, [load])
  const running = rows?.some(active) ?? false
  useEffect(() => {
    if (!running) return
    const t = window.setInterval(load, 4000)
    return () => window.clearInterval(t)
  }, [running, load])

  return (
    <div className="weeks-page">
      <p className="hint">
        Her hafta için sunum ve anlatım notu ders profilinizden, o haftaya bağladığınız kaynaklardan ve üretim ayarlarından yazılır.
        Bir haftanın hazırlanması birkaç dakika sürer; bu sayfadan ayrılabilirsiniz.
      </p>
      {course.missing.length > 0 && (
        <p className="missing">
          Üretime başlamak için ders profilinde şu alanlar gerekli: {course.missing.join(', ')}. <Link to="../profil">Ders profiline git</Link>
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {!rows && !error && <p className="muted">Haftalar yükleniyor…</p>}
      {rows && (
        <ol className="week-list">
          {rows.map((r) => (
            <WeekItem key={r.week} courseId={course.id} r={r} open={open === r.week} onToggle={() => setOpen(open === r.week ? null : r.week)}
              disabled={course.missing.length > 0} defaults={course.settings} termStart={course.profile.term_start || undefined} onStarted={() => { setOpen(null); load() }} />
          ))}
        </ol>
      )}
    </div>
  )
}

function WeekItem({ courseId, r, open, onToggle, disabled, defaults, onStarted, termStart }: {
  courseId: string; r: WeekRow; open: boolean; onToggle: () => void; disabled: boolean; defaults?: Settings; onStarted: () => void; termStart?: string
}) {
  const busy = active(r)
  const d = r.draft
  const failed = r.job?.status === 'hata' && (!d || new Date(r.job.created_at) > new Date(d.created_at))
  return (
    <li className={busy ? 'week-item busy' : 'week-item'}>
      <div className="week-line">
        <span className="wk">{r.week}</span>
        <div className="wk-topic">
          {r.topic_tr ? <strong>{r.topic_tr}</strong> : <span className="muted">Konu girilmedi; ders profilinden ve kaynaklardan seçilir</span>}
          {r.note && <span className="fine">{r.note}</span>}
          <span className="wk-state">
            {busy && <span className="running" role="status">{r.job!.status === 'kuyrukta' ? 'Sırada' : r.job!.status === 'bekliyor' ? 'Bir saat içinde hazır olacak (toplu işlem); bu sayfadan ayrılabilirsiniz' : `Hazırlanıyor: ${r.job!.step || 'başladı'}`}</span>}
            {!busy && failed && <span className="error">Hazırlanamadı: {r.job!.error}</span>}
            {!busy && !failed && d && <span className="ok">Sürüm {d.version} hazır, {fmtDate(d.created_at)} · {LABEL[d.language_layout]} · {d.settings.slides_per_week} slayt</span>}
            {!busy && !failed && !d && <span className="muted">Henüz hazırlanmadı</span>}
          </span>
        </div>
        <div className="wk-actions">
          {d && !busy && <Downloads files={d.outputs} />}
          <button className={d || open ? 'quiet' : 'primary'} disabled={disabled || !!busy} onClick={onToggle} aria-expanded={open}>
            {open ? 'Vazgeç' : d ? 'Yeniden hazırla' : 'Hazırla'}
          </button>
        </div>
      </div>
      {d && !busy && (d.to_verify.length > 0 || d.findings.length > 0) && <Review d={d} />}
      {d && !busy && d.source_mix && <SourceMixLine mix={d.source_mix} />}
      {d && !busy && d.facts && d.facts.total > 0 && <WeekFacts courseId={courseId} week={r.week} counts={d.facts} version={d.version} />}
      <WeekVideos courseId={courseId} week={r.week} hasDraft={!!d} busy={!!busy} />
      <WeekPhotos courseId={courseId} week={r.week} hasDraft={!!d} busy={!!busy} />
      <WeekQuiz courseId={courseId} week={r.week} hasDraft={!!d} busy={!!busy} />
      {d && !busy && <Commands courseId={courseId} target="hafta" week={r.week} onApplied={onStarted} />}
      {d && !busy && <WeekShare courseId={courseId} week={r.week} version={d.version} />}
      {d && !busy && <div className="fb-wrap"><TimeFeedback kind="hafta" draftId={d.id} guess={300} /></div>}
      {open && <ProducePanel courseId={courseId} week={r.week} defaults={defaults} last={d} onStarted={onStarted} termStart={termStart} />}
    </li>
  )
}

function Downloads({ files }: { files: OutputFile[] }) {
  const [err, setErr] = useState('')
  async function get(f: OutputFile) {
    try {
      const { url } = await api.downloadOutput(f.id)
      window.location.assign(url)
    } catch (e) { setErr((e as Error).message) }
  }
  const groups = ['sunum', 'anlatim_notu'].map((doc) => ({ doc, items: files.filter((f) => f.doc === doc) })).filter((g) => g.items.length)
  return (
    <div className="dl">
      {groups.map((g) => (
        <span key={g.doc} className="dl-group">
          <span className="dl-label">{DOC[g.doc]}</span>
          {g.items.map((f) => (
            <button key={f.id} className="dl-btn" onClick={() => get(f)} title={f.filename}>{f.fmt.toUpperCase()}</button>
          ))}
        </span>
      ))}
      {err && <span className="error">{err}</span>}
    </div>
  )
}

function Review({ d }: { d: WeekDraft }) {
  return (
    <details className="review">
      <summary>
        {d.to_verify.length > 0 && `${d.to_verify.length} olgu kaynağından doğrulanmalı`}
        {d.to_verify.length > 0 && d.findings.length > 0 && ', '}
        {d.findings.length > 0 && `${d.findings.length} denetim notu`}
      </summary>
      {d.to_verify.length > 0 && (
        <>
          <p className="fine">Model bu olguları yüklediğiniz kaynaklarda bulamadı. Sunuma girmediler; isterseniz kaynağını ekleyip yeniden hazırlayın.</p>
          <ul className="results">{d.to_verify.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </>
      )}
      {d.findings.length > 0 && (
        <>
          <p className="fine">Otomatik denetimin iki düzeltme turundan sonra kalan notları:</p>
          <ul className="results">{d.findings.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </>
      )}
    </details>
  )
}

type Choice = Record<string, string>

// Dersin tarihi en az üç gün sonraysa toplu işlem (bir saat içinde, model gideri yarı) önerilir.
function lectureDaysAway(termStart: string | undefined, week: number): number | null {
  if (!termStart) return null
  const d = new Date(termStart + 'T09:00:00')
  if (Number.isNaN(d.getTime())) return null
  d.setDate(d.getDate() + (week - 1) * 7)
  return Math.floor((d.getTime() - Date.now()) / 86400000)
}

function ProducePanel({ courseId, week, defaults, last, onStarted, termStart }: { courseId: string; week: number; defaults?: Settings; last: WeekDraft | null; onStarted: () => void; termStart?: string }) {
  const away = lectureDaysAway(termStart, week)
  const [batch, setBatch] = useState(away !== null && away >= 3)
  const [choice, setChoice] = useState<Choice>({})
  const [instruction, setInstruction] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const set = (k: string, v: string) => setChoice((c) => ({ ...c, [k]: v }))
  const def = (k: keyof Settings) => (defaults ? LABEL[String(defaults[k])] ?? String(defaults[k]) : '')

  async function start() {
    setBusy(true); setErr('')
    try {
      const settings = Object.fromEntries(Object.entries(choice).filter(([, v]) => v && v !== 'oto'))
      await api.produceWeek(courseId, week, { settings, instruction, batch })
      onStarted()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  return (
    <div className="produce">
      <p className="fine">
        Değiştirmediğiniz ayar ders profilindeki varsayılanla gelir. Bu seçimler yalnız bu haftanın {last ? 'yeni sürümü' : 'ilk sürümü'} için geçerlidir.
      </p>
      <div className="produce-grid">
        {SETTINGS.map((g) => (
          <label key={g.key}>{g.legend}
            <select value={choice[g.key] ?? 'oto'} onChange={(e) => set(g.key, e.target.value)}>
              <option value="oto">Ders ayarı ({def(g.key)})</option>
              {g.options.map((o) => <option key={o.v} value={o.v}>{o.label}</option>)}
            </select>
          </label>
        ))}
        <label>Dil
          <select value={choice.language_layout ?? 'oto'} onChange={(e) => set('language_layout', e.target.value)}>
            <option value="oto">Ders ayarı ({def('language_layout')})</option>
            {LANGS.map((o) => <option key={o.v} value={o.v}>{o.label}</option>)}
          </select>
        </label>
        <div className="slide-field">
          <span>Slayt sayısı</span>
          <Stepper label="Slayt sayısı" min={SLIDE_MIN} max={SLIDE_MAX}
            value={choice.slides_per_week && choice.slides_per_week !== 'oto' ? Number(choice.slides_per_week) : (defaults?.slides_per_week ?? 10)}
            onChange={(n) => set('slides_per_week', String(n))} />
          <span className="fine">
            {choice.slides_per_week && choice.slides_per_week !== 'oto' ? <button type="button" className="link" onClick={() => set('slides_per_week', 'oto')}>Ders ayarına dön ({defaults?.slides_per_week})</button> : 'Ders ayarı'}
            {' · hazır: '}{SLIDES.filter((n) => n !== 'oto').map((n, i) => <span key={n}>{i ? ', ' : ''}<button type="button" className="link" onClick={() => set('slides_per_week', String(n))}>{n}</button></span>)}
          </span>
        </div>
      </div>
      <WeekSources courseId={courseId} week={week} />
      <label className="produce-note">Bu hafta için notunuz (isteğe bağlı)
        <textarea rows={2} value={instruction} onChange={(e) => setInstruction(e.target.value)} maxLength={2000}
          placeholder="Örnek: Çözümlü örnekte Türkiye'den bir KOBİ kullanılsın; 2025 verileri öne çıksın." />
      </label>
      <fieldset className="produce-when">
        <legend>Ne zaman hazırlansın</legend>
        <label><input type="radio" name={`when-${week}`} checked={!batch} onChange={() => setBatch(false)} /> Şimdi <span className="fine">(birkaç dakika)</span></label>
        <label><input type="radio" name={`when-${week}`} checked={batch} onChange={() => setBatch(true)} /> Bir saat içinde <span className="fine">(toplu işlem; sonuç aynı, sistemin model gideri yarıya iner{away !== null && away >= 3 ? `, ders ${away} gün sonra` : ''})</span></label>
      </fieldset>
      <div className="actions">
        <button className="primary" disabled={busy} onClick={start}>{busy ? 'Sıraya alınıyor…' : `${week}. haftayı hazırla`}</button>
        {err && <span className="error" role="alert">{err}</span>}
      </div>
    </div>
  )
}
