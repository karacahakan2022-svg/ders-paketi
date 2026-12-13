import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, Link, Navigate, Outlet, RouterProvider } from 'react-router-dom'
import './index.css'
import { configured, supabase } from './lib/supabase'
import { SessionProvider, useSession } from './lib/session'
import { MeProvider, profileGaps, useMe } from './lib/me'
import { Account } from './pages/Account'
import { CourseLayout, Upcoming } from './pages/CourseLayout'
import { Courses } from './pages/Courses'
import { Decisions } from './pages/Decisions'
import { Exams } from './pages/Exams'
import { Assignments } from './pages/Assignments'
import { Login, SetPassword } from './pages/Login'
import { ProfileForm } from './pages/ProfileForm'
import { Sources } from './pages/Sources'
import { Weeks } from './pages/Weeks'
import { PublicWeek } from './pages/PublicWeek'
import { api } from './lib/api'

// Davet bağlantısı (?davet=KOD): kod girişten sonra hesaba bağlanmak üzere saklanır.
const invite = new URLSearchParams(window.location.search).get('davet')
if (invite) window.localStorage.setItem('dp-davet', invite)

function Shell() {
  const { session, ready, mustSetPassword, passwordSet } = useSession()
  if (!configured) {
    return <main className="login"><div className="login-card"><h1 className="brand">Ders Paketi</h1><p className="error">Site ayarları eksik: Netlify ortam değişkenleri girilmemiş.</p></div></main>
  }
  if (!ready) return null
  if (!session) return <Login />
  if (mustSetPassword) return <SetPassword onDone={passwordSet} />
  return <MeProvider><Signed email={session.user.email ?? ''} /></MeProvider>
}

function Signed({ email }: { email: string }) {
  const { me, error, status } = useMe()
  if (status === 403) {
    return (
      <main className="login"><div className="login-mark" aria-hidden="true"><span className="spine" /></div>
        <div className="login-card">
          <h1 className="brand">Ders Paketi</h1>
          <p className="error" role="alert">{error}</p>
          <button className="primary" onClick={() => supabase.auth.signOut()}>Başka adresle giriş yap</button>
        </div>
      </main>
    )
  }
  const [inviteMsg, setInviteMsg] = useState('')
  useEffect(() => {
    const code = window.localStorage.getItem('dp-davet')
    if (!me || !code) return
    window.localStorage.removeItem('dp-davet')
    api.claimInvite(code).then((r) => setInviteMsg(r.message)).catch(() => {})
  }, [me])
  const gaps = me ? profileGaps(me) : []
  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">Ders Paketi</Link>
        <nav>
          <Link to="/">Derslerim</Link>
          <Link to="/hesap" className="who">{me?.institution?.name ? `${me.institution.name}` : email}</Link>
          <button className="quiet" onClick={() => supabase.auth.signOut()}>Çıkış</button>
        </nav>
      </header>
      {!me && !error && <section className="page"><p className="muted">Yükleniyor…</p></section>}
      {!me && error && <section className="page"><p className="error" role="alert">{error}</p></section>}
      {inviteMsg && <p className="invite-note" role="status">{inviteMsg} <button className="link small" onClick={() => setInviteMsg('')}>Kapat</button></p>}
      {me && gaps.length > 0 && <Account onboarding />}
      {me && gaps.length === 0 && <Outlet />}
    </>
  )
}

const router = createBrowserRouter([
  { path: '/ornek/:token', element: <PublicWeek /> },
  {
    element: <Shell />,
    children: [
      { path: '/', element: <Courses /> },
      { path: '/hesap', element: <Account /> },
      {
        path: '/ders/:id',
        element: <CourseLayout />,
        children: [
          { index: true, element: <Navigate to="profil" replace /> },
          { path: 'profil', element: <ProfileForm /> },
          { path: 'kaynaklar', element: <Sources /> },
          { path: 'haftalar', element: <Weeks /> },
          { path: 'sinavlar', element: <Exams /> },
          { path: 'odevler', element: <Assignments /> },
          { path: 'syllabus', element: <Upcoming title="Syllabus" phase="4">Syllabus, seçtiğiniz biçimde (üniversitenizin formu ya da genel Bologna biçimi) ders profilinden ve akademik takvimden üretilir.</Upcoming> },
          { path: 'gunluk', element: <Decisions /> },
        ],
      },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <SessionProvider>
      <RouterProvider router={router} />
    </SessionProvider>
  </StrictMode>,
)
