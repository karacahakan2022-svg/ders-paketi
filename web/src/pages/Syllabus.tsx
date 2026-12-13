import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import type { SyllabusInfo } from '../lib/types'
import { useCourse } from './CourseLayout'

const fmtDate = (s: string) => new Date(s).toLocaleString('tr-TR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })

// Syllabus ders profilinden ve dönem takviminden kurulur; model çağrısı yoktur, kredi düşmez.
export function Syllabus() {
  const { course } = useCourse()
  const [info, setInfo] = useState<SyllabusInfo | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const load = useCallback(() => api.syllabus(course.id).then(setInfo).catch((e) => setErr(e.message)), [course.id])
  useEffect(() => { load() }, [load])

  async function make() {
    setBusy(true); setErr('')
    try { await api.makeSyllabus(course.id); await load() } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  async function get(id: string) {
    try { window.location.assign((await api.downloadOutput(id)).url) } catch (e) { setErr((e as Error).message) }
  }

  if (!info) return err ? <p className="error" role="alert">{err}</p> : <p className="fine">Yükleniyor…</p>
  const p = info.preview
  const last = info.latest
  return (
    <div className="syl">
      <p className="hint">
        Syllabus ders profilinizden kurulur: ders bilgileri, öğrenme çıktıları, tarihli haftalık plan ve değerlendirme tablosu.
        Tarihler dönemin ilk ders gününden hesaplanır; sınav tarihleri ilgili haftaya yazılır. Üniversitenizin syllabus şablonunu
        Ders profili &gt; Belge formatları bölümünde seçerseniz belge o şablonun üst ve alt bilgisiyle hazırlanır. Kredi düşmez.
      </p>

      {p.warnings.length > 0 && (
        <div className="syl-warn" role="status">
          <p>Hazırlamadan önce bakın:</p>
          <ul>{p.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
          <Link to="../profil">Ders profiline git</Link>
        </div>
      )}

      <div className="syl-actions">
        <button className="primary" disabled={busy} onClick={make}>{busy ? 'Hazırlanıyor…' : last ? 'Yeniden hazırla' : "Syllabus'u hazırla"}</button>
        {last && (
          <span className="syl-last">
            Sürüm {last.version} ({last.lang}), {fmtDate(last.created_at)}
            {last.outputs.map((o) => <button key={o.id} className="dl-btn" onClick={() => get(o.id)} title={o.filename}>{o.fmt.toUpperCase()}</button>)}
          </span>
        )}
        {err && <span className="error" role="alert">{err}</span>}
      </div>

      <h3 className="syl-h">Haftalık plan</h3>
      <table className="syl-table">
        <thead><tr><th scope="col">Hafta</th><th scope="col">Tarih</th><th scope="col">Konu</th><th scope="col">Not</th></tr></thead>
        <tbody>
          {p.weeks.map((w) => (
            <tr key={w.week} className={w.note ? 'marked' : ''}>
              <td className="num">{w.week}</td>
              <td>{w.date_tr || <span className="muted">tarih yok</span>}</td>
              <td>{w.topic_tr || w.topic_en || (w.note ? '' : <span className="muted">konu girilmedi</span>)}{w.topic_tr && w.topic_en && <span className="syl-en">{w.topic_en}</span>}</td>
              <td>{w.note}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3 className="syl-h">Değerlendirme</h3>
      <table className="syl-table syl-assess">
        <thead><tr><th scope="col">Etkinlik</th><th scope="col">Tarih</th><th scope="col" className="num">Ağırlık</th></tr></thead>
        <tbody>
          {p.assessments.map((a, i) => <tr key={i}><td>{a.label_tr}</td><td>{a.date_tr}</td><td className="num">%{a.weight}</td></tr>)}
          <tr className={p.total === 100 ? 'total' : 'total bad'}><td>Toplam</td><td /><td className="num">%{p.total}</td></tr>
        </tbody>
      </table>
    </div>
  )
}
