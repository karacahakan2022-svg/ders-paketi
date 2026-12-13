import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, Link, Navigate, Outlet, RouterProvider } from 'react-router-dom'
import './index.css'
import { configured, supabase } from './lib/supabase'
import { SessionProvider, useSession } from './lib/session'
import { Account } from './pages/Account'
import { CourseLayout, Upcoming } from './pages/CourseLayout'
import { Courses } from './pages/Courses'
import { Decisions } from './pages/Decisions'
import { Login, SetPassword } from './pages/Login'
import { ProfileForm } from './pages/ProfileForm'
import { Sources } from './pages/Sources'

function Shell() {
  const { session, ready, mustSetPassword, passwordSet } = useSession()
  if (!configured) {
    return <main className="login"><div className="login-card"><h1 className="brand">Ders Paketi</h1><p className="error">Site ayarları eksik: Netlify ortam değişkenleri girilmemiş.</p></div></main>
  }
  if (!ready) return null
  if (!session) return <Login />
  if (mustSetPassword) return <SetPassword onDone={passwordSet} />
  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">Ders Paketi</Link>
        <nav>
          <Link to="/">Derslerim</Link>
          <Link to="/hesap" className="who">{session.user.email}</Link>
          <button className="quiet" onClick={() => supabase.auth.signOut()}>Çıkış</button>
        </nav>
      </header>
      <Outlet />
    </>
  )
}

const router = createBrowserRouter([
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
          { path: 'haftalar', element: <Upcoming title="Haftalar" phase="2">Her haftanın TR-EN sunumu ve anlatım notu burada üretilir, önizlenir ve hazır komutlarla düzeltilir.</Upcoming> },
          { path: 'sinavlar', element: <Upcoming title="Sınavlar" phase="3">Vize ve final soruları, A/B kitapçık, cevap anahtarı ve kör çözüm testi burada hazırlanır.</Upcoming> },
          { path: 'syllabus', element: <Upcoming title="Syllabus" phase="4">Syllabus kurumun formunda, ders profilinden ve akademik takvimden üretilir.</Upcoming> },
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
