import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../lib/api'
import type { PartnerLink, SlideRef, WeekPhoto, WeekPhotos as Data } from '../lib/types'

// Haftanın fotoğraf sayfaları: hoca kullanma hakkı olan fotoğrafı yükler, hangi sayfadan sonra geleceğini ve başlığını yazar.
// Fotoğraf ayrı bir sayfadır; kaynak ve lisans sayfaya yazılmaz, kayıtta kalır. Değişiklik kredisiz sunuma işlenir.
export function WeekPhotos({ courseId, week, hasDraft, busy }: { courseId: string; week: number; hasDraft: boolean; busy: boolean }) {
  const [data, setData] = useState<Data | null>(null)
  const [open, setOpen] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [slides, setSlides] = useState<SlideRef[]>([])
  const [err, setErr] = useState('')
  const [working, setWorking] = useState(false)

  const load = () => api.photos(courseId, week).then(setData).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [courseId, week, busy]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (open && hasDraft) api.weekSlides(courseId, week).then(setSlides).catch(() => {})
  }, [open, hasDraft, courseId, week])
  const applying = data?.job && (data.job.status === 'kuyrukta' || data.job.status === 'calisiyor')
  useEffect(() => {
    if (!applying) return
    const t = window.setTimeout(load, 3000)
    return () => window.clearTimeout(t)
  }, [applying, data]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!data) return null
  const items = data.items
  const full = items.length >= data.max

  async function run(fn: () => Promise<unknown>) {
    setErr(''); setWorking(true)
    try { await fn(); await load(); setDirty(true) } catch (e) { setErr((e as Error).message) } finally { setWorking(false) }
  }
  async function apply() {
    setErr('')
    try { await api.applyPhotos(courseId, week); setDirty(false); await load() } catch (e) { setErr((e as Error).message) }
  }

  const summary = items.length === 0 ? 'Fotoğraf yok' : items.length === 1 ? `Fotoğraf: ${items[0].caption_tr || items[0].caption_en}` : `${items.length} fotoğraf`
  return (
    <div className="wv">
      <div className="wv-line">
        <span className={items.length ? '' : 'muted'}>{summary}</span>
        {applying && <span className="running" role="status">Fotoğraflar sunuma işleniyor</span>}
        {data.job?.status === 'hata' && !applying && <span className="error">{data.job.error}</span>}
        <button className="link small" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? 'Kapat' : 'Fotoğraf ekle'}</button>
      </div>
      {open && (
        <div className="wv-panel">
          <p className="fine">
            Fotoğraf sunuma ayrı bir sayfa olarak girer: büyük fotoğraf ve altında Türkçe ve İngilizce başlık. Fotoğrafçı, site ve lisans
            sayfaya yazılmaz; kaydınızda kalır. Bir haftada en çok {data.max} fotoğraf olur.
          </p>
          <Partners links={data.partners} courseId={courseId} week={week} />
          {items.length > 0 && (
            <ul className="wv-list wp-list">
              {items.map((p) => <PhotoRow key={p.id} p={p} working={working} onRemove={() => run(() => api.deletePhoto(p.id))} />)}
            </ul>
          )}
          {!full && <UploadForm slides={slides} working={working} onSubmit={(fd) => run(() => api.addPhoto(courseId, week, fd))} />}
          {dirty && hasDraft && !applying && (
            <div className="wv-apply">
              <span>Değişiklik son sürüme henüz işlenmedi.</span>
              <button className="primary" onClick={apply}>Sunuma işle</button>
              <span className="fine">Kredi düşmez; yalnız sunum ve PDF yenilenir.</span>
            </div>
          )}
          {dirty && !hasDraft && <p className="fine">Fotoğraflar haftayı hazırladığınızda sunuma girer.</p>}
          {err && <p className="error" role="alert">{err}</p>}
        </div>
      )}
    </div>
  )
}

function Partners({ links, courseId, week }: { links: PartnerLink[]; courseId: string; week: number }) {
  const paid = links.filter((l) => l.paid), free = links.filter((l) => !l.paid)
  const go = (l: PartnerLink) => { api.partnerClick(l.key, courseId, week).catch(() => {}) }
  const row = (ls: PartnerLink[]) => ls.map((l) => (
    <a key={l.key} href={l.url} target="_blank" rel={l.affiliate ? 'sponsored noopener noreferrer' : 'noopener noreferrer'} onClick={() => go(l)}>{l.name}</a>
  ))
  return (
    <div className="wp-partners">
      <div><span className="wp-label">Ücretli fotoğraf ve tasarım</span>{row(paid)}</div>
      <div><span className="wp-label">Ücretsiz lisanslı</span>{row(free)}</div>
      <p className="fine">Bağlantılar haftanın konusuyla arama açar. Ücretli sitelerin bağlantıları ortaklık bağlantısıdır: satın alırsanız Ders Paketi komisyon alabilir, fiyat sizin için değişmez.</p>
    </div>
  )
}

function PhotoRow({ p, working, onRemove }: { p: WeekPhoto; working: boolean; onRemove: () => void }) {
  const [src, setSrc] = useState('')
  useEffect(() => {
    let url = ''
    api.photoThumb(p.id).then((u) => { url = u; setSrc(u) }).catch(() => {})
    return () => { if (url) URL.revokeObjectURL(url) }
  }, [p.id])
  return (
    <li>
      <span className="wv-thumb">{src && <img src={src} alt="" width={96} height={54} />}</span>
      <div>
        <span className="wv-title">{p.caption_tr || p.caption_en}</span>
        <span className="fine">{[p.caption_tr && p.caption_en ? p.caption_en : '', p.after_title ? `"${p.after_title}" sayfasından sonra` : 'Terimler sayfasından önce', `Kaynak: ${p.source_note}`].filter(Boolean).join(' · ')}</span>
      </div>
      <button className="quiet danger" disabled={working} onClick={onRemove}>Kaldır</button>
    </li>
  )
}

function UploadForm({ slides, working, onSubmit }: { slides: SlideRef[]; working: boolean; onSubmit: (fd: FormData) => void }) {
  const [key, setKey] = useState(0)
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const fd = new FormData(e.currentTarget)
    fd.set('rights_confirmed', fd.get('rights_confirmed') ? 'true' : 'false')
    onSubmit(fd)
    setKey((k) => k + 1)
  }
  const content = slides.filter((s) => s.index > 1)
  return (
    <form key={key} className="wp-form" onSubmit={submit}>
      <label>Fotoğraf (JPEG, PNG ya da WebP; en çok 15 MB)
        <input type="file" name="file" accept="image/jpeg,image/png,image/webp" required />
      </label>
      <label>Hangi sayfadan sonra
        <select name="after_title" defaultValue="">
          <option value="">Terimler sayfasından önce</option>
          {content.map((s) => <option key={s.index} value={s.title}>{s.index + 1}. {s.title}</option>)}
        </select>
      </label>
      <label>Başlık (Türkçe)<input name="caption_tr" maxLength={160} placeholder="Bakım için karaya alınmış yat" /></label>
      <label>Başlık (İngilizce)<input name="caption_en" maxLength={160} placeholder="A yacht hauled out for maintenance" /></label>
      <label className="wp-wide">Kaynak ve lisans (sayfada görünmez)<input name="source_note" required maxLength={500} placeholder="Adobe Stock, standart lisans, dosya no 123456" /></label>
      <label className="wp-check"><input type="checkbox" name="rights_confirmed" required /> Bu fotoğrafı derste kullanma hakkım var.</label>
      <div><button className="quiet" disabled={working}>Fotoğrafı ekle</button></div>
    </form>
  )
}
