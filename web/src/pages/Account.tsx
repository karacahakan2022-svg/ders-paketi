import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Assets } from '../components/Assets'
import { UnitPicker, type UnitValue } from '../components/UnitPicker'
import { api } from '../lib/api'
import { profileGaps, useMe } from '../lib/me'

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
      {!onboarding && <Assets />}
    </section>
  )
}
