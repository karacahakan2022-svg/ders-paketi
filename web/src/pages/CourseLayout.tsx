import { useCallback, useEffect, useState } from 'react'
import { NavLink, Outlet, useOutletContext, useParams } from 'react-router-dom'
import { api } from '../lib/api'
import type { Course } from '../lib/types'

type Ctx = { course: Course; setCourse: (c: Course) => void; reload: () => void }
export const useCourse = () => useOutletContext<Ctx>()

const TABS = [
  { to: 'profil', label: 'Ders profili' },
  { to: 'kaynaklar', label: 'Kaynaklar' },
  { to: 'haftalar', label: 'Haftalar' },
  { to: 'sinavlar', label: 'Sınavlar' },
  { to: 'odevler', label: 'Proje ve ödev' },
  { to: 'syllabus', label: 'Syllabus' },
  { to: 'gunluk', label: 'Karar günlüğü' },
]

export function CourseLayout() {
  const { id = '' } = useParams()
  const [course, setCourse] = useState<Course | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const reload = useCallback(() => {
    api.course(id).then(setCourse).catch((e) => setError(e.message))
  }, [id])
  useEffect(reload, [reload])

  async function toggleArchive() {
    if (!course) return
    try {
      setCourse(await (course.archived ? api.unarchiveCourse(course.id) : api.archiveCourse(course.id)))
    } catch (e) { setNotice((e as Error).message) }
  }

  if (error) return <section className="page"><p className="error" role="alert">{error}</p></section>
  if (!course) return <section className="page"><p className="muted">Ders yükleniyor…</p></section>

  return (
    <section className="page course">
      <header className="course-head">
        <span className="course-code">{course.code}</span>
        <div>
          <h1>{course.name_tr || 'Adsız ders'}</h1>
          {course.name_en && <p className="course-en">{course.name_en}</p>}
        </div>
        <button className="quiet course-archive" onClick={toggleArchive}>{course.archived ? 'Arşivden çıkar' : 'Arşivle'}</button>
      </header>
      {notice && <p className="error" role="alert">{notice}</p>}
      {course.archived && <p className="missing">Bu ders arşivde; aktif ders kotanızdan düştü. Üretim için arşivden çıkarın.</p>}
      {!course.archived && course.code_status !== 'dogrulandi' && (
        <p className="verify-line">
          Ders kodu henüz doğrulanmadı. Doğrulanana kadar en çok iki hafta hazırlanabilir ve sınav açılmaz.
          {' '}<NavLink to="kaynaklar">Dersin bilgi paketini yükleyin</NavLink>; belgede ders kodu ({course.code}) geçiyorsa ders kendiliğinden doğrulanır.
        </p>
      )}
      <nav className="tabs" aria-label="Ders bölümleri">
        {TABS.map((t) => (
          <NavLink key={t.to} to={t.to} className={({ isActive }) => (isActive ? 'tab active' : 'tab')}>
            {t.label}
            {t.to === 'profil' && course.missing.length > 0 && <span className="badge" title="Eksik alan">{course.missing.length}</span>}
          </NavLink>
        ))}
      </nav>
      <Outlet context={{ course, setCourse, reload } satisfies Ctx} />
    </section>
  )
}

export function Upcoming({ title, phase, children }: { title: string; phase: string; children: string }) {
  const { course } = useCourse()
  return (
    <div className="upcoming">
      <h2>{title}</h2>
      <p>{children}</p>
      <p className="muted">Bu bölüm {phase}. aşamada açılacak.</p>
      {course.missing.length > 0 && (
        <p className="warn-line">Üretime başlamadan önce ders profilindeki {course.missing.length} gerekli alanın dolması gerekiyor.</p>
      )}
    </div>
  )
}
