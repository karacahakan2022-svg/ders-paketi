import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import type { ExamDraft, ExamOutput, ExamRow, ExamsInfo, BloomKey, Coverage } from '../lib/types'
import { useCourse } from './CourseLayout'
import { Stepper } from '../components/Stepper'
import { TimeFeedback } from '../components/TimeFeedback'
import { Commands } from '../components/Commands'

const NAME = { V: 'Vize', F: 'Final' } as const
const QUESTIONS = [0, 8, 12, 16, 20, 24, 28, 32, 40]
const LANG_NAME: Record<string, string> = { TR: 'Türkçe', EN: 'İngilizce' }
const fmtDate = (s: string) => new Date(s).toLocaleString('tr-TR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
const active = (r: ExamRow) => r.job && (r.job.status === 'kuyrukta' || r.job.status === 'calisiyor')

export function Exams() {
  const { course } = useCourse()
  const [info, setInfo] = useState<ExamsInfo | null>(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState<string | null>(null)

  const load = useCallback(() => api.exams(course.id).then(setInfo).catch((e) => setError(e.message)), [course.id])
  useEffect(() => { load() }, [load])
  const running = info?.exams.some(active) ?? false
  useEffect(() => {
    if (!running) return
    const t = window.setInterval(load, 4000)
    return () => window.clearInterval(t)
  }, [running, load])

  const none = info && info.drafted_weeks.length === 0
  return (
    <div className="weeks-page">
      <p className="hint">
        Sorular yalnız hazırladığınız haftaların sunumlarından yazılır. Çoktan seçmeli her soruyu ikinci bir model sunumu görmeden çözer;
        yanlış ya da kararsız çözülen soru bir kez yeniden yazılır. A ve B kitapçıkları aynı soruları farklı sırada taşır.
        Yazılı sorular için cevap anahtarında örnek cevap ve puanlama ölçütleri (rubrik) yer alır.
      </p>
      {course.missing.length > 0 && (
        <p className="missing">Üretime başlamak için ders profilinde şu alanlar gerekli: {course.missing.join(', ')}. <Link to="../profil">Ders profiline git</Link></p>
      )}
      {none && <p className="missing">Henüz hazırlanmış hafta yok. Sınav için önce <Link to="../haftalar">haftaların sunumlarını</Link> hazırlayın.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {!info && !error && <p className="muted">Sınavlar yükleniyor…</p>}
      {info && (
        <ol className="week-list">
          {info.exams.map((r) => (
            <ExamItem key={r.exam} courseId={course.id} r={r} info={info} open={open === r.exam}
              onToggle={() => setOpen(open === r.exam ? null : r.exam)}
              disabled={course.missing.length > 0 || !!none} onStarted={() => { setOpen(null); load() }} />
          ))}
        </ol>
      )}
    </div>
  )
}

function ExamItem({ courseId, r, info, open, onToggle, disabled, onStarted }: {
  courseId: string; r: ExamRow; info: ExamsInfo; open: boolean; onToggle: () => void; disabled: boolean; onStarted: () => void
}) {
  const busy = active(r)
  const d = r.draft
  const failed = r.job?.status === 'hata' && (!d || new Date(r.job.created_at) > new Date(d.created_at))
  const wk = d?.settings.weeks ?? r.defaults.weeks
  return (
    <li className={busy ? 'week-item busy' : 'week-item'}>
      <div className="week-line">
        <span className="wk exam-mark">{r.exam}</span>
        <div className="wk-topic">
          <strong>{NAME[r.exam]}</strong>
          <span className="fine">{wk.length ? `Haftalar ${wk.join(', ')}` : 'Hafta seçilmedi'}{r.defaults.weight ? ` · ağırlık yüzde ${r.defaults.weight}` : ''}</span>
          <span className="wk-state">
            {busy && <span className="running" role="status">{r.job!.status === 'kuyrukta' ? 'Sırada' : `Hazırlanıyor: ${r.job!.step || 'başladı'}`}</span>}
            {!busy && failed && <span className="error">Hazırlanamadı: {r.job!.error}</span>}
            {!busy && !failed && d && <span className="ok">Sürüm {d.version} hazır, {fmtDate(d.created_at)} · {[d.settings.questions ? `${d.settings.questions} çoktan seçmeli` : '', d.open_items?.length ? `${d.open_items.length} yazılı` : ''].filter(Boolean).join(' + ')} soru · {d.settings.minutes} dakika</span>}
            {!busy && !failed && !d && <span className="muted">Henüz hazırlanmadı</span>}
          </span>
        </div>
        <div className="wk-actions">
          <button className={d || open ? 'quiet' : 'primary'} disabled={disabled || !!busy} onClick={onToggle} aria-expanded={open}>
            {open ? 'Vazgeç' : d ? 'Yeniden hazırla' : 'Hazırla'}
          </button>
        </div>
      </div>
      {d && !busy && <ExamFiles d={d} studentLang={info.student_lang} />}
      {d && !busy && <Commands courseId={courseId} target="sinav" exam={r.exam} questions={d.settings.questions ?? 0} onApplied={onStarted} />}
      {open && <ExamPanel courseId={courseId} r={r} drafted={info.drafted_weeks} onStarted={onStarted} />}
    </li>
  )
}

function ExamFiles({ d, studentLang }: { d: ExamDraft; studentLang: string }) {
  const [err, setErr] = useState('')
  async function get(f: ExamOutput) {
    try {
      const { url } = await api.downloadOutput(f.id)
      window.location.assign(url)
    } catch (e) { setErr((e as Error).message) }
  }
  const rows: { label: string; items: ExamOutput[] }[] = []
  for (const doc of ['sinav', 'cevap_anahtari'] as const) {
    const variants = [...new Set(d.outputs.filter((o) => o.doc === doc).map((o) => o.variant))].sort()
    for (const v of variants) {
      const [b, lang] = v.split('-')
      const what = doc === 'sinav' ? 'Öğrenci kitapçığı' : 'Cevap anahtarı'
      rows.push({ label: `${what} ${b}${lang !== studentLang || doc === 'cevap_anahtari' ? ` (${LANG_NAME[lang] ?? lang})` : ''}`, items: d.outputs.filter((o) => o.doc === doc && o.variant === v) })
    }
  }
  const plan = d.outputs.filter((o) => o.doc === 'kapsam_tablosu')
  if (plan.length) rows.push({ label: 'Sınav planı (öğrenme çıktısı ve Bloom)', items: plan })
  const lms = d.outputs.filter((o) => o.doc === 'soru_aktarimi')
  if (lms.length) rows.push({ label: 'LMS soru bankası (XML: Moodle, ZIP: QTI 2.1 ile Canvas, Blackboard)', items: lms })
  const total = d.blind.checked || 0
  const firstWrong = Object.keys(d.blind.first ?? {}).length
  const left = Object.keys(d.blind.remaining ?? {}).length
  return (
    <div className="exam-files">
      <ul className="exam-dl">
        {rows.map((r) => (
          <li key={r.label}>
            <span>{r.label}</span>
            <span className="dl">{r.items.map((f) => <button key={f.id} className="dl-btn" onClick={() => get(f)} title={f.filename}>{f.fmt.toUpperCase()}</button>)}</span>
          </li>
        ))}
      </ul>
      {err && <p className="error">{err}</p>}
      {d.coverage && d.coverage.total > 0 && <CoverageTable c={d.coverage} />}
      {total > 0 && <details className="review">
        <summary>
          Kör çözüm: ilk turda {total - firstWrong}/{total} doğru{left > 0 ? `, ${left} soru incelenmeli` : firstWrong > 0 ? ', yeniden yazılan sorular da doğru çözüldü' : ''}
        </summary>
        <p className="fine">
          Sorular, sunumları görmeyen ikinci bir model tarafından seçenekleri karıştırılarak çözüldü. Yanlış ya da kararsız çözülen sorular bir kez yeniden yazıldı.
        </p>
        {d.findings.length > 0 ? (
          <><p className="fine">Denetimin kalan notları; soruları kitapçıkta bir kez okuyun:</p><ul className="results">{d.findings.map((x, i) => <li key={i}>{x}</li>)}</ul></>
        ) : <p className="fine">İncelenmesi gereken soru kalmadı. Yine de kitapçığı sınavdan önce bir kez okuyun.</p>}
      </details>}
      <TimeFeedback kind="sinav" draftId={d.id} guess={240} />
      {total === 0 && d.findings.length > 0 && <details className="review"><summary>{d.findings.length} denetim notu</summary><ul className="results">{d.findings.map((x, i) => <li key={i}>{x}</li>)}</ul></details>}
    </div>
  )
}

function ExamPanel({ courseId, r, drafted, onStarted }: { courseId: string; r: ExamRow; drafted: number[]; onStarted: () => void }) {
  const base = r.draft?.settings ?? r.defaults
  const [weeks, setWeeks] = useState<number[]>(base.weeks.filter((w) => drafted.includes(w)))
  const [questions, setQuestions] = useState(base.questions)
  const [openQ, setOpenQ] = useState(base.open_questions ?? 0)
  const openPts = openQ ? (questions ? Math.min(50, 10 * openQ) : 100) : 0
  const [date, setDate] = useState(base.date || r.defaults.date)
  const [minutes, setMinutes] = useState(base.minutes)
  const [difficulty, setDifficulty] = useState<string>(base.difficulty ?? 'oto')
  const [instruction, setInstruction] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const toggle = (w: number) => setWeeks((s) => (s.includes(w) ? s.filter((x) => x !== w) : [...s, w].sort((a, b) => a - b)))
  const notDrafted = r.defaults.weeks.filter((w) => !drafted.includes(w))

  async function start() {
    setBusy(true); setErr('')
    try {
      await api.produceExam(courseId, r.exam, { weeks, questions, open_questions: openQ, date, minutes, difficulty, instruction })
      onStarted()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  return (
    <div className="produce">
      <fieldset className="chips">
        <legend>Kapsanan haftalar</legend>
        {drafted.map((w) => (
          <label key={w} className={weeks.includes(w) ? 'chip on' : 'chip'}>
            <input type="checkbox" checked={weeks.includes(w)} onChange={() => toggle(w)} />{w}
          </label>
        ))}
      </fieldset>
      {notDrafted.length > 0 && (
        <p className="fine">Ders profilinde bu sınava bağlı olup henüz hazırlanmamış haftalar: {notDrafted.join(', ')}. Bu haftalardan soru yazılması için önce sunumlarını hazırlayın.</p>
      )}
      <div className="produce-grid">
        <label>Çoktan seçmeli soru
          <select value={questions} onChange={(e) => setQuestions(Number(e.target.value))}>
            {QUESTIONS.map((n) => <option key={n} value={n}>{n === 0 ? 'Yok' : n}</option>)}
          </select>
        </label>
        <div className="slide-field">
          <span>Yazılı (açık uçlu) soru</span>
          <Stepper label="Yazılı soru sayısı" min={0} max={10} value={openQ} onChange={setOpenQ} />
        </div>
        {questions > 0 && <label>Zorluk dağılımı
          <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
            <option value="oto">Otomatik (önerilen): %30 kolay, %50 orta, %20 zor</option>
            <option value="kolay">Kolay ağırlıklı: %50 kolay, %40 orta, %10 zor</option>
            <option value="dengeli">Dengeli: %30 kolay, %50 orta, %20 zor</option>
            <option value="zor">Zor ağırlıklı: %20 kolay, %40 orta, %40 zor</option>
          </select>
        </label>}
        <label>Süre (dakika)
          <input type="number" min={20} max={180} step={5} value={minutes} onChange={(e) => setMinutes(Number(e.target.value))} />
        </label>
        <label>Sınav tarihi
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
      </div>
      <p className="fine">
        Puanlama: {questions > 0 && `${questions} çoktan seçmeli soru, toplam ${100 - openPts} puan`}{questions > 0 && openQ > 0 && '; '}
        {openQ > 0 && `${openQ} yazılı soru, toplam ${openPts} puan (her biri için örnek cevap ve puanlama ölçütleri cevap anahtarında)`}
        {questions + openQ === 0 && 'En az bir soru seçin.'}
      </p>
      <label className="produce-note">Bu sınav için notunuz (isteğe bağlı)
        <textarea rows={2} value={instruction} onChange={(e) => setInstruction(e.target.value)} maxLength={2000}
          placeholder="Örnek: Hesap sorusu en az dört olsun; mevzuat sorularında yürürlükteki yönetmelik esas alınsın." />
      </label>
      <div className="actions">
        <button className="primary" disabled={busy || weeks.length === 0 || questions + openQ === 0} onClick={start}>{busy ? 'Sıraya alınıyor…' : `${NAME[r.exam]} sınavını hazırla`}</button>
        {weeks.length === 0 && <span className="fine">En az bir hafta seçin.</span>}
        {err && <span className="error" role="alert">{err}</span>}
      </div>
    </div>
  )
}

const BLOOM: [BloomKey, string][] = [
  ['hatirlama', 'Hatırlama'], ['anlama', 'Anlama'], ['uygulama', 'Uygulama'],
  ['analiz', 'Analiz'], ['degerlendirme', 'Değerlendirme'], ['yaratma', 'Yaratma'],
]

const DIFF = { kolay: 'Kolay', orta: 'Orta', zor: 'Zor' } as const

// Sınav planı: satırlar öğrenme çıktıları, sütunlar Bloom düzeyleri, hücrelerde A kitapçığındaki soru numaraları.
function CoverageTable({ c }: { c: Coverage }) {
  return (
    <details className="review coverage" open={c.warnings.length > 0}>
      <summary>
        Sınav planı: {c.rows.filter((r) => r.total > 0).length}/{c.rows.length} öğrenme çıktısı ölçülüyor
        {c.warnings.length > 0 ? `, ${c.warnings.length} uyarı` : ''}
      </summary>
      {c.warnings.length > 0 && <ul className="results">{c.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
      <div className="cov-scroll">
        <table className="cov-table">
          <thead>
            <tr><th scope="col">Öğrenme çıktısı</th>{BLOOM.map(([k, l]) => <th key={k} scope="col">{l}</th>)}<th scope="col" className="num">Toplam</th></tr>
          </thead>
          <tbody>
            {c.rows.map((r) => (
              <tr key={r.oc} className={r.total === 0 ? 'cov-empty' : ''}>
                <th scope="row"><strong>{r.oc}</strong>{r.text && <span className="fine"> {r.text}</span>}</th>
                {BLOOM.map(([k]) => <td key={k}>{r.cells[k].join(', ')}</td>)}
                <td className="num">{r.total}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr><th scope="row">Toplam</th>{BLOOM.map(([k]) => <td key={k}>{c.bloom_totals[k] || ''}</td>)}<td className="num">{c.total}</td></tr>
          </tfoot>
        </table>
      </div>
      {c.difficulty && c.difficulty.totals && (
        <p className="cov-diff">
          Zorluk (çoktan seçmeli): {(['kolay', 'orta', 'zor'] as const).map((k) => `${DIFF[k]} ${c.difficulty!.totals[k]}/${c.difficulty!.target[k]}`).join(' · ')}
          <span className="fine"> (yapılan/hedef)</span>
          {c.difficulty.cold.length > 0 && <span className="warn"> · sunum görülmeden çözülen: {c.difficulty.cold.join(', ')}</span>}
        </p>
      )}
      <p className="fine">Soru numaraları A kitapçığına göredir; Y yazılı soruları gösterir. Aynı tablo indirilebilir sınav planında da var.</p>
    </details>
  )
}
