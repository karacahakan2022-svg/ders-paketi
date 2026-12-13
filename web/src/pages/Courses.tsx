import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import type { Course, Usage } from '../lib/types'

export function Courses() {
  const [courses, setCourses] = useState<Course[] | null>(null)
  const [error, setError] = useState('')
  const [adding, setAdding] = useState(false)
  const [usage, setUsage] = useState<Usage | null>(null)

  useEffect(() => {
    api.courses().then(setCourses).catch((e) => setError(e.message))
    api.usage().then(setUsage).catch(() => {})
  }, [])

  return (
    <section className="page">
      <header className="page-head">
        <h1>Derslerim</h1>
        {!adding && courses && courses.length > 0 && (
          <button className="primary" onClick={() => setAdding(true)}>Yeni ders</button>
        )}
      </header>
      {usage && (
        <p className="quota-line">
          {usage.plan_name}: {usage.course_limit === null ? `${usage.slots_used} aktif ders (sınırsız)` : `${usage.slots_used} / ${usage.course_limit} aktif ders`}
          {' · '}{usage.credits} kredi · <Link to="/hesap#plan">Plan ve kullanım</Link>
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {courses === null && !error && <p className="muted">Dersler yükleniyor…</p>}
      {(adding || (courses && courses.length === 0)) && <NewCourse onCancel={courses?.length ? () => setAdding(false) : undefined} />}
      {courses && courses.length > 0 && (
        <ul className="shelf">
          {courses.map((c) => (
            <li key={c.id}>
              <Link to={`/ders/${c.id}`} className="binder">
                <span className="binder-code">{c.code}</span>
                <span className="binder-body">
                  <span className="binder-name">{c.name_tr || 'Adsız ders'}</span>
                  <span className="binder-meta">
                    {c.term || 'Dönem girilmedi'}
                    <span className="sep" aria-hidden="true" />
                    {c.source_count ?? 0} kaynak
                  </span>
                </span>
                <span className={c.archived ? 'status' : c.missing.length || c.code_status !== 'dogrulandi' ? 'status warn' : 'status done'}>
                  {c.archived ? 'Arşivde' : c.missing.length ? `${c.missing.length} gerekli alan eksik` : c.code_status !== 'dogrulandi' ? 'Ders kodu doğrulanmadı' : 'Üretime hazır'}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function NewCourse({ onCancel }: { onCancel?: () => void }) {
  const nav = useNavigate()
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [term, setTerm] = useState('2027 Bahar')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const c = await api.createCourse({ code, name_tr: name, name_en: '', term })
      nav(`/ders/${c.id}/profil`)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <form className="new-course" onSubmit={submit}>
      <h2>{onCancel ? 'Yeni ders' : 'İlk dersinizi açın'}</h2>
      <p className="muted">Kod ve adla başlayın; ayrıntıları ders profilinde doldurursunuz.</p>
      <div className="row">
        <label className="w-code">Ders kodu<input required value={code} onChange={(e) => setCode(e.target.value)} placeholder="ISL301" /></label>
        <label className="grow">Dersin adı<input required value={name} onChange={(e) => setName(e.target.value)} placeholder="İşletme Finansmanı" /></label>
        <label className="w-term">Dönem<input value={term} onChange={(e) => setTerm(e.target.value)} /></label>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions">
        <button className="primary" disabled={busy}>Dersi aç</button>
        {onCancel && <button type="button" className="quiet" onClick={onCancel}>Vazgeç</button>}
      </div>
    </form>
  )
}
