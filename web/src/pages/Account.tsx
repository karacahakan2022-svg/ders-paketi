import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Assets } from '../components/Assets'
import { UnitPicker, type UnitValue } from '../components/UnitPicker'
import { api } from '../lib/api'
import type { Usage, InviteStats } from '../lib/types'
import { profileGaps, useMe } from '../lib/me'
import { RuleShareToggle } from '../components/RuleShareToggle'

const TITLES = ['Prof. Dr.', 'Doç. Dr.', 'Dr. Öğr. Üyesi', 'Öğr. Gör. Dr.', 'Öğr. Gör.', 'Arş. Gör. Dr.', 'Arş. Gör.']

export function Account({ onboarding = false }: { onboarding?: boolean }) {
  const { me, set } = useMe()
  const nav = useNavigate()
  const [name, setName] = useState('')
  const [title, setTitle] = useState('')
  const [unit, setUnit] = useState<UnitValue>({ institution_id: null, faculty_id: null, department_id: null, faculty: '', department: '' })
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!me) return
    setName(me.full_name ?? '')
    setTitle(me.title ?? '')
    setUnit({
      institution_id: me.institution?.id ?? null,
      faculty_id: me.faculty_id, department_id: me.department_id,
      faculty: me.faculty_id ? '' : me.faculty, department: me.department_id ? '' : me.department,
    })
  }, [me])

  if (!me) return null

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setMsg('')
    try {
      const m = await api.updateMe({ full_name: name, title, ...unit })
      set(m)
      if (onboarding && profileGaps(m).length === 0) nav('/')
      else setMsg('Kaydedildi.')
    } catch (err) { setMsg((err as Error).message) }
    setBusy(false)
  }

  return (
    <section className="page narrow">
      <h1>{onboarding ? 'Başlamadan önce' : 'Hesabım'}</h1>
      {onboarding && (
        <div className="onboard"><p>Ders açmadan önce sizi ve biriminizi tanıyalım. Syllabus, sınav kâğıdı ve sunumlar biriminizin formatıyla hazırlanır.</p></div>
      )}
      <form className="new-course" onSubmit={submit}>
        <p className="muted">{me.email}</p>
        <div className="row">
          <label className="w-term">
            Unvan
            <input list="unvanlar" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Dr. Öğr. Üyesi" />
            <datalist id="unvanlar">{TITLES.map((t) => <option key={t} value={t} />)}</datalist>
          </label>
          <label className="grow">Ad soyad<input required value={name} onChange={(e) => setName(e.target.value)} /></label>
        </div>
        <UnitPicker
          idPrefix="hesap" value={unit} allowNewInstitution
          lockedName={me.institution?.from_email ? me.institution.name : undefined}
          onChange={(v) => setUnit(v)}
        />
        <p className="hint">Yeni açtığınız derslerde öğretim elemanı, üniversite, fakülte ve bölüm bu bilgilerle dolar; her derste ayrıca değiştirebilirsiniz.</p>
        <div className="actions">
          <button className="primary" disabled={busy}>{onboarding ? 'Kaydet ve devam et' : 'Kaydet'}</button>
          {msg && <span role="status" className="muted">{msg}</span>}
        </div>
      </form>
      {!onboarding && <PlanUsage />}
      {!onboarding && <Invite />}
      {!onboarding && (
        <section className="plan" aria-labelledby="havuz-h">
          <h2 id="havuz-h">Ortak kural havuzu</h2>
          <p>Derslerinize yazdığınız kurallar, onay verirseniz adsız olarak diğer öğretim elemanlarına öneri olur. Sık kullanılan kurallar sistemin varsayılan talimatlarını geliştirmekte de kullanılır.</p>
          <RuleShareToggle />
        </section>
      )}
      {!onboarding && <Assets />}
    </section>
  )
}

const fmtDay = (s: string) => new Date(s).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' })

