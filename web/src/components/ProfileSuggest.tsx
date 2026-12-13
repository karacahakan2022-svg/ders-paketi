import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { Profile, ProfileSuggestion, SuggestJob } from '../lib/types'

type Key = keyof ProfileSuggestion
const LABELS: [Key, string][] = [
  ['course_type', 'Ders türü'], ['level', 'Düzey'], ['credits', 'Kredi'], ['ects', 'AKTS'], ['hours_theory', 'Teori saati'], ['hours_practice', 'Uygulama saati'],
  ['objectives_tr', 'Dersin amacı'], ['objectives_en', 'Course objectives'], ['description_tr', 'Dersin içeriği'], ['description_en', 'Course content'],
  ['learning_outcomes', 'Öğrenme çıktıları'], ['weeks', 'Haftalık plan'], ['assessments', 'Değerlendirme'], ['textbook', 'Ders kitabı'], ['references', 'Kaynaklar'],
]

function show(k: Key, v: unknown): string {
  if (v === null || v === undefined || v === '') return ''
  if (k === 'learning_outcomes') return (v as Profile['learning_outcomes']).map((o, i) => `ÖÇ${i + 1}: ${o.tr || o.en}`).join('\n')
  if (k === 'weeks') return (v as Profile['weeks']).filter((w) => w.topic_tr || w.topic_en || w.note).map((w) => `${w.week}. ${[w.topic_tr || w.topic_en, w.note && `(${w.note})`].filter(Boolean).join(' ')}`).join('\n')
  if (k === 'assessments') return (v as Profile['assessments']).map((a) => `${a.label || a.kind} %${a.weight}`).join(', ')
  return String(v)
}

// Bilgi paketinden (yüklenen PDF ya da bağlantı) profil önerisi: hoca alanları seçip forma işler, sonra kaydeder.
export function ProfileSuggest({ courseId, p, apply }: { courseId: string; p: Profile; apply: (patch: Partial<Profile>) => void }) {
  const [job, setJob] = useState<SuggestJob>(null)
  const [pick, setPick] = useState<Set<Key>>(new Set())
  const [err, setErr] = useState('')
  const [done, setDone] = useState('')
  const load = () => api.profileSuggestion(courseId).then((r) => setJob(r.job)).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [courseId]) // eslint-disable-line react-hooks/exhaustive-deps
  const running = job && (job.status === 'kuyrukta' || job.status === 'calisiyor')
  useEffect(() => {
    if (!running) return
    const t = window.setTimeout(load, 3000)
    return () => window.clearTimeout(t)
  }, [running, job]) // eslint-disable-line react-hooks/exhaustive-deps
  const sug = job?.status === 'bitti' ? job.result.suggestion : undefined
  const rows = sug ? LABELS.filter(([k]) => show(k, sug[k]) && show(k, sug[k]) !== show(k, p[k as keyof Profile])) : []
  useEffect(() => {
    // boş alanlar önceden seçili gelir; dolu alanın üzerine yazmak hocanın seçimidir
    setPick(new Set(rows.filter(([k]) => !show(k, p[k as keyof Profile])).map(([k]) => k)))
  }, [job?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  async function start() {
    setErr(''); setDone('')
    try { await api.suggestProfile(courseId); await load() } catch (e) { setErr((e as Error).message) }
  }
  function applyPicked() {
    if (!sug) return
    const patch: Partial<Profile> = {}
    for (const k of pick) if (k !== 'name_en') (patch as Record<string, unknown>)[k] = sug[k]
    apply(patch)
    setDone(`${pick.size} alan forma işlendi. Kaydetmeyi unutmayın.`)
  }
  const toggle = (k: Key) => setPick((s) => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n })
  return (
    <div className="psug">
      <div className="psug-line">
        <button type="button" className="quiet" onClick={start} disabled={!!running}>{running ? `Okunuyor: ${job!.step || 'sırada'}` : 'Bilgi paketinden doldur'}</button>
        <span className="fine">Kaynaklar'a yüklediğiniz bilgi paketi (yoksa yukarıdaki bağlantı) okunur; öneriler forma siz seçince işlenir.</span>
      </div>
      {job?.status === 'hata' && <p className="error">{job.error}</p>}
      {err && <p className="error">{err}</p>}
      {sug && rows.length === 0 && !done && <p className="fine">Bilgi paketindeki bilgiler formla aynı.</p>}
      {sug && rows.length > 0 && (
        <div className="psug-panel">
          <p className="fine">Kaynak: {job!.result.sources?.join(', ')}. İşaretlediğiniz alanlar formdaki değerin yerine geçer.</p>
          <ul>
            {rows.map(([k, l]) => (
              <li key={k}>
                <label className="check">
                  <input type="checkbox" checked={pick.has(k)} onChange={() => toggle(k)} />
                  <span><strong>{l}</strong>{show(k, p[k as keyof Profile]) ? <span className="fine"> (şu an dolu)</span> : <span className="fine"> (şu an boş)</span>}</span>
                </label>
                <pre className="psug-val">{show(k, sug[k])}</pre>
              </li>
            ))}
          </ul>
          <button type="button" className="primary" disabled={pick.size === 0} onClick={applyPicked}>Seçilen {pick.size} alanı forma işle</button>
        </div>
      )}
      {done && <p className="ok" role="status">{done}</p>}
    </div>
  )
}
