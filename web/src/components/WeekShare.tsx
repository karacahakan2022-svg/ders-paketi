import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { WeekShare as Share } from '../lib/types'

// Haftanın o anki sürümünü salt okunur bağlantıyla paylaşma (meslektaşa örnek göstermek için).
export function WeekShare({ courseId, week, version }: { courseId: string; week: number; version: number }) {
  const [share, setShare] = useState<Share | null | undefined>(undefined)
  const [err, setErr] = useState('')
  const [copied, setCopied] = useState(false)
  useEffect(() => { api.share(courseId, week).then((r) => setShare(r.share)).catch(() => setShare(null)) }, [courseId, week, version])
  if (share === undefined) return null
  const url = share ? `${window.location.origin}${share.path}` : ''
  async function make() {
    setErr('')
    try {
      const r = await api.createShare(courseId, week)
      setShare(r.share)
      try { await navigator.clipboard.writeText(`${window.location.origin}${r.share.path}`); setCopied(true) } catch { /* elle kopyalanır */ }
    } catch (e) { setErr((e as Error).message) }
  }
  async function revoke() {
    if (!share) return
    try { await api.revokeShare(share.token); setShare(null); setCopied(false) } catch (e) { setErr((e as Error).message) }
  }
  const stale = share && share.version !== version
  return (
    <div className="wshare">
      {!share && <button className="link small" onClick={make}>Örnek olarak paylaş</button>}
      {share && (
        <>
          <span>Paylaşım açık{stale ? ` (sürüm ${share.version})` : ''}, {share.views} görüntülenme:</span>
          <a href={url} target="_blank" rel="noreferrer">{url.replace(/^https?:\/\//, '')}</a>
          {copied && <span className="ok">kopyalandı</span>}
          {stale && <button className="link small" onClick={make}>Son sürümü paylaş</button>}
          <button className="link small" onClick={revoke}>Paylaşımı kapat</button>
        </>
      )}
      {err && <span className="error">{err}</span>}
    </div>
  )
}
