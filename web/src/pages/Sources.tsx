import { useEffect, useRef, useState, type DragEvent, type FormEvent } from 'react'
import { api } from '../lib/api'
import type { Source } from '../lib/types'
import { useCourse } from './CourseLayout'

const KINDS: Record<string, string> = {
  kitap: 'Ders kitabı bölümü', makale: 'Makale', tez: 'Tez', soylesi: 'Söyleşi ya da röportaj', mevzuat: 'Mevzuat', rapor: 'Rapor',
  eski_sunum: 'Eski sunum ya da not', eski_syllabus: 'Eski syllabus', bilgi_paketi: 'Ders bilgi paketi (ders kodunu doğrular)', diger: 'Diğer',
}

const fmtSize = (b: number) => (b > 1024 * 1024 ? `${(b / 1024 / 1024).toLocaleString('tr-TR', { maximumFractionDigits: 1 })} MB` : `${Math.max(1, Math.round(b / 1024))} KB`)
const fmtWeeks = (w: number[]) => (w.length ? w.join(', ') : 'Haftaya bağlanmadı')

export function Sources() {
  const { course, reload } = useCourse()
  const [items, setItems] = useState<Source[] | null>(null)
  const [error, setError] = useState('')

  const load = () => api.sources(course.id).then(setItems).catch((e) => setError(e.message))
  useEffect(() => { load() }, [course.id]) // eslint-disable-line react-hooks/exhaustive-deps
  const indexing = !!items?.some((s) => s.index_status === 'bekliyor' || s.index_status === 'isleniyor')
  useEffect(() => {
    if (!indexing) return
    const t = window.setTimeout(load, 4000)
    return () => window.clearTimeout(t)
  }, [indexing, items]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="sources">
      <Uploader courseId={course.id} onDone={() => { load(); reload() }} />
      {error && <p className="error" role="alert">{error}</p>}
      {items && items.length === 0 && <p className="muted">Henüz kaynak yok. Ders kitabı bölümleri, mevzuat, raporlar ve eski notlarınız haftaların dayanağı olur.</p>}
      {items && items.length > 0 && (
        <table className="src-table">
          <thead>
            <tr><th>Dosya</th><th>Tür</th><th>Haftalar</th><th className="num">Boyut</th><th /></tr>
          </thead>
          <tbody>
            {items.map((s) => <SourceRow key={s.id} s={s} onChange={load} />)}
          </tbody>
        </table>
      )}
    </div>
  )
}

