import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { FactCounts, FactStatus, WeekFact, WeekFacts as Data } from '../lib/types'

// Olguların kaynakları: sayfadaki her rakam, tarih ve eşik için kaynak dosya, sayfa ve kaynaktan aynen alıntı.
// Kaynağında bulunanlar tek tıkla onaylanır; şüpheliler işaretlenir ve yeniden hazırlamada düzeltilir.
export function WeekFacts({ courseId, week, counts, version }: { courseId: string; week: number; counts: FactCounts; version: number }) {
  const [data, setData] = useState<Data | null>(null)
  const [open, setOpen] = useState(false)
  const [err, setErr] = useState('')
  const [working, setWorking] = useState(false)

  useEffect(() => { setData(null) }, [version])
  useEffect(() => {
    if (open && !data) api.facts(courseId, week).then(setData).catch((e) => setErr(e.message))
  }, [open, data, courseId, week])

  const c = data?.counts ?? counts
  const pendingOk = data ? data.facts.filter((f) => f.status === 'bekliyor' && f.source_name && f.quote_found).length : c.sourced - c.approved

  async function approveAll() {
    setErr(''); setWorking(true)
    try { setData(await api.approveFacts(courseId, week)); setOpen(true) } catch (e) { setErr((e as Error).message) } finally { setWorking(false) }
  }
  async function setStatus(f: WeekFact, status: FactStatus) {
    setErr('')
    try {
      await api.setFact(f.id, status)
      setData(await api.facts(courseId, week))
    } catch (e) { setErr((e as Error).message) }
  }

  const parts = [
    `${c.sourced} kaynağında bulundu`,
    c.unverified ? `${c.unverified} alıntısı kaynakta bulunamadı` : '',
    c.unsourced ? `${c.unsourced} kaynaksız` : '',
  ].filter(Boolean)
  return (
    <div className="wf">
      <div className="wf-line">
        <span>
          {c.total} olgu: {parts.join(', ')}
          {c.approved > 0 && <span className="ok"> · {c.approved} onaylı</span>}
          {c.flagged > 0 && <span className="error"> · {c.flagged} işaretli</span>}
        </span>
        {pendingOk > 0 && <button className="small" disabled={working} onClick={approveAll}>Kaynağında bulunan {pendingOk} olguyu onayla</button>}
        <button className="link small" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? 'Kapat' : 'Olguları ve kaynaklarını gör'}</button>
      </div>
      {err && <p className="error">{err}</p>}
      {open && data && (
        <ol className="wf-list">
          {data.facts.map((f) => (
            <li key={f.id} className={`wf-item ${f.status}`}>
              <div className="wf-claim"><span className="wf-slide">{f.slide}</span> {f.claim}</div>
              {f.source_name ? (
                <div className="wf-src">
                  <span>{f.source_name}{f.pages && `, ${f.pages}`}</span>
                  {f.quote && <blockquote>{f.quote}</blockquote>}
                  {!f.quote_found && <span className="warn">Bu alıntı kaynak metninde bulunamadı; kaynağı açıp kontrol edin.</span>}
                </div>
              ) : (
                <div className="wf-src"><span className="warn">Yüklediğiniz kaynaklarda dayanağı bulunamadı.</span></div>
              )}
              <div className="wf-act">
                {f.status === 'onaylandi' && <span className="ok">Onaylandı</span>}
                {f.status === 'isaretli' && <span className="error">İşaretlendi</span>}
                {f.status !== 'onaylandi' && <button className="link small" onClick={() => setStatus(f, 'onaylandi')}>Onayla</button>}
                {f.status !== 'isaretli' && <button className="link small" onClick={() => setStatus(f, 'isaretli')}>İşaretle</button>}
                {f.status !== 'bekliyor' && <button className="link small" onClick={() => setStatus(f, 'bekliyor')}>Geri al</button>}
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
