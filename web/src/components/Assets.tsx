import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import type { Asset, AssetKind } from '../lib/types'

export const ASSET_LABEL: Record<AssetKind, string> = {
  logo: 'Logo',
  sunum: 'Sunum şablonu',
  syllabus: 'Syllabus şablonu',
  bilgi_paketi: 'Bilgi paketi formu',
  sinav: 'Sınav kâğıdı şablonu',
  anlatim_notu: 'Anlatım notu şablonu',
}
export const ASSET_ACCEPT: Record<AssetKind, string> = {
  logo: '.png,.jpg,.jpeg,.svg',
  sunum: '.pptx,.potx',
  syllabus: '.docx', bilgi_paketi: '.docx', sinav: '.docx', anlatim_notu: '.docx',
}

export function useAssets() {
  const [assets, setAssets] = useState<Asset[] | null>(null)
  const [error, setError] = useState('')
  const reload = useCallback(() => api.assets().then(setAssets).catch((e) => setError(e.message)), [])
  useEffect(() => { reload() }, [reload])
  return { assets, error, reload, setAssets }
}

export function UploadButton({ kind, onUploaded, label }: { kind: AssetKind; onUploaded: (a: Asset) => void; label?: string }) {
  const ref = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function upload(f: File) {
    setBusy(true)
    setError('')
    const fd = new FormData()
    fd.append('kind', kind)
    fd.append('file', f)
    try { onUploaded(await api.uploadAsset(fd)) } catch (e) { setError((e as Error).message) }
    setBusy(false)
    if (ref.current) ref.current.value = ''
  }
  return (
    <span className="upload-btn">
      <input ref={ref} type="file" accept={ASSET_ACCEPT[kind]} hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
      <button type="button" className="quiet bordered" disabled={busy} onClick={() => ref.current?.click()}>
        {busy ? 'Yükleniyor…' : label ?? `${ASSET_LABEL[kind]} yükle`}
      </button>
      {error && <span className="error" role="alert">{error}</span>}
    </span>
  )
}

/** Hesap sayfasında hocanın bütün logo ve şablonları. */
export function Assets() {
  const { assets, error, reload } = useAssets()
  async function remove(a: Asset) {
    await api.deleteAsset(a.id)
    reload()
  }
  return (
    <section className="assets">
      <h2>Logo ve şablonlarım</h2>
      <p className="hint">Logoyu ve kurumunuzun şablonlarını yalnız siz kullanırsınız; başka hocalara gösterilmez. Derslerde hangi belgenin hangi şablonla hazırlanacağını ders profilindeki Kurum ve format bölümünde seçersiniz.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {assets && assets.length > 0 && (
        <ul className="asset-list">
          {assets.map((a) => (
            <li key={a.id}>
              <span className="asset-kind">{ASSET_LABEL[a.kind]}</span>
              <span className="asset-name">{a.filename}</span>
              <button type="button" className="link" onClick={() => remove(a)}>Sil</button>
            </li>
          ))}
        </ul>
      )}
      {assets && assets.length === 0 && <p className="muted">Henüz yüklediğiniz dosya yok.</p>}
      <div className="asset-actions">
        {(['logo', 'sunum', 'syllabus', 'sinav'] as AssetKind[]).map((k) => <UploadButton key={k} kind={k} onUploaded={() => reload()} />)}
      </div>
    </section>
  )
}
