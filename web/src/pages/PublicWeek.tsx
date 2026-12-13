import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../lib/api'
import type { PublicShare } from '../lib/types'

// Salt okunur örnek hafta: giriş istemez. Anlatım notu, kaynak dosyaları ve kaynakça paylaşılmaz.
export function PublicWeek() {
  const { token = '' } = useParams()
  const [d, setD] = useState<PublicShare | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { api.publicShare(token).then(setD).catch((e) => setErr(e.message)) }, [token])
  useEffect(() => { if (d) document.title = `${d.course.code} ${d.week}. hafta · Ders Paketi örneği` }, [d])
  return (
    <div className="public">
      <header className="topbar">
        <a href="/" className="brand">Ders Paketi</a>
        <nav><a href={d?.invite_code ? `/?davet=${d.invite_code}` : '/'} className="who">Kendi dersiniz için deneyin</a></nav>
      </header>
      <section className="page">
        {err && <p className="error" role="alert">{err}</p>}
        {!d && !err && <p className="muted">Yükleniyor…</p>}
        {d && (
          <>
            <p className="pub-meta">{d.course.code} {d.course.name}{d.instructor && ` · ${d.instructor}`}{d.institution && `, ${d.institution}`}</p>
            <h1>{d.week}. hafta{d.title && `: ${d.title}`}</h1>
            <p className="hint">
              Bu sayfa öğretim elemanının paylaştığı salt okunur bir örnektir. Sunum Ders Paketi ile hazırlandı ve öğretim elemanınca gözden geçirildi.
              {d.pdf_url && <> <a href={d.pdf_url}>Sunumu PDF olarak indirin</a>.</>}
            </p>
            <ol className="pub-slides">
              {d.slides.map((s, i) => (
                <li key={i} className={`pub-slide ${s.type}`}>
                  <h2>{s.num && <span className="pub-num">{s.num}</span>}{s.title}</h2>
                  {s.subtitle && <p className="pub-sub">{s.subtitle}</p>}
                  {s.lead.length > 0 && <ul>{s.lead.map((x, k) => <li key={k}>{x}</li>)}</ul>}
                  {s.blocks.map((b, k) => b.figure
                    ? <p key={k} className="pub-fig">{b.title} <span className="fine">(şekil ve tablolar PDF'te)</span></p>
                    : <div key={k} className="pub-block"><h3>{b.title}</h3><ul>{b.items.map((x, j) => <li key={j}>{x}</li>)}</ul></div>)}
                </li>
              ))}
            </ol>
            <p className="pub-cta">
              Ders Paketi, öğretim elemanlarının ders profilinden ve kendi kaynaklarından haftalık sunum, anlatım notu ve sınav hazırlamasına yardım eder.{' '}
              <a href={d.invite_code ? `/?davet=${d.invite_code}` : '/'}>Üniversite e-postanızla deneyin</a>.
            </p>
          </>
        )}
      </section>
    </div>
  )
}
