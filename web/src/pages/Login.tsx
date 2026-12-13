import { useState, type FormEvent } from 'react'
import { supabase } from '../lib/supabase'

// Üniversite e-postası: ...edu.tr ile biter, öğrenci alt alan adı (ogr., ogrenci. ...) değildir.
const STUDENT = /@(?:[a-z0-9-]+\.)*(?:ogr|ogrenci|std|stu|student|students)\./i
export const isUniversityEmail = (e: string) => /@(?:[a-z0-9-]+\.)+edu\.tr$/i.test(e.trim()) && !STUDENT.test(e.trim())

type Mode = 'login' | 'signup' | 'reset'

export function Login() {
  const [mode, setMode] = useState<Mode>('login')
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')

  function go(m: Mode) {
    setMode(m)
    setError('')
    setInfo('')
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    setInfo('')
    const addr = email.trim()
    if (mode === 'signup') {
      if (!isUniversityEmail(addr)) return setError('Hesap üniversite e-postasıyla açılır (adınız@universite.edu.tr). Öğrenci adresleriyle hesap açılmaz.')
      if (password.length < 10) return setError('Parola en az 10 karakter olmalı.')
    }
    setBusy(true)
    if (mode === 'login') {
      const { error } = await supabase.auth.signInWithPassword({ email: addr, password })
      if (error) setError(/confirm/i.test(error.message) ? 'E-posta adresiniz henüz onaylanmadı. Size gönderilen bağlantıya tıklayın.' : 'E-posta ya da parola hatalı.')
    } else if (mode === 'signup') {
      const { error } = await supabase.auth.signUp({
        email: addr,
        password,
        options: { emailRedirectTo: window.location.origin, data: { full_name: name.trim() } },
      })
      if (error) setError('Hesap açılamadı: ' + error.message)
      else setInfo(`${addr} adresine onay bağlantısı gönderdik. Bağlantıya tıkladığınızda hesabınız açılır.`)
    } else {
      const { error } = await supabase.auth.resetPasswordForEmail(addr, { redirectTo: window.location.origin })
      if (error) setError('Bağlantı gönderilemedi. Adresi denetleyip yeniden deneyin.')
      else setInfo('Hesabınız varsa parola belirleme bağlantısı e-postanıza gönderildi.')
    }
    setBusy(false)
  }

  const submitLabel = mode === 'login' ? 'Giriş yap' : mode === 'signup' ? 'Hesap aç' : 'Bağlantı gönder'

  return (
    <main className="login">
      <div className="login-mark" aria-hidden="true">
        <span className="spine" />
      </div>
      <form className="login-card" onSubmit={submit}>
        <h1 className="brand">Ders Paketi</h1>
        <p className="muted">Dersinizin haftalık sunumu, anlatım notu, sınavı ve syllabus'u, tek ders profilinden. Türkiye'deki üniversitelerin öğretim elemanlarına açıktır.</p>
        {mode !== 'reset' && (
          <div className="switch" role="tablist" aria-label="Giriş ya da hesap açma">
            <button type="button" role="tab" aria-selected={mode === 'login'} className={mode === 'login' ? 'on' : ''} onClick={() => go('login')}>Giriş</button>
            <button type="button" role="tab" aria-selected={mode === 'signup'} className={mode === 'signup' ? 'on' : ''} onClick={() => go('signup')}>Hesap aç</button>
          </div>
        )}
        {mode === 'signup' && (
          <label>
            Ad soyad
            <input autoComplete="name" required value={name} onChange={(e) => setName(e.target.value)} />
          </label>
        )}
        <label>
          Üniversite e-postası
          <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="adiniz@universite.edu.tr" />
        </label>
        {mode !== 'reset' && (
          <label>
            Parola
            <input type="password" autoComplete={mode === 'signup' ? 'new-password' : 'current-password'} required value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
        )}
        {mode === 'signup' && <p className="hint">En az 10 karakter. Üniversitenizi e-posta adresinizden tanırız.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        {info && <p className="ok" role="status">{info}</p>}
        <button className="primary" disabled={busy}>{submitLabel}</button>
        {mode === 'login' && <button type="button" className="link" onClick={() => go('reset')}>Parolamı unuttum</button>}
        {mode === 'reset' && <button type="button" className="link" onClick={() => go('login')}>Girişe dön</button>}
        <p className="fine">Öğrenci bilgisi, not ve otomasyon verisi bu uygulamaya girmez.</p>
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
        <p className="muted">Bundan sonra bu parola ve üniversite e-postanızla giriş yapacaksınız.</p>
        <label>Yeni parola<input type="password" autoComplete="new-password" value={p1} onChange={(e) => setP1(e.target.value)} /></label>
        <label>Yeni parola (tekrar)<input type="password" autoComplete="new-password" value={p2} onChange={(e) => setP2(e.target.value)} /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>Parolayı kaydet</button>
      </form>
    </main>
  )
}
