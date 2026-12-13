import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../lib/api'
import type { VideoSuggestion, WeekVideo, WeekVideos as Data } from '../lib/types'

const ORIGIN: Record<WeekVideo['origin'], string> = {
  sistem: 'Sistem seçti',
  oneri: 'Önerilerden seçtiniz',
  hoca: 'Sizin bağlantınız',
}

// Haftanın videoları: sistem üretimde konuya uyan bir YouTube videosu ekler; hoca kaldırır,
// önerilerden başkasını seçer ya da kendi YouTube bağlantısını verir. Değişiklik kredisiz sunuma işlenir.
export function WeekVideos({ courseId, week, hasDraft, busy }: { courseId: string; week: number; hasDraft: boolean; busy: boolean }) {
  const [data, setData] = useState<Data | null>(null)
  const [open, setOpen] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [url, setUrl] = useState('')
  const [sugs, setSugs] = useState<VideoSuggestion[] | null>(null)
  const [err, setErr] = useState('')
  const [working, setWorking] = useState(false)

  const load = () => api.videos(courseId, week).then(setData).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [courseId, week, busy]) // eslint-disable-line react-hooks/exhaustive-deps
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
  const add = (u: string) => run(async () => { await api.addVideo(courseId, week, u); setUrl(''); setSugs((s) => s?.filter((x) => x.url !== u) ?? null) })
  const remove = (v: WeekVideo) => run(() => api.deleteVideo(courseId, week, v.id))
  async function showSugs(refresh = false) {
    setErr('')
    try { setSugs((await api.suggestVideos(courseId, week, refresh)).items) } catch (e) { setErr((e as Error).message) }
  }
  async function apply() {
    setErr('')
    try { await api.applyVideos(courseId, week); setDirty(false); await load() } catch (e) { setErr((e as Error).message) }
  }
  function submit(e: FormEvent) { e.preventDefault(); if (url.trim()) add(url.trim()) }

  const summary = items.length === 0 ? 'Video yok' : items.length === 1 ? `Video: ${items[0].title}` : `${items.length} video`
  return (
    <div className="wv">
      <div className="wv-line">
        <span className={items.length ? '' : 'muted'}>{summary}</span>
        {applying && <span className="running" role="status">Videolar sunuma işleniyor</span>}
        {data.job?.status === 'hata' && !applying && <span className="error">{data.job.error}</span>}
        <button className="link small" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? 'Kapat' : 'Videoları düzenle'}</button>
      </div>
      {open && (
        <div className="wv-panel">
          <p className="fine">Sistem her hafta konuya uyan bir YouTube videosu bulursa sunuma bir sayfa olarak ekler (küçük resim ve bağlantı). Uygun video yoksa sayfa eklenmez. Bir haftada en çok {data.max} video olur.</p>
          {items.length > 0 && (
            <ul className="wv-list">
              {items.map((v) => (
                <li key={v.id}>
                  <a className="wv-thumb" href={v.url} target="_blank" rel="noopener noreferrer" aria-label={`${v.title} (YouTube)`}><img src={v.thumbnail_url} alt="" width={96} height={54} loading="lazy" onError={(e) => { e.currentTarget.style.visibility = 'hidden' }} /></a>
                  <div>
                    <a href={v.url} target="_blank" rel="noopener noreferrer" className="wv-title">{v.title}</a>
                    <span className="fine">{[v.channel, v.duration, ORIGIN[v.origin]].filter(Boolean).join(' · ')}</span>
                  </div>
                  <button className="quiet danger" disabled={working} onClick={() => remove(v)}>Kaldır</button>
                </li>
              ))}
            </ul>
          )}
          {!full && (
            <form className="wv-add" onSubmit={submit}>
              <input aria-label="YouTube bağlantısı" placeholder="YouTube bağlantısı (youtube.com/watch?v=… ya da youtu.be/…)" value={url} onChange={(e) => setUrl(e.target.value)} />
              <button className="quiet" disabled={working || !url.trim()}>Ekle</button>
            </form>
          )}
          {data.suggest_available && !full && (
            sugs === null ? <button className="link small" onClick={() => showSugs()}>Konuya uygun başka videoları göster</button> : (
              <div className="wv-sugs">
                {sugs.length === 0 && <p className="muted">Bu konu için başka uygun video bulunamadı.</p>}
                <ul className="wv-list">
                  {sugs.map((s) => (
                    <li key={s.video_id}>
                      <a className="wv-thumb" href={s.url} target="_blank" rel="noopener noreferrer" aria-label={`${s.title} (YouTube)`}><img src={s.thumbnail_url} alt="" width={96} height={54} loading="lazy" onError={(e) => { e.currentTarget.style.visibility = 'hidden' }} /></a>
                      <div>
                        <a href={s.url} target="_blank" rel="noopener noreferrer" className="wv-title">{s.title}</a>
                        <span className="fine">{[s.channel, s.duration, s.license === 'creativeCommon' ? 'Creative Commons' : ''].filter(Boolean).join(' · ')}</span>
                      </div>
                      <button className="quiet" disabled={working} onClick={() => add(s.url)}>Ekle</button>
                    </li>
                  ))}
                </ul>
                <button className="link small" onClick={() => showSugs(true)}>Yeniden ara</button>
              </div>
            )
          )}
          {!data.suggest_available && <p className="fine">Otomatik video önerisi şu an kapalı; YouTube bağlantısını kendiniz ekleyebilirsiniz.</p>}
          {dirty && hasDraft && !applying && (
            <div className="wv-apply">
              <span>Değişiklik son sürüme henüz işlenmedi.</span>
              <button className="primary" onClick={apply}>Sunuma işle</button>
              <span className="fine">Kredi düşmez; yalnız sunum ve PDF yenilenir.</span>
            </div>
          )}
          {dirty && !hasDraft && <p className="fine">Videolar haftayı hazırladığınızda sunuma girer.</p>}
          {err && <p className="error" role="alert">{err}</p>}
        </div>
      )}
    </div>
  )
}
