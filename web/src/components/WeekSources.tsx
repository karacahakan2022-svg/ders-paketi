import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import type { PlanChange, PlanItem, SourceMix, SourcePlan } from '../lib/types'

// Haftanın kaynakları: haftaya uyan bütün kaynaklar seçili ve yüzdesi otomatik gelir.
// Hoca bir kaynağı kaldırır ya da yüzdesini değiştirir; değiştirilen oran sabitlenir, kalan pay öteki kaynaklara dağılır.
export function WeekSources({ courseId, week }: { courseId: string; week: number }) {
  const [plan, setPlan] = useState<SourcePlan | null>(null)
  const [edit, setEdit] = useState<Record<string, string>>({})
  const [err, setErr] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => { api.sourcePlan(courseId, week).then(setPlan).catch((e) => setErr(e.message)) }, [courseId, week])

  async function save(changes: PlanChange[]) {
    if (saving) return
    setErr(''); setSaving(true)
    try { setPlan(await api.saveSourcePlan(courseId, week, changes)); setEdit({}) } catch (e) { setErr((e as Error).message) } finally { setSaving(false) }
  }
  async function reset() {
    setErr(''); setSaving(true)
    try { setPlan(await api.resetSourcePlan(courseId, week)); setEdit({}) } catch (e) { setErr((e as Error).message) } finally { setSaving(false) }
  }
  function commitShare(it: PlanItem) {
    const raw = edit[it.source_id]
    if (raw === undefined) return
    const n = Math.round(Number(raw))
    if (!Number.isFinite(n) || n === it.share) { setEdit((e) => { const c = { ...e }; delete c[it.source_id]; return c }); return }
    save([{ source_id: it.source_id, share: Math.max(0, Math.min(100, n)) }])
  }

  if (!plan) return err ? <p className="error" role="alert">{err}</p> : <p className="fine">Kaynaklar yükleniyor…</p>
  if (plan.items.length === 0) {
    return (
      <div className="ws">
        <p className="ws-head">Bu haftanın kaynakları</p>
        <p className="fine">Bu haftaya uyan kaynak yok. Sunum ders profilinden yazılır. <Link to="../kaynaklar">Kaynak yükleyin</Link>; haftaya bağlanan ya da bütün haftalara açık kaynaklar burada seçili gelir.</p>
      </div>
    )
  }
  const total = plan.items.reduce((a, i) => a + (i.included ? i.share : 0), 0)
  return (
    <section className="ws" aria-labelledby={`ws-h-${week}`} aria-busy={saving}>
      <p className="ws-head" id={`ws-h-${week}`}>Bu haftanın kaynakları</p>
      <p className="fine">
        Sunumun içeriği bu kaynaklardan yazılır. İstemediğiniz kaynağın işaretini kaldırın; bir kaynağa daha çok ya da daha az yer vermek için yüzdesini değiştirin.
        Değiştirdiğiniz oran sabit kalır, kalan pay öteki kaynaklara konuya uygunluklarına göre dağılır.
      </p>
      <ul className="ws-list">
        {plan.items.map((it) => (
          <li key={it.source_id} className={it.included ? '' : 'off'}>
            <div className="ws-name">
              <input type="checkbox" id={`ws-${it.source_id}`} checked={it.included}
                onChange={(e) => save([{ source_id: it.source_id, included: e.target.checked }])} />
              <label htmlFor={`ws-${it.source_id}`} className="ws-label">
                <span className="ws-kind">{it.kind_label}</span>
                <span className="ws-file">{it.filename}</span>
                <span className="fine">{it.tagged ? `${week}. haftaya bağlı` : 'bütün haftalar'}{it.pages ? `, ${it.pages} sayfa` : ''}</span>
              </label>
            </div>
            <span className="ws-share">
              <input type="number" min={0} max={100} step={5} inputMode="numeric" aria-label={`${it.filename} yüzdesi`}
                disabled={!it.included}
                value={edit[it.source_id] ?? String(it.share)}
                onChange={(e) => setEdit((s) => ({ ...s, [it.source_id]: e.target.value }))}
                onBlur={() => commitShare(it)}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); commitShare(it) } }} />
              <span aria-hidden>%</span>
              {it.locked && it.included
                ? <button type="button" className="link" onClick={() => save([{ source_id: it.source_id, locked: false }])} title="Bu oranı otomatik dağılıma bırak">sabit</button>
                : <span />}
            </span>
            <span className="ws-bar" aria-hidden><span style={{ width: `${it.included ? it.share : 0}%` }} /></span>
          </li>
        ))}
      </ul>
      <div className="ws-foot">
        <span className={total === 100 ? 'fine' : 'error'}>Toplam yüzde {total}</span>
        {!plan.auto && <button type="button" className="link" onClick={reset}>Otomatik seçime dön</button>}
        {plan.auto && <span className="fine">Otomatik seçim</span>}
        {err && <span className="error" role="alert">{err}</span>}
      </div>
    </section>
  )
}

// Üretim sonrası: plandaki pay ile modele giden metindeki gerçek pay.
export function SourceMixLine({ mix }: { mix: SourceMix[] }) {
  const used = mix.filter((m) => m.planned > 0 || m.used > 0)
  if (used.length === 0) return null
  return (
    <p className="ws-mix fine">
      Kaynak kullanımı: {used.map((m, i) => (
        <span key={m.source_id}>{i ? ', ' : ''}{m.filename} yüzde {m.used}{Math.abs(m.planned - m.used) >= 5 ? ` (plan ${m.planned})` : ''}</span>
      ))}
    </p>
  )
}