function SourceRow({ s, onChange }: { s: Source; onChange: () => void }) {
  const [editing, setEditing] = useState(false)
  const [weeks, setWeeks] = useState(s.weeks.join(', '))
  const [kind, setKind] = useState(s.kind)
  const [err, setErr] = useState('')

  async function save() {
    try {
      await api.patchSource(s.id, { weeks, kind })
      setEditing(false)
      onChange()
    } catch (e) { setErr((e as Error).message) }
  }
  async function remove() {
    if (!window.confirm(`${s.filename} silinsin mi?`)) return
    await api.deleteSource(s.id)
    onChange()
  }
  async function open() {
    const { url } = await api.downloadSource(s.id)
    window.open(url, '_blank', 'noopener')
  }

  return (
    <tr>
      <td><button className="link file" onClick={open}>{s.filename}</button>{s.page_count ? <span className="muted"> {s.page_count} sayfa</span> : null}<IndexState s={s} />{err && <div className="error">{err}</div>}</td>
      <td>{editing ? <select value={kind} onChange={(e) => setKind(e.target.value)}>{Object.entries(KINDS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select> : KINDS[s.kind] ?? s.kind}</td>
      <td>{editing ? <input aria-label="Haftalar" value={weeks} onChange={(e) => setWeeks(e.target.value)} placeholder="1-3, 5" /> : <span className={s.weeks.length ? '' : 'muted'}>{fmtWeeks(s.weeks)}</span>}</td>
      <td className="num">{fmtSize(s.size_bytes)}</td>
      <td className="row-actions">
        {editing ? (
          <><button className="quiet" onClick={save}>Kaydet</button><button className="quiet" onClick={() => setEditing(false)}>Vazgeç</button></>
        ) : (
          <><button className="quiet" onClick={() => setEditing(true)}>Düzenle</button><button className="quiet danger" onClick={remove}>Sil</button></>
        )}
      </td>
    </tr>
  )
}

function Uploader({ courseId, onDone }: { courseId: string; onDone: () => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [files, setFiles] = useState<File[]>([])
  const [weeks, setWeeks] = useState('')
  const [kind, setKind] = useState('kitap')
  const [rights, setRights] = useState(false)
  const [busy, setBusy] = useState(false)
  const [over, setOver] = useState(false)
  const [results, setResults] = useState<{ name: string; ok: boolean; text: string }[]>([])

  function pick(list: FileList | null) {
    if (list) setFiles([...list])
  }
  function drop(e: DragEvent) {
    e.preventDefault()
    setOver(false)
    pick(e.dataTransfer.files)
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    const out: typeof results = []
    for (const f of files) {
      const fd = new FormData()
      fd.append('file', f)
      fd.append('weeks', weeks)
      fd.append('kind', kind)
      fd.append('rights_confirmed', String(rights))
      try {
        await api.uploadSource(courseId, fd)
        out.push({ name: f.name, ok: true, text: 'Yüklendi.' })
      } catch (err) {
        out.push({ name: f.name, ok: false, text: (err as Error).message })
      }
    }
    setResults(out)
    setFiles([])
    if (input.current) input.current.value = ''
    setBusy(false)
    onDone()
  }

  return (
    <form className="uploader" onSubmit={submit}>
      <div
        className={over ? 'drop over' : 'drop'}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
      >
        <p><strong>Dosyaları buraya bırakın</strong> ya da <button type="button" className="link" onClick={() => input.current?.click()}>bilgisayardan seçin</button>.</p>
        <p className="muted">PDF, Word, PowerPoint, txt; dosya başına en çok 50 MB. Öğrenci listesi, not çizelgesi ya da cevap kâğıdı yüklemeyin; uygulama bunları reddeder.</p>
        <input ref={input} type="file" multiple hidden accept=".pdf,.docx,.pptx,.txt,.md" onChange={(e) => pick(e.target.files)} />
        {files.length > 0 && <ul className="picked">{files.map((f) => <li key={f.name}>{f.name}</li>)}</ul>}
      </div>
      {files.length > 0 && (
        <div className="upload-opts">
          <div className="row">
            <label className="w-term">Tür<select value={kind} onChange={(e) => setKind(e.target.value)}>{Object.entries(KINDS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
            <label className="grow">Kullanılacağı haftalar<input value={weeks} onChange={(e) => setWeeks(e.target.value)} placeholder="1-3, 5 (sonra da değiştirebilirsiniz)" /></label>
          </div>
          <label className="check">
            <input type="checkbox" checked={rights} onChange={(e) => setRights(e.target.checked)} />
            Bu kaynakları derste kullanma hakkım var. Kaynak yalnız bu derste kullanılır, başka kullanıcıya ya da model eğitimine gitmez.
          </label>
          <button className="primary" disabled={busy || !rights}>{busy ? 'Yükleniyor…' : `${files.length} dosyayı yükle`}</button>
        </div>
      )}
      {results.length > 0 && (
        <ul className="results">{results.map((r) => <li key={r.name} className={r.ok ? 'ok' : 'error'}><strong>{r.name}</strong>: {r.text}</li>)}</ul>
      )}
    </form>
  )
}

function IndexState({ s }: { s: Source }) {
  if (s.index_status === 'hazir') return <div className="muted small">Aranabilir: üretimde yalnız haftanın konusuna uyan {s.chunk_count} parçadan seçilir.</div>
  if (s.index_status === 'hata') return <div className="muted small">Dosya parçalara bölünemedi; üretimde dosyanın başı kullanılır.</div>
  return <div className="muted small">Hazırlanıyor: dosya aranabilir parçalara bölünüyor.</div>
}
