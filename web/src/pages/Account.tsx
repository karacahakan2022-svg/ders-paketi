import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../lib/api'

export function Account() {
  const [name, setName] = useState('')
  const [title, setTitle] = useState('')
  const [email, setEmail] = useState('')
  const [msg, setMsg] = useState('')

  useEffect(() => {
    api.me().then((m) => { setName(m.full_name ?? ''); setTitle(m.title ?? ''); setEmail(m.email) }).catch((e) => setMsg(e.message))
  }, [])

  async function submit(e: FormEvent) {
    e.preventDefault()
    try {
      await api.updateMe({ full_name: name, title })
      setMsg('Kaydedildi.')
    } catch (err) { setMsg((err as Error).message) }
  }

  return (
    <section className="page narrow">
      <h1>Hesabım</h1>
      <form className="new-course" onSubmit={submit}>
        <p className="muted">{email}</p>
        <div className="row">
          <label className="w-term">Unvan<input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Dr. Öğr. Üyesi" /></label>
          <label className="grow">Ad soyad<input required value={name} onChange={(e) => setName(e.target.value)} /></label>
        </div>
        <p className="hint">Yeni açtığınız derslerde öğretim elemanı alanı bu adla dolar.</p>
        <div className="actions"><button className="primary">Kaydet</button>{msg && <span role="status" className="muted">{msg}</span>}</div>
      </form>
    </section>
  )
}
