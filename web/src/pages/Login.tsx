import { useState, type FormEvent } from 'react'
import { supabase } from '../lib/supabase'

export function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const [mode, setMode] = useState<'login' | 'reset'>('login')

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setInfo('')
    if (mode === 'login') {
      const { error } = await supabase.auth.signInWithPassword({ email: email.trim(), password })
      if (error) setError('E-posta ya da parola hatalı.')
    } else {
      const { error } = await supabase.auth.resetPasswordForEmail(email.trim(), { redirectTo: window.location.origin })
      if (error) setError('Bağlantı gönderilemedi. Adresi denetleyip yeniden deneyin.')
      else setInfo('Hesabınız varsa parola belirleme bağlantısı e-postanıza gönderildi.')
    }
    setBusy(false)
  }

  return (
    <main className="login">
      <div className="login-mark" aria-hidden="true">
        <span className="spine" />
      </div>
      <form className="login-card" onSubmit={submit}>
        <h1 className="brand">Ders Paketi</h1>
        <p className="muted">Dersinizin haftalık sunumu, anlatım notu, sınavı ve syllabus'u, tek ders profilinden.</p>
        <label>
          Kurum e-postası
          <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        {mode === 'login' && (
          <label>
            Parola
            <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        {info && <p className="ok" role="status">{info}</p>}
        <button className="primary" disabled={busy}>{mode === 'login' ? 'Giriş yap' : 'Bağlantı gönder'}</button>
        <button type="button" className="link" onClick={() => { setMode(mode === 'login' ? 'reset' : 'login'); setError(''); setInfo('') }}>
          {mode === 'login' ? 'Parolamı unuttum' : 'Girişe dön'}
        </button>
        <p className="fine">Hesaplar davetle açılır. Hesabınız yoksa bölüm yöneticinize yazın.</p>
      </form>
    </main>
  )
}

export function SetPassword({ onDone }: { onDone: () => void }) {
  const [p1, setP1] = useState('')
  const [p2, setP2] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (p1.length < 10) return setError('Parola en az 10 karakter olmalı.')
    if (p1 !== p2) return setError('İki parola aynı değil.')
    setBusy(true)
    const { error } = await supabase.auth.updateUser({ password: p1 })
    setBusy(false)
    if (error) setError('Parola kaydedilemedi: ' + error.message)
    else onDone()
  }

  return (
    <main className="login">
      <div className="login-mark" aria-hidden="true"><span className="spine" /></div>
      <form className="login-card" onSubmit={submit}>
        <h1 className="brand">Parolanızı belirleyin</h1>
        <p className="muted">Bundan sonra bu parola ve kurum e-postanızla giriş yapacaksınız.</p>
        <label>Yeni parola<input type="password" autoComplete="new-password" value={p1} onChange={(e) => setP1(e.target.value)} /></label>
        <label>Yeni parola (tekrar)<input type="password" autoComplete="new-password" value={p2} onChange={(e) => setP2(e.target.value)} /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>Parolayı kaydet</button>
      </form>
    </main>
  )
}
