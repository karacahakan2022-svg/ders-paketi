import { useState } from 'react'
import { api } from '../lib/api'

/** Pilot ölçümü: bu sürüm ne kadar zaman kazandırdı? */
export function TimeFeedback({ kind, draftId, guess }: { kind: 'hafta' | 'sinav'; draftId: string; guess: number }) {
  const [manual, setManual] = useState(String(guess))
  const [review, setReview] = useState('')
  const [quality, setQuality] = useState('')
  const [done, setDone] = useState('')
  const [err, setErr] = useState('')
  async function send() {
    setErr('')
    try {
      await api.feedback({ kind, draft_id: draftId, minutes_manual: Number(manual) || 0, minutes_review: Number(review) || 0, quality: quality ? Number(quality) : null, note: '' })
      const saved = (Number(manual) || 0) - (Number(review) || 0)
      setDone(saved > 0 ? `Teşekkürler. Bu sürüm yaklaşık ${Math.round(saved / 6) / 10} saat kazandırdı.` : 'Teşekkürler, kaydedildi.')
    } catch (e) { setErr((e as Error).message) }
  }
  if (done) return <p className="fine ok">{done}</p>
  return (
    <details className="review feedback">
      <summary>Bu sürüm size ne kadar zaman kazandırdı?</summary>
      <div className="feedback-row">
        <label>Elle hazırlasaydınız (dakika)<input type="number" min={0} max={6000} value={manual} onChange={(e) => setManual(e.target.value)} /></label>
        <label>Gözden geçirip düzeltmek (dakika)<input type="number" min={0} max={6000} value={review} onChange={(e) => setReview(e.target.value)} placeholder="ör. 40" /></label>
        <label>Kalite
          <select value={quality} onChange={(e) => setQuality(e.target.value)}>
            <option value="">Seçin</option>
            <option value="5">Olduğu gibi kullanılır</option>
            <option value="4">Küçük düzeltmeyle</option>
            <option value="3">Orta düzeltmeyle</option>
            <option value="2">Çok düzeltme gerekti</option>
            <option value="1">Kullanılamaz</option>
          </select>
        </label>
        <button className="quiet" disabled={!review} onClick={send}>Gönder</button>
      </div>
      {err && <p className="error">{err}</p>}
      <p className="fine">Pilot süresince kazanılan süreyi ölçüyoruz; bu bilgi yalnız ürünü geliştirmek için kullanılır.</p>
    </details>
  )
}
