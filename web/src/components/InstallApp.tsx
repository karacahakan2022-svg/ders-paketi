import { useEffect, useState } from 'react'

// Kurulabilen web uygulaması: tarayıcı kurulum önerirse üst çubukta "Uygulamayı yükle" görünür.
// iPhone ve iPad'de Safari bu olayı vermez; orada Paylaş > Ana Ekrana Ekle yolu bir kez anlatılır.
type Prompt = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }> }

const standalone = () => window.matchMedia('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true
const ios = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

export function InstallApp() {
  const [evt, setEvt] = useState<Prompt | null>(null)
  const [hint, setHint] = useState(false)
  const [done, setDone] = useState(standalone())
  useEffect(() => {
    const on = (e: Event) => { e.preventDefault(); setEvt(e as Prompt) }
    const installed = () => { setDone(true); setEvt(null) }
    window.addEventListener('beforeinstallprompt', on)
    window.addEventListener('appinstalled', installed)
    return () => { window.removeEventListener('beforeinstallprompt', on); window.removeEventListener('appinstalled', installed) }
  }, [])
  if (done) return null
  if (evt) {
    return <button className="quiet" onClick={async () => { await evt.prompt(); const r = await evt.userChoice; if (r.outcome === 'accepted') setDone(true); setEvt(null) }}>Uygulamayı yükle</button>
  }
  if (ios() && !localStorage.getItem('dp-ios-ipucu')) {
    return (
      <span className="install-hint">
        <button className="link small" onClick={() => setHint(!hint)} aria-expanded={hint}>Ana ekrana ekle</button>
        {hint && <span role="note">Safari'de Paylaş düğmesine, sonra "Ana Ekrana Ekle"ye dokunun. <button className="link small" onClick={() => { localStorage.setItem('dp-ios-ipucu', '1'); setHint(false) }}>Tamam</button></span>}
      </span>
    )
  }
  return null
}

export function registerServiceWorker() {
  if (!('serviceWorker' in navigator) || !import.meta.env.PROD) return
  window.addEventListener('load', () => { navigator.serviceWorker.register('/sw.js').catch(() => {}) })
}
