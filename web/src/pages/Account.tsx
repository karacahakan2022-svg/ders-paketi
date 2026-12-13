import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { profileGaps, useMe } from '../lib/me'

const TITLES = ['Prof. Dr.', 'Doç. Dr.', 'Dr. Öğr. Üyesi', 'Öğr. Gör. Dr.', 'Öğr. Gör.', 'Arş. Gör. Dr.', 'Arş. Gör.']

export function Account({ onboarding = false }: { onboarding?: boolean }) {
  const { me, set } = useMe()
  const nav = useNavigate()
  const [f, setF] = useState({ full_name: '', title: '', faculty: '', department: '', institution_name: '', institution_name_en: '' })
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!me) return
    setF({
      full_name: me.full_name ?? '',
      title: me.title ?? '',
      faculty: me.faculty,
      department: me.department,
      institution_name: me.institution?.name ?? '',
      institution_name_en: me.institution?.name_en ?? '',
    })
  }, [me])

  if (!me) return null
  const inst = me.institution
  const canRename = inst?.can_rename ?? false
  const up = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      const m = await api.updateMe(f)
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
        <div className="onboard"><p>Ders açmadan önce sizi ve üniversitenizi tanıyalım. Bu bilgiler syllabus, sınav kâğıdı ve dosya özelliklerine yazılır.</p></div>
      )}
      <form className="new-course" onSubmit={submit}>
        <p className="muted">{me.email}</p>
        <div className="row">
          <label className="w-term">
            Unvan
            <input list="unvanlar" value={f.title} onChange={up('title')} placeholder="Dr. Öğr. Üyesi" />
            <datalist id="unvanlar">{TITLES.map((t) => <option key={t} value={t} />)}</datalist>
          </label>
          <label className="grow">Ad soyad<input required value={f.full_name} onChange={up('full_name')} /></label>
        </div>
        <label>
          Üniversite
          <input required={canRename} readOnly={!canRename} value={f.institution_name} onChange={up('institution_name')} placeholder="Üniversitenin tam adı" />
        </label>
        {canRename && (
          <label>Üniversitenin İngilizce adı<input value={f.institution_name_en} onChange={up('institution_name_en')} placeholder="İngilizce sunum ve syllabus için" /></label>
        )}
        <p className="hint">
          {inst && !inst.name && `Üniversitenizi ${inst.domain} adresinden tanıdık. Bu adresten giren ilk öğretim elemanı sizsiniz; üniversitenin adını siz yazın, sonra gelen meslektaşlarınız aynı adı görür.`}
          {inst && inst.name && !canRename && `${inst.domain} adresinden giren öğretim elemanları bu üniversiteye bağlanır. Ad yanlışsa bize yazın.`}
          {inst && inst.name && canRename && `${inst.domain} adresinden giren öğretim elemanları bu adı görür.`}
        </p>
        <div className="row">
          <label className="grow">Fakülte ya da yüksekokul<input required value={f.faculty} onChange={up('faculty')} placeholder="İktisadi ve İdari Bilimler Fakültesi" /></label>
          <label className="grow">Bölüm ya da program<input required value={f.department} onChange={up('department')} placeholder="İşletme" /></label>
        </div>
        <p className="hint">Yeni açtığınız derslerde öğretim elemanı, fakülte ve bölüm alanları bu bilgilerle dolar.</p>
        <div className="actions">
          <button className="primary" disabled={busy}>{onboarding ? 'Kaydet ve devam et' : 'Kaydet'}</button>
          {msg && <span role="status" className="muted">{msg}</span>}
        </div>
      </form>
    </section>
  )
}
