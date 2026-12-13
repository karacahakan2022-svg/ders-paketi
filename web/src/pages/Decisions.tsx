import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { Decision } from '../lib/types'
import { useCourse } from './CourseLayout'

const fmt = new Intl.DateTimeFormat('tr-TR', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Istanbul' })

export function Decisions() {
  const { course } = useCourse()
  const [items, setItems] = useState<Decision[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { api.decisions(course.id).then(setItems).catch((e) => setError(e.message)) }, [course.id])

  return (
    <div className="log">
      <p className="hint">Her üretim, komut ve profil değişikliği buraya düşer. "Nerede kaldık" sorusunun cevabı en üstteki kayıttır.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {items && items.length === 0 && <p className="muted">Henüz kayıt yok.</p>}
      {items && (
        <ol className="timeline" reversed>
          {items.map((d) => (
            <li key={d.id}>
              <time dateTime={d.at}>{fmt.format(new Date(d.at))}</time>
              <div>
                <strong>{d.instruction}</strong>
                {d.summary && <p>{d.summary}</p>}
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