function PlanUsage() {
  const [u, setU] = useState<Usage | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { api.usage().then(setU).catch((e) => setErr(e.message)) }, [])
  if (err) return <p className="error">{err}</p>
  if (!u) return null
  return (
    <section className="plan" id="plan" aria-labelledby="plan-h">
      <h2 id="plan-h">Plan ve kullanım</h2>
      <dl className="plan-grid">
        <div><dt>Plan</dt><dd>{u.plan_name}{u.plan_until ? `, ${fmtDay(u.plan_until)} tarihine kadar` : ''}</dd></div>
        <div><dt>Aktif ders</dt><dd>{u.course_limit === null ? `${u.slots_used} (sınırsız)` : `${u.slots_used} / ${u.course_limit}`}</dd></div>
        <div><dt>Kredi</dt><dd>{u.credits}</dd></div>
        <div><dt>Bu ay</dt><dd>{u.month.weeks} hafta, {u.month.exams} sınav sürümü, {u.month.credits_spent} kredi harcandı</dd></div>
        <div><dt>Kazanılan süre</dt><dd>{u.time.feedback_count ? `${Math.round(u.time.reported_saved_min / 6) / 10} saat (${u.time.feedback_count} bildirim)` : 'Henüz bildirim yok'}</dd></div>
      </dl>
      <p className="hint">
        Her derste her haftanın ilk sürümü ve bir yeniden hazırlaması, vize ve finalin de ilk sürümü ve bir yeniden hazırlaması plana dahildir.
        Sonraki her hafta sürümü {u.prices.hafta_ek_surum}, her sınav sürümü {u.prices.sinav_ek_surum} kredidir.
        Dersin kaynakları {u.included.storage_mb} MB'ı aşarsa her başlayan 50 MB {u.prices.buyuk_yukleme} kredidir.
        Üretim yapılmış bir ders arşivlense de ay sonuna kadar aktif ders sayılır.
      </p>
      {u.ledger.length > 0 && (
        <table className="ledger">
          <thead><tr><th>Tarih</th><th>İşlem</th><th>Ders</th><th>Kredi</th></tr></thead>
          <tbody>
            {u.ledger.map((l, i) => (
              <tr key={i}><td>{fmtDay(l.created_at)}</td><td>{l.reason_tr}{l.ref && l.reason === 'yukleme' ? ` (${l.ref})` : ''}</td><td>{l.code ?? ''}</td><td className={l.delta > 0 ? 'ok' : ''}>{l.delta > 0 ? `+${l.delta}` : l.delta}</td></tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="fine">Kredi ve plan satın alma yakında. Pilot süresince plan ve kredi bizden tanımlanır.</p>
    </section>
  )
}

function Invite() {
  const [st, setSt] = useState<InviteStats | null>(null)
  const [copied, setCopied] = useState(false)
  useEffect(() => { api.invite().then(setSt).catch(() => {}) }, [])
  if (!st) return null
  const url = `${window.location.origin}/?davet=${st.code}`
  async function copy() {
    try { await navigator.clipboard.writeText(url); setCopied(true); window.setTimeout(() => setCopied(false), 2000) } catch { /* elle kopyalanır */ }
  }
  return (
    <section className="plan" aria-labelledby="davet-h">
      <h2 id="davet-h">Meslektaşınızı davet edin</h2>
      <p>
        Bu bağlantıyla hesap açan bir öğretim elemanı ilk haftasını hazırladığında ikinize de {st.reward} kredi yazılır
        (en çok {st.max_rewarded} davet).
      </p>
      <div className="invite-row">
        <input readOnly value={url} aria-label="Davet bağlantınız" onFocus={(e) => e.target.select()} />
        <button className="quiet" onClick={copy}>{copied ? 'Kopyalandı' : 'Bağlantıyı kopyala'}</button>
      </div>
      <p className="fine">{st.invited ? `${st.invited} kişi davetinizle katıldı, ${st.rewarded} tanesi ilk haftasını hazırladı; ${st.credits_earned} kredi kazandınız.` : 'Henüz davetinizle katılan yok.'}</p>
    </section>
  )
}
